
import subprocess
import sys
from pathlib import Path

# 현재 파일이 있는 프로젝트 폴더
BASE_DIR = Path(__file__).resolve().parent

# 현재 사용 중인 Python 가상환경으로 Streamlit 실행
def main():
    app_path = BASE_DIR / "app.py"

    if not app_path.exists():
        print("오류: app.py 파일을 찾을 수 없습니다.")
        input("엔터를 누르면 종료합니다.")
        return

    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path)
    ]

    print("대학 학사·장학 AI 상담 시스템 실행 중...")
    subprocess.run(command, cwd=BASE_DIR)


if __name__ == "__main__":
    main()
