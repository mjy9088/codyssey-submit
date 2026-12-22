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