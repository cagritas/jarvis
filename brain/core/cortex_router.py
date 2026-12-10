"""CortexRouter: Three-gear cognitive routing (Vites 1 Reflex / Vites 2 Plan-ReAct / Vites 3 Antigravity)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_EXPLICIT_ANTIGRAVITY_RE = re.compile(r"\bantigravity\b|ust[-\s]?akil|üst[-\s]?akıl", re.IGNORECASE)
_EXPLICIT_GEMINI_RE = re.compile(r"\b(gemini|antigravity)\b", re.IGNORECASE)

_GEAR3_PATTERNS = (
    re.compile(r"\bantigravity\b", re.IGNORECASE),
    re.compile(r"\brefactor(ing)?\b", re.IGNORECASE),
    re.compile(r"cok\s+dosyali|çok\s+dosyalı", re.IGNORECASE),
    re.compile(r"bastan\s+sona\s+yaz|baştan\s+sona\s+yaz", re.IGNORECASE),
    re.compile(r"mimariyi\s+degistir|mimariyi\s+değiştir", re.IGNORECASE),
    re.compile(r"eskalasyon|ust[-\s]?akil|üst[-\s]?akıl", re.IGNORECASE),
)

_GEAR2_PATTERNS = (
    re.compile(r"\b(ara[sş]t[ıi]r|incele|kar[sş][ıi]la[sş]t[ıi]r|özetle|ozetle|nedir|kimdir|nas[ıi]l\s+yap[ıi]l[ıi]r)\b", re.IGNORECASE),
    re.compile(r"\b(internetten|web'?ten|google|gemini|searxng|url|site|haber|g[üu]ncel|fiyat|dok[üu]man)\b", re.IGNORECASE),
    re.compile(r"\b(dosya|klasör|klasor|dizin|satir|satır|kod|git|commit|diff)\b", re.IGNORECASE),
    re.compile(r"\b(olu[sş]tur|yaz|kaydet|düzenle|duzenle|sil|kaldır|kaldir|çalıştır|calistir)\b", re.IGNORECASE),
    re.compile(r"\b(servisler|disk|süreçler|surecler|process|teşhis|teshis|hata)\b", re.IGNORECASE),
    re.compile(r"/(tmp|opt|home|etc|var)/"),
)

_CHAT_MEMORY_PATTERNS = (
    re.compile(r"\b(hat[ıi]rla|tercih|unutma|karar[ıi]m|severim|sevmem|de[ğg]i[sş]ti)\b", re.IGNORECASE),
)

_TELEMETRY_PATTERNS = (
    re.compile(r"\b(s[ıi]cakl[ıi]k|derece|cpu|nvme|ram|bellek|vram|gtt|fan|rpm|wifi|wi-fi|donan[ıi]m|durum|enerji|watt|uptime|servisler|s[üu]re[cç]ler)\b", re.IGNORECASE),
)

_TRIVIAL_CHAT_RE = re.compile(
    r"^(selam+|merhaba+|hey+|naber|nas[ıi]ls[ıi]n|g[üu]nayd[ıi]n|iyi\s+(ak[sş]amlar|geceler)|te[sş]ekk[üu]r(ler)?|sa[ğg]ol|tamam|ok|olur|evet|hay[ıi]r|eyvallah)[!?.]*$",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    """Selected cognitive gear and scoped tool names for the turn."""

    gear: int
    reason: str
    tool_names: list[str]
    needs_telemetry: bool = False
    skip_memory_embed: bool = False
    use_fast_model: bool = False


class CortexRouter:
    """Deterministic cognitive gear router tuned for <1ms routing overhead."""

    def route(
        self,
        user_message: str,
        allow_antigravity: bool = True,
        ai_mode: str = "local_only",
    ) -> RoutingDecision:
        text = user_message.strip()
        needs_telemetry = any(p.search(text) for p in _TELEMETRY_PATTERNS)
        explicit_ag = bool(_EXPLICIT_ANTIGRAVITY_RE.search(text))
        explicit_gemini = bool(_EXPLICIT_GEMINI_RE.search(text))
        is_hybrid = str(ai_mode).strip().lower() == "hybrid"

        if allow_antigravity and any(p.search(text) for p in _GEAR3_PATTERNS):
            if is_hybrid or explicit_ag:
                return RoutingDecision(
                    gear=3,
                    reason="Agir cok dosyali muhendislik / Antigravity eskalasyonu tespit edildi.",
                    tool_names=["escalate_to_antigravity", "workspace_fs_git", "memory_graph"],
                    needs_telemetry=needs_telemetry,
                    skip_memory_embed=False,
                    use_fast_model=False,
                )
            return RoutingDecision(
                gear=2,
                reason="Yerel cok dosyali muhendislik / mimari planlama (100% local_only).",
                tool_names=["inspect_own_hardware", "search_web_local", "code_intel", "workspace_fs_git", "memory_graph"],
                needs_telemetry=needs_telemetry,
                skip_memory_embed=False,
                use_fast_model=False,
            )

        if any(p.search(text) for p in _GEAR2_PATTERNS):
            gear2_tools = ["inspect_own_hardware", "search_web_local", "code_intel", "workspace_fs_git", "memory_graph"]
            if is_hybrid or explicit_gemini:
                gear2_tools.insert(1, "ask_gemini_cli")
            return RoutingDecision(
                gear=2,
                reason="Arastirma, dosya/sistem islemi veya cok adimli planlama tespit edildi.",
                tool_names=gear2_tools,
                needs_telemetry=needs_telemetry,
                skip_memory_embed=False,
                use_fast_model=False,
            )

        if any(p.search(text) for p in _CHAT_MEMORY_PATTERNS):
            return RoutingDecision(
                gear=1,
                reason="Hizli refleks ve zamansal hafiza guncelleme/hatirlama.",
                tool_names=["inspect_own_hardware", "memory_graph"],
                needs_telemetry=needs_telemetry,
                skip_memory_embed=False,
                use_fast_model=False,
            )

        is_trivial = bool(_TRIVIAL_CHAT_RE.match(text)) and not needs_telemetry
        g1_tools = ["inspect_own_hardware", "memory_graph"]
        if is_hybrid or explicit_gemini:
            g1_tools.insert(1, "ask_gemini_cli")
        return RoutingDecision(
            gear=1,
            reason="Hizli refleks sohbet.",
            tool_names=g1_tools if not is_trivial else [],
            needs_telemetry=needs_telemetry,
            skip_memory_embed=is_trivial,
            use_fast_model=is_trivial,
        )
