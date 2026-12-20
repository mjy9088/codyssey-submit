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
서버는 Argon2 해시와 세션 만료 시각을 메모리에 보관한다. sid는 HttpOnly, SameSite=Strict이며 로그인부터 1시간 유효하다.
인증 실패는 401, 없는 대화와 타인 소유 대화는 모두 404, 중복 가입은 409, 잘못된 입력은 422다.

## 임시 저장 구조와 교체 지점

실제 DB와 마이그레이션은 아직 없다. 다음은 B와 합의할 논리 관계다.

- 계정 하나에 여러 세션과 대화가 연결된다. 현재 accounts는 아이디별 비밀번호 해시, sessions는 토큰별 아이디와 만료 시각을 담는다.
- history는 아이디와 UUID 순으로 대화를 찾는다. 대화 하나에는 question과 answer로 구성된 Turn이 입력 순서대로 쌓인다.
- 제목은 첫 질문의 앞 48자다. 현재 검색은 본인 문답에서 대소문자를 무시한 부분 문자열을 순차 비교한다. 저장소 교체 후에도 소유자 조건은 모든 조회와 쓰기에 적용한다.
- C는 async reply(history, question)의 문자열 반환 계약을 유지한다. 실제 연동 시 동시 질문 순서, 시간 제한, 제공자 실패 처리를 결정한다.
- D는 동일 출처에서 세션 쿠키를 사용하고 401이면 로그인 화면으로 돌아간다. 검색어는 URL에 포함되므로 프록시 로그에도 주의한다.

## 배포 준비

Docker를 사용할 수 있는 환경에서 다음 명령으로 로컬 확인이 가능하다.

```sh
docker build -t chat-recall .
docker run --rm -p 127.0.0.1:8000:8000 -e COOKIE_SECURE=0 chat-recall
```

컨테이너는 PORT 환경 변수(기본 8000)로 수신한다. 외부 배포 시 HTTPS를 적용하고 COOKIE_SECURE 기본값 1을 유지한다.
상태 확인 경로는 /health다. 임시 저장소는 프로세스마다 분리되므로 단일 인스턴스와 워커 1개로만 실행한다.
공개 운영 전 영구 저장과 공유 세션, 로그인 및 요청 횟수 제한, 실제 AI와 화면 통합을 완료하고 재시작 후 데이터 유지와 계정 격리를 재검증한다.
