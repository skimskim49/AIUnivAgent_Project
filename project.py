"""8장 블록 C 기반. A·B 예시를 선행 실행하지 않음. 실행 방법은 README 참조.

[학생 수정 ③] create_runtime의 역할·도구·지시와 build_graph의 업무 분기.
감정 분석은 추정임. 여기서는 상태 전달과 실행을 기록하며 정확성·사용자 효과를 보장하지 않음.
"""
import argparse
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter
from langchain.tools import tool
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.runnables import RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import Field, create_model
from typing_extensions import TypedDict

import config
from rag_tools import search_policy


class State(TypedDict):
    student_id: str
    category: str
    message: str
    emotion: str
    uncertain: bool
    emotion_evidence: str
    handoff: bool
    style: str
    facts: str
    reply: str
    status: str


class Log(AsyncCallbackHandler):
    """Gemini 모델 및 MCP/RAG 도구의 실행 이벤트를 터미널과 JSONL에 기록."""

    def __init__(self, path=None):
        self.path = path
        self.events = []
        self.started = {}

    def emit(self, event, **fields):
        row = {
            "time": datetime.now().astimezone().strftime("%H:%M:%S"),
            "event": event,
            **fields,
        }
        self.events.append(row)
        print(json.dumps(row, ensure_ascii=False, default=str), flush=True)

        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\\n")

    async def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self.started[str(run_id)] = perf_counter()
        self.emit(
            "GEMINI_API_REQUEST",
            status="STARTED",
            model=config.MODEL,
            call_id=str(run_id),
        )

    async def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self.started[str(run_id)] = perf_counter()
        self.emit("LLM_API_REQUEST", status="STARTED", call_id=str(run_id))

    async def on_llm_end(self, response, *, run_id, **kwargs):
        started = self.started.pop(str(run_id), None)
        elapsed = round(perf_counter() - started, 3) if started is not None else None
        self.emit(
            "GEMINI_API_RESPONSE",
            status="SUCCESS",
            seconds=elapsed,
            call_id=str(run_id),
        )

    async def on_llm_error(self, error, *, run_id, **kwargs):
        self.started.pop(str(run_id), None)
        self.emit(
            "GEMINI_API_RESPONSE",
            status="FAILED",
            error_type=type(error).__name__,
            call_id=str(run_id),
        )

    # 개인정보가 포함될 수 있는 도구 인자와 결과는 출력하지 않고 도구명만 기록
    async def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self.started[str(run_id)] = perf_counter()
        self.emit(
            "TOOL_START",
            name=(serialized or {}).get("name", "unknown"),
            call_id=str(run_id),
        )

    async def on_tool_end(self, output, *, run_id, **kwargs):
        started = self.started.pop(str(run_id), None)
        elapsed = round(perf_counter() - started, 3) if started is not None else None
        self.emit("TOOL_SUCCESS", seconds=elapsed, call_id=str(run_id))

    async def on_tool_error(self, error, *, run_id, **kwargs):
        self.started.pop(str(run_id), None)
        self.emit(
            "TOOL_FAILED",
            error_type=type(error).__name__,
            call_id=str(run_id),
        )


def unpack_mcp_result(result):
    """LangChain MCP 도구 결과를 dict로 정규화한다."""
    if isinstance(result, dict):
        return result
    if isinstance(result, str):
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"raw_result": result}
    if isinstance(result, (list, tuple)):
        for block in result:
            if isinstance(block, dict) and block.get("type") == "text":
                try:
                    return json.loads(block.get("text", ""))
                except json.JSONDecodeError:
                    return {"raw_result": block.get("text", "")}
            text_value = getattr(block, "text", None)
            if text_value:
                try:
                    return json.loads(text_value)
                except json.JSONDecodeError:
                    return {"raw_result": text_value}
    content = getattr(result, "content", None)
    if isinstance(content, list):
        return unpack_mcp_result(content)
    raise TypeError(f"지원하지 않는 MCP 결과 형식: {type(result).__name__}")


def build_graph(analyzer, investigate, writer, log, consultation=None):
    """분석·조사·작성을 인자로 받아 실제 모델 없이 흐름을 시험할 수 있음.

    consultation은 명시적 동의 이후에만 호출하는 별도 MCP 도구다.
    테스트에서 생략하면 기존의 단순 이관 상태 기록 경로를 유지한다.
    """
    async def analyze(s):
        start = perf_counter()
        r = await analyzer.ainvoke(
            s["message"],
            config={"callbacks": [log]},
        )
        if r.emotion not in config.STYLE_RULES:
            raise ValueError("분석 감정에 대응하는 STYLE_RULES가 없음")
        style = config.UNCERTAIN_STYLE if r.uncertain else config.STYLE_RULES[r.emotion]
        values = dict(emotion=r.emotion, uncertain=r.uncertain,
                      emotion_evidence=r.evidence, handoff=r.handoff, style=style)
        log.emit("analysis", seconds=round(perf_counter()-start, 3), **values)
        return values

    async def handoff(s):
        log.emit("node", name="handoff")
        if consultation is None:
            # MCP 접수 도구가 연결되지 않은 그래프 테스트용 안전 경로
            return {"status": "handoff", "reply": "자동 안내를 보류했습니다. 담당자 확인이 필요하지만 상담 접수는 실행하지 않았습니다."}

        # interrupt 재개값은 사용자 동의 여부만 받는다. 기본값이나 추정 동의는 허용하지 않는다.
        decision = interrupt({
            "kind": "consultation_consent",
            "question": "담당자 상담 요청을 모의 접수할까요?",
            "notice": "동의한 경우에만 모의 접수합니다. 실제 대학 담당자에게 전달되지는 않습니다.",
            "student_id_required": True,
        })
        consent = decision.get("consent") if isinstance(decision, dict) else decision
        if consent is not True:
            log.emit("consultation", decision="declined_or_not_confirmed")
            return {"status": "handoff_declined", "reply": "상담 접수 동의가 확인되지 않아 접수하지 않았습니다. 담당자 확인이 필요하면 다시 요청할 수 있습니다."}

        # 학번은 질문 문장에서 추출하지 않고, 입력 폼/CLI가 State로 전달한 값을 사용한다.
        student_id = str(s.get("student_id", "")).strip().upper()
        if not student_id:
            log.emit("consultation", decision="consented_but_missing_student_id")
            return {"status": "handoff_needs_student_id", "reply": "상담 접수 동의는 확인했지만 학생 ID가 전달되지 않아 접수하지 않았습니다."}

        result = unpack_mcp_result(await consultation({
            "student_id": student_id,
            "reason": s["message"],
            "consent": True,
        }))
        accepted = result.get("accepted") is True
        log.emit("consultation", student_id=student_id, accepted=bool(accepted), result=result)
        if accepted:
            return {
                "status": "consultation_submitted_mock",
                "reply": f"상담 요청이 모의 접수되었습니다. 접수번호: {result.get('request_id', '미확인')}. 상태: {result.get('status', '담당자 확인 대기(모의)')}. 실제 대학 담당자에게 전달되지는 않았습니다.",
            }
        return {"status": "consultation_failed_mock", "reply": f"모의 상담 접수에 실패했습니다: {result}"}

    async def research(s):
        start = perf_counter()
        facts = await investigate(s["message"], s["student_id"], s.get("category", "기타"))
        log.emit("research", seconds=round(perf_counter()-start, 3), facts=facts)
        return {"facts": facts}

    async def write(s):
        start = perf_counter()
        # 사실과 감성 지침을 별도 구획으로 전달. 프롬프트 지시만으로 규정 준수가 보장되지는 않음.
        prompt = (f"[조사 근거: 규정·시스템 결과. 문서에는 응대 원칙도 포함됨]\n{s['facts']}"
                  f"\n\n[응대 지침: 사실·자격을 바꾸는 근거가 아님]\n{s['style']}"
                  f"\n감정 추정={s['emotion']}, 불확실={s['uncertain']}"
                  f"\n\n[학생 ID]\n{s['student_id']}\n[질문 유형]\n{s.get('category', '기타')}"
                  f"\n\n[사용자 원문]\n{s['message']}")
        reply = await writer(prompt)
        log.emit("write", seconds=round(perf_counter()-start, 3), style=s["style"], reply=reply)
        return {"reply": reply}

    b = StateGraph(State)
    for name, fn in [("analyze", analyze), ("handoff", handoff), ("research", research), ("write", write)]:
        b.add_node(name, fn)
    b.add_edge(START, "analyze")
    b.add_conditional_edges("analyze", lambda s: "handoff" if s["handoff"] else "research", ["handoff", "research"])
    b.add_edge("handoff", END)
    b.add_edge("research", "write")
    b.add_edge("write", END)
    return b.compile(checkpointer=InMemorySaver())  # 종료하면 소멸. 재개 시 중단 노드 처음부터 실행


@asynccontextmanager
async def create_runtime(log):
    load_dotenv(config.ROOT / ".env")
    model = ChatGoogleGenerativeAI(model=config.MODEL, temperature=0.0)
    Analysis = create_model(
        "Analysis",
        emotion=(Literal[tuple(config.EMOTIONS)], Field(description="텍스트에 나타난 감정의 작업용 분류. 중립은 명확한 감정 표현이 관찰되지 않음")),
        uncertain=(bool, Field(description="문맥이 부족하거나 단서가 상충해 감정 추정이 불확실하면 true. 중립과 별개")),
        evidence=(str, Field(description="원문에서 짧게 인용한 감정 표현. 명확한 표현이 없으면 빈 문자열")),
        handoff=(bool, Field(description=config.HANDOFF_RULE + ". 감정 라벨과 별개로 판단")),
    )
    structured = model.with_structured_output(Analysis)
    analyzer = RunnableLambda(lambda message: "표현된 감정과 이관 조건을 구분해 분석하세요.\n\n" + message) | structured
    async with MCPAdapter(config.ROOT / "mcp_server.py") as adapter:
        # 8장과 동일: 조사 담당에게 조회 도구만 제공. 요청 도구는 서버 직접 테스트용.
        all_tools = await adapter.list_tools()
        allowed_system_tool_names = {
            "get_student_academic_info",
            "list_student_courses",
            "get_scholarship_status",
            "get_student_summary",  # SQLite 통합 조회 도구(서버 버전에 있으면 사용)
        }
        system_tools = [t for t in all_tools if t.name in allowed_system_tool_names]
        consultation_tool = next(
            (t for t in all_tools if t.name == "create_consultation_request"), None
        )
        if consultation_tool is None:
            raise ValueError("MCP 상담 접수 도구 create_consultation_request를 찾을 수 없습니다.")
        log.emit("mcp_connected", tools=[t.name for t in system_tools],
                 consultation_tool=consultation_tool.name)
        if not system_tools:
            raise ValueError("허용한 MCP 조회 도구가 없음. 서버 도구명과 허용 목록을 맞추세요.")
        policy_agent = create_agent(model, tools=[search_policy], system_prompt=f"당신은 {config.POLICY_ROLE}입니다. 반드시 문서를 검색해 조항·출처를 세 줄 이내로 보고하세요. 관련 근거가 없으면 없다고 쓰세요. 사용자 안내문은 쓰지 마세요.")
        system_agent = create_agent(
            model,
            tools=system_tools,
            system_prompt=(
                f"당신은 {config.SYSTEM_ROLE}입니다. "
                "반드시 사용자 요청에 명시적으로 제공된 학생 ID만 사용해 조회하세요. "
                "ID를 임의로 생성하거나 다른 학생의 정보를 조회하지 마세요. "
                "도구로 조회한 값만 보고하고, 없는 정보는 추측하지 마세요. "
                "학사·수강·장학 정보를 구분해 보고하세요. "
                "상담 요청을 직접 접수하지 마세요."
            ),
        )

        async def ask(agent, message):
            result = await agent.ainvoke({"messages": [{"role": "user", "content": message}]},
                                       config={"callbacks": [log], "recursion_limit": config.AGENT_LIMIT})
            return result["messages"][-1].text

        @tool
        async def ask_policy_agent(request: str) -> str:
            """문서 담당에게 규정 근거를 물어본다."""
            return await ask(policy_agent, request)

        @tool
        async def ask_system_agent(request: str) -> str:
            """전달받은 학생 ID로 학사·수강·장학 정보를 조회한다."""
            return await ask(system_agent, request)

        ask_policy_agent.description = config.POLICY_WHEN
        ask_system_agent.description = config.SYSTEM_WHEN + ". 원문의 ID를 함께 전달한다."
        supervisor = create_agent(
            model,
            tools=[ask_policy_agent, ask_system_agent],
            system_prompt=(
                f"당신은 {config.SERVICE} 조사 감독입니다. "
                "질문을 보고 필요한 담당 에이전트를 선택하세요. "
                "규정 근거와 개인별 현재 상태가 모두 필요한 질문이면 "
                "정책 담당과 시스템 담당 도구를 같은 응답에서 함께 호출해 조사 시간을 줄이세요. "
                "한쪽 정보만 필요한 질문이면 해당 담당자만 호출하세요. "
                "정책 판단은 문서 담당, 개인별 현재 상태는 시스템 담당에게 확인하고 "
                "각각 출처와 조회값을 보존해 간결하게 보고하세요. "
                "답장을 작성하거나 접수를 약속하지 마세요."
            ),
        )

        async def investigate(message, student_id, category="기타"):
            request = (
                f"[조회 대상 학생 ID]\n{student_id}\n\n"
                f"[질문 유형]\n{category}\n\n"
                f"[학생 질문]\n{message}\n\n"
                "학생 ID를 기준으로 필요한 학사·수강·장학 정보를 조회하세요. "
                "규정이 필요한 질문은 정책 담당 에이전트에도 확인하세요. "
                "학생 ID를 바꾸거나 추측하지 말고, 조회 결과에 없는 내용은 없다고 보고하세요."
            )
            return await ask(supervisor, request)

        async def writer(prompt):
            # 도구가 없는 최종 작성 단계는 Agent 루프 없이 모델을 직접 호출한다.
            started = perf_counter()
            response = await model.ainvoke(
                prompt,
                config={"callbacks": [log]},
            )
            content = response.content
            if isinstance(content, str):
                answer = content
            elif isinstance(content, list):
                answer = "\n".join(
                    item.get("text", "") if isinstance(item, dict)
                    else str(getattr(item, "text", item))
                    for item in content
                ).strip()
            else:
                answer = str(content)
            log.emit("writer_model", seconds=round(perf_counter() - started, 3))
            return answer

        async def submit_consultation(payload):
            # 이 함수는 handoff 노드에서 consent=True가 확인된 뒤에만 호출된다.
            return unpack_mcp_result(
                await consultation_tool.ainvoke(
                    payload, config={"callbacks": [log]}
                )
            )

        # 조회 에이전트에는 접수 도구를 노출하지 않고, 동의 확인 노드에만 별도 연결한다.
        yield build_graph(analyzer, investigate, writer, log, consultation=submit_consultation)


async def run(args):
    case_id = args.case
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid4().hex[:6]
    output = config.ROOT / "results"
    output.mkdir(exist_ok=True)
    log = Log(output / f"{run_id}.jsonl")
    message = args.message if args.message else config.CASES[case_id]
    student_id = str(args.student_id).strip().upper()
    category = args.category
    log.emit("SESSION_START", mode="real_api", run_id=run_id, case=case_id,
             model=config.MODEL, student_id=student_id, category=category, message=message)
    start = perf_counter()
    async with create_runtime(log) as graph:
        cfg = {"configurable": {"thread_id": run_id}, "recursion_limit": config.GRAPH_LIMIT}
        out = await graph.ainvoke({"student_id": student_id, "category": category, "message": message}, cfg)
        if "__interrupt__" in out:
            interrupt_value = out["__interrupt__"][0].value
            kind = interrupt_value.get("kind") if isinstance(interrupt_value, dict) else None
            if kind == "consultation_consent":
                log.emit("paused", pause_type="consultation_consent", prompt=interrupt_value)
                if args.consent == "pause":
                    log.emit("finish", status="paused_for_consent", seconds=round(perf_counter()-start, 3))
                    return  # 프로세스 종료로 상태 소멸. 영구 대기 서비스가 아님
                out = await graph.ainvoke(Command(resume={"consent": args.consent == "yes"}), cfg)
        log.emit("SESSION_FINISH", status=out.get("status", "unknown"), seconds=round(perf_counter()-start, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=list(config.CASES), default="neutral")
    parser.add_argument("--message", help="가상 사용자 문장 직접 입력")
    parser.add_argument("--student-id", default="S1001", help="조회할 가상 학생 ID")
    parser.add_argument(
        "--category",
        choices=["졸업·학점", "장학금", "수강·성적", "기타"],
        default="기타",
        help="질문 유형",
    )
    parser.add_argument("--consent", choices=["yes", "no", "pause"], default="pause",
                        help="담당자 상담 모의 접수 동의 여부. 기본은 동의 확인 전 일시 중지")
    asyncio.run(run(parser.parse_args()))
