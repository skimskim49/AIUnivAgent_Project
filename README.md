# 감정 인식과 멀티 에이전트 협업 기반 대학 학사·장학 상담 시스템

대학생의 학사정보 및 장학 관련 질문을 지원하기 위해 **감정 분석, LangGraph 기반 멀티 에이전트 협업, RAG, MCP**를 결합한 상담 시스템입니다.

> 본 프로젝트는 수업 과제 및 기능 시연을 위한 프로토타입입니다. 학생·학사 데이터는 가상 데이터이며, 실제 대학 학사 시스템이나 담당자에게 연결되지 않습니다. 상담 이관은 사용자 동의 후 SQLite에 모의 접수 기록을 저장하는 방식으로 구현했습니다.

## 1. 프로젝트 개요

사용자의 질문을 분석한 뒤 Supervisor Agent가 필요한 작업을 판단하고, 정책 문서 검색과 학생 데이터 조회를 수행하도록 구성했습니다. 각 작업의 결과와 감정 분석 결과는 Writer가 종합하여 최종 답변으로 제공합니다.

### 주요 기능

- **감정 분석 및 응답 조정**: 질문에 포함된 감정 표현을 분석하고 응답의 어조와 안내 방식을 조정합니다.
- **Supervisor 기반 업무 분배**: 질문의 내용에 따라 정책 검색 또는 학생 정보 조회 작업을 선택합니다.
- **RAG 정책 검색**: 등록된 학사·장학 정책 문서에서 관련 조항을 검색합니다.
- **MCP 기반 학사정보 조회**: SQLite에 저장된 가상 학생의 학사정보, 수강 내역, 장학금 신청 현황을 조회합니다.
- **동의 기반 모의 상담 접수**: 학생의 명시적인 동의를 확인한 뒤 모의 상담 요청을 저장합니다.
- **실행 로그 기록**: Gemini API 및 도구 실행 이벤트를 터미널과 JSONL 로그로 확인할 수 있습니다.

## 2. 시스템 구성

```text
사용자 질문
    |
    v
Emotion Analysis
    |
    v
Supervisor Agent
    |
    +-----------------------+
    |                       |
    v                       v
Policy Agent            System Agent
    |                       |
    v                       v
RAG 정책 문서 검색       MCP 서버 / SQLite 조회
    |                       |
    +-----------+-----------+
                |
                v
             Writer
                |
                v
           최종 답변
                |
                v
      필요 시 상담 동의 확인
                |
        +-------+-------+
        |               |
      거부              동의
        |               |
   접수하지 않음     모의 상담 접수
```

### 에이전트 및 구성 요소

| 구성 요소 | 역할 |
|---|---|
| Emotion Analysis | 사용자 질문의 감정 상태를 추정하고 응답 스타일에 반영 |
| Supervisor Agent | 질문을 분석하고 하위 에이전트의 작업을 조정 |
| Policy Agent | RAG를 통해 학사·장학 정책 문서 검색 |
| System Agent | MCP 도구를 통해 학생별 학사·수강·장학 정보 조회 |
| Writer | 조사 결과와 감정 분석 결과를 종합해 최종 답변 작성 |
| Consultation | 사용자 동의가 확인된 경우 모의 상담 요청 저장 |

## 3. 기술 스택

| 구분 | 기술 |
|---|---|
| Language | Python |
| LLM | Google Gemini |
| Agent Framework | LangChain, LangGraph |
| Retrieval | RAG, Google Generative AI Embeddings |
| Tool Integration | MCP, FastMCP |
| Database | SQLite |
| User Interface | Streamlit |

## 4. 프로젝트 구조

```text
AIUnivAgent_Project/
├── app.py                  # Streamlit 사용자 인터페이스
├── run_app.py              # Streamlit 실행 스크립트
├── project.py              # LangGraph 멀티 에이전트 워크플로
├── config.py               # 모델, RAG, 에이전트 및 응답 설정
├── rag_tools.py            # 정책 문서 로딩 및 RAG 검색 도구
├── mcp_server.py           # 학생 데이터 조회 및 모의 상담 MCP 도구
├── requirements.txt        # Python 패키지 및 버전
├── data/
│   ├── academic_scholarship_policy.txt  # 기본 RAG 검색 대상 문서
│   └── cs_policy_manual.pdf             # 참고용 정책 문서
├── database/
│   ├── db_init.py          # SQLite 테이블 생성
│   └── seed_data.py        # 가상 학생 및 학사 데이터 입력
└── results/                # 실행 과정에서 생성된 JSONL 로그
```

**RAG 기본 검색 대상:** `config.py`의 `DOC_FILE` 설정은 `data/academic_scholarship_policy.txt`를 가리킵니다. `cs_policy_manual.pdf` 파일은 저장소에 포함되어 있지만, 기본 설정에서 자동 검색 대상은 아닙니다.

## 5. 실행 환경 및 설치

### 5.1 요구 사항

- Python 3.12 권장
- Google Gemini API Key
- 인터넷 연결(API 호출 및 임베딩 생성에 필요)

### 5.2 저장소 내려받기

```bash
git clone https://github.com/skimskim49/AIUnivAgent_Project.git
cd AIUnivAgent_Project
```

### 5.3 가상환경 생성 및 활성화

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS / Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

### 5.4 패키지 설치

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5.5 환경변수 설정

프로젝트 최상위 폴더에 `.env` 파일을 만들고 Gemini API Key를 설정합니다.

```env
GOOGLE_API_KEY=발급받은_Gemini_API_Key
```

API Key가 포함된 `.env` 파일은 공개 저장소에 올리지 마세요. `.gitignore`에서 `.env` 파일을 제외하도록 설정되어 있습니다.

## 6. 데이터베이스 초기화

학생 정보와 학사 데이터는 SQLite를 사용합니다. 테이블 생성 및 가상 데이터 입력은 프로젝트 폴더에서 다음과 같이 실행할 수 있습니다.

```bash
python database/db_init.py
```

가상 학생 데이터를 처음 입력할 때:

```bash
python database/seed_data.py
```

`seed_data.py`는 학생 및 학사 기본 정보를 `INSERT OR IGNORE`로 입력하지만, 수강 과목과 장학금 내역은 실행할 때마다 추가될 수 있습니다. **이미 데이터가 입력된 DB에서 시드 스크립트를 반복 실행하지 마세요.** 초기 상태가 필요하면 기존 로컬 DB를 백업한 뒤 초기화 여부를 확인하세요.

## 7. 프로그램 실행

프로젝트 최상위 폴더에서 실행합니다.

```bash
python run_app.py
```

실행 스크립트가 현재 Python 환경을 사용해 Streamlit 앱을 시작합니다. 브라우저에서 열린 화면에서 학생 등록 및 학사·장학 상담 기능을 사용할 수 있습니다.

## 8. 주요 시연 및 검증 시나리오

| 시나리오 | 확인 내용 |
|---|---|
| 학생 등록 | 가상 학생의 기본 정보와 학사정보 등록 |
| RAG 정책 검색 | 장학·학사 질문에 대해 정책 문서 검색 도구가 실행되는지 확인 |
| MCP 학사정보 조회 | 학생별 평점, 이수 학점, 수강 내역 및 장학 상태 조회 |
| 데이터 변경 | SQLite의 이수 학점을 변경한 뒤 동일 질문의 조회 결과가 반영되는지 확인 |
| 감정 표현 비교 | 같은 주제에 중립·불안 표현을 달리해 응답 어조 비교 |
| 상담 동의 거부 | 동의하지 않은 경우 상담 접수가 진행되지 않는지 확인 |
| 상담 동의 승인 | 동의한 경우 모의 상담 요청이 저장되는지 확인 |

### CLI 사례 실행

`project.py`에는 다음과 같은 사례 실행 옵션이 정의되어 있습니다.

```bash
python project.py --case neutral
python project.py --case anxious
python project.py --case scholarship
python project.py --case courses
python project.py --case handoff
```

각 사례는 중립, 불안 표현, 장학, 수강, 상담 이관 관련 입력을 확인하기 위한 예시입니다. 실제 모델 호출에는 Gemini API Key와 네트워크 연결이 필요하며 API 사용량에 따라 비용이 발생할 수 있습니다.

## 9. 로그 확인

실행 중 주요 이벤트가 터미널에 출력되며, JSONL 로그 파일도 `results/`에 생성될 수 있습니다.

| 로그 이벤트 | 의미 |
|---|---|
| `GEMINI_API_REQUEST` | Gemini 모델 요청 시작 |
| `GEMINI_API_RESPONSE` | 모델 응답 성공 또는 실패 |
| `TOOL_START` | 도구 실행 시작 |
| `TOOL_SUCCESS` | 도구 실행 완료 |
| `TOOL_FAILED` | 도구 실행 실패 |

로그는 모델 및 도구의 실행 흐름을 확인하기 위한 것으로, 감정 분석의 정확도나 답변 품질을 정량적으로 입증하는 평가 결과는 아닙니다. 로그를 외부에 공유하기 전에는 질문 내용 등 민감할 수 있는 정보가 포함되어 있는지 확인하세요.

## 10. 구현 범위 및 한계

- 학생 및 학사 데이터는 시연을 위한 가상 데이터입니다.
- 실제 대학 학사정보 시스템과 연동되어 있지 않습니다.
- 상담 요청은 학생 동의 후 로컬 SQLite에 모의 접수되며, 실제 담당자에게 전달되거나 알림이 발송되지 않습니다.
- RAG 검색은 기본 설정에 지정된 정책 문서의 내용과 범위에 한정됩니다.
- 감정 분석은 모델의 추정이며 사용자의 실제 감정을 정확히 판별한다고 보장하지 않습니다.
- 실제 서비스로 확장하려면 사용자 인증, 권한 관리, 개인정보 보호, 공식 정책 데이터 연계 및 실제 행정 시스템과의 연동 검토가 필요합니다.

## 11. 시연 영상

[대학 학사·장학 상담 AI 시스템 시연 영상 보기](https://youtu.be/FBB_pQaaSh0)

## 12. 저장소

[GitHub - skimskim49/AIUnivAgent_Project](https://github.com/skimskim49/AIUnivAgent_Project)
