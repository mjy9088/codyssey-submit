-- 사용법: docker compose exec -T db psql -U postgres -d postgres < scripts/check_logs.sql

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

-- 4. 최근 생성된 대화 로그 20건 (제목 = 첫 번째 질문 48자)
SELECT
    c.id AS chat_id,
    c.owner,
    c.created_at,
    LEFT(COALESCE((
        SELECT t.question
        FROM turns t
        WHERE t.chat_id = c.id
        ORDER BY t.id
        LIMIT 1
    ), '새 대화'), 48) AS title,
    (SELECT COUNT(*) FROM turns t WHERE t.chat_id = c.id) AS turn_count
FROM chats c
ORDER BY c.created_at DESC, c.id
LIMIT 20;

-- !!!!!!!!!주의: 실제 존재하는 계정명, 검색어로 바꿔서 실행하기!!!!!!!!!!
-- 데이터가 수백 건 이하로 적을 때는 PostgreSQL 옵티마이저가 Seq Scan을 자동으로 선택하는 것이 정상, 강제로 인덱스를 통해 탐색하도록 함.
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
WHERE c.owner = 'test_user' -- 계정명 변경하기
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