"""Tier 0 hardware, sensor, storage, and systemd service inspection tool."""

from __future__ import annotations

from typing import Any

from brain.core.proprioception import collect_telemetry
from brain.tools.registry import ToolContext, ToolDefinition


async def _handle_hardware(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    action = str(args.get("action", "summary")).strip().lower()
    telemetry = await collect_telemetry()

    if action == "services":
        res = await ctx.sandbox.run_readonly(
            ["systemctl", "is-active", "jarvis-llm", "jarvis-embed", "jarvis-brain", "docker", "zerotier-one"],
        )
        return {"telemetry": telemetry, "services_status": res.stdout.strip().splitlines()}

    if action == "disk":
        res = await ctx.sandbox.run_readonly(["df", "-h", "/", "/boot/efi", "/tmp/jarvis-runtime"])
        return {"telemetry": telemetry, "disk": res.stdout.strip()}

    if action == "processes":
        res = await ctx.sandbox.run_readonly(["ps", "-eo", "pid,comm,%cpu,%mem,rss", "--sort=-rss"])
        lines = res.stdout.strip().splitlines()[:12]
        return {"telemetry": telemetry, "top_processes": lines}

    return {"telemetry": telemetry}


HARDWARE_TOOL = ToolDefinition(
    name="inspect_own_hardware",
    description=(
        "JARVIS'in anlik CPU/NVMe sicakligini, fan RPM, Vulkan GTT VRAM kullanimi, RAM/Swap durumu, "
        "Wi-Fi sinyalini, disk dolulugunu veya systemd servis durumunu guvenli (Seviye 0) olarak okur."
    ),
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["summary", "services", "disk", "processes"],
                "description": "Okunacak donanim alt sistemi (varsayilan: summary).",
            }
        },
        "additionalProperties": False,
    },
    handler=_handle_hardware,
)
