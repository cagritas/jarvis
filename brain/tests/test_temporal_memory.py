"""Tests for Hippocampus PostgreSQL + pgvector + bge-m3 temporal superseding memory."""

from __future__ import annotations

import uuid
from pathlib import Path

import httpx
import pytest

from brain.config import get_settings
from brain.memory.embedder import LocalEmbedder
from brain.memory.hippocampus import Hippocampus


@pytest.mark.asyncio
async def test_temporal_fact_supersedes_and_recalls_active_only() -> None:
    cfg = get_settings()
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{cfg.embed_base_url.removesuffix('/v1')}/health")
            if r.status_code >= 400:
                pytest.skip("Local bge-m3 embed server is not running here")
    except Exception:
        pytest.skip("Local bge-m3 embed server unreachable")

    embedder = LocalEmbedder(base_url=cfg.embed_base_url, model_name=cfg.embed_model_name, expected_dim=cfg.embed_dim)
    hippo = Hippocampus(cfg.postgres_dsn, embedder)
    schema_path = Path(__file__).resolve().parent.parent / "memory" / "schema.sql"
    await hippo.connect(schema_path=schema_path)

    test_subject = f"pytest_kahve_{uuid.uuid4().hex[:8]}"
    created_ids: list[str] = []
    try:
        first = await hippo.upsert_temporal_fact(
            category="preference",
            subject=test_subject,
            fact_text="Orta sekerli Turk kahvesi icer.",
        )
        created_ids.append(first["id"])

        second = await hippo.upsert_temporal_fact(
            category="preference",
            subject=test_subject,
            fact_text="Artik yalnizca sekersiz sade filtre kahve tercih ediyor.",
        )
        created_ids.append(second["id"])
        assert first["id"] in second["superseded_ids"]

        # Default active recall should NOT return the superseded fact
        mem_active = await hippo.recall_context(query=f"{test_subject} kahve", top_facts=10, include_history=False)
        matching_active = [f for f in mem_active.facts if f.subject == test_subject]
        assert len(matching_active) == 1
        assert matching_active[0].id == second["id"]
        assert "sekersiz sade filtre kahve" in matching_active[0].fact_text

        # History recall should show the superseded link
        mem_hist = await hippo.recall_context(query=f"{test_subject} kahve", top_facts=10, include_history=True)
        matching_hist = {f.id: f for f in mem_hist.facts if f.subject == test_subject}
        assert matching_hist[first["id"]].valid_until is not None
        assert matching_hist[first["id"]].superseded_by == second["id"]
        assert matching_hist[second["id"]].valid_until is None
    finally:
        if hippo._pool is not None and created_ids:
            async with hippo._pool.acquire() as conn:
                await conn.execute("DELETE FROM temporal_facts WHERE subject = $1", test_subject)
        await hippo.close()
        await embedder.close()
