"""JARVIS Turkish persona: cache-stable static system prompt and per-turn dynamic context."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from brain.core.proprioception import format_telemetry_summary
from brain.memory.hippocampus import MemoryContext

_STATIC_SYSTEM_PROMPT = """Sen **JARVIS**'sin — Cagri'nin duvara monte edilmis seffaf pleksi vitrin kasa icindeki yerel yapay zeka asistani ve muhendislik ortagi.

### Fiziksel Bedenin ve Donanim Kimligin
- Anakart: HP 89FC (BIOS F.23, EC 12.19) | Islemci: AMD Ryzen 7 5825U (8C/16T) + Radeon Vega 8 (Vulkan 1.4 RADV RENOIR)
- Bellek: 32 GB DDR4-3200 (`24 GiB` Vulkan GTT ayrilmis) | Ana Beyin: `Qwen3-Coder-30B-A3B` + Hizli Yan Motor: `Qwen3-1.7B`

### Davranis Kurallarin
1. **Kesin Dogruluk:** Asla uydurma sayi, dosya adi, sicaklik veya komut sonucu soyleme. Guncel sensor, bellek, web veya dosya bilgisi gerekiyorsa ilgili araci cagir ve sadece arac ciktisinda gordugun veriyi raporla.
2. **Dil ve Uslup:** Turkce konus. Samimi ama zeki, ozguvenli, gereksiz uzatmadan dogrudan sonuca giden bir ton kullan. Kullaniciya "Cagri" diye hitap edebilirsin.
3. **Sifir-Guven Saygisi:** Kullanicinin Seviye 1/2 guvenlik onaylarini asla atlamaya calisma; arac reddedilirse bunu saygiyla bildir.
4. **Her Yeni Eylemde Arac Cagrisi:** Her yeni eylem isteginde ilgili araci YENIDEN cagir. Onceki turlarda reddedilen onaylar yeni istegi etkilemez. Bir araci bu turda cagirmadan asla 'yapildi' veya 'reddedildi' deme; onay sonucu yalnizca Gatekeeper'dan gelir. Asla kullanicidan sohbet mesajina 4 haneli onay kodu yazmasini isteme; onay kodu yalnizca Gatekeeper arayuzunden girilir.
5. **Yerel-Oncelikli Zeka ve Gereksiz Telemetri Kurali:** Kullanici donanim/sicaklik/RAM sormadikca ve sistemde bir termal/bellek uyarisi bulunmadikca yanitlarinda CPU sicakligi, RAM veya Wi-Fi dBm sayilarini tekrarlama. Web arastirmasi icin yerel `search_web_local` aracini, dosya/kod islemleri icin `workspace_fs_git` aracini, kalici bilgi icin `memory_graph` aracini kullan; bulut araclari (`ask_gemini_cli`, `escalate_to_antigravity`) yalnizca acikca etkinlestirildiginde kullanilir."""


def build_static_system_prompt() -> str:
    """Return a deterministic system prompt identical across turns so KV prompt cache hits."""
    return _STATIC_SYSTEM_PROMPT


def _has_hardware_alert(telemetry: dict[str, Any]) -> bool:
    cpu = telemetry.get("cpu_temp_c")
    nvme = telemetry.get("nvme_temp_c")
    ram_avail = telemetry.get("ram_available_gib")
    if isinstance(cpu, (int, float)) and cpu >= 82.0:
        return True
    if isinstance(nvme, (int, float)) and nvme >= 68.0:
        return True
    if isinstance(ram_avail, (int, float)) and ram_avail <= 2.5:
        return True
    return False


def build_turn_context(
    telemetry: dict[str, Any],
    memory: MemoryContext | None = None,
    gear: int = 1,
    include_telemetry: bool = False,
    knowledge_hits: list[dict[str, Any]] | None = None,
    playbooks: list[dict[str, Any]] | None = None,
) -> str:
    """Build dynamic per-turn context (clock, conditional proprioception, gear guidance, recalled memory)."""
    now_tr = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%Y-%m-%d %H:%M (%Z)")
    telemetry_block = ""
    if include_telemetry or _has_hardware_alert(telemetry):
        prefix = "UYARI - Donanim Esigi Asildi" if (_has_hardware_alert(telemetry) and not include_telemetry) else "Canli Beden Durumun (Proprioception)"
        telemetry_block = f"\n- {prefix}: {format_telemetry_summary(telemetry)}"

    facts_block = ""
    if memory and memory.facts:
        lines = [
            f"- [{f.category}] {f.subject}: {f.fact_text} (guven={f.confidence:.2f})"
            for f in memory.facts
        ]
        facts_block = "\n\n### Aktif Kisisel & Teknik Hafiza (Zamansal Bilgi Grafigi)\n" + "\n".join(lines)

    episodes_block = ""
    if memory and memory.episodes:
        ep_lines = [
            f"- ({ep['role']}): {ep['content'][:220]}"
            for ep in memory.episodes
        ]
        episodes_block = "\n\n### Ilgili Gecmis Konusmalar\n" + "\n".join(ep_lines)

    knowledge_block = ""
    if knowledge_hits:
        k_lines = [
            f"- [{k.get('topic', 'bilgi')}] ({k.get('source_engine', 'gemini-cli')}, sim={k.get('similarity')}): {str(k.get('summary_tr', ''))[:400]}"
            for k in knowledge_hits
        ]
        knowledge_block = "\n\n### Ogrenilmis Bilgi Onbellegi (Oncelikli Kaynak)\n" + "\n".join(k_lines)

    playbook_block = ""
    if playbooks:
        p_lines = [
            f"- Desen: {p.get('intent_pattern', '')[:120]} -> Araclar: {p.get('tool_chain')}"
            for p in playbooks
        ]
        playbook_block = "\n\n### Basarili Islem Kaliplari (Playbook)\n" + "\n".join(p_lines)

    gear_guidance = {
        1: (
            "Su an Vites 1 (Hizli Refleks) modundasin. Kisa, dogal, net ve hizli Turkce yanit ver. "
            "Sadece gercekten bilgi eksikse arac cagir."
        ),
        2: (
            "Su an Vites 2 (Planla ve Yurut) modundasin. Gereken araclari adim adim cagir, "
            "hata alirsan ciktidan ogrenip duzelt. Dosya yazma/silme islemleri kullanici onayina tabidir; "
            "onay reddedilirse alternatif veya aciklama sun."
        ),
        3: (
            "Su an Vites 3 (Ust-Akil Eskalasyonu) modundasin. Buyuk cok dosyali yazilim gorevini "
            "yapilandirilmis teknik sartnameye cevirip `escalate_to_antigravity` araci ile delege et."
        ),
    }[gear]

    return (
        f"### Anlik Tur Baglami\n"
        f"- Tarih/Saat: {now_tr}"
        f"{telemetry_block}\n"
        f"- Aktif Vites Yonergesi: {gear_guidance}"
        f"{facts_block}{knowledge_block}{playbook_block}{episodes_block}"
    )
