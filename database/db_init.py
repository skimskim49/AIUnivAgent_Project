
from pathlib import Path
import sqlite3

# 데이터베이스 파일 경로
DB_DIR = Path(__file__).resolve().parent
DB_PATH = DB_DIR / "student_db.sqlite"


def get_connection():
    """SQLite 데이터베이스 연결"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    """학생 데이터베이스 테이블 생성"""

    DB_DIR.mkdir(parents=True, exist_ok=True)

    with get_connection() as conn:

        # 1. 학생 기본 정보
        conn.execute("""
            CREATE TABLE IF NOT EXISTS students (
                student_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                grade INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT '재학'
            )
        """)

        # 2. 학사 정보
        conn.execute("""
            CREATE TABLE IF NOT EXISTS academic_info (
                student_id TEXT PRIMARY KEY,
                total_credits INTEGER NOT NULL DEFAULT 0,
                major_credits INTEGER NOT NULL DEFAULT 0,
                general_credits INTEGER NOT NULL DEFAULT 0,
                other_credits INTEGER NOT NULL DEFAULT 0,
                required_credits INTEGER NOT NULL DEFAULT 130,
                gpa REAL NOT NULL DEFAULT 0.0,
                FOREIGN KEY (student_id)
                    REFERENCES students(student_id)
                    ON DELETE CASCADE
            )
        """)

        # 3. 수강 과목
        conn.execute("""
            CREATE TABLE IF NOT EXISTS courses (
                course_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                course_name TEXT NOT NULL,
                credits INTEGER NOT NULL DEFAULT 3,
                grade TEXT,
                completion_status TEXT NOT NULL DEFAULT '이수',
                semester TEXT,
                FOREIGN KEY (student_id)
                    REFERENCES students(student_id)
                    ON DELETE CASCADE
            )
        """)

        # 4. 장학금 정보
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scholarships (
                scholarship_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                scholarship_name TEXT NOT NULL,
                application_status TEXT NOT NULL,
                review_status TEXT NOT NULL,
                semester TEXT,
                FOREIGN KEY (student_id)
                    REFERENCES students(student_id)
                    ON DELETE CASCADE
            )
        """)

        # 5. 상담 이력
        conn.execute("""
            CREATE TABLE IF NOT EXISTS consultations (
                consultation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                category TEXT NOT NULL,
                question TEXT NOT NULL,
                emotion TEXT,
                response TEXT,
                status TEXT DEFAULT '상담 완료',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id)
                    REFERENCES students(student_id)
                    ON DELETE CASCADE
            )
        """)

    print(f"데이터베이스 생성 완료: {DB_PATH}")
    print("테이블 5개 생성 완료")


if __name__ == "__main__":
    create_tables()
