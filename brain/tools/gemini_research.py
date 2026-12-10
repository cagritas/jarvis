"""Tier 0 Gemini CLI OAuth research tool (zero coding/writes, backed by Hippocampus knowledge_cache)."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any

from brain.tools.registry import ToolContext, ToolDefinition

_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")


def _extract_gemini_text_and_sources(stdout_text: str) -> tuple[str, list[str]]:
    raw = stdout_text.strip()
    if not raw:
        return "", []

    text = raw
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            candidate = parsed.get("response") or parsed.get("text") or parsed.get("content")
            if isinstance(candidate, str) and candidate.strip():
                text = candidate.strip()
    except json.JSONDecodeError:
        pass

    urls = list(dict.fromkeys(_URL_RE.findall(text)))[:8]
    return text, urls


def _looks_like_auth_failure(text: str) -> bool:
    low = text.lower()
    return any(
        tok in low
        for tok in (
            "please authenticate",
            "oauth",
            "login",
            "unauthenticated",
            "credentials",
            "unauthorized",
            "401",
            "sign in",
        )
    )


async def _handle_ask_gemini_cli(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    topic = str(args.get("topic", query[:120])).strip() or query[:120]
    force_refresh = bool(args.get("force_refresh", False))

    if not query:
        return {"error": "Arastirma sorgusu (query) bos olamaz."}

    if ctx.hippocampus and not force_refresh:
        try:
            hits = await ctx.hippocampus.search_knowledge_cache(
                query=query,
                min_similarity=ctx.settings.knowledge_cache_sim_threshold,
                limit=1,
            )
            if hits:
                hit = hits[0]
                return {
                    "status": "cache_hit",
                    "source": hit.get("source_engine", "knowledge_cache"),
                    "topic": hit.get("topic"),
                    "summary_tr": hit.get("summary_tr"),
                    "sources": hit.get("sources", []),
                    "similarity": hit.get("similarity"),
                    "hit_count": hit.get("hit_count"),
                }
        except Exception:
            pass

    gemini_bin = shutil.which(ctx.settings.gemini_cli_bin) or shutil.which("agy")
    if not gemini_bin:
        local_agy = Path.home() / ".local" / "bin" / "agy"
        if local_agy.exists():
            gemini_bin = str(local_agy)
    if not gemini_bin:
        return {
            "status": "cli_missing",
            "fallback": "search_web_local",
            "error": "Antigravity CLI (`agy`) ikili dosyasi bulunamadi; search_web_local ile devam edebilirsin.",
        }

    ro_dir = ctx.settings.gemini_ro_workdir
    ro_dir.mkdir(parents=True, exist_ok=True)

    research_prompt = (
        "Kullanicinin sorusunu YALNIZCA guncel bilgi ve arastirma odakli yanitla. "
        "Kod degisikligi veya dosya yazma islemi yapma. "
        "Dogrudan, dogrulanabilir, ozet ve net Turkce yanit ver; mumkunse kaynak URL veya adlarini belirt.\n\n"
        f"Soru: {query}"
    )

    uid = os.getuid()
    runtime_bus = Path(f"/run/user/{uid}/bus")
    safe_env = {
        "HOME": os.environ.get("HOME", "/home/cagri"),
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin") + f":{Path.home() / '.local' / 'bin'}",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TERM": "dumb",
    }
    if runtime_bus.exists():
        safe_env["XDG_RUNTIME_DIR"] = f"/run/user/{uid}"
        safe_env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime_bus}"

    timeout_int = max(10, int(ctx.settings.gemini_cli_timeout_s))
    t0 = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_exec(
            gemini_bin,
            "-p",
            research_prompt,
            "--mode",
            "plan",
            "--output-format",
            "json",
            "--disable-slash-commands",
            "--print-timeout",
            f"{timeout_int}s",
            cwd=str(ro_dir),
            env=safe_env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(),
            timeout=ctx.settings.gemini_cli_timeout_s + 5.0,
        )
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        return {
            "status": "timeout",
            "fallback": "search_web_local",
            "error": f"Antigravity CLI ({timeout_int}s) icinde yanit vermedi; search_web_local kullanabilirsin.",
        }
    except Exception as exc:
        return {
            "status": "error",
            "fallback": "search_web_local",
            "error": str(exc),
        }

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    stdout_txt = stdout_b.decode("utf-8", errors="replace").strip()
    stderr_txt = stderr_b.decode("utf-8", errors="replace").strip()

    combined = f"{stderr_txt}\n{stdout_txt}".strip()
    if proc.returncode != 0:
        if any(tok in combined.lower() for tok in ("429", "resource_exhausted", "exceeded your current quota", "quota")):
            return {
                "status": "quota_exceeded",
                "fallback": "search_web_local",
                "error": "Antigravity CLI kota/hiz sinirina takildi; search_web_local ile devam et.",
                "detail": combined[:400],
            }
        if _looks_like_auth_failure(combined):
            return {
                "status": "login_needed",
                "fallback": "search_web_local",
                "error": "Antigravity CLI (`agy`) kisisel Google oturumu henuz acilmamis.",
                "action_for_user": "MacBook terminalinde `jarvis-gemini-login` komutunu calistirarak Google hesabinizla bir kez giris yapin.",
                "detail": combined[:400],
            }
        return {
            "status": "cli_error",
            "fallback": "search_web_local",
            "returncode": proc.returncode,
            "error": combined[:500] or "Antigravity CLI sifir disi cikis kodu verdi.",
        }

    if not stdout_txt and any(tok in stderr_txt.lower() for tok in ("429", "resource_exhausted", "exceeded your current quota")):
        return {
            "status": "quota_exceeded",
            "fallback": "search_web_local",
            "error": "Antigravity CLI kota/hiz sinirina takildi; search_web_local ile devam et.",
            "detail": stderr_txt[:400],
        }

    summary_tr, sources = _extract_gemini_text_and_sources(stdout_txt)
    if not summary_tr:
        return {
            "status": "empty_response",
            "fallback": "search_web_local",
            "error": "Antigravity CLI bos yanit dondurdu.",
        }

    if ctx.hippocampus and ctx.settings.enable_knowledge_distill:
        try:
            await ctx.hippocampus.save_knowledge_cache(
                topic=topic,
                query_text=query,
                summary_tr=summary_tr,
                sources=sources,
                source_engine="antigravity-cli",
                ttl_days=ctx.settings.knowledge_cache_ttl_days,
            )
        except Exception:
            pass

    return {
        "status": "ok",
        "source": "antigravity-cli",
        "topic": topic,
        "summary_tr": summary_tr,
        "sources": sources,
        "latency_ms": latency_ms,
    }


GEMINI_CLI_TOOL = ToolDefinition(
    name="ask_gemini_cli",
    description=(
        "Kisisel Google OAuth oturumuyla calisan ucretsiz Gemini CLI uzerinden guncel web bilgisi, "
        "dokumantasyon ve genel arastirma yapar; yaniti yerel pgvector bilgi onbellegine kaydeder. "
        "Kod yazma veya dosya duzenleme icin KULLANILMAZ."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Arastirilacak veya dogrulanacak soru / konu."},
            "topic": {"type": "string", "description": "Onbellek icin kisa baslik (opsiyonel)."},
            "force_refresh": {"type": "boolean", "description": "Onbellegi atlayip taze sorgu yap (varsayilan false)."},
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    handler=_handle_ask_gemini_cli,
)
