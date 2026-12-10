"""Tier 0 local SearXNG web research & HTML page reader tool."""

from __future__ import annotations

import io
from typing import Any

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from brain.tools.registry import ToolContext, ToolDefinition


def _extract_clean_text(html: str, limit: int = 4500) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "header", "footer", "nav"]):
        tag.decompose()
    lines = [ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip()]
    joined = "\n".join(lines)
    return joined[:limit]


def _extract_pdf_text(raw_bytes: bytes, limit: int = 4500, max_pages: int = 10) -> tuple[int, str]:
    reader = PdfReader(io.BytesIO(raw_bytes))
    chunks: list[str] = []
    pages_read = 0
    for page in reader.pages[:max_pages]:
        pages_read += 1
        txt = (page.extract_text() or "").strip()
        if txt:
            chunks.append(txt)
        if sum(len(c) for c in chunks) >= limit:
            break
    return pages_read, "\n\n".join(chunks)[:limit]


def _is_skipped_binary_ctype(ctype: str) -> bool:
    return any(
        ctype.startswith(prefix)
        for prefix in ("image/", "video/", "audio/", "application/zip", "application/octet-stream", "application/x-")
    )


async def _handle_web_research(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    action = str(args.get("action", "search")).strip().lower()
    base = ctx.settings.searxng_url.rstrip("/")

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        if action == "fetch_page":
            url = str(args.get("url", "")).strip()
            if not url.startswith(("http://", "https://")):
                return {"error": "Gecerli bir http/https URL verilmelidir."}
            resp = await client.get(url, headers={"User-Agent": "JarvisLocalResearch/3.0"})
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower().split(";", 1)[0].strip()
            head_bytes = resp.content[:5]

            if "application/pdf" in ctype or head_bytes == b"%PDF-":
                try:
                    pages_read, pdf_text = _extract_pdf_text(resp.content[:12_000_000])
                except Exception as exc:
                    return {
                        "url": str(resp.url),
                        "status_code": resp.status_code,
                        "content_type": "application/pdf",
                        "error": f"PDF metni cikarilamadi (sifreli/bozuk olabilir): {exc}",
                    }
                return {
                    "url": str(resp.url),
                    "status_code": resp.status_code,
                    "content_type": "application/pdf",
                    "pages_extracted": pages_read,
                    "text_excerpt": pdf_text,
                }

            if _is_skipped_binary_ctype(ctype):
                return {
                    "url": str(resp.url),
                    "status_code": resp.status_code,
                    "skipped_binary": True,
                    "content_type": ctype,
                    "hint": "Ikili (binary) dosya atlandi; lutfen HTML veya PDF kaynagi secin.",
                }

            return {
                "url": str(resp.url),
                "status_code": resp.status_code,
                "content_type": ctype or "text/html",
                "text_excerpt": _extract_clean_text(resp.text),
            }

        query = str(args.get("query", "")).strip()
        if not query:
            return {"error": "Arama sorgusu (query) bos olamaz."}
        max_results = min(max(int(args.get("max_results", 5)), 1), 8)
        resp = await client.get(
            f"{base}/search",
            params={"q": query, "format": "json"},
        )
        resp.raise_for_status()
        data = resp.json()
        results = [
            {
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": r.get("content", ""),
                "engine": r.get("engine", ""),
            }
            for r in data.get("results", [])[:max_results]
        ]
        return {"query": query, "result_count": len(results), "results": results}


WEB_RESEARCH_TOOL = ToolDefinition(
    name="search_web_local",
    description=(
        "Yerel SearXNG motoru ile internette arama yapar (action='search') veya verilen URL'deki "
        "web sayfasinin temiz metnini okur (action='fetch_page')."
    ),
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["search", "fetch_page"],
                "description": "Arama veya sayfa icerigi cekme.",
            },
            "query": {
                "type": "string",
                "description": "action='search' icin arama sorgusu.",
            },
            "url": {
                "type": "string",
                "description": "action='fetch_page' icin okunacak URL.",
            },
            "max_results": {
                "type": "integer",
                "description": "En fazla kac sonuc donecegi (1-8, varsayilan 5).",
            },
        },
        "additionalProperties": False,
    },
    handler=_handle_web_research,
)
