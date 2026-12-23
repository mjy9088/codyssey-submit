# Chat Recall 제출 검증 가이드

[공개 GitHub 저장소](https://github.com/my-trash-bin/261220-team-project) · [README](../README.md) · [아키텍처와 API](architecture.md) · [DB 구조와 점검](db.md)

## 서비스 시연

1. [.env.example](../.env.example)을 루트의 `.env`로 복사하고 `AI_API_KEY`를 입력한다. [시연 실행 방법](../README.md#시연-실행)을 따라 `just demo`를 실행한다.
2. 터미널에 나온 `https://<이름>.trycloudflare.com`을 외부 네트워크에서 연다. 평가 시점에 접속할 수 있는 임시 URL을 제출하고, 평가가 끝날 때까지 시연 컨테이너와 터널을 실행해 둔다.
3. 회원가입하고 로그인한다. 질문을 보내 답변이 같은 화면에 표시되는지 확인한다. 같은 대화에서 직전 질문을 다시 물어 문맥을 확인한다.
4. **홈**을 누른 뒤 질문을 보내 새 대화를 시작한다. 홈으로 돌아와 이전 질문이나 답변에 들어 있던 단어를 검색하고 결과에서 저장된 대화를 연다.
5. 로그아웃하고 첫 계정에서 만든 대화의 API 주소를 연다. 로그인 없이 요청하면 `401`, 다른 계정으로 로그인해 같은 주소를 요청하면 `404`가 반환된다.

## 요구사항과 확인 방법

| 요구사항 | 확인할 곳 | 확인 방법 |
| --- | --- | --- |
| 문제 정의, 타겟 사용자, 핵심 시나리오 | [README](../README.md) | 제품 소개에서 세 항목을 확인한다. |
| FastAPI 웹 UI, 인증과 접근 제어 | [웹 API 명세](architecture.md#http-계약), [API 테스트](../tests/test_api.py) | 브라우저에서 가입·로그인·질문을 실행한다. 테스트에서 중복 가입, 세션 만료, 타인 대화의 조회·추가 거부를 확인한다. |
| 시스템 구조와 API 요청·응답 예시 | [기술 문서](architecture.md) | 브라우저, 웹 서버, AI 서버, PostgreSQL의 역할과 통신 흐름을 확인한다. 웹 API의 로그인·질문 예시와 내부 AI 서버의 JSON·NDJSON 예시를 볼 수 있다. |
| 서버의 AI API 호출과 대화 문맥 | [AI 연동 코드](../chat_provider/ai_client.py), [연동 명세](architecture.md#외부-채팅-서비스-연동) | AI 서버가 API 키를 사용하고 `AI_CONTEXT_LIMIT` 범위의 최근 문답을 새 질문과 함께 모델로 보낸다. 시연의 이어지는 질문과 AI 연동 테스트로 확인한다. |
| DB 구조, 문답 저장, 계정별 조회 | [ERD](db.md#1-데이터베이스-erd), [DB 점검 SQL](../scripts/check_logs.sql) | [DB 점검 가이드](db.md#4-db-점검)의 명령에 시연 계정을 넣는다. 사용자, 대화 ID, 문답 저장 시각, 질문과 답변이 나온다. |
| 요청 수신, AI 호출·응답, DB 저장 성공·실패 로그 | [운영 로그 안내](architecture.md#운영-로그) | 시연 중 `docker compose --profile demo logs backend chat-provider`를 실행한다. 웹의 `chat_id`와 AI의 `session_id`로 같은 대화를 찾고, AI의 `request_id`로 호출 결과를 대조한다. |
| 입력 검증, AI 실패·타임아웃과 사용자 안내 | [웹 API 테스트](../tests/test_api.py), [AI 클라이언트 테스트](../tests/test_ai_client.py) | `just test`로 잘못된 입력, AI 오류·타임아웃, DB 저장 오류를 확인한다. 웹에서는 빈 질문을 제출하거나 응답 실패 시 질문창 아래 안내를 확인한다. |
| 외부 접속, 실행 방법과 환경 변수 | [시연 실행 방법](../README.md#시연-실행), [환경 변수 예시](../.env.example) | 평가 시점에 발급한 Quick Tunnel 주소로 외부 로그인과 실제 AI 질문·응답을 확인한다. |
| 민감정보 관리 | [.env.example](../.env.example), [.gitignore](../.gitignore), [환경 변수 안내](../README.md#시연-실행) | 예제에서 환경 변수 이름과 공개 가능한 설정을 확인한다. 실제 AI 키는 로컬 `.env`에 입력하며, 운영 DB 연결 정보는 `DATABASE_URL`로 전달한다. `git check-ignore .env`로 무시 규칙을 확인한다. |
| 브랜치 전략, 작업 브랜치, PR 병합 | [AI 서버 PR #2](https://github.com/my-trash-bin/261220-team-project/pull/2), [설정 정리 PR #9](https://github.com/my-trash-bin/261220-team-project/pull/9) | 기능·설정 작업 브랜치에서 `main`으로 병합된 내역을 확인한다. |
| 팀 역할과 개인별 작업 | [README](../README.md#팀-역할과-개인별-작업), [기술 문서](architecture.md#팀-역할과-개인별-작업) | 팀별 역할을 커밋과 PR 내역에 대조한다. |
| 팀원별 유의미한 커밋 10회 이상 | `git shortlog -sn --no-merges origin/main` | `421d938` 기준 Juyeong Maing 21건, TaeDongUm 14건, fwb056 12건, 손희진 9건이다. 병합을 제외한 커밋 수 기준으로 손희진이 1건 부족하다. 제출 전 각 커밋의 내용과 최종 수치를 확인한다. |

## 브랜치 운영 근거

초기 통합에서는 `main`을 공통 브랜치로 두고 소규모 변경을 직접 반영했다. 웹·DB·AI가 함께 바뀌는 동안 `main`과 `develop`을 별도로 운영하면 같은 변경을 두 브랜치에 동기화하는 일이 생긴다. AI 서버 추가와 설정 정리처럼 검토할 내용이 있는 작업은 별도 브랜치와 PR로 진행해 변경과 병합 이력을 남겼다.
