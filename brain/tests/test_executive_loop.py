"""Tests for CortexRouter, ReAct self-correction, speech chunking, and Tier 1/2 Gatekeeper pause/resume."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from brain.api.protocol import ApprovalResolutionPayload, SynapseEnvelope, SynapseEventType
from brain.config import BrainSettings
from brain.core.cortex_router import CortexRouter
from brain.core.executive_loop import ExecutiveLoop
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyEngine
from brain.tools.fs_git_ops import WORKSPACE_FS_GIT_TOOL
from brain.tools.hardware_ops import HARDWARE_TOOL
from brain.tools.registry import ToolRegistry


def _sse_tool_call(name: str, args: dict[str, Any]) -> bytes:
    chunk1 = {
        "choices": [
            {
                "delta": {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ]
                }
            }
        ]
    }
    chunk2 = {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}
    return f"data: {json.dumps(chunk1)}\n\ndata: {json.dumps(chunk2)}\n\ndata: [DONE]\n\n".encode()


def _sse_text(text: str) -> bytes:
    chunk1 = {"choices": [{"delta": {"content": text}}]}
    chunk2 = {
        "choices": [{"delta": {}, "finish_reason": "stop"}],
        "timings": {"predicted_per_second": 18.4, "prompt_per_second": 110.2},
    }
    return f"data: {json.dumps(chunk1)}\n\ndata: {json.dumps(chunk2)}\n\ndata: [DONE]\n\n".encode()


def test_cortex_router_three_gears() -> None:
    router = CortexRouter()
    g1 = router.route("Merhaba Jarvis, bugun nasilsin?")
    assert g1.gear == 1

    g2 = router.route("Internetten Linux bubblewrap nedir arastir ve ozetle.")
    assert g2.gear == 2
    assert "search_web_local" in g2.tool_names

    g3 = router.route("Antigravity ile projenin tum modullerini refactor et.")
    assert g3.gear == 3
    assert "escalate_to_antigravity" in g3.tool_names


@pytest.mark.asyncio
async def test_executive_loop_react_self_correction_and_approval_pause(tmp_path: Path) -> None:
    good_file = tmp_path / "gercek.txt"
    good_file.write_text("42 derece ve saglikli", encoding="utf-8")
    target_write = tmp_path / "yeni_not.txt"

    scripted_responses = [
        # Step 1: Model guesses wrong path -> tool error -> self-correct
        _sse_tool_call("workspace_fs_git", {"action": "read_file", "path": str(tmp_path / "yok.txt")}),
        # Step 2: Model recovers and reads good_file
        _sse_tool_call("workspace_fs_git", {"action": "read_file", "path": str(good_file)}),
        # Step 3: Model requests Tier 1 write_file
        _sse_tool_call("workspace_fs_git", {"action": "write_file", "path": str(target_write), "content": "onayli icerik\n"}),
        # Step 4: Final Turkish sentence chunks
        _sse_text("Dosya kontrol edildi. Yeni not guvenli sekilde yazildi!"),
    ]
    call_idx = {"i": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        idx = min(call_idx["i"], len(scripted_responses) - 1)
        call_idx["i"] += 1
        return httpx.Response(200, content=scripted_responses[idx])

    mock_client = httpx.AsyncClient(base_url="http://mock-llm/v1", transport=httpx.MockTransport(handler))
    settings = BrainSettings(
        runtime_dir=tmp_path,
        workspace_dir=tmp_path,
        allowed_write_roots=(str(tmp_path), "/tmp/jarvis-runtime"),
    )
    reg = ToolRegistry()
    reg.register(HARDWARE_TOOL)
    reg.register(WORKSPACE_FS_GIT_TOOL)
    policy = PolicyEngine(hmac_secret=b"z" * 32, allowed_write_roots=settings.allowed_write_roots)
    sandbox = BwrapSandbox(runtime_dir=tmp_path)
    loop = ExecutiveLoop(settings=settings, registry=reg, policy=policy, sandbox=sandbox, llm_client=mock_client)

    events: list[SynapseEnvelope] = []

    async def emit(env: SynapseEnvelope) -> None:
        events.append(env)
        if env.event_type == SynapseEventType.APPROVAL_REQUIRED:
            # Resolve Tier 1 diff approval asynchronously as client would
            aid = env.payload["approval_id"]
            assert env.payload["tier"] == 1
            assert "+onayli icerik" in (env.payload.get("diff_preview") or "")
            asyncio.get_running_loop().call_soon(
                loop.resolve_approval,
                ApprovalResolutionPayload(approval_id=aid, approved=True),
            )

    out = await loop.run_turn(f"Dosyayi oku ve {target_write} dosyasini olustur", emit=emit)
    await mock_client.aclose()

    assert out.gear == 2
    assert len(out.tool_history) == 3
    assert "yok" in json.dumps(out.tool_history[0]["result"]) or "error" in out.tool_history[0]["result"]
    assert "42 derece" in out.tool_history[1]["result"]["content"]
    assert target_write.read_text(encoding="utf-8") == "onayli icerik\n"

    speech_chunks = [e.payload["text"] for e in events if e.event_type == SynapseEventType.SPEECH_CHUNK]
    assert len(speech_chunks) >= 2
    assert any("Dosya kontrol edildi." in c for c in speech_chunks)


def test_static_system_prompt_is_cache_stable() -> None:
    from brain.core.persona import build_static_system_prompt

    p1 = build_static_system_prompt()
    p2 = build_static_system_prompt()
    assert p1 == p2
    assert "°C" not in p1
    assert "Tarih" not in p1
    assert "Saat" not in p1
    assert "YENIDEN cagir" in p1
