
"""대학 학사·장학 상담용 MCP 서버.
SQLite 기반 가상 학생 데이터만 사용한다.
실제 대학 학사 시스템과 연결되지 않는다.
"""

from fastmcp import FastMCP
from database.db_init import get_connection

mcp = FastMCP("university-academic-scholarship")


def _normalize_student_id(student_id: str) -> str:
    return student_id.strip().upper()


def _get_student(student_id: str):
    """학생 기본 정보와 학사 정보를 함께 조회한다."""
    key = _normalize_student_id(student_id)

    with get_connection() as conn:
        student = conn.execute("""
            SELECT
                s.student_id,
                s.name AS student_name,
                s.department AS major,
                s.grade AS year,
                s.status,
                a.total_credits AS earned_credits,
                a.required_credits,
                a.major_credits,
                a.general_credits,
                a.other_credits,
                a.gpa
            FROM students s
            JOIN academic_info a
                ON s.student_id = a.student_id
            WHERE s.student_id = ?
        """, (key,)).fetchone()

    if student is None:
        return None, key

    return dict(student), key


@mcp.tool
def get_student_academic_info(student_id: str) -> dict:
    """학생의 학과, 학년, 이수 학점, 졸업 기준 학점, 평점 정보를 조회한다."""

    student, key = _get_student(student_id)

    if student is None:
        return {
            "error": "등록되지 않은 가상 학생 ID",
            "student_id": key
        }

    student["remaining_credits"] = max(
        0,
        student["required_credits"] - student["earned_credits"]
    )

    student["data_notice"] = "수업 시연용 가상 데이터이며 실제 학사 정보가 아님"

    return student


@mcp.tool
def list_student_courses(student_id: str) -> dict:
    """학생의 학기별 수강 과목, 학점, 성적을 조회한다."""

    _, key = _get_student(student_id)

    if _get_student(key)[0] is None:
        return {
            "error": "등록되지 않은 가상 학생 ID",
            "student_id": key
        }

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                semester,
                course_name AS course,
                credits,
                grade,
                completion_status
            FROM courses
            WHERE student_id = ?
            ORDER BY semester, course_id
        """, (key,)).fetchall()

    return {
        "student_id": key,
        "courses": [dict(row) for row in rows],
        "data_notice": "수업 시연용 가상 수강 내역"
    }


@mcp.tool
def get_scholarship_status(student_id: str) -> dict:
    """학생의 장학금 신청 상태와 심사 상태를 조회한다."""

    student, key = _get_student(student_id)

    if student is None:
        return {
            "error": "등록되지 않은 가상 학생 ID",
            "student_id": key
        }

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                scholarship_name,
                application_status,
                review_status,
                semester
            FROM scholarships
            WHERE student_id = ?
            ORDER BY scholarship_id
        """, (key,)).fetchall()

    return {
        "student_id": key,
        "scholarships": [dict(row) for row in rows],
        "data_notice": "수업 시연용 가상 장학금 정보"
    }


@mcp.tool
def get_student_summary(student_id: str) -> dict:
    """학생의 기본 정보, 학사 정보, 수강 과목, 장학금 정보를 통합 조회한다."""

    academic = get_student_academic_info(student_id)

    if "error" in academic:
        return academic

    courses = list_student_courses(student_id)
    scholarships = get_scholarship_status(student_id)

    return {
        "student": academic,
        "courses": courses["courses"],
        "scholarships": scholarships["scholarships"],
        "data_notice": "모든 정보는 수업 시연용 가상 데이터"
    }


@mcp.tool
def create_consultation_request(
    student_id: str,
    reason: str,
    consent: bool
) -> dict:
    """학생 동의가 확인된 경우에만 모의 상담 요청을 SQLite에 저장한다.
    실제 대학 담당자에게 전달하지 않는다.
    """

    student, key = _get_student(student_id)

    if student is None:
        return {
            "accepted": False,
            "error": "등록되지 않은 가상 학생 ID",
            "student_id": key
        }

    if consent is not True:
        return {
            "accepted": False,
            "status": "접수하지 않음",
            "note": "학생 동의가 확인되지 않음"
        }

    if not reason or not reason.strip():
        return {
            "accepted": False,
            "status": "접수하지 않음",
            "note": "상담 사유가 필요함"
        }

    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO consultations
            (student_id, category, question, status)
            VALUES (?, ?, ?, ?)
        """, (
            key,
            "학사·장학 상담",
            reason.strip(),
            "담당자 확인 대기(모의)"
        ))

        consultation_id = cursor.lastrowid

    request_id = f"AC-{consultation_id:04d}"

    return {
        "accepted": True,
        "request_id": request_id,
        "student_id": key,
        "reason": reason.strip(),
        "status": "담당자 확인 대기(모의)",
        "notice": "모의 접수이며 실제 대학 담당자에게 전달되지 않음"
    }


if __name__ == "__main__":
    mcp.run(show_banner=False)
