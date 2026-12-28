# DB 설계 및 검색 최적화

Chat Recall은 PostgreSQL에 계정, 대화방, 문답을 저장한다. 아래 점검 스크립트는 실행 중인 Compose DB에서 문답과 검색 실행 계획을 조회한다.

---

## 1. 데이터베이스 ERD
> 관련 코드: [`app/schema.sql`](../app/schema.sql#L3-L18)


```mermaid
erDiagram
    accounts ||--o{ chats : "owns"
    chats ||--o{ turns : "contains"

    accounts {
        text username PK
        text password_hash
    }

    chats {
        uuid id PK
        text owner FK
        timestamptz created_at
    }

    turns {
        bigserial id PK
        uuid chat_id FK
        text question
        text answer
        timestamptz created_at
    }
```

- `accounts`: 사용자 계정 정보
- `chats`: 사용자별 대화방 목록 (`owner`로 소유자 격리)
- `turns`: 각 대화방에 속한 질문·답변 내역과 문답 단위 저장 시각. 시각을 기록하기 전에 저장한 문답의 `created_at`은 `NULL`.

---

## 2. 확장 및 인덱스 설계 이유 (`app/schema.sql`)
> 관련 코드: [`app/schema.sql`](../app/schema.sql#L1-L45)

### 2.1 `pg_trgm` 확장 활성화
- `public` 스키마에 `pg_trgm` 확장을 활성화하여 `ILIKE '%검색어%'`와 같은 부분 문자열 검색을 인덱스로 가속할 수 있도록 구성했습니다.
- `pytest` 격리 스키마 환경에서도 안정적으로 동작하도록 인덱스 정의 시 `public.gin_trgm_ops`를 명시했습니다.

### 2.2 인덱스 목록

| 테이블 | 인덱스명 | 타입 | 역할 및 설계 이유 |
|---|---|---|---|
| `chats` | `idx_chats_owner_created_at` | B-Tree `(owner, created_at DESC)` | 소유자별 최신 대화방 목록 조회 및 정렬 최적화 |
| `turns` | `idx_turns_chat_id_id` | B-Tree `(chat_id, id)` | 특정 대화방의 문답 순서 조회 및 첫 질문(제목) 추출 최적화 |
| `turns` | `idx_turns_question_trgm` | GIN `(question public.gin_trgm_ops)` | 질문 본문 내 부분 문자열(`ILIKE '%...%'`) 검색 가속 |
| `turns` | `idx_turns_answer_trgm` | GIN `(answer public.gin_trgm_ops)` | 답변 본문 내 부분 문자열(`ILIKE '%...%'`) 검색 가속 |

---

## 3. 검색 로직 개선 (`app/chat.py`)
> 관련 코드: [`app/chat.py`](../app/chat.py#L138-L150), [`app/chat.py`](../app/chat.py#L301-L337)

- 기존 Python 메모리 필터링 방식을 제거하고, **SQL `EXISTS` + `ILIKE`** 기반 조회로 전환해 DB 인덱스 활용 및 소유자 격리를 보장했습니다.
- `escape_like()` 헬퍼 함수를 추가하여 검색어에 포함된 `%`, `_`, `\` 문자가 SQL 와일드카드로 오작동하지 않고 일반 문자로 매칭되도록 처리했습니다.

---

## 4. DB 점검
> 관련 파일: [`scripts/check_logs.sql`](../scripts/check_logs.sql), [`compose.yaml`](../compose.yaml)

`scripts/check_logs.sql`은 다음 항목을 조회한다.

1. `pg_trgm` 확장 설치 여부 및 스키마 확인
2. `chats` / `turns` 테이블의 생성된 인덱스 목록 확인
3. 계정별 대화방 수 및 전체 문답 수 집계
4. 최근 문답 20건의 소유자, 생성 시각, 질문과 답변
5. 검색 쿼리의 `EXPLAIN (ANALYZE, BUFFERS)` 실행 계획 확인

### 실행 방법

PostgreSQL 컨테이너가 실행 중일 때 저장소 루트에서 아래 명령을 실행한다. `demo_user`는 조회할 계정으로 바꾼다. `-v owner=demo_user`를 생략하면 전체 계정의 최근 문답을 조회한다.

```sh
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U recall -d recall -v owner=demo_user < scripts/check_logs.sql
```

PowerShell에서는 파일을 파이프로 전달한다.

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding UTF8 scripts/check_logs.sql | docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U recall -d recall -v owner=demo_user
```

> **참고**: 데이터가 수백 건 이하로 적을 때는 PostgreSQL 옵티마이저가 인덱스보다 전체 스캔(`Seq Scan`)을 선택하는 것이 정상입니다.

---

## 5. 테스트 실행 (`tests/test_api.py`)
> 관련 파일: [`tests/test_api.py`](../tests/test_api.py#L271-L341), [`scripts/local.py`](../scripts/local.py#L62-L65)

검색 기능(질문/답변 본문 매칭, 대소문자 무시, 빈 검색어 처리), 특수문자(`%`, `_`) 이스케이프, 소유자 격리 여부는 아래 명령어로 검증합니다.

```sh
uv run scripts/local.py test
```
