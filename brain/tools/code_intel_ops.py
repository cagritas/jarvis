"""Tier 0 read-only CodeIntel tool: AST RepoMap, symbol slicing, and fast code search."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from brain.company.code_intel import build_repo_map, read_symbol, search_code
from brain.tools.registry import ToolContext, ToolDefinition


async def _handle_code_intel(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    action = str(args.get("action", "repo_map")).strip().lower()
    raw_repo = str(args.get("repo_path", "")).strip()
    repo_root = Path(raw_repo).expanduser().resolve() if raw_repo else ctx.settings.workspace_dir.resolve()
    if not repo_root.exists() or not repo_root.is_dir():
        return {"error": f"Depo klasoru bulunamadi: {repo_root}"}

    if action == "repo_map":
        max_tokens = max(400, min(6000, int(args.get("max_tokens", 2000))))
        focus = str(args.get("query", "")).strip() or None
        rm = build_repo_map(repo_root, max_tokens=max_tokens, focus_query=focus)
        return {
            "repo_root": rm.repo_root,
            "total_files": rm.total_files,
            "included_files": rm.included_files,
            "estimated_tokens": rm.estimated_tokens,
            "repo_map": rm.rendered_map,
        }

    if action == "read_symbol":
        rel_path = str(args.get("path", "")).strip()
        sym = str(args.get("symbol", "")).strip()
        if not rel_path or not sym:
            return {"error": "read_symbol icin 'path' ve 'symbol' alanlari zorunludur."}
        return read_symbol(repo_root, rel_path=rel_path, symbol_name=sym)

    if action == "search_code":
        pattern = str(args.get("pattern", "")).strip()
        if not pattern:
            return {"error": "search_code icin 'pattern' alani zorunludur."}
        max_hits = max(1, min(100, int(args.get("max_hits", 30))))
        hits = search_code(repo_root, pattern=pattern, max_hits=max_hits)
        return {"repo_root": str(repo_root), "pattern": pattern, "count": len(hits), "hits": hits}

    return {"error": f"Desteklenmeyen code_intel action: {action}"}


CODE_INTEL_TOOL = ToolDefinition(
    name="code_intel",
    description=(
        "Kod tabani uzerinde Seviye 0 salt-okunur AST analizi yapar: "
        "'repo_map' butceli sinif/fonksiyon haritasi cikarir, 'read_symbol' yalnizca ilgili "
        "sembolun satirlarini okur, 'search_code' hizli regex kod aramasi yapar."
    ),
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["repo_map", "read_symbol", "search_code"],
            },
            "repo_path": {"type": "string", "description": "Hedef git deposu kok dizini."},
            "query": {"type": "string", "description": "repo_map odak anahtar kelimesi."},
            "max_tokens": {"type": "integer", "description": "repo_map maksimum token butcesi."},
            "path": {"type": "string", "description": "read_symbol icin goreceli dosya yolu."},
            "symbol": {"type": "string", "description": "Sinif veya fonksiyon adi (ornek: CortexRouter.route)."},
            "pattern": {"type": "string", "description": "search_code icin regex/metin kalibi."},
            "max_hits": {"type": "integer", "description": "search_code maksimum sonuc sayisi."},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    handler=_handle_code_intel,
)
