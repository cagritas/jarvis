-- JARVIS Hippocampus Temporal & Episodic Memory Schema (PostgreSQL 16 + pgvector)

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    channel TEXT NOT NULL DEFAULT 'cli',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS messages (
    id BIGSERIAL PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
    content TEXT NOT NULL,
    embedding vector(1024),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_session_created
    ON messages (session_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_messages_embedding_hnsw
    ON messages USING hnsw (embedding vector_cosine_ops)
    WHERE embedding IS NOT NULL;

CREATE TABLE IF NOT EXISTS temporal_facts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category TEXT NOT NULL CHECK (category IN ('preference', 'project', 'hardware', 'person', 'rule')),
    subject TEXT NOT NULL,
    fact_text TEXT NOT NULL,
    embedding vector(1024) NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.9,
    valid_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_until TIMESTAMPTZ NULL,
    superseded_by UUID NULL REFERENCES temporal_facts(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_temporal_facts_active
    ON temporal_facts (category, lower(subject))
    WHERE valid_until IS NULL;

CREATE INDEX IF NOT EXISTS idx_temporal_facts_embedding_hnsw
    ON temporal_facts USING hnsw (embedding vector_cosine_ops)
    WHERE valid_until IS NULL;

CREATE TABLE IF NOT EXISTS audit_trail (
    id BIGSERIAL PRIMARY KEY,
    session_id UUID REFERENCES sessions(id) ON DELETE SET NULL,
    tool_name TEXT NOT NULL,
    security_tier INT NOT NULL CHECK (security_tier IN (0, 1, 2, 99)),
    arguments JSONB NOT NULL DEFAULT '{}'::jsonb,
    decision TEXT NOT NULL CHECK (decision IN ('auto_allowed', 'approved', 'denied', 'failed')),
    detail TEXT NOT NULL DEFAULT '',
    executed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS friction_logs (
    id BIGSERIAL PRIMARY KEY,
    trigger_prompt TEXT NOT NULL,
    failure_type TEXT NOT NULL CHECK (failure_type IN ('missing_tool', 'slow_response', 'error')),
    diagnostic_context JSONB NOT NULL DEFAULT '{}'::jsonb,
    resolved_by_growth BOOLEAN NOT NULL DEFAULT FALSE,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Katman 1: Distilled external knowledge cache (Gemini CLI + SearXNG research results)
CREATE TABLE IF NOT EXISTS knowledge_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic TEXT NOT NULL,
    query_text TEXT NOT NULL,
    summary_tr TEXT NOT NULL,
    sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_engine TEXT NOT NULL DEFAULT 'gemini-cli',
    embedding vector(1024) NOT NULL,
    hit_count INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_knowledge_cache_embedding_hnsw
    ON knowledge_cache USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_knowledge_cache_created
    ON knowledge_cache (created_at DESC);

-- Katman 2: Procedural tool playbooks learned from successful Gear 2 executions
CREATE TABLE IF NOT EXISTS procedural_playbooks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    intent_pattern TEXT NOT NULL,
    tool_chain JSONB NOT NULL,
    notes_tr TEXT NOT NULL DEFAULT '',
    embedding vector(1024) NOT NULL,
    success_count INT NOT NULL DEFAULT 1,
    fail_count INT NOT NULL DEFAULT 0,
    last_used_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_procedural_playbooks_embedding_hnsw
    ON procedural_playbooks USING hnsw (embedding vector_cosine_ops);
