
from db_init import get_connection, create_tables


def insert_students():
    create_tables()

    with get_connection() as conn:

        # 1. 학생 기본 정보
        students = [
            ("S1001", "가상학생A", "AISW", 3, "재학"),
            ("S1002", "가상학생B", "컴퓨터공학", 2, "재학"),
            ("S1003", "가상학생C", "AISW", 4, "재학"),
            ("S1004", "가상학생D", "컴퓨터공학", 3, "재학"),
            ("S1005", "가상학생E", "AISW", 2, "재학"),
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO students
            (student_id, name, department, grade, status)
            VALUES (?, ?, ?, ?, ?)
        """, students)

        # 2. 학사 정보
        academic_info = [
            ("S1001", 105, 66, 30, 9, 130, 3.45),
            ("S1002", 60, 30, 24, 6, 130, 3.10),
            ("S1003", 120, 75, 30, 15, 130, 3.85),
            ("S1004", 90, 54, 27, 9, 130, 2.70),
            ("S1005", 45, 24, 15, 6, 130, 3.60),
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO academic_info
            (student_id, total_credits, major_credits,
             general_credits, other_credits, required_credits, gpa)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, academic_info)

        # 3. 수강 과목
        courses = [
            ("S1001", "데이터베이스", 3, "B+", "이수", "2026-1"),
            ("S1001", "정보보안", 3, "B+", "이수", "2026-1"),
            ("S1001", "알고리즘", 3, "B0", "이수", "2026-1"),
            ("S1001", "게임프로그래밍", 3, "B0", "이수", "2026-1"),
            ("S1002", "자료구조", 3, "B+", "이수", "2026-1"),
            ("S1002", "프로그래밍기초", 3, "A0", "이수", "2026-1"),
            ("S1003", "인공지능", 3, "A+", "이수", "2026-1"),
            ("S1003", "머신러닝", 3, "A0", "이수", "2026-1"),
            ("S1004", "운영체제", 3, "C+", "이수", "2026-1"),
            ("S1004", "컴퓨터네트워크", 3, "B0", "이수", "2026-1"),
            ("S1005", "Python프로그래밍", 3, "A0", "이수", "2026-1"),
            ("S1005", "데이터분석기초", 3, "A+", "이수", "2026-1"),
        ]

        conn.executemany("""
            INSERT INTO courses
            (student_id, course_name, credits, grade,
             completion_status, semester)
            VALUES (?, ?, ?, ?, ?, ?)
        """, courses)

        # 4. 장학금 정보
        scholarships = [
            ("S1001", "국가장학금", "신청 완료", "심사 대기", "2026-1"),
            ("S1001", "교내 성적 장학금", "미신청", "해당 없음", "2026-1"),
            ("S1002", "국가장학금", "미신청", "해당 없음", "2026-1"),
            ("S1002", "교내 성적 장학금", "미신청", "해당 없음", "2026-1"),
            ("S1003", "국가장학금", "신청 완료", "선발 완료", "2026-1"),
            ("S1003", "교내 성적 장학금", "신청 완료", "심사 대기", "2026-1"),
            ("S1004", "국가장학금", "신청 완료", "심사 대기", "2026-1"),
            ("S1004", "교내 성적 장학금", "미신청", "해당 없음", "2026-1"),
            ("S1005", "국가장학금", "신청 완료", "서류 확인 중", "2026-1"),
            ("S1005", "교내 성적 장학금", "미신청", "해당 없음", "2026-1"),
        ]

        conn.executemany("""
            INSERT INTO scholarships
            (student_id, scholarship_name, application_status,
             review_status, semester)
            VALUES (?, ?, ?, ?, ?)
        """, scholarships)

    print("가상 학생 5명 및 관련 데이터 등록 완료")


if __name__ == "__main__":
    insert_students()
