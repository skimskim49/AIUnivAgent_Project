# 대학 학사·장학 인지감성 멀티 에이전트 시스템

## 1. 프로젝트 개요

본 프로젝트는 대학생의 학사 및 장학 관련 상담을 지원하기 위한 인지감성 기반 멀티 에이전트 시스템이다.

사용자의 질문에서 감정 상태를 분석하고, Supervisor Agent가 질문의 성격에 따라 Policy Agent와 System Agent에 작업을 분배한다.

Policy Agent는 RAG를 활용하여 학사 및 장학 관련 문서를 검색하고, System Agent는 MCP를 통해 SQLite 데이터베이스에 저장된 학생별 학사정보를 조회한다. 이후 Writer가 조사 결과와 감정 분석 결과를 종합하여 사용자에게 최종 답변을 제공한다.

또한 추가적인 상담이 필요한 경우 사용자에게 상담 이관 동의를 요청하고, 동의한 경우 모의 상담 접수를 수행하도록 구현하였다.

※ 본 프로젝트는 수업 과제용 프로토타입이며, 학생정보와 상담 데이터는 가상 데이터이다. 실제 대학 학사 시스템 및 담당자와 연동되지 않는다.

## 2. 파일과 역할

| 파일 | 역할 |
|---|---|
| `config.py` | Gemini 모델 및 시스템 설정 |
| `project.py` | LangGraph 기반 멀티 에이전트 워크플로 |
| `rag_tools.py` | 학사·장학 정책 문서 검색 |
| `mcp_server.py` | SQLite 데이터베이스 조회를 위한 MCP 서버 |
| `app.py` | Streamlit 사용자 인터페이스 및 상담 기록 관리 |
| `run_app.py` | Streamlit 프로그램 실행 |
| `database/db_init.py` | 데이터베이스 및 테이블 초기화 |
| `database/seed_data.py` | 가상 학생 및 학사 데이터 생성 |
| `requirements.txt` | Python 패키지 목록 |
| `.env.example` | API 환경변수 설정 예시 |

### 핵심 에이전트 구성

- **Emotion Analysis:** 사용자 질문의 감정 상태를 분석한다.
- **Supervisor Agent:** 질문을 분석하고 필요한 하위 에이전트에 작업을 분배한다.
- **Policy Agent:** RAG를 통해 학사 및 장학 관련 정책을 검색한다.
- **System Agent:** MCP를 통해 학생의 학사정보 및 수강정보를 조회한다.
- **Writer:** 검색 및 조회 결과와 감정 분석 결과를 반영하여 최종 답변을 작성한다.

## 3. 실행 준비

### 3.1 개발 환경

- Python 3.12
- LangChain
- LangGraph
- Google Gemini API
- MCP
- SQLite
- Streamlit

### 3.2 가상환경 활성화

Windows PowerShell에서 프로젝트 폴더로 이동한 후 가상환경을 활성화한다.

```powershell
.\py312\Scripts\Activate.ps1
```

### 3.3 패키지 설치

```powershell
pip install -r requirements.txt
```

### 3.4 API 키 설정

프로젝트 최상위 폴더의 `.env.example`을 참고하여 `.env` 파일을 생성하고 본인의 Gemini API Key를 설정한다.

실제 API Key가 포함된 `.env` 파일은 GitHub에 업로드하거나 제출하지 않는다.

## 4. 프로그램 실행 및 테스트

### 4.1 프로그램 실행

```powershell
python run_app.py
```

또는 VS Code에서 `run_app.py`를 실행한다.

프로그램이 실행되면 Streamlit 웹 인터페이스에서 학생정보 등록 및 상담 기능을 사용할 수 있다.

### 4.2 기능별 테스트

프로젝트에 포함된 테스트 파일을 활용하여 주요 기능을 확인한다.

- `test_graph.py`: LangGraph 워크플로 테스트
- `test_rag.py`: 정책 문서 검색 테스트
- `test_server.py`: MCP 서버 및 도구 테스트

실제 테스트 실행 명령은 각 테스트 파일의 실행 방식을 따른다.

### 4.3 실제 모델 기반 상담 사례

프로젝트에서 제공하는 CLI 테스트 모드를 활용하여 다음 사례를 확인할 수 있다.

```powershell
python project.py --case neutral
python project.py --case anxious
python project.py --case scholarship
python project.py --case courses
python project.py --case handoff
```

- `neutral`: 중립적인 질문에 대한 응답
- `anxious`: 불안 표현이 포함된 질문에 대한 응답
- `scholarship`: 장학 관련 상담
- `courses`: 수강 관련 상담
- `handoff`: 상담 이관 관련 사례

실제 모델 실행 시 Gemini API 호출에 따른 비용이 발생할 수 있다.

## 5. 로그 확인 및 기능 검증

본 시스템은 상담 처리 과정에서 발생하는 주요 이벤트를 터미널에 출력한다.

| 로그 이벤트 | 설명 |
|---|---|
| `GEMINI_API_REQUEST` | Gemini API 요청 시작 |
| `GEMINI_API_RESPONSE` | Gemini API 응답 성공 또는 실패 |
| `TOOL_START` | 에이전트 도구 실행 시작 |
| `TOOL_SUCCESS` | 도구 실행 완료 |
| `analysis` | 사용자 감정 분석 결과 |
| `research` | 정책 및 학사정보 조사 결과 |
| `write` | 최종 답변 생성 결과 |
| `mcp_connected` | MCP 서버 연결 및 도구 확인 |

실제 Gemini API 요청과 응답 로그를 통해 모델 호출 여부를 확인할 수 있으며, 도구 실행 로그를 통해 RAG 검색 및 MCP 조회 과정을 확인할 수 있다.

### 주요 검증 사례

1. **감정에 따른 응답 비교:** 동일한 상담 주제에 중립적인 표현과 불안한 표현을 각각 입력하여 응답 스타일의 차이를 확인한다.
2. **시스템 데이터 변경:** 학생의 이수 학점을 변경한 후 동일한 질문을 입력하여 조회 결과와 답변의 변화를 확인한다.
3. **RAG 검색:** 학사 및 장학 관련 질문에 대해 관련 정책 문서를 검색하는지 확인한다.
4. **MCP 조회:** 학생별 학사정보와 수강정보가 데이터베이스에서 정상적으로 조회되는지 확인한다.
5. **상담 이관:** 사용자의 동의 여부에 따라 모의 상담 접수 도구가 실행되는지 확인한다.

※ 로그는 API 및 도구 호출 흐름을 확인하기 위한 자료이며, 감정 분석 정확도나 공감 품질을 정량적으로 증명하는 지표는 아니다.

## 6. 기능의 범위와 한계

- 학생정보 및 학사정보는 테스트를 위한 가상 데이터이다.
- 실제 대학 학사정보 시스템과 연동되지 않는다.
- 상담 이관은 사용자 동의 이후 모의 접수하는 방식이며 실제 담당자에게 전달되지 않는다.
- 장학 및 학사 정책 검색은 시스템에 등록된 문서의 범위 내에서 수행한다.
- 감정 분석 결과는 모델의 추정값이며 항상 정확한 감정 판단을 보장하지 않는다.
- Gemini API 호출 및 모델 응답은 네트워크와 API 이용 환경에 영향을 받는다.
- 실제 서비스 운영을 위해서는 사용자 인증, 접근 권한 관리, 개인정보 보호 및 실제 대학 데이터 연동이 추가로 필요하다.

## 7. 프로젝트 개발 및 수정 방향

본 프로젝트는 제공된 LangGraph, LangChain, RAG, MCP 기반 코드를 활용하여 대학 학사·장학 상담이라는 주제에 맞게 수정 및 확장하였다.

주요 변경 사항은 다음과 같다.

1. 대학 학사 및 장학 상담에 맞는 가상 학생 데이터와 정책 문서를 구성하였다.
2. Policy Agent를 통해 학사 및 장학 관련 문서를 검색하도록 구성하였다.
3. System Agent가 MCP 서버를 통해 학생별 학사정보를 조회하도록 구성하였다.
4. 사용자 감정 분석 결과가 Writer의 응답 작성 과정에 반영되도록 구성하였다.
5. Supervisor Agent가 질문의 성격에 따라 하위 에이전트를 선택하도록 구성하였다.
6. 사용자 동의 여부를 확인한 후 모의 상담 이관을 수행하도록 구성하였다.
7. Streamlit 기반 사용자 인터페이스와 상담 기록 저장 기능을 구현하였다.
8. Gemini API 및 도구 실행 로그를 통해 실제 실행 과정을 확인할 수 있도록 구성하였다.

## 8. 실행 시연 영상

본 프로젝트의 주요 기능 및 테스트 과정은 아래 YouTube 영상을 통해 확인할 수 있다.

- 시연 영상: (https://youtu.be/FBB_pQaaSh0?si=TN0RAYe3KJ1FQ122)

## 8. GitHub 저장소

[(https://github.com/skimskim49/library_agent_project)](https://github.com/skimskim49/AIUnivAgent_Project)



