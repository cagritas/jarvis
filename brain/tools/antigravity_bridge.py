"""Tier 1 approved Vites 3 bridge to official google-antigravity Python SDK."""

from __future__ import annotations

import asyncio
from typing import Any

from brain.api.protocol import SynapseEventType
from brain.tools.registry import ToolContext, ToolDefinition


async def _handle_antigravity_escalation(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    task_spec = str(args.get("task_spec", args.get("prompt", ""))).strip()
    if not task_spec:
        return {"error": "Eskalasyon icin task_spec zorunludur."}

    try:
        from google.antigravity import Agent, CapabilitiesConfig, LocalAgentConfig
    except ImportError as exc:
        return {"error": f"google-antigravity SDK kurulu degil: {exc}"}

    workspace = str(args.get("workspace", str(ctx.settings.workspace_dir)))
    config = LocalAgentConfig(
        system_instructions=(
            "Sen JARVIS'in Vites 3 ust-akil muhendislik ajanisin. "
            f"Calisma alani: {workspace}. Gorevi guvenli ve testli sekilde tamamla."
        ),
        capabilities=CapabilitiesConfig(),
    )

    thoughts: list[str] = []
    tool_events: list[dict[str, Any]] = []
    chunks: list[str] = []

    try:
        async with Agent(config) as agent:
            response = await agent.chat(task_spec)

            async def _pump_thoughts() -> None:
                thoughts_stream = getattr(response, "thoughts", None)
                if thoughts_stream is None:
                    return
                async for thought in thoughts_stream:
                    t_str = str(thought)
                    thoughts.append(t_str)
                    await ctx.emit(SynapseEventType.THOUGHT_STEP, {"source": "antigravity", "text": t_str})

            async def _pump_tools() -> None:
                calls_stream = getattr(response, "tool_calls", None)
                if calls_stream is None:
                    return
                async for call in calls_stream:
                    c_info = {"name": getattr(call, "name", str(call)), "args": getattr(call, "args", {})}
                    tool_events.append(c_info)
                    await ctx.emit(SynapseEventType.TOOL_STARTED, {"source": "antigravity", **c_info})

            async def _pump_tokens() -> None:
                async for token in response:
                    chunks.append(str(token))

            await asyncio.gather(_pump_thoughts(), _pump_tools(), _pump_tokens())
    except Exception as exc:
        return {
            "status": "antigravity_error",
            "error": str(exc),
            "hint": "Antigravity CLI oturum acilmamis veya bulut kotasi/kimlik dogrulamasi eksik olabilir.",
        }

    return {
        "status": "completed",
        "thoughts_count": len(thoughts),
        "tool_calls": tool_events,
        "output": "".join(chunks),
    }


ANTIGRAVITY_TOOL = ToolDefinition(
    name="escalate_to_antigravity",
    description=(
        "Cok dosyali buyuk yazilim gelistirme veya agir refactoring gorevlerini kullanici onayiyla (Seviye 1) "
        "resmi google-antigravity SDK ajanina devreder."
    ),
    parameters={
        "type": "object",
        "properties": {
            "task_spec": {"type": "string", "description": "Yapilacak yazilim gorevinin ayrintili teknik sartnamesi."},
            "workspace": {"type": "string", "description": "Calisma dizini."},
        },
        "required": ["task_spec"],
        "additionalProperties": False,
    },
    handler=_handle_antigravity_escalation,
)
