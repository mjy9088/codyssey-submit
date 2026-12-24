CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;

CREATE TABLE IF NOT EXISTS accounts (
    username text PRIMARY KEY,
    password_hash text NOT NULL
);

CREATE TABLE IF NOT EXISTS chats (
    id uuid PRIMARY KEY,
    owner text NOT NULL REFERENCES accounts(username),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS turns (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_id uuid NOT NULL REFERENCES chats(id),
    question text NOT NULL,
    answer text NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_turns_title_trgm
    ON turns USING gin ((left(question, 48)) public.gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_turns_chat_id_created_at
    ON turns (chat_id, created_at);


-- Existing turns have no recorded creation time.
ALTER TABLE turns ADD COLUMN IF NOT EXISTS created_at timestamptz;
ALTER TABLE turns ALTER COLUMN created_at SET DEFAULT clock_timestamp();


CREATE INDEX IF NOT EXISTS idx_chats_owner_created_at
    ON chats (owner, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_turns_chat_id_id
    ON turns (chat_id, id);


CREATE INDEX IF NOT EXISTS idx_turns_question_trgm
    ON turns USING gin (question public.gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_turns_answer_trgm
    ON turns USING gin (answer public.gin_trgm_ops);
