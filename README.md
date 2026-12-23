# Chat Recall

[GitHub 저장소](https://github.com/my-trash-bin/261220-team-project) · [아키텍처와 API](docs/architecture.md) · [DB 점검](docs/db.md)

- **문제 정의** — ChatGPT에서 예전 질문이나 답변을 다시 찾기 어렵다. 대화 제목을 기억하지 못할 때는 본문의 단서로 찾을 수 있어야 한다.
- **타겟 사용자** — AI 챗봇에 자주 질문하고 이전 답변을 다시 참고하는 사람.
- **핵심 시나리오** — 로그인하고 AI에게 텍스트로 질문한다. 나중에 질문이나 답변에 포함된 단어로 검색해 저장된 대화를 다시 연다.

## 로컬 실행

`just`, `uv`, Docker Compose가 설치된 환경에서 저장소 루트에서 실행한다.

```sh
just bootstrap
just start
```

`just bootstrap`은 Python 3.12와 개발 의존성을 준비한다. `just start`는 PostgreSQL, AI 서버, 웹 서버를 순서대로 시작한다. Windows에서 기본 위치에 설치된 Docker Desktop은 필요할 때 시작을 시도한다. 다른 환경에서는 Docker 엔진을 실행해 둔다.

| 명령 | 동작 |
| --- | --- |
| `just start [target]` | 서비스 시작 |
| `just stop [target]` | 서비스 종료 |
| `just restart [target]` | 서비스 재시작 |
| `just status` | 웹과 AI 서버의 상태 확인 |
| `just test` | PostgreSQL 통합 테스트와 AI 연동 테스트 실행 |

`target`은 `all`(기본값), `web`, `ai`, `db` 중 하나다. 대상이 이미 실행 중이면 `start`는 실패한다. `just start db`, `just restart db`, `just stop db`는 Compose의 PostgreSQL만 제어한다. `just` 없이 실행하려면 `uv run scripts/local.py start db`처럼 같은 인자를 전달한다.

[웹 화면](http://127.0.0.1:8000)에서 계정을 만들고 질문을 보낸다. 기본 설정에서는 모의 답변이 표시된다. 채팅에는 먼저 보낸 문답부터 표시되며 다음 질문은 대화 아래에 입력한다. **홈**에서 질문을 보내 새 대화를 시작하거나, 질문과 답변의 일부를 검색해 이전 대화를 열 수 있다. [API 문서](http://127.0.0.1:8000/docs)에서도 요청을 실행할 수 있다.

웹과 AI 서버는 백그라운드에서 실행된다. 로그는 각각 `.local/run/server.log`와 `.local/run/ai/server.log`에 남고 가상환경은 `.local/venv`에 생성된다. 계정과 대화는 PostgreSQL의 Docker 볼륨에 저장되며 웹 서버를 재시작하면 다시 로그인한다.

기본 실행에는 `.env`가 필요 없다. 개발 환경에서 로컬 AI 서버(`127.0.0.1:8001`)를 쓰려면 `AI_API_KEY`, `AI_API_URL`, `AI_MODEL`, `CHAT_PROVIDER_API_KEY`를 설정한다. `CHAT_PROVIDER_URL`을 지정하면 해당 채팅 서버에 연결한다. `all`은 기본 DB나 로컬 55432번 PostgreSQL을 쓰는 경우 DB도 함께 관리한다. 외부 `DATABASE_URL`을 쓰는 경우 `all`은 웹과 AI 서버를 관리하며, `db`는 언제나 로컬 PostgreSQL을 대상으로 한다. 테스트는 로컬 PostgreSQL의 임시 스키마와 모의 채팅 서비스를 사용한다. 설정 예시와 연동 방법은 [환경 변수 예시](.env.example)와 [기술 문서](docs/architecture.md)에 있다.

## 시연 실행

Docker Compose가 DB, 웹, AI 서버와 Cloudflare 터널을 실행한다. 호스트에는 Docker Compose와 `just`가 필요하다. `just demo`는 개발용 부트스트랩 없이 실행할 수 있다.

### 준비

루트의 [.env.example](.env.example)을 `.env`로 복사하고 발급받은 `AI_API_KEY`를 입력한다. Compose는 웹과 AI 서버 사이에서 쓰는 인증 키를 자동으로 생성한다. 로컬 웹 서버가 실행 중이면 `just stop web`으로 8000번 포트를 비운다.

| 환경 변수 | 용도 |
| --- | --- |
| `AI_API_KEY` | AI API 인증 키 |
| `AI_API_URL`, `AI_MODEL` | AI API 호출 주소와 모델 이름 |
| `AI_TIMEOUT`, `AI_CONTEXT_LIMIT` | AI 응답 제한 시간(초)과 문맥에 넣을 최근 문답 수 |
| `CHAT_PROVIDER_URL`, `CHAT_PROVIDER_API_KEY` | 개발·외부 배포에서 사용할 AI 서버 주소와 내부 인증 키 |
| `DATABASE_URL`, `COOKIE_SECURE` | 개발·외부 배포에서 사용할 DB 연결 주소와 세션 쿠키의 HTTPS 설정 |

### 실행

```sh
just demo
```

`just` 없이 실행하려면 Compose로 시작한 뒤 URL을 확인한다. 아래 파일 입력 리다이렉션은 POSIX 셸과 Windows CMD에서 쓸 수 있다.

```sh
docker compose --profile demo up -d --build --wait --wait-timeout 90 backend
docker compose --profile demo stop tunnel
docker compose --profile demo exec -T backend python -c "from pathlib import Path; Path('/run/chat-recall-tunnel/cloudflared.log').unlink(missing_ok=True)"
docker compose --profile demo up -d --no-deps tunnel
docker compose --profile demo exec -T backend python - < scripts/demo_url.py
```

시연 서비스는 백그라운드에서 실행된다. `just demo`는 실행할 때마다 새 임시 HTTPS 주소를 발급받아 `Quick Tunnel URL`로 출력한다. 공개 접속을 확인하려면 `just demo-url`을 실행한다. 이 명령은 현재 주소의 `/health`를 한 번 요청해 결과를 출력한다.

- [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)은 Cloudflare 계정, 로그인, API 키, 도메인 없이 임시 HTTPS 주소를 만든다. 위의 `AI_API_KEY`는 실제 AI 응답을 생성할 때 사용한다.
- 시연을 마치려면 `just demo-stop`으로 서비스를 종료한다. 변경한 코드를 적용하려면 종료 후 `just demo`를 실행한다.
- DNS 또는 HTTPS 확인이 계속 실패하면 로컬 앱은 `http://127.0.0.1:8000`에서 사용할 수 있다. 터널 연결 기록은 `docker compose --profile demo logs tunnel`에서 확인한다.
- 계정과 대화는 로컬 실행과 같은 DB에 저장된다.

서버 로그는 다음 명령으로 확인한다.

```sh
docker compose --profile demo logs -f backend chat-provider tunnel
```

## 팀 역할과 개인별 작업

| 팀원 | 역할 | 작업 요약 |
| --- | --- | --- |
| Juyeong Maing | 백엔드와 서비스 구조 | FastAPI 인증·대화 API, PostgreSQL 영속화, 로컬 실행 자동화, 외부 채팅 서비스 연동 계약과 통합 테스트 |
| fwb056 | 데이터베이스와 검색 | PostgreSQL 질문·답변 본문 검색과 GIN 인덱스, 검색어 특수문자 처리, 계정별 검색 격리 테스트와 DB 점검 문서 |
| TaeDongUm | 채팅과 AI 연동 | 채팅 서비스 API, AI 모델 호출과 대화 문맥 구성, 호출 오류·로그 처리, AI 연동 테스트와 시연 스크립트 |
| 손희진 | 디자인과 프론트엔드 | Refind 로고와 로그인·질문·검색 화면 시안, 회원가입과 검색 입력 UI, 사이드바와 스타일시트 |

## 브랜치 전략

배포 기준 브랜치는 `main`이다. 소규모 변경은 `main`에 직접 반영하고, 채팅 서비스 연동과 시연 설정처럼 검토가 필요한 변경은 작업 브랜치에서 PR을 열어 `main`에 병합했다.
