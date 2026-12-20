# 백엔드 구조와 연동 기준

브라우저는 FastAPI가 제공하는 app/index.html에서 같은 출처의 JSON API를 호출한다.
app/main.py가 라우터와 입력 오류 처리를 등록하고 app/models.py가 요청과 응답 형식을 정의한다.
app/auth.py의 current_user가 쿠키로 사용자를 확인한다. app/chat.py는 해당 사용자 범위에서만 대화를 찾고
app/provider.py의 reply에 이전 문답과 새 질문을 전달한다. 응답을 받은 후에만 문답 한 쌍을 추가한다.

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
|POST /api/chats/{id}/turns|JSON text 1~4000자|201 question과 answer|
|GET /health|없음|200 status 값 ok|

가입과 로그인은 JSON 객체를 받는다. 아이디는 영문, 숫자, 밑줄 3~32자이며 비밀번호는 8~128자다.
서버는 Argon2 해시를 PostgreSQL에 저장한다. 세션과 만료 시각은 메모리에 보관한다. sid는 HttpOnly, SameSite=Strict이며 로그인부터 1시간 유효하다.
인증 실패는 401, 없는 대화와 타인 소유 대화는 모두 404, 중복 가입은 409, 잘못된 입력은 422다.

## PostgreSQL 17

app/db.py가 psycopg로 연결한다. 시작 시 app/schema.sql로 없는 테이블을 만들고 /health는 SELECT 1로 연결을 확인한다.
기존 테이블 구조 변경에는 별도 마이그레이션이 필요하다. DB 작업별로 연결을 열고 성공 시 커밋, 예외 시 롤백한 뒤 닫는다.

|테이블|열과 관계|
|---|---|
|accounts|username(text PK), password_hash(text)|
|chats|id(uuid PK), owner(text FK → accounts.username), created_at(timestamptz)|
|turns|id(bigint 자동 증가 PK), chat_id(uuid FK → chats.id), question(text), answer(text)|

- 한 계정에는 여러 대화가 있고, 각 대화의 문답은 turns.id 오름차순으로 읽는다. 조회와 추가 시 소유자를 검사한다.
- 제목은 첫 질문의 앞 48자다. 본인 문답만 가져와 Python에서 대소문자를 무시하고 부분 문자열을 비교한다. 기본 키에 자동 생성되는 인덱스 외에 별도 인덱스는 없다. 인덱스 설계와 고급 검색은 B 담당이다.
- compose.yaml의 계정과 암호는 로컬 개발 전용이다. 로컬 접속은 127.0.0.1:55432, DB와 사용자 이름은 recall이다. `docker compose exec db psql -U recall -d recall`로 확인한다. pgdata 볼륨을 삭제하면 데이터가 사라진다.
- C는 async reply(history, question)의 문자열 반환 계약을 유지한다. 실제 연동 시 동시 질문 순서, 시간 제한, 제공자 실패 처리를 결정한다.
- D는 동일 출처에서 세션 쿠키를 사용하고 401이면 로그인 화면으로 돌아간다. 검색어는 URL에 포함되므로 프록시 로그에도 주의한다.

## 배포 준비

Docker를 사용할 수 있는 환경에서 다음 명령으로 로컬 확인이 가능하다.

```sh
docker compose up -d --wait db
docker build -t chat-recall .
docker run --rm --network chat-recall_default -p 127.0.0.1:8000:8000 -e COOKIE_SECURE=0 -e DATABASE_URL=postgresql://recall:recall_local_only@db:5432/recall chat-recall
```

컨테이너는 PORT 환경 변수(기본 8000)로 수신한다. 외부 배포 시 HTTPS를 적용하고 COOKIE_SECURE 기본값 1을 유지한다.
상태 확인 경로는 /health다. 세션은 프로세스마다 분리되므로 단일 인스턴스와 워커 1개로만 실행한다.
공개 운영 전 별도 DB 계정과 비밀 환경 변수 DATABASE_URL, 공유 세션, 로그인 및 요청 횟수 제한, 실제 AI와 화면 통합을 완료하고 재시작 후 데이터 유지와 계정 격리를 재검증한다.
