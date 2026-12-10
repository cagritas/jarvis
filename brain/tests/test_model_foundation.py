"""Unit tests for Phase 5 local-first model foundation, fast sidecar fallback, and reasoning cleanup."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

import httpx
import pytest

from brain.api.protocol import SynapseEnvelope, SynapseEventType
from brain.config import BrainSettings
from brain.core.cortex_router import CortexRouter
from brain.core.executive_loop import ExecutiveLoop
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyEngine
from brain.tools.fs_git_ops import WORKSPACE_FS_GIT_TOOL
from brain.tools.gemini_research import GEMINI_CLI_TOOL
from brain.tools.memory_ops import MEMORY_GRAPH_TOOL
from brain.tools.registry import ToolRegistry
from brain.tools.web_research import WEB_RESEARCH_TOOL


def test_local_only_router_excludes_cloud_unless_explicit() -> None:
    router = CortexRouter()

    # Heavy refactoring defaults to Gear 2 local tools when ai_mode="local_only"
    local_refactor = router.route("Projeyi tamamen refactor et ve duzelt", ai_mode="local_only")
    assert local_refactor.gear == 2
    assert "escalate_to_antigravity" not in local_refactor.tool_names
    assert "ask_gemini_cli" not in local_refactor.tool_names
    assert "workspace_fs_git" in local_refactor.tool_names

    # Explicit research without "gemini" stays 100% local via search_web_local
    local_search = router.route("Linux cgroups nasil calisir arastir", ai_mode="local_only")
    assert local_search.gear == 2
    assert "search_web_local" in local_search.tool_names
    assert "ask_gemini_cli" not in local_search.tool_names

    # Explicit user mention overrides local_only for that turn
    explicit_gemini = router.route("Gemini ile en son kernel notlarini arastir", ai_mode="local_only")
    assert "ask_gemini_cli" in explicit_gemini.tool_names

    explicit_ag = router.route("Antigravity ile tum repoyu refactor et", ai_mode="local_only")
    assert explicit_ag.gear == 3
    assert "escalate_to_antigravity" in explicit_ag.tool_names

    # Trivial greeting uses fast sidecar model
    hi = router.route("selam", ai_mode="local_only")
    assert hi.gear == 1
    assert hi.use_fast_model is True
    assert hi.tool_names == []


@pytest.mark.asyncio
async def test_fast_model_routing_and_primary_fallback(tmp_path: Path) -> None:
    primary_calls: list[dict[str, Any]] = []
    fast_calls: list[dict[str, Any]] = []
    fail_fast = {"flag": False}

    async def primary_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        primary_calls.append(body)
        sse = (
            'data: {"choices":[{"delta":{"reasoning_content":"Analiz..."}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"<think>gizli</think>Ana model yaniti."}}],"timings":{"predicted_per_second":11.2}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"))

    async def fast_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        fast_calls.append(body)
        if fail_fast["flag"]:
            return httpx.Response(503, json={"error": "down"})
        if not body.get("stream", True):
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"root_cause_tr":"test hatasi"}'}}]},
            )
        sse = (
            'data: {"choices":[{"delta":{"content":"Hizli yanit!"}}],"timings":{"predicted_per_second":18.4}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode("utf-8"))

    reg = ToolRegistry()
    reg.register(WEB_RESEARCH_TOOL)
    reg.register(WORKSPACE_FS_GIT_TOOL)
    reg.register(MEMORY_GRAPH_TOOL)
    reg.register(GEMINI_CLI_TOOL)

    loop = ExecutiveLoop(
        settings=BrainSettings(runtime_dir=tmp_path, ai_mode="local_only", enable_fast_llm=True),
        registry=reg,
        policy=PolicyEngine(hmac_secret=b"a" * 32),
        sandbox=BwrapSandbox(runtime_dir=tmp_path),
        llm_client=httpx.AsyncClient(base_url="http://primary/v1", transport=httpx.MockTransport(primary_handler)),
        fast_llm_client=httpx.AsyncClient(base_url="http://fast/v1", transport=httpx.MockTransport(fast_handler)),
    )

    events: list[SynapseEnvelope] = []

    async def emit(env: SynapseEnvelope) -> None:
        events.append(env)

    # 1. Trivial greeting hits fast sidecar with zero tools
    out1 = await loop.run_turn("selam", emit=emit)
    assert out1.response_text == "Hizli yanit!"
    assert len(fast_calls) == 1
    assert "tools" not in fast_calls[0]
    assert len(primary_calls) == 0

    # 2. Fast compress_text_fast helper works
    compressed = await loop.compress_text_fast("log ozetle")
    assert "root_cause_tr" in compressed

    # 3. If fast sidecar fails, trivial greeting seamlessly falls back to primary LLM (with <think> stripped)
    fail_fast["flag"] = True
    out2 = await loop.run_turn("merhaba", emit=emit)
    assert out2.response_text == "Ana model yaniti."
    assert "<think>" not in out2.response_text
    assert any(e.event_type == SynapseEventType.THOUGHT_STEP and "Derin analiz" in str(e.payload.get("text")) for e in events)
    await loop.close()


def test_semantic_version_sync() -> None:
    import brain

    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    assert brain.__version__ == pyproject["project"]["version"]

    repo_root = Path(__file__).resolve().parents[2]
    version_file = repo_root / "VERSION"
    changelog_file = repo_root / "CHANGELOG.md"
    if version_file.exists() and changelog_file.exists():
        assert version_file.read_text(encoding="utf-8").strip() == brain.__version__
        assert f"## [{brain.__version__}]" in changelog_file.read_text(encoding="utf-8")
