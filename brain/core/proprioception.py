"""Live hardware proprioception: reads CPU/NVMe thermals, fan RPM, GTT VRAM, RAM, and Wi-Fi."""

from __future__ import annotations

import asyncio
import glob
import time
from pathlib import Path
from typing import Any

_TELEMETRY_CACHE_LOCK: asyncio.Lock | None = None
_TELEMETRY_CACHE: tuple[float, dict[str, Any]] | None = None


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _read_hwmon_metrics() -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "cpu_temp_c": None,
        "nvme_temp_c": None,
        "igpu_temp_c": None,
        "igpu_power_w": None,
        "fan1_rpm": None,
    }
    for hw_dir_str in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        hw_dir = Path(hw_dir_str)
        name = _read_text(hw_dir / "name") or ""

        if name == "k10temp":
            raw = _read_text(hw_dir / "temp1_input")
            if raw and raw.lstrip("-").isdigit():
                metrics["cpu_temp_c"] = round(int(raw) / 1000.0, 1)

        elif name == "nvme":
            raw = _read_text(hw_dir / "temp1_input")
            if raw and raw.lstrip("-").isdigit():
                metrics["nvme_temp_c"] = round(int(raw) / 1000.0, 1)

        elif name == "amdgpu":
            raw_t = _read_text(hw_dir / "temp1_input")
            if raw_t and raw_t.lstrip("-").isdigit():
                metrics["igpu_temp_c"] = round(int(raw_t) / 1000.0, 1)
            raw_p = _read_text(hw_dir / "power1_average") or _read_text(hw_dir / "power1_input")
            if raw_p and raw_p.isdigit():
                metrics["igpu_power_w"] = round(int(raw_p) / 1_000_000.0, 2)

        elif name == "hp":
            raw_f = _read_text(hw_dir / "fan1_input")
            if raw_f and raw_f.isdigit():
                metrics["fan1_rpm"] = int(raw_f)

    return metrics


def _read_memory_info() -> dict[str, Any]:
    info: dict[str, int] = {}
    raw = _read_text(Path("/proc/meminfo")) or ""
    for line in raw.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        num = v.strip().split()[0]
        if num.isdigit():
            info[k] = int(num)

    total_kb = info.get("MemTotal", 0)
    avail_kb = info.get("MemAvailable", 0)
    swap_total = info.get("SwapTotal", 0)
    swap_free = info.get("SwapFree", 0)

    return {
        "ram_total_gib": round(total_kb / 1024 / 1024, 2),
        "ram_available_gib": round(avail_kb / 1024 / 1024, 2),
        "ram_used_gib": round(max(0, total_kb - avail_kb) / 1024 / 1024, 2),
        "swap_used_mib": round(max(0, swap_total - swap_free) / 1024, 1),
    }


def _read_gtt_vram() -> dict[str, Any]:
    for card_str in sorted(glob.glob("/sys/class/drm/card*/device")):
        card = Path(card_str)
        gtt_total = _read_text(card / "mem_info_gtt_total")
        gtt_used = _read_text(card / "mem_info_gtt_used")
        vram_total = _read_text(card / "mem_info_vram_total")
        if gtt_total and gtt_used and gtt_total.isdigit() and gtt_used.isdigit():
            return {
                "gtt_total_gib": round(int(gtt_total) / (1024**3), 2),
                "gtt_used_gib": round(int(gtt_used) / (1024**3), 2),
                "vram_carveout_mib": round(int(vram_total) / (1024**2), 1) if (vram_total and vram_total.isdigit()) else None,
            }
    return {"gtt_total_gib": None, "gtt_used_gib": None, "vram_carveout_mib": None}


def _read_wifi_and_uptime() -> dict[str, Any]:
    uptime_s = None
    up_raw = _read_text(Path("/proc/uptime"))
    if up_raw:
        try:
            uptime_s = int(float(up_raw.split()[0]))
        except ValueError:
            pass

    signal_dbm = None
    rx_mbps = None
    wireless_raw = _read_text(Path("/proc/net/wireless"))
    if wireless_raw:
        for line in wireless_raw.splitlines()[2:]:
            stripped = line.strip()
            if not stripped or ":" not in stripped:
                continue
            _, rest = stripped.split(":", 1)
            cols = rest.split()
            if len(cols) >= 3:
                try:
                    level = int(float(cols[2].rstrip(".")))
                    signal_dbm = f"{level} dBm"
                    break
                except ValueError:
                    pass

    return {
        "uptime_seconds": uptime_s,
        "wifi_signal": signal_dbm,
        "wifi_rx_bitrate": rx_mbps,
    }


def collect_telemetry_sync() -> dict[str, Any]:
    """Collect real-time hardware telemetry snapshot from Linux sysfs/procfs."""
    snap: dict[str, Any] = {}
    snap.update(_read_hwmon_metrics())
    snap.update(_read_memory_info())
    snap.update(_read_gtt_vram())
    snap.update(_read_wifi_and_uptime())
    return snap


async def collect_telemetry() -> dict[str, Any]:
    """Async wrapper around real-time Linux hardware telemetry snapshot."""
    return await asyncio.to_thread(collect_telemetry_sync)


async def get_cached_telemetry(max_age_s: float = 5.0) -> dict[str, Any]:
    """Return cached telemetry snapshot within max_age_s to avoid redundant procfs scans per turn."""
    global _TELEMETRY_CACHE_LOCK, _TELEMETRY_CACHE
    now = time.monotonic()
    if _TELEMETRY_CACHE is not None and (now - _TELEMETRY_CACHE[0]) < max_age_s:
        return dict(_TELEMETRY_CACHE[1])

    if _TELEMETRY_CACHE_LOCK is None:
        _TELEMETRY_CACHE_LOCK = asyncio.Lock()

    async with _TELEMETRY_CACHE_LOCK:
        now = time.monotonic()
        if _TELEMETRY_CACHE is not None and (now - _TELEMETRY_CACHE[0]) < max_age_s:
            return dict(_TELEMETRY_CACHE[1])
        snap = await collect_telemetry()
        _TELEMETRY_CACHE = (time.monotonic(), snap)
        return dict(snap)


def format_telemetry_summary(snap: dict[str, Any]) -> str:
    """Compact human-readable telemetry line injected into Jarvis working context."""
    wifi_str = str(snap.get("wifi_signal"))
    if snap.get("wifi_rx_bitrate"):
        wifi_str = f"{wifi_str} ({snap.get('wifi_rx_bitrate')})"
    return (
        f"CPU: {snap.get('cpu_temp_c')}°C | NVMe: {snap.get('nvme_temp_c')}°C | "
        f"Fan: {snap.get('fan1_rpm')} RPM | PPT: {snap.get('igpu_power_w')} W | "
        f"RAM: {snap.get('ram_used_gib')}/{snap.get('ram_total_gib')} GiB "
        f"(Bos: {snap.get('ram_available_gib')} GiB, Swap: {snap.get('swap_used_mib')} MiB) | "
        f"Vulkan GTT: {snap.get('gtt_used_gib')}/{snap.get('gtt_total_gib')} GiB | "
        f"Wi-Fi: {wifi_str}"
    )
