"""Tier 0 Temporal Knowledge Graph memory tool (remember / recall)."""

from __future__ import annotations

from typing import Any

from brain.tools.registry import ToolContext, ToolDefinition


async def _handle_memory_graph(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    if ctx.hippocampus is None:
        return {"error": "Hippocampus veritabani baglantisi aktif degil."}

    action = str(args.get("action", "recall")).strip().lower()
    if action == "remember":
        category = str(args.get("category", "preference")).strip().lower()
        if category not in {"preference", "project", "hardware", "person", "rule"}:
            category = "preference"
        subject = str(args.get("subject", "")).strip()
        fact_text = str(args.get("fact_text", "")).strip()
        if not subject or not fact_text:
            return {"error": "subject ve fact_text alanlari zorunludur."}
        confidence = float(args.get("confidence", 0.92))
        return await ctx.hippocampus.upsert_temporal_fact(
            category=category,
            subject=subject,
            fact_text=fact_text,
            confidence=confidence,
        )

    if action == "recall":
        query = str(args.get("query", "")).strip()
        if not query:
            return {"error": "recall icin query zorunludur."}
        include_history = bool(args.get("include_history", False))
        mem = await ctx.hippocampus.recall_context(query=query, top_facts=6, top_episodes=3, include_history=include_history)
        return {
            "facts": [
                {
                    "id": f.id,
                    "category": f.category,
                    "subject": f.subject,
                    "fact_text": f.fact_text,
                    "active": f.valid_until is None,
                    "superseded_by": f.superseded_by,
                    "similarity": round(f.similarity, 4),
                }
                for f in mem.facts
            ],
            "episodes": mem.episodes,
        }

    return {"error": f"Bilinmeyen memory_graph action: {action}"}


MEMORY_GRAPH_TOOL = ToolDefinition(
    name="memory_graph",
    description=(
        "Cagri'nin tercihlerini, proje kararlarini ve donanim gerceklerini zamansal bilgi grafigine "
        "kaydeder (action='remember' — eski celisen bilgiyi otomatik gunceller/superseded yapar) veya "
        "gecmis bilgileri arar (action='recall')."
    ),
    parameters={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["remember", "recall"]},
            "category": {
                "type": "string",
                "enum": ["preference", "project", "hardware", "person", "rule"],
            },
            "subject": {"type": "string", "description": "Konu basligi (orn: 'kahve tercihi')."},
            "fact_text": {"type": "string", "description": "Guncel bilgi cumlesi."},
            "query": {"type": "string", "description": "recall icin arama cumlesi."},
            "include_history": {"type": "boolean", "description": "Eskiden gecerli kayitlari da getir."},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    handler=_handle_memory_graph,
)
