# 백엔드 구조와 연동 기준

브라우저는 FastAPI가 제공하는 화면에서 같은 출처의 JSON·NDJSON API를 호출한다. `app/auth.py`는 세션 쿠키로 사용자를 확인하고 `app/chat.py`는 그 사용자의 대화만 조회한다. `app/provider.py`는 새 질문과 이전 문답을 AI 서버에 전달한다. AI 서버(`chat_provider`)는 최근 `AI_CONTEXT_LIMIT`개의 문답을 문맥으로 구성해 AI API를 호출한다. 웹 서버는 완성된 질문·답변을 PostgreSQL에 저장한다.

```mermaid
flowchart LR
    browser["브라우저"] <-->|HTTPS| tunnel["Cloudflare Quick Tunnel"]
    tunnel <--> web["FastAPI 웹 서버"]
    web <--> db[("PostgreSQL")]
    web <-->|HTTP| provider["FastAPI AI 서버"]
    provider <-->|HTTPS| ai["AI API"]
```

## HTTP 계약

|요청|입력|성공 결과|
|---|---|---|
|POST /api/register|username, password|201 username|
|POST /api/login|동일|200 username 및 sid 쿠키|
|GET /api/me|쿠키|200 username|
|POST /api/logout|쿠키|204 세션 삭제|
|POST /api/chats|쿠키|201 id와 빈 turns|
|GET /api/chats?q=검색어|선택 쿼리 최대 100자|200 id와 title 목록, 생성 역순|
|GET /api/chats/{id}|대화 UUID|200 id와 turns|
|POST /api/chats/{id}/turns|JSON text 1~4000자|201 question, answer, created_at|
|POST /api/chats/{id}/turns/stream|JSON text 1~4000자|200 NDJSON 이벤트 스트림|
|GET /health|없음|200 status 값 ok|

가입과 로그인은 JSON 객체를 받는다. 아이디는 영문, 숫자, 밑줄 3~32자이며 비밀번호는 8~128자다.
서버는 Argon2 해시를 PostgreSQL에 저장한다. 세션과 만료 시각은 메모리에 보관한다. sid는 HttpOnly, SameSite=Strict이며 로그인부터 1시간 유효하다.
인증 실패는 401, 없는 대화와 타인 소유 대화는 모두 404, 중복 가입이나 같은 대화에서 응답이 진행 중이면 409, 잘못된 입력은 422다. 일괄 응답 중 채팅 서비스가 실패하면 502를 반환한다.

스트리밍 엔드포인트는 `delta` 이벤트로 답변 일부를 보내고 저장을 마치면 `done`을 보낸다. 채팅 서비스가 실패하면 `{"type":"error","detail":"채팅 서비스에서 답변을 받지 못했습니다."}`로 종료한다. 완료 신호 없이 끝난 외부 스트림의 답변은 저장하지 않는다.

### 웹 API 예시

`POST /api/login`에 `{"username":"demo_user","password":"example-password"}`를 보내면 `200`과 `{"username":"demo_user"}`, `Set-Cookie`의 `sid`가 돌아온다. 같은 세션에서 `POST /api/chats`로 대화를 만들면 `201`과 대화 UUID, 빈 `turns` 배열을 받는다.

`POST /api/chats/{id}/turns`에 `{"text":"문맥은 어떻게 유지해?"}`를 보내면 `201`과 저장된 문답을 받는다. 같은 대화의 `GET /api/chats/{id}`는 이 문답을 `turns` 배열에 포함해 반환한다.

```json
{
  "question": "문맥은 어떻게 유지해?",
  "answer": "최근 문답을 새 질문과 함께 참고해요.",
  "created_at": "2026-12-23T15:00:00Z"
}
```

## 외부 채팅 서비스 연동

별도 채팅 시스템은 아래 HTTP 계약을 구현한다. Chat Recall은 로컬 실행 시 루트의 `.env`를 읽는다. 배포 시에는 컨테이너에 환경 변수를 전달한다.

|환경 변수|설정값|
|---|---|
|`CHAT_PROVIDER_URL`|채팅 시스템의 전체 POST URL. 예시는 `https://chat.example/api/chat`|
|`CHAT_PROVIDER_API_KEY`|필요한 경우 서버가 `Authorization: Bearer` 헤더로 보낼 API 키|

두 응답 방식 모두 같은 URL에 `Content-Type: application/json`으로 POST한다. `session_id`는 Chat Recall에서 대화를 만들 때 발급한 UUID다. 두 응답 방식에서 같은 대화는 같은 ID를 쓰며, 한 계정에서 여러 대화를 만들어도 각각 다른 ID를 쓴다. 외부 서비스는 이 ID를 키로 첫 호출에 컨텍스트를 만들고 이후 호출에서 이어 쓸 수 있다. `history`는 Chat Recall에 저장된 정상 완료 문답을 오래된 순으로 제공하며 첫 질문에는 빈 배열을 보낸다. 실패 후 외부 컨텍스트를 재구성할 때 이 기록을 기준으로 삼을 수 있다.

```json
{
  "session_id": "02d78414-34ce-42f8-a658-5188feafd2fc",
  "question": "실행 방법도 알려 줘",
  "history": [{"question": "FastAPI가 뭐야?", "answer": "Python 웹 프레임워크입니다."}]
}
```

화면에서 질문하면 Chat Recall은 `Accept: application/x-ndjson, application/json;q=0.9`를 보내 스트리밍을 우선 요청한다. 일괄 응답 API는 반대로 JSON을 우선 요청한다. 외부 채팅 시스템은 지원하는 형식을 골라 실제 응답의 `Content-Type`으로 알린다. 둘 다 지원한다면 `Accept`의 우선순위를 따른다. 화면은 스트리밍 조각을 도착하는 대로 표시하고, JSON 응답은 완성된 답변을 한 번에 표시한다.

- 일괄 응답은 2xx와 `Content-Type: application/json`으로 `{"answer":"완성된 답변"}`을 반환한다.
- 스트리밍 응답은 2xx와 `Content-Type: application/x-ndjson`으로 UTF-8 JSON 객체를 한 줄씩 보낸다. `delta`의 `text`를 순서대로 이어 붙이며 마지막 줄은 `done`이어야 한다. 실시간 표시를 위해 전송할 때마다 버퍼를 비운다.

```ndjson
{"type":"delta","text":"첫 번째 부분"}
{"type":"delta","text":"과 두 번째 부분"}
{"type":"done"}
```

HTTP 연결과 읽기의 대기 시간은 각각 30초다. URL을 비워 두면 같은 계약을 사용하는 로컬 모의 채팅 서비스가 실행된다. `uv run scripts/local.py test`는 로컬 모의 서비스와 테스트용 HTTP 엔드포인트를 사용해 응답, 문맥 전달, 저장과 검색을 확인한다.

## PostgreSQL 17

app/db.py가 psycopg로 연결한다. 시작 시 app/schema.sql로 없는 테이블을 만들고 /health는 SELECT 1로 연결을 확인한다.
시작 시 기존 DB에도 `turns.created_at`을 추가한다. DB 작업별로 연결을 열고 성공 시 커밋, 예외 시 롤백한 뒤 닫는다.

|테이블|열과 관계|
|---|---|
|accounts|username(text PK), password_hash(text)|
|chats|id(uuid PK), owner(text FK → accounts.username), created_at(timestamptz)|
|turns|id(bigint 자동 증가 PK), chat_id(uuid FK → chats.id), question(text), answer(text), created_at(timestamptz)|

- 한 계정에는 여러 대화가 있고, 각 대화의 문답은 turns.id 오름차순으로 읽는다. 조회와 추가 시 소유자를 검사한다.
- 제목은 첫 질문의 앞 48자다. 검색은 본인 대화에 속한 질문 또는 답변의 부분 문자열을 PostgreSQL `ILIKE`로 찾는다. [DB와 검색 인덱스 문서](db.md)에 세부 구조가 있다.
- `created_at`은 질문·답변 한 쌍의 DB 저장 시각이다. 이전 데이터는 기록된 시각이 없어 `null`로 반환한다. 서버 로그에는 커밋 후 `turn_save_success`를, 저장 실패 시 `turn_save_failure`를 기록한다.
- `compose.yaml`의 계정과 암호는 로컬 개발 전용이다. 로컬 접속은 127.0.0.1:55432, DB와 사용자 이름은 recall이다. 루트에서 `docker compose exec db psql -U recall -d recall`로 확인한다. pgdata 볼륨을 삭제하면 데이터가 사라진다.
- 웹 화면은 같은 출처로 세션 쿠키를 보내고, 세션 오류가 발생하면 로그인 화면으로 돌아간다.

## 운영 로그

로컬에서는 웹 서버 로그 `.local/run/server.log`와 AI 서버 로그 `.local/run/ai/server.log`를 확인한다. Compose에서는 `docker compose --profile demo logs backend chat-provider`로 두 로그를 함께 볼 수 있다.

- 웹 로그의 `chat_request_received`에서 질문 요청을 확인하고, `chat_provider_failure`에서 AI 서버 호출 실패를 확인한다.
- AI 로그의 `request_received`에 나온 `session_id`는 웹 로그의 `chat_id`와 같다. 그 줄의 `request_id`로 `ai_call_start`, `ai_call_success` 또는 `ai_call_failure`를 찾는다.
- 웹 로그의 `turn_save_success` 또는 `turn_save_failure`에서 같은 `chat_id`의 저장 결과를 확인한다. 질문과 답변을 직접 조회하는 방법은 [DB 점검 가이드](db.md#4-db-점검)에 있다.

## 배포 준비

Docker를 사용할 수 있는 환경에서 다음 명령으로 로컬 확인이 가능하다.

```sh
docker compose up -d --wait db
docker build -t chat-recall .
docker run --rm --network chat-recall_default -p 127.0.0.1:8000:8000 -e COOKIE_SECURE=0 -e DATABASE_URL=postgresql://recall:recall_local_only@db:5432/recall chat-recall
```

컨테이너는 PORT 환경 변수(기본 8000)로 수신한다. 외부 배포 시 HTTPS를 적용하고 COOKIE_SECURE 기본값 1을 유지한다.
상태 확인 경로는 /health다. 세션은 프로세스마다 분리되므로 단일 인스턴스와 워커 1개로만 실행한다.
외부 공개 시 운영용 `DATABASE_URL`과 채팅 서비스 환경 변수를 설정한다. 빌드하거나 로컬 서버를 시작하는 방법은 [README](../README.md#로컬-실행)에 있다.

## 팀 역할과 개인별 작업

| 팀원 | 맡은 영역과 작업 |
| --- | --- |
| Juyeong Maing | 인증·대화 API, PostgreSQL 연결, 로컬 실행 자동화, 외부 채팅 서비스 연동과 통합 테스트 |
| fwb056 | 질문·답변 검색, GIN 인덱스와 검색어 처리, 소유자 격리 테스트 및 DB 점검 SQL |
| TaeDongUm | 독립 AI 서버, AI API 호출과 문맥 구성, 실패 처리와 로그, 시연 초기 구성 |
| 손희진 | Refind 로고와 화면 시안, 회원가입·검색 UI, 사이드바와 스타일시트 |
