"""Tool registry and execution context passed to JARVIS tools."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from brain.api.protocol import SynapseEventType
from brain.config import BrainSettings
from brain.memory.hippocampus import Hippocampus
from brain.security.bwrap_sandbox import BwrapSandbox


@dataclass(slots=True)
class ToolContext:
    """Runtime dependencies injected into tool handlers."""

    settings: BrainSettings
    hippocampus: Hippocampus | None
    sandbox: BwrapSandbox
    session_id: str
    turn_id: str
    emit: Callable[[SynapseEventType, dict[str, Any]], Awaitable[None]]


ToolHandler = Callable[[dict[str, Any], ToolContext], Awaitable[dict[str, Any]]]


@dataclass(slots=True)
class ToolDefinition:
    """MCP-compatible schema + async handler."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: ToolHandler

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """Maintains all registered JARVIS capabilities and emits filtered OpenAI tool schemas."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def openai_schemas(self, names: list[str] | None = None) -> list[dict[str, Any]]:
        if names is None:
            return [t.to_openai_tool() for t in self._tools.values()]
        return [self._tools[n].to_openai_tool() for n in names if n in self._tools]
