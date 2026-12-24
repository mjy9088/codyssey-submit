# Chat Recall 제출 검증 가이드

[공개 GitHub 저장소](https://github.com/my-trash-bin/261220-team-project) · [README](../README.md) · [아키텍처와 API](architecture.md) · [DB 구조와 점검](db.md)

## 서비스 시연

1. [.env.example](../.env.example)을 루트의 `.env`로 복사하고 `AI_API_KEY`를 입력한다. [시연 실행 방법](../README.md#시연-실행)을 따라 `just demo`를 실행한다.
2. 터미널에 나온 `https://<이름>.trycloudflare.com`을 외부 네트워크에서 연다. 평가 시점에 접속할 수 있는 임시 URL을 제출하고, 평가가 끝날 때까지 시연 컨테이너와 터널을 실행해 둔다.
3. 회원가입하고 로그인한다. 질문을 보내 답변이 같은 화면에 표시되는지 확인한다. 같은 대화에서 직전 질문을 다시 물어 문맥을 확인한다.
4. **홈**을 누른 뒤 질문을 보내 새 대화를 시작한다. 홈으로 돌아와 이전 질문이나 답변에 들어 있던 단어를 검색하고 결과에서 저장된 대화를 연다.
5. 로그아웃하고 첫 계정에서 만든 대화의 API 주소를 연다. 로그인 없이 요청하면 `401`, 다른 계정으로 로그인해 같은 주소를 요청하면 `404`가 반환된다.

## 요구사항과 확인 방법

| 요구사항 | 확인할 곳 |
| --- | --- |
| 문제 정의, 타겟 사용자, 핵심 시나리오 | [README](../README.md) |
| FastAPI 웹 UI, 인증과 접근 제어 | [웹 API 명세](architecture.md#http-계약), [API 테스트](../tests/test_api.py) |
| 시스템 구조와 API 요청·응답 예시 | [기술 문서](architecture.md) |
| 서버의 AI API 호출과 대화 문맥 | [AI 연동 코드](../chat_provider/ai_client.py), [연동 명세](architecture.md#외부-채팅-서비스-연동) |
| DB 구조, 문답 저장, 계정별 조회 | [ERD](db.md#1-데이터베이스-erd), [DB 점검 SQL](../scripts/check_logs.sql) |
| 요청 수신, AI 호출·응답, DB 저장 성공·실패 로그 | [운영 로그 안내](architecture.md#운영-로그) |
| 입력 검증, AI 실패·타임아웃과 사용자 안내 | [웹 API 테스트](../tests/test_api.py), [AI 클라이언트 테스트](../tests/test_ai_client.py) |
| 외부 접속, 실행 방법과 환경 변수 | [시연 실행 방법](../README.md#시연-실행), [환경 변수 예시](../.env.example) |
| 민감정보 관리 | [.env.example](../.env.example), [.gitignore](../.gitignore), [환경 변수 안내](../README.md#시연-실행) |
| 브랜치 전략, 작업 브랜치, PR 병합 | [AI 서버 PR #2](https://github.com/my-trash-bin/261220-team-project/pull/2), 아래 문단 |
| 팀 역할과 개인별 작업 | [README](../README.md#팀-역할과-개인별-작업), [기술 문서](architecture.md#팀-역할과-개인별-작업) |
| 팀원별 유의미한 커밋 10회 이상 | `git shortlog -sn --no-merges origin/main` |

## 브랜치 관리 전략

현재 상태에서 유의미한 이점 없는 main/development 분리 전략에 따른 비용 낭비를 줄이고 빠른 개발을 위헤 main에서 작업함
