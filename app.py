"""Streamlit UI for the university academic/scholarship counseling multi-agent demo.

Run from the project root:
    streamlit run app.py

This UI keeps the existing LangGraph runtime alive in a background event loop so
InMemorySaver can resume consultation-consent interrupts across Streamlit reruns.
All student data and staff handoff are simulated.
"""
from __future__ import annotations

import asyncio
import re
import threading
from uuid import uuid4

import streamlit as st

import config
from project import Command, Log, create_runtime
from database.db_init import create_tables, get_connection


# ---------------------------------------------------------------------
# Database helpers: student registration only (no account/password).
# ---------------------------------------------------------------------
def register_student(
    student_id: str,
    name: str,
    department: str,
    grade: int,
    total_credits: int,
    major_credits: int,
    general_credits: int,
    other_credits: int,
    required_credits: int,
    gpa: float,
) -> None:
    sid = student_id.strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{3,20}", sid):
        raise ValueError("학번은 영문 대문자·숫자·하이픈·밑줄 조합으로 3~20자 입력해 주세요.")
    if not name.strip() or not department.strip():
        raise ValueError("이름과 학과를 입력해 주세요.")
    if not 1 <= grade <= 6:
        raise ValueError("학년은 1~6학년 범위로 입력해 주세요.")
    credits = [total_credits, major_credits, general_credits, other_credits, required_credits]
    if any(value < 0 for value in credits):
        raise ValueError("학점은 0 이상이어야 합니다.")
    if total_credits > 300 or required_credits < 1 or required_credits > 300:
        raise ValueError("총 이수 학점 또는 졸업 기준 학점을 확인해 주세요.")
    if not 0.0 <= gpa <= 4.5:
        raise ValueError("평점은 0.0~4.5 범위로 입력해 주세요.")

    # students + academic_info를 한 트랜잭션으로 저장한다.
    try:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO students (student_id, name, department, grade, status)
                VALUES (?, ?, ?, ?, '재학')
                """,
                (sid, name.strip(), department.strip(), grade),
            )
            conn.execute(
                """
                INSERT INTO academic_info
                (student_id, total_credits, major_credits, general_credits,
                 other_credits, required_credits, gpa)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid, total_credits, major_credits, general_credits,
                    other_credits, required_credits, gpa,
                ),
            )
    except Exception as exc:
        # 중복 학번/DB 오류를 화면에 안전하게 표시한다.
        if "UNIQUE constraint failed" in str(exc):
            raise ValueError("이미 등록된 학번입니다. 기존 학번으로 상담을 시작해 주세요.") from exc
        raise


def get_student(student_id: str):
    sid = student_id.strip().upper()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT s.student_id, s.name, s.department, s.grade, s.status,
                   a.total_credits, a.major_credits, a.general_credits,
                   a.other_credits, a.required_credits, a.gpa
            FROM students s
            JOIN academic_info a ON a.student_id = s.student_id
            WHERE s.student_id = ?
            """,
            (sid,),
        ).fetchone()
    return dict(row) if row else None


def update_student_total_credits(student_id: str, total_credits: int) -> None:
    """시연용: 선택한 학생의 총 이수 학점만 SQLite에서 수정한다."""
    sid = student_id.strip().upper()
    if not 0 <= total_credits <= 300:
        raise ValueError("총 이수 학점은 0~300 범위로 입력해 주세요.")

    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE academic_info
            SET total_credits = ?
            WHERE student_id = ?
            """,
            (int(total_credits), sid),
        )
        if cursor.rowcount == 0:
            raise ValueError("해당 학생의 학사 정보가 존재하지 않습니다.")


def create_chat_tables() -> None:
    """Create persistent conversation/message tables in the existing SQLite DB."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                conversation_id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '새 상담',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                kind TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (conversation_id) REFERENCES chat_sessions(conversation_id)
                    ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_chat_sessions_student_updated "
            "ON chat_sessions(student_id, updated_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation "
            "ON chat_messages(conversation_id, message_id)"
        )


def cleanup_empty_chat_sessions(student_id: str, keep_conversation_id: str | None = None) -> None:
    """Remove unused draft conversations, while preserving the currently open draft."""
    sid = student_id.strip().upper()
    with get_connection() as conn:
        if keep_conversation_id:
            conn.execute(
                """
                DELETE FROM chat_sessions
                WHERE student_id = ?
                  AND conversation_id <> ?
                  AND NOT EXISTS (
                      SELECT 1 FROM chat_messages m
                      WHERE m.conversation_id = chat_sessions.conversation_id
                  )
                """,
                (sid, keep_conversation_id),
            )
        else:
            conn.execute(
                """
                DELETE FROM chat_sessions
                WHERE student_id = ?
                  AND NOT EXISTS (
                      SELECT 1 FROM chat_messages m
                      WHERE m.conversation_id = chat_sessions.conversation_id
                  )
                """,
                (sid,),
            )


def create_chat_session(student_id: str) -> str:
    # 새 대화를 만들 때 이전에 시작만 하고 질문하지 않은 빈 대화는 정리한다.
    cleanup_empty_chat_sessions(student_id)
    conversation_id = uuid4().hex
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO chat_sessions (conversation_id, student_id, title) VALUES (?, ?, ?)",
            (conversation_id, student_id.strip().upper(), "새 상담"),
        )
    return conversation_id


def list_chat_sessions(student_id: str):
    # 현재 열려 있는 빈 대화는 보존하되, 목록에는 실제 메시지가 있는 대화만 노출한다.
    cleanup_empty_chat_sessions(
        student_id,
        keep_conversation_id=st.session_state.get("conversation_id"),
    )
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT s.conversation_id, s.title, s.created_at, s.updated_at
            FROM chat_sessions s
            WHERE s.student_id = ?
              AND EXISTS (
                  SELECT 1 FROM chat_messages m
                  WHERE m.conversation_id = s.conversation_id
              )
            ORDER BY s.updated_at DESC, s.created_at DESC
            """,
            (student_id.strip().upper(),),
        ).fetchall()
    return [dict(row) for row in rows]


def load_chat_messages(conversation_id: str):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT role, content, kind FROM chat_messages
            WHERE conversation_id = ? ORDER BY message_id
            """,
            (conversation_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_chat_session(student_id: str, conversation_id: str) -> bool:
    """Delete one conversation owned by the selected student, including its messages."""
    sid = student_id.strip().upper()
    with get_connection() as conn:
        owned = conn.execute(
            "SELECT 1 FROM chat_sessions WHERE conversation_id = ? AND student_id = ?",
            (conversation_id, sid),
        ).fetchone()
        if not owned:
            return False
        # Delete messages explicitly so cleanup does not depend on SQLite FK settings.
        conn.execute(
            "DELETE FROM chat_messages WHERE conversation_id = ?",
            (conversation_id,),
        )
        conn.execute(
            "DELETE FROM chat_sessions WHERE conversation_id = ? AND student_id = ?",
            (conversation_id, sid),
        )
    return True


def persist_chat_message(role: str, content: str, kind: str | None = None) -> None:
    conversation_id = st.session_state.get("conversation_id")
    if not conversation_id:
        return
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO chat_messages (conversation_id, role, content, kind) VALUES (?, ?, ?, ?)",
            (conversation_id, role, content, kind),
        )
        if role == "user":
            row = conn.execute(
                "SELECT title FROM chat_sessions WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            if row and row["title"] == "새 상담":
                title = content.strip().replace("\n", " ")[:30] or "새 상담"
                conn.execute(
                    "UPDATE chat_sessions SET title = ?, updated_at = datetime('now', 'localtime') "
                    "WHERE conversation_id = ?",
                    (title, conversation_id),
                )
            else:
                conn.execute(
                    "UPDATE chat_sessions SET updated_at = datetime('now', 'localtime') "
                    "WHERE conversation_id = ?",
                    (conversation_id,),
                )
        else:
            conn.execute(
                "UPDATE chat_sessions SET updated_at = datetime('now', 'localtime') "
                "WHERE conversation_id = ?",
                (conversation_id,),
            )


# ---------------------------------------------------------------------
# Persistent async runtime. One graph/checkpointer is kept alive while
# Streamlit reruns; unique thread_id values isolate individual sessions.
# ---------------------------------------------------------------------
class GraphRuntime:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(
            target=self.loop.run_forever,
            name="langgraph-event-loop",
            daemon=True,
        )
        self.thread.start()
        self.log = Log()
        self.graph = None
        self.lock = asyncio.Lock()
        future = asyncio.run_coroutine_threadsafe(self._initialize(), self.loop)
        future.result(timeout=180)

    async def _initialize(self):
        self.context = create_runtime(self.log)
        self.graph = await self.context.__aenter__()

    async def _invoke(self, payload, cfg, resume=False):
        async with self.lock:
            if resume:
                return await self.graph.ainvoke(Command(resume=payload), cfg)
            return await self.graph.ainvoke(payload, cfg)

    def invoke(self, payload, cfg, resume=False):
        future = asyncio.run_coroutine_threadsafe(
            self._invoke(payload, cfg, resume=resume), self.loop
        )
        return future.result(timeout=300)


@st.cache_resource
def get_graph_runtime():
    return GraphRuntime()


def add_chat_message(role: str, content: str, kind: str | None = None):
    item = {"role": role, "content": content, "kind": kind}
    st.session_state.chat_messages.append(item)
    persist_chat_message(role, content, kind)


def handle_graph_output(out):
    """Store LangGraph interrupts and add user-facing messages to chat history."""
    interrupts = out.get("__interrupt__", [])
    if interrupts:
        value = interrupts[0].value
        kind = value.get("kind")
        st.session_state.pending_kind = kind
        st.session_state.pending_value = value
        st.session_state.last_graph_output = out

        # Avoid duplicate chat bubbles if Streamlit reruns.
        marker = f"pending:{kind}:{st.session_state.thread_id}"
        if st.session_state.last_chat_marker != marker:
            if kind == "consultation_consent":
                notice = value.get(
                    "notice",
                    "추가 확인이 필요한 문의입니다. 담당자 상담 요청을 모의 접수할지 선택해 주세요."
                )
                add_chat_message("assistant", notice, "consent")
            st.session_state.last_chat_marker = marker
        return

    st.session_state.pending_kind = None
    st.session_state.pending_value = None
    st.session_state.last_graph_output = out
    st.session_state.last_result = out

    reply = out.get("reply") or out.get("response")
    if reply:
        marker = f"result:{st.session_state.thread_id}"
        if st.session_state.last_chat_marker != marker:
            add_chat_message("assistant", str(reply), "final")
            st.session_state.last_chat_marker = marker


# ---------------------------------------------------------------------
# Streamlit chat page.
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="대학 학사·장학 상담 AI",
    page_icon="🎓",
    layout="wide",
)

try:
    create_tables()
    create_chat_tables()
except Exception as exc:
    st.error(f"데이터베이스 초기화 오류: {exc}")
    st.stop()

st.title("🎓 대학 학사·장학 상담 AI")
st.caption("학생의 감정 상태를 고려하는 RAG·MCP 기반 멀티 에이전트")
st.info(
    "시연용 서비스입니다. 학생 정보는 SQLite에 저장되는 가상 데이터이며, "
    "실제 대학 학사 시스템이나 담당자에게 연결되지 않습니다."
)

for key, default in {
    "student_id": "",
    "pending_kind": None,
    "pending_value": None,
    "last_graph_output": None,
    "last_result": None,
    "thread_id": None,
    "conversation_id": None,
    "chat_messages": [],
    "last_chat_marker": None,
    "delete_confirmation_id": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

with st.sidebar:
    st.header("🎓 상담 메뉴")
    page = st.radio(
        "화면 선택",
        ["AI 상담 채팅", "학생 정보 등록", "학사정보 수정(시연)"],
        label_visibility="collapsed",
    )
    st.divider()
    st.subheader("현재 학생")
    if st.session_state.student_id:
        profile = get_student(st.session_state.student_id)
        if profile:
            st.success(f"{profile['name']} ({profile['student_id']})")
            st.caption(f"{profile['department']} · {profile['grade']}학년")
            st.caption(
                f"이수 {profile['total_credits']} / "
                f"졸업 기준 {profile['required_credits']}학점"
            )
            if st.button("학생 변경", use_container_width=True):
                st.session_state.student_id = ""
                st.session_state.pending_kind = None
                st.session_state.pending_value = None
                st.session_state.thread_id = None
                st.session_state.conversation_id = None
                st.session_state.chat_messages = []
                st.session_state.last_chat_marker = None
                st.session_state.delete_confirmation_id = None
                st.rerun()
        else:
            st.session_state.student_id = ""
            st.info("등록된 학생이 없습니다.")
    else:
        st.info("학생을 등록하거나 기존 학번을 선택해 주세요.")

    # ChatGPT-style conversation history in the sidebar.
    if st.session_state.student_id:
        st.divider()
        st.subheader("💬 이전 상담")
        if st.button("＋ 새 상담", use_container_width=True, type="primary"):
            st.session_state.conversation_id = create_chat_session(st.session_state.student_id)
            st.session_state.chat_messages = []
            st.session_state.thread_id = None
            st.session_state.pending_kind = None
            st.session_state.pending_value = None
            st.session_state.last_result = None
            st.session_state.last_chat_marker = None
            st.rerun()

        sessions = list_chat_sessions(st.session_state.student_id)
        if not sessions:
            st.caption("아직 저장된 상담이 없습니다.")
        for session in sessions:
            conversation_id = session["conversation_id"]
            label = session["title"] or "새 상담"
            if len(label) > 28:
                label = label[:28] + "…"

            open_col, delete_col = st.columns([5, 1])
            is_active = conversation_id == st.session_state.conversation_id
            if open_col.button(
                f"{'▸ ' if is_active else ''}{label}",
                key=f"open_chat_{conversation_id}",
                use_container_width=True,
            ):
                st.session_state.conversation_id = conversation_id
                st.session_state.chat_messages = load_chat_messages(conversation_id)
                st.session_state.thread_id = None
                st.session_state.pending_kind = None
                st.session_state.pending_value = None
                st.session_state.last_result = None
                st.session_state.last_chat_marker = None
                st.session_state.delete_confirmation_id = None
                st.rerun()

            if delete_col.button(
                "🗑",
                key=f"delete_chat_{conversation_id}",
                help="이 상담 내역 삭제",
                use_container_width=True,
            ):
                st.session_state.delete_confirmation_id = conversation_id
                st.rerun()

            if st.session_state.delete_confirmation_id == conversation_id:
                st.warning(f"'{label}' 상담 내역을 삭제할까요? 삭제한 내역은 복구할 수 없습니다.")
                confirm_col, cancel_col = st.columns(2)
                if confirm_col.button(
                    "삭제",
                    key=f"confirm_delete_{conversation_id}",
                    type="primary",
                    use_container_width=True,
                ):
                    deleted = delete_chat_session(st.session_state.student_id, conversation_id)
                    if deleted and st.session_state.conversation_id == conversation_id:
                        st.session_state.conversation_id = None
                        st.session_state.chat_messages = []
                        st.session_state.thread_id = None
                        st.session_state.pending_kind = None
                        st.session_state.pending_value = None
                        st.session_state.last_result = None
                        st.session_state.last_graph_output = None
                        st.session_state.last_chat_marker = None
                    st.session_state.delete_confirmation_id = None
                    st.rerun()
                if cancel_col.button(
                    "취소",
                    key=f"cancel_delete_{conversation_id}",
                    use_container_width=True,
                ):
                    st.session_state.delete_confirmation_id = None
                    st.rerun()



if page == "학사정보 수정(시연)":
    st.header("학사정보 수정 (시연용)")
    st.caption(
        "가상 학생 데이터의 총 이수 학점을 수정합니다. "
        "변경 내용은 SQLite에 저장되며 System Agent의 MCP 조회에 반영됩니다."
    )
    st.warning("시연 전용 기능입니다. 실제 대학 학사 시스템의 정보는 변경되지 않습니다.")

    # 현재 학생이 선택되어 있지 않으면 등록된 학번을 입력해 선택한다.
    if not st.session_state.student_id:
        with st.form("select_student_for_edit_form"):
            edit_student_id = st.text_input(
                "수정할 학생 ID",
                placeholder="예: S1001",
            )
            select_for_edit = st.form_submit_button(
                "학생 불러오기",
                type="primary",
                use_container_width=True,
            )
        if select_for_edit:
            selected_profile = get_student(edit_student_id)
            if selected_profile:
                st.session_state.student_id = selected_profile["student_id"]
                st.rerun()
            else:
                st.error("등록된 학생 ID를 찾을 수 없습니다.")
        st.stop()

    edit_profile = get_student(st.session_state.student_id)
    if not edit_profile:
        st.error("현재 선택된 학생의 학사 정보를 찾을 수 없습니다.")
        st.stop()

    st.markdown(
        f"**대상 학생:** {edit_profile['name']} "
        f"({edit_profile['student_id']}) · {edit_profile['department']}"
    )
    st.metric("현재 총 이수 학점", f"{edit_profile['total_credits']}학점")

    with st.form("academic_credit_edit_form"):
        new_total_credits = st.number_input(
            "변경할 총 이수 학점",
            min_value=0,
            max_value=300,
            value=int(edit_profile["total_credits"]),
            step=1,
            key=f"edit_total_credits_{edit_profile['student_id']}",
        )
        save_academic_change = st.form_submit_button(
            "학사정보 변경 저장",
            type="primary",
            use_container_width=True,
        )

    if save_academic_change:
        try:
            update_student_total_credits(
                edit_profile["student_id"],
                int(new_total_credits),
            )
            st.success(
                f"{edit_profile['student_id']} 학생의 총 이수 학점을 "
                f"{int(new_total_credits)}학점으로 변경했습니다."
            )
            st.info(
                "AI 상담 채팅으로 이동한 뒤 새 상담에서 동일한 질문을 입력해 "
                "변경된 정보가 조회되는지 확인하세요."
            )
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"학사정보 변경 중 오류가 발생했습니다: {type(exc).__name__}: {exc}")


if page == "학생 정보 등록":
    st.header("학생 정보 등록")
    st.caption("계정이나 비밀번호 없이 학생 기본 정보와 학사 정보를 등록합니다.")
    with st.form("student_registration_form"):
        c1, c2 = st.columns(2)
        with c1:
            student_id = st.text_input("학번", placeholder="예: S2001").strip().upper()
            name = st.text_input("이름")
            department = st.text_input("학과", placeholder="예: AISW")
            grade = st.number_input("학년", min_value=1, max_value=6, value=3, step=1)
        with c2:
            total_credits = st.number_input("총 이수 학점", min_value=0, max_value=300, value=0)
            required_credits = st.number_input("졸업 기준 학점", min_value=1, max_value=300, value=130)
            gpa = st.number_input("평점 (4.5 만점)", min_value=0.0, max_value=4.5, value=0.0, step=0.01)
        st.markdown("**이수 학점 세부 내역**")
        a, b, c = st.columns(3)
        with a:
            major_credits = st.number_input("전공 학점", min_value=0, max_value=300, value=0)
        with b:
            general_credits = st.number_input("교양 학점", min_value=0, max_value=300, value=0)
        with c:
            other_credits = st.number_input("기타 학점", min_value=0, max_value=300, value=0)
        submitted = st.form_submit_button("학생 정보 등록", type="primary", use_container_width=True)

    if submitted:
        try:
            register_student(
                student_id, name, department, int(grade), int(total_credits),
                int(major_credits), int(general_credits), int(other_credits),
                int(required_credits), float(gpa),
            )
            st.session_state.student_id = student_id
            st.session_state.pending_kind = None
            st.session_state.pending_value = None
            st.session_state.thread_id = None
            st.session_state.conversation_id = None
            st.session_state.chat_messages = []
            st.session_state.last_chat_marker = None
            st.success(f"{name.strip()} 학생 등록 완료! 이제 AI 상담 채팅을 이용할 수 있습니다.")
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"등록 중 오류가 발생했습니다: {type(exc).__name__}: {exc}")

elif page == "AI 상담 채팅":
    st.header("AI 상담 채팅")

    # 학생이 아직 선택되지 않은 경우, 채팅 화면에서 기존 등록 학번으로 바로 시작할 수 있다.
    if not st.session_state.student_id:
        st.subheader("기존 등록 학생으로 시작")
        st.caption("이미 등록된 학생은 학번을 입력해 상담을 시작할 수 있습니다.")
        with st.form("existing_student_chat_form"):
            existing_id = st.text_input(
                "학번",
                placeholder="예: S1001",
                key="existing_student_chat_id",
            )
            choose_existing = st.form_submit_button(
                "상담 시작",
                type="primary",
                use_container_width=True,
            )
        if choose_existing:
            profile = get_student(existing_id)
            if profile:
                st.session_state.student_id = profile["student_id"]
                st.session_state.pending_kind = None
                st.session_state.pending_value = None
                st.session_state.thread_id = None
                st.session_state.conversation_id = None
                st.session_state.chat_messages = []
                st.session_state.last_chat_marker = None
                st.rerun()
            else:
                st.error("등록된 학번을 찾을 수 없습니다.")

        st.info("신규 학생이라면 사이드바의 '학생 정보 등록' 메뉴에서 먼저 정보를 등록해 주세요.")
        st.stop()

    # 이미 학생이 선택된 경우에는 다른 등록 학생으로 전환할 수 있다.
    with st.expander("다른 기존 학생으로 시작"):
        with st.form("switch_existing_student_form"):
            switch_id = st.text_input(
                "변경할 학번",
                placeholder="예: S1002",
                key="switch_existing_student_id",
            )
            switch_existing = st.form_submit_button("학생 변경")
        if switch_existing:
            profile = get_student(switch_id)
            if profile:
                st.session_state.student_id = profile["student_id"]
                st.session_state.pending_kind = None
                st.session_state.pending_value = None
                st.session_state.thread_id = None
                st.session_state.conversation_id = None
                st.session_state.chat_messages = []
                st.session_state.last_chat_marker = None
                st.rerun()
            else:
                st.error("등록된 학번을 찾을 수 없습니다.")

    profile = get_student(st.session_state.student_id)
    if not profile:
        st.error("학생 정보를 찾을 수 없습니다. 다시 등록하거나 학번을 선택해 주세요.")
        st.stop()

    if not st.session_state.conversation_id:
        st.session_state.conversation_id = create_chat_session(st.session_state.student_id)
        st.session_state.chat_messages = []

    # Render previous conversation.
    for item in st.session_state.chat_messages:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])
            if item.get("kind") == "consent":
                st.caption("동의 여부를 선택하기 전에는 상담 요청이 저장되지 않습니다.")

    # If the graph is waiting for a decision, show controls instead of chat input.
    if st.session_state.pending_kind:
        pending = st.session_state.pending_value or {}
        cfg = {
            "configurable": {"thread_id": st.session_state.thread_id},
            "recursion_limit": config.GRAPH_LIMIT,
        }
        runtime = get_graph_runtime()

        if st.session_state.pending_kind == "consultation_consent":
            st.warning("담당자 상담 요청을 모의 접수할까요?")
            st.caption(
                "동의한 경우에만 가상 상담 요청이 SQLite에 저장됩니다. "
                "실제 담당자에게 전달되지는 않습니다."
            )
            yes_col, no_col = st.columns(2)
            if yes_col.button("동의하고 모의 접수", type="primary", use_container_width=True):
                with st.spinner("상담 요청을 모의 접수하고 있습니다..."):
                    try:
                        out = runtime.invoke({"consent": True}, cfg, resume=True)
                        handle_graph_output(out)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"모의 접수 오류: {type(exc).__name__}: {exc}")
            if no_col.button("동의하지 않음", use_container_width=True):
                try:
                    out = runtime.invoke({"consent": False}, cfg, resume=True)
                    handle_graph_output(out)
                    st.rerun()
                except Exception as exc:
                    st.error(f"처리 오류: {type(exc).__name__}: {exc}")

    else:
        # 상담 분야 선택 UI는 숨기고 기본 분류를 사용한다.
        category = "기타"
        user_prompt = st.chat_input("궁금한 내용을 입력하세요.")
        if user_prompt:
            # 현재 실행 중에도 사용자가 보낸 질문을 즉시 채팅창에 표시한다.
            # 다음 rerun에서는 chat_messages를 통해 대화 기록에 그대로 남는다.
            with st.chat_message("user"):
                st.markdown(user_prompt)
            add_chat_message("user", user_prompt)

            runtime = get_graph_runtime()
            st.session_state.thread_id = uuid4().hex
            st.session_state.last_chat_marker = None
            cfg = {
                "configurable": {"thread_id": st.session_state.thread_id},
                "recursion_limit": config.GRAPH_LIMIT,
            }
            payload = {
                "student_id": st.session_state.student_id,
                "category": category,
                "message": user_prompt.strip(),
            }
            with st.spinner("감정과 질문을 분석하고 RAG·MCP 에이전트가 정보를 확인하고 있습니다..."):
                try:
                    out = runtime.invoke(payload, cfg)
                    handle_graph_output(out)
                    st.rerun()
                except Exception as exc:
                    add_chat_message(
                        "assistant",
                        f"상담 처리 중 오류가 발생했습니다: {type(exc).__name__}: {exc}",
                    )
                    st.rerun()

    result = st.session_state.last_result
    if result:
        meta = []
        if result.get("emotion"):
            meta.append(f"감정 분석(추정): {result.get('emotion')}")
        if result.get("status"):
            meta.append(f"처리 상태: {result.get('status')}")
        if meta:
            st.caption(" · ".join(meta))

    if st.session_state.chat_messages and not st.session_state.pending_kind:
        if st.button("새 상담 대화 시작"):
            st.session_state.conversation_id = create_chat_session(st.session_state.student_id)
            st.session_state.chat_messages = []
            st.session_state.last_result = None
            st.session_state.pending_value = None
            st.session_state.pending_kind = None
            st.session_state.thread_id = None
            st.session_state.last_chat_marker = None
            st.rerun()
