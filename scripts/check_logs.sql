-- 사용법: docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U recall -d recall -v owner=demo_user < scripts/check_logs.sql
\if :{?owner}
\else
\set owner ''
\endif

-- 1. pg_trgm 확장 설치 여부 및 스키마 확인
SELECT extname, nspname AS schema_name, extversion
FROM pg_extension e
JOIN pg_namespace n ON e.extnamespace = n.oid
WHERE extname = 'pg_trgm';

-- 2. chats / turns 테이블에 생성된 인덱스 목록 확인
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE tablename IN ('chats', 'turns')
ORDER BY tablename, indexname;

-- 3. 계정별 대화방 수 및 전체 문답(turn) 수 집계
SELECT
    a.username,
    COUNT(DISTINCT c.id) AS chat_count,
    COUNT(t.id) AS turn_count,
    MAX(c.created_at) AS last_chat_at
FROM accounts a
LEFT JOIN chats c ON c.owner = a.username
LEFT JOIN turns t ON t.chat_id = c.id
GROUP BY a.username
ORDER BY last_chat_at DESC NULLS LAST, a.username;

-- 4. 최근 저장된 문답 20건. owner를 입력하면 해당 계정만 표시한다.
SELECT
    c.owner AS username,
    c.id AS chat_id,
    t.id AS turn_id,
    t.created_at,
    t.question,
    t.answer
FROM turns t
JOIN chats c ON c.id = t.chat_id
WHERE :'owner' = '' OR c.owner = :'owner'
ORDER BY t.created_at DESC NULLS LAST, t.id DESC
LIMIT 20;

-- 5. 예시 검색어의 인덱스 실행 계획
-- 데이터가 적을 때도 인덱스 경로를 확인할 수 있도록 점검 중에만 순차 스캔을 비활성화한다.
SET enable_seqscan = off;

EXPLAIN (ANALYZE, BUFFERS)
SELECT
    c.id,
    (
        SELECT t.question
        FROM turns t
        WHERE t.chat_id = c.id
        ORDER BY t.id
        LIMIT 1
    ) AS first_question
FROM chats c
WHERE (:'owner' = '' OR c.owner = :'owner')
  AND EXISTS (
      SELECT 1
      FROM turns t
      WHERE t.chat_id = c.id
        AND (
            t.question ILIKE '%도커%' ESCAPE '\'    -- 검색어(질문) 변경하기
            OR t.answer ILIKE '%도커%' ESCAPE '\'   -- 검색어(답변) 변경하기
        )
  )
ORDER BY c.created_at DESC, c.id;

SET enable_seqscan = on;  -- 확인 후 원래대로 복구
