# Chat Recall

ChatGPT 등 AI 챗봇을 쓰다 보면 예전에 받은 답변이 기억나도 대화 제목을 떠올리기 어렵다.
Chat Recall은 질문이나 답변의 일부만으로 이 서비스에 저장한 대화를 다시 찾도록 돕는다.
기존 ChatGPT 계정의 기록을 가져오는 기능은 없다.

## 직접 확인하기

[mise](https://mise.jdx.dev/)와 Docker Desktop(Compose 포함)을 설치하고 Docker 엔진을 실행한 뒤 저장소 루트로 이동한다. 처음에는 mise.toml 내용을 확인하고 설정을 신뢰한다.

```powershell
mise trust
mise install
mise exec -- just start
```

mise가 Python 3.12와 just를 설치한다. 시작할 때 프로젝트 가상 환경(.venv)을 준비하고 requirements-dev.txt의 의존성을 설치한다. 터미널을 닫아도 서버는 백그라운드에서 실행된다.

|작업|mise로 직접 실행|mise가 활성화된 셸|
|---|---|---|
|시작| `mise exec -- just start` | `just start` |
|상태 확인| `mise exec -- just status` | `just status` |
|종료| `mise exec -- just stop` | `just stop` |
|DB만 시작| `mise exec -- just db-start` | `just db-start` |
|웹과 DB 종료| `mise exec -- just db-stop` | `just db-stop` |
|재시작| `mise exec -- just restart` | `just restart` |

계정과 대화는 PostgreSQL 17의 Docker 볼륨에 저장된다. 웹 서버를 재시작하면 다시 로그인해야 한다. 실행 로그는 `.run/server.log`에 남는다.
start와 restart는 로컬 DB(127.0.0.1:55432)가 준비되면 웹 서버를 시작한다. stop은 웹만 종료한다. DATABASE_URL을 지정하면 해당 PostgreSQL에 연결하며 로컬 DB 자동 시작을 생략한다. 웹 종료 명령은 just로 시작한 서버만 관리한다. 기존에 `mise run dev`로 실행한 서버는 해당 터미널에서 Ctrl+C로 종료한 뒤 시작한다.

- 서버 실행 없이 설치만 하려면 `mise run setup`을 실행한다.
- 테스트는 `mise run test`로 실행한다. 테스트는 DATABASE_URL과 무관하게 로컬 Docker DB의 임시 스키마에서 실행한다.
- 패키지를 수동으로 삭제한 경우 `mise run --force setup`으로 다시 설치한다.

[웹 화면](http://127.0.0.1:8000)에서 테스트용 아이디와 비밀번호로 가입하면 바로 로그인된다.
'FastAPI 실행 방법'을 보내고 모의 응답을 확인한다. 새 대화를 누른 뒤 '실행'으로 검색해 첫 대화를 다시 열어 본다.
로그아웃하고 다른 계정으로 같은 검색을 하면 첫 계정의 대화는 보이지 않는다.
[API 문서](http://127.0.0.1:8000/docs)에서도 요청을 실행할 수 있다.

**A의 로컬 통합용 버전이다.** 실제 비밀번호나 민감한 내용은 입력하지 않는다.

## 팀 역할과 진행 상황

|담당|역할|현재 작업 및 남은 일|
|---|---|---|
|A|백엔드와 전체 구조|FastAPI 구성, 회원가입과 세션, 대화 권한과 API, PostgreSQL 연결과 기본 스키마, 테스트, 컨테이너 설정 작성|
|B|DB와 검색|인덱스 및 고급 검색 구현 예정|
|C|실제 채팅과 AI|모의 응답을 실제 모델 호출로 교체하고 문맥 및 오류 처리 구현 예정|
|D|디자인과 프론트엔드|API 확인용 HTML을 실제 사용자 화면으로 교체 예정|

[기술 문서](docs/architecture.md) · [협업 규칙](CONTRIBUTING.md)

## 브랜치 전략

기존 `feature/a-backend`만 GitHub PR로 `main`에 한 번 병합한다. 이후 모든 팀원은 별도 브랜치나 PR 없이 `main`에서 직접 작업하고 커밋·푸시한다.
