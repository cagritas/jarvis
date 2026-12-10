"""Three-layer Hippocampus memory: Working Memory + pgvector Episodic + Temporal Knowledge Graph."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import asyncpg
from pgvector.asyncpg import register_vector


@dataclass(slots=True)
class TemporalFactRecord:
    """Active or historical temporal knowledge graph node."""

    id: str
    category: str
    subject: str
    fact_text: str
    confidence: float
    valid_from: datetime
    valid_until: datetime | None
    superseded_by: str | None
    similarity: float = 1.0


@dataclass(slots=True)
class MemoryContext:
    """Recalled temporal facts and episodic conversation snippets."""

    facts: list[TemporalFactRecord] = field(default_factory=list)
    episodes: list[dict[str, Any]] = field(default_factory=list)


class Hippocampus:
    """Manages PostgreSQL + pgvector long-term episodic and temporal memory."""

    def __init__(self, dsn: str, embedder: Any) -> None:
        self._dsn = dsn
        self._embedder = embedder
        self._pool: asyncpg.Pool | None = None

    async def connect(self, schema_path: Path | None = None) -> None:
        """Initialize connection pool with pgvector codec and optionally ensure schema."""
        if self._pool is not None:
            return

        async def _init_conn(conn: asyncpg.Connection) -> None:
            await register_vector(conn)

        self._pool = await asyncpg.create_pool(
            dsn=self._dsn,
            min_size=1,
            max_size=10,
            init=_init_conn,
        )
        if schema_path and schema_path.exists():
            sql = schema_path.read_text(encoding="utf-8")
            async with self._pool.acquire() as conn:
                await conn.execute(sql)

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    def _require_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Hippocampus baglantisi henuz baslatilmadi.")
        return self._pool

    async def ensure_session(self, session_id: str | None = None, channel: str = "cli") -> str:
        """Return an existing session UUID or insert a new session row."""
        pool = self._require_pool()
        sid = uuid.UUID(session_id) if session_id else uuid.uuid4()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO sessions (id, channel)
                VALUES ($1, $2)
                ON CONFLICT (id) DO NOTHING
                """,
                sid,
                channel,
            )
        return str(sid)

    async def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        embed_text: bool = True,
        precomputed_vec: list[float] | None = None,
    ) -> int:
        """Persist a chat message and optionally index its 1024d embedding."""
        pool = self._require_pool()
        if precomputed_vec is not None:
            vec = precomputed_vec
        else:
            vec = await self._embedder.embed(content) if (embed_text and len(content.strip()) >= 4) else None
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO messages (session_id, role, content, embedding)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                uuid.UUID(session_id),
                role,
                content,
                vec,
            )
        return int(row["id"])

    async def get_recent_messages(self, session_id: str, limit: int = 12) -> list[dict[str, str]]:
        """Return chronological recent messages for working-memory prompt assembly."""
        pool = self._require_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT role, content
                FROM messages
                WHERE session_id = $1
                ORDER BY id DESC
                LIMIT $2
                """,
                uuid.UUID(session_id),
                limit,
            )
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    async def upsert_temporal_fact(
        self,
        category: str,
        subject: str,
        fact_text: str,
        confidence: float = 0.92,
    ) -> dict[str, Any]:
        """Insert a new active temporal fact and supersede contradicting/matching prior active facts."""
        pool = self._require_pool()
        vec = await self._embedder.embed(f"{subject}: {fact_text}")
        new_id = uuid.uuid4()

        async with pool.acquire() as conn:
            async with conn.transaction():
                prior_rows = await conn.fetch(
                    """
                    SELECT id, subject, fact_text,
                           1 - (embedding <=> $1) AS sim
                    FROM temporal_facts
                    WHERE valid_until IS NULL
                      AND category = $2
                      AND (
                        lower(subject) = lower($3)
                        OR (1 - (embedding <=> $1)) > 0.88
                      )
                    """,
                    vec,
                    category,
                    subject.strip(),
                )

                await conn.execute(
                    """
                    INSERT INTO temporal_facts (id, category, subject, fact_text, embedding, confidence)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    """,
                    new_id,
                    category,
                    subject.strip(),
                    fact_text.strip(),
                    vec,
                    float(confidence),
                )

                superseded_ids = [r["id"] for r in prior_rows]
                if superseded_ids:
                    await conn.execute(
                        """
                        UPDATE temporal_facts
                        SET valid_until = NOW(),
                            superseded_by = $1
                        WHERE id = ANY($2::uuid[])
                        """,
                        new_id,
                        superseded_ids,
                    )

        return {
            "id": str(new_id),
            "category": category,
            "subject": subject.strip(),
            "fact_text": fact_text.strip(),
            "superseded_ids": [str(x) for x in superseded_ids],
        }

    async def recall_context(
        self,
        query: str,
        top_facts: int = 5,
        top_episodes: int = 3,
        include_history: bool = False,
        exclude_session_id: str | None = None,
        precomputed_vec: list[float] | None = None,
    ) -> MemoryContext:
        """Retrieve semantically relevant active temporal facts and episodic past turns."""
        pool = self._require_pool()
        vec = precomputed_vec if precomputed_vec is not None else await self._embedder.embed(query)
        active_filter = "" if include_history else "WHERE valid_until IS NULL"

        async with pool.acquire() as conn:
            fact_rows = await conn.fetch(
                f"""
                SELECT id, category, subject, fact_text, confidence,
                       valid_from, valid_until, superseded_by,
                       1 - (embedding <=> $1) AS sim
                FROM temporal_facts
                {active_filter}
                ORDER BY embedding <=> $1
                LIMIT $2
                """,
                vec,
                top_facts,
            )

            if exclude_session_id:
                ep_rows = await conn.fetch(
                    """
                    SELECT session_id, role, content, created_at,
                           1 - (embedding <=> $1) AS sim
                    FROM messages
                    WHERE embedding IS NOT NULL
                      AND session_id <> $2
                    ORDER BY embedding <=> $1
                    LIMIT $3
                    """,
                    vec,
                    uuid.UUID(exclude_session_id),
                    top_episodes,
                )
            else:
                ep_rows = await conn.fetch(
                    """
                    SELECT session_id, role, content, created_at,
                           1 - (embedding <=> $1) AS sim
                    FROM messages
                    WHERE embedding IS NOT NULL
                    ORDER BY embedding <=> $1
                    LIMIT $2
                    """,
                    vec,
                    top_episodes,
                )

        facts = [
            TemporalFactRecord(
                id=str(r["id"]),
                category=r["category"],
                subject=r["subject"],
                fact_text=r["fact_text"],
                confidence=float(r["confidence"]),
                valid_from=r["valid_from"],
                valid_until=r["valid_until"],
                superseded_by=str(r["superseded_by"]) if r["superseded_by"] else None,
                similarity=float(r["sim"]),
            )
            for r in fact_rows
        ]
        episodes = [
            {
                "session_id": str(r["session_id"]),
                "role": r["role"],
                "content": r["content"],
                "created_at": r["created_at"].astimezone(timezone.utc).isoformat(),
                "similarity": round(float(r["sim"]), 4),
            }
            for r in ep_rows
            if float(r["sim"]) >= 0.35
        ]
        return MemoryContext(facts=facts, episodes=episodes)

    async def log_audit(
        self,
        session_id: str | None,
        tool_name: str,
        security_tier: int,
        arguments: dict[str, Any],
        decision: str,
        detail: str = "",
    ) -> None:
        """Append immutable audit trail record for every tool evaluation."""
        pool = self._require_pool()
        sid = uuid.UUID(session_id) if session_id else None
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO audit_trail (session_id, tool_name, security_tier, arguments, decision, detail)
                VALUES ($1, $2, $3, $4::jsonb, $5, $6)
                """,
                sid,
                tool_name,
                int(security_tier),
                json.dumps(arguments, ensure_ascii=False),
                decision,
                detail[:1000],
            )

    async def search_knowledge_cache(
        self,
        query: str,
        min_similarity: float = 0.86,
        limit: int = 2,
        precomputed_vec: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Lookup unexpired distilled knowledge hits matching semantic query."""
        pool = self._require_pool()
        vec = precomputed_vec if precomputed_vec is not None else await self._embedder.embed(query)
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, topic, query_text, summary_tr, sources, source_engine, hit_count,
                       1 - (embedding <=> $1) AS sim
                FROM knowledge_cache
                WHERE (expires_at IS NULL OR expires_at > NOW())
                  AND (1 - (embedding <=> $1)) >= $2
                ORDER BY embedding <=> $1
                LIMIT $3
                """,
                vec,
                float(min_similarity),
                limit,
            )
            hit_ids = [r["id"] for r in rows]
            if hit_ids:
                await conn.execute(
                    "UPDATE knowledge_cache SET hit_count = hit_count + 1 WHERE id = ANY($1::uuid[])",
                    hit_ids,
                )

        results: list[dict[str, Any]] = []
        for r in rows:
            raw_sources = r["sources"]
            if isinstance(raw_sources, str):
                try:
                    raw_sources = json.loads(raw_sources)
                except Exception:
                    raw_sources = []
            results.append(
                {
                    "id": str(r["id"]),
                    "topic": r["topic"],
                    "query_text": r["query_text"],
                    "summary_tr": r["summary_tr"],
                    "sources": raw_sources or [],
                    "source_engine": r["source_engine"],
                    "hit_count": int(r["hit_count"]),
                    "similarity": round(float(r["sim"]), 4),
                }
            )
        return results

    async def save_knowledge_cache(
        self,
        topic: str,
        query_text: str,
        summary_tr: str,
        sources: list[Any] | None = None,
        source_engine: str = "gemini-cli",
        ttl_days: int | None = 7,
        precomputed_vec: list[float] | None = None,
    ) -> str:
        """Persist a verified external research summary into pgvector knowledge_cache."""
        pool = self._require_pool()
        vec = precomputed_vec if precomputed_vec is not None else await self._embedder.embed(f"{topic}: {query_text}")
        row_id = uuid.uuid4()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO knowledge_cache (id, topic, query_text, summary_tr, sources, source_engine, embedding, expires_at)
                VALUES (
                    $1, $2, $3, $4, $5::jsonb, $6, $7,
                    CASE WHEN $8::int > 0 THEN NOW() + make_interval(days => $8::int) ELSE NULL END
                )
                """,
                row_id,
                topic[:240],
                query_text[:1000],
                summary_tr[:8000],
                json.dumps(sources or [], ensure_ascii=False),
                source_engine,
                vec,
                int(ttl_days or 0),
            )
        return str(row_id)

    async def recall_playbooks(
        self,
        query: str,
        min_similarity: float = 0.84,
        limit: int = 2,
        precomputed_vec: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve successful procedural tool patterns for similar past tasks."""
        pool = self._require_pool()
        vec = precomputed_vec if precomputed_vec is not None else await self._embedder.embed(query)
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT intent_pattern, tool_chain, notes_tr, success_count,
                       1 - (embedding <=> $1) AS sim
                FROM procedural_playbooks
                WHERE success_count > fail_count
                  AND (1 - (embedding <=> $1)) >= $2
                ORDER BY embedding <=> $1, success_count DESC
                LIMIT $3
                """,
                vec,
                float(min_similarity),
                limit,
            )
        out: list[dict[str, Any]] = []
        for r in rows:
            chain = r["tool_chain"]
            if isinstance(chain, str):
                try:
                    chain = json.loads(chain)
                except Exception:
                    chain = []
            out.append(
                {
                    "intent_pattern": r["intent_pattern"],
                    "tool_chain": chain,
                    "notes_tr": r["notes_tr"],
                    "success_count": int(r["success_count"]),
                    "similarity": round(float(r["sim"]), 4),
                }
            )
        return out

    async def record_playbook(
        self,
        intent_pattern: str,
        tool_chain: list[dict[str, Any]],
        notes_tr: str = "",
        success: bool = True,
        precomputed_vec: list[float] | None = None,
    ) -> None:
        """Record or reinforce a reusable multi-step tool chain playbook."""
        if not tool_chain:
            return
        pool = self._require_pool()
        vec = precomputed_vec if precomputed_vec is not None else await self._embedder.embed(intent_pattern)
        async with pool.acquire() as conn:
            existing = await conn.fetchrow(
                """
                SELECT id
                FROM procedural_playbooks
                WHERE (1 - (embedding <=> $1)) >= 0.90
                ORDER BY embedding <=> $1
                LIMIT 1
                """,
                vec,
            )
            if existing:
                col = "success_count" if success else "fail_count"
                await conn.execute(
                    f"""
                    UPDATE procedural_playbooks
                    SET {col} = {col} + 1,
                        tool_chain = $2::jsonb,
                        notes_tr = CASE WHEN length($3) > 0 THEN $3 ELSE notes_tr END,
                        last_used_at = NOW()
                    WHERE id = $1
                    """,
                    existing["id"],
                    json.dumps(tool_chain, ensure_ascii=False),
                    notes_tr[:1000],
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO procedural_playbooks (intent_pattern, tool_chain, notes_tr, embedding, success_count, fail_count)
                    VALUES ($1, $2::jsonb, $3, $4, $5, $6)
                    """,
                    intent_pattern[:500],
                    json.dumps(tool_chain, ensure_ascii=False),
                    notes_tr[:1000],
                    vec,
                    1 if success else 0,
                    0 if success else 1,
                )

    async def log_friction(
        self,
        trigger_prompt: str,
        failure_type: str,
        diagnostic_context: dict[str, Any],
    ) -> None:
        """Record cognitive/tool friction for future Phase 6 Growth Mode."""
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO friction_logs (trigger_prompt, failure_type, diagnostic_context)
                VALUES ($1, $2, $3::jsonb)
                """,
                trigger_prompt[:2000],
                failure_type,
                json.dumps(diagnostic_context, ensure_ascii=False),
            )
