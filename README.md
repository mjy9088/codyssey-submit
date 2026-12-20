# Chat Recall

- **문제 정의** — ChatGPT에서 예전 질문이나 답변을 다시 찾기 어렵다. 대화 제목을 기억하지 못할 때는 본문의 단서로 찾을 수 있어야 한다.
- **타겟 사용자** — AI 챗봇에 자주 질문하고 이전 답변을 다시 참고하는 사람.
- **핵심 시나리오** — 로그인하고 AI에게 텍스트로 질문한다. 나중에 질문이나 답변에 포함된 단어로 검색해 저장된 대화를 다시 연다.

## 로컬 실행

`uv`와 Docker Compose가 설치된 환경에서 저장소 루트에서 실행한다.

```sh
uv run scripts/local.py start
```

첫 실행에서 Python 3.12, 가상환경, 패키지와 로컬 PostgreSQL을 준비하고 웹 서버를 시작한다. Windows에서 기본 위치에 설치된 Docker Desktop은 필요할 때 시작을 시도한다. 다른 환경에서는 Docker 엔진을 실행해 둔다.

`just`를 쓰는 경우 `just start`로 같은 절차를 실행한다. `just` 또는 `just --list`로 명령 목록을 확인할 수 있다.

|작업|just 사용|직접 실행|
|---|---|---|
|시작|`just start`|`uv run scripts/local.py start`|
|상태 확인|`just status`|`uv run scripts/local.py status`|
|웹 종료|`just stop`|`uv run scripts/local.py stop`|
|재시작|`just restart`|`uv run scripts/local.py restart`|
|DB만 시작|`just db-start`|`uv run scripts/local.py db-start`|
|웹과 DB 종료|`just db-stop`|`uv run scripts/local.py db-stop`|
|테스트|`just test`|`uv run scripts/local.py test`|

[웹 화면](http://127.0.0.1:8000)에서 새 계정을 만들고 질문을 보낸다. 기본 설정에서는 모의 응답이 온다. 연결된 채팅 시스템이 스트리밍을 지원하면 답변이 도착하는 대로 표시되고, 일괄 응답만 지원하면 완성된 답변이 한 번에 표시된다. **새 대화**로 별도 채팅 세션을 만들고, 첫 질문의 단어를 검색해 이전 대화를 다시 열 수 있다. [API 문서](http://127.0.0.1:8000/docs)에서도 요청을 실행할 수 있다.

웹 서버는 백그라운드에서 실행된다. 실행 로그는 `.local/run/server.log`에 남고 가상환경은 `.local/venv`에 생성된다. 계정과 대화는 PostgreSQL의 Docker 볼륨에 저장되며 웹 서버를 재시작하면 다시 로그인한다.

기본 실행에는 `.env`가 필요 없다. 설정을 바꾸려면 [환경 변수 예시](.env.example)를 참고해 루트에 `.env`를 만든다. `DATABASE_URL`을 지정하면 웹 서버는 해당 DB에 연결하고 로컬 DB 시작을 건너뛴다. 테스트는 로컬 PostgreSQL의 임시 스키마와 모의 채팅 서비스를 사용한다. 외부 채팅 서비스 설정과 배포 방법은 [기술 문서](docs/architecture.md)에 있다.

## 팀 역할

|담당|역할과 작업 범위|남은 일|
|---|---|---|
|A|백엔드와 전체 구조, 인증·대화 API, PostgreSQL 연결, 로컬 실행과 통합 테스트|—|
|B|데이터베이스와 검색|검색 인덱스 및 고급 검색 구현|
|C|채팅과 AI 연동|별도 채팅 시스템 구현, AI 모델 연결과 운영 환경 검증|
|D|디자인과 프론트엔드|사용자 화면 설계 및 구현|

## 브랜치 전략

팀원은 별도 작업 브랜치 없이 `main`에서 빠르게 개발한다.
