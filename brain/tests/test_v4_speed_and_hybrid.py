"""Brain v4.0 unit tests: KV-cache prefix stability, security blocks, TOKEN_DELTA, Gemini CLI, and self-learning."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from brain.api.protocol import SecurityTier, SynapseEnvelope, SynapseEventType
from brain.config import BrainSettings
from brain.core.cortex_router import CortexRouter
from brain.core.executive_loop import ExecutiveLoop
from brain.core.persona import build_turn_context
from brain.memory.hippocampus import MemoryContext
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyBlockedError, PolicyEngine
from brain.tools.antigravity_bridge import _handle_antigravity_escalation
from brain.tools.gemini_research import _handle_ask_gemini_cli
from brain.tools.registry import ToolContext, ToolRegistry


class _FakeHippocampus:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []
        self.knowledge_saved: list[dict[str, Any]] = []
        self.knowledge_hits: list[dict[str, Any]] = []
        self.playbooks_recorded: list[dict[str, Any]] = []
        self.embed_calls = 0

        class _Embedder:
            def __init__(self, outer: _FakeHippocampus) -> None:
                self._outer = outer

            async def embed(self, text: str) -> list[float]:
                self._outer.embed_calls += 1
                return [0.01] * 1024

        self._embedder = _Embedder(self)

    async def ensure_session(self, session_id: str | None = None, channel: str = "cli") -> str:
        return session_id or "00000000-0000-0000-0000-000000000001"

    async def get_recent_messages(self, session_id: str, limit: int = 8) -> list[dict[str, str]]:
        return [{"role": r, "content": c} for sid, r, c in self.messages if sid == session_id][-limit:]

    async def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        embed_text: bool = True,
        precomputed_vec: list[float] | None = None,
    ) -> int:
        self.messages.append((session_id, role, content))
        return len(self.messages)

    async def recall_context(
        self,
        query: str,
        top_facts: int = 5,
        top_episodes: int = 3,
        include_history: bool = False,
        exclude_session_id: str | None = None,
        precomputed_vec: list[float] | None = None,
    ) -> MemoryContext:
        return MemoryContext()

    async def search_knowledge_cache(
        self,
        query: str,
        min_similarity: float = 0.86,
        limit: int = 2,
        precomputed_vec: list[float] | None = None,
    ) -> list[dict[str, Any]]:
        return list(self.knowledge_hits[:limit])

    async def save_knowledge_cache(self, **kwargs: Any) -> str:
        self.knowledge_saved.append(kwargs)
        return "00000000-0000-0000-0000-000000000099"

    async def recall_playbooks(self, **kwargs: Any) -> list[dict[str, Any]]:
        return []

    async def record_playbook(self, **kwargs: Any) -> None:
        self.playbooks_recorded.append(kwargs)

    async def log_audit(self, *args: Any, **kwargs: Any) -> None:
        return None

    async def log_friction(self, *args: Any, **kwargs: Any) -> None:
        return None


def _make_sse_client(recorded_requests: list[list[dict[str, Any]]]) -> httpx.AsyncClient:
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        recorded_requests.append(body["messages"])
        sse_lines = [
            'data: {"choices":[{"delta":{"content":"Merhaba "}}]}\n\n',
            'data: {"choices":[{"delta":{"content":"Cagri!"}}],"timings":{"predicted_per_second":18.5,"cache_n":900,"prompt_n":24}}\n\n',
            "data: [DONE]\n\n",
        ]
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content="".join(sse_lines).encode("utf-8"),
        )

    return httpx.AsyncClient(
        base_url="http://127.0.0.1:9999/v1",
        transport=httpx.MockTransport(handler),
    )


def test_tier0_blocks_sensitive_files_and_allows_gemini_cli() -> None:
    policy = PolicyEngine(hmac_secret=b"0" * 32)
    tier, action = policy.classify("ask_gemini_cli", {"query": "Python 3.13 yenilikleri"})
    assert tier == SecurityTier.TIER0_READONLY
    assert action == "query"

    for secret_path in (
        "/home/cagri/.ssh/id_ed25519",
        "/opt/jarvis/.hmac_secret",
        "/opt/jarvis/.env",
        "/home/cagri/.gemini/oauth_creds.json",
        "/home/cagri/.gemini/gemini-credentials.json",
        "/etc/shadow",
        "/tmp/jarvis-runtime/server.key",
    ):
        with pytest.raises(PolicyBlockedError):
            policy.classify("workspace_fs_git", {"action": "read_file", "path": secret_path})

    with pytest.raises(PolicyBlockedError):
        policy.classify("workspace_fs_git", {"action": "run_readonly_cmd", "command": "cat /home/cagri/.ssh/id_rsa"})


def test_persona_hides_telemetry_on_casual_chat() -> None:
    snap = {
        "cpu_temp_c": 48.0,
        "nvme_temp_c": 38.0,
        "fan1_rpm": 1200,
        "igpu_power_w": 5.0,
        "ram_used_gib": 14.0,
        "ram_total_gib": 30.7,
        "ram_available_gib": 16.0,
        "swap_used_mib": 0.0,
        "gtt_used_gib": 14.0,
        "gtt_total_gib": 24.0,
        "wifi_signal": "-52 dBm",
    }
    casual_ctx = build_turn_context(telemetry=snap, gear=1, include_telemetry=False)
    assert "48.0°C" not in casual_ctx
    assert "Wi-Fi" not in casual_ctx

    hw_ctx = build_turn_context(telemetry=snap, gear=1, include_telemetry=True)
    assert "48.0°C" in hw_ctx


def test_router_flags_trivial_and_telemetry_queries() -> None:
    router = CortexRouter()
    selam = router.route("selam")
    assert selam.gear == 1
    assert selam.skip_memory_embed is True
    assert selam.needs_telemetry is False

    sicaklik = router.route("cpu sıcaklığı kaç derece")
    assert sicaklik.gear == 1
    assert sicaklik.needs_telemetry is True
    assert sicaklik.skip_memory_embed is False

    research = router.route("Gemini ile bugun teknolojik gelismeleri arastir")
    assert research.gear == 2
    assert "ask_gemini_cli" in research.tool_names


@pytest.mark.asyncio
async def test_executive_loop_preserves_kv_prefix_and_streams_token_delta(tmp_path: Path) -> None:
    recorded_msgs: list[list[dict[str, Any]]] = []
    client = _make_sse_client(recorded_msgs)
    hippo = _FakeHippocampus()
    settings = BrainSettings(hmac_secret_path=tmp_path / ".hmac", runtime_dir=tmp_path / "rt")
    loop = ExecutiveLoop(
        settings=settings,
        registry=ToolRegistry(),
        policy=PolicyEngine(hmac_secret=b"1" * 32),
        sandbox=BwrapSandbox(runtime_dir=tmp_path / "rt"),
        hippocampus=hippo,
        router=CortexRouter(),
        llm_client=client,
    )

    events: list[SynapseEnvelope] = []

    async def emit(env: SynapseEnvelope) -> None:
        events.append(env)

    await loop.run_turn("selam", emit=emit, session_id="00000000-0000-0000-0000-000000000001")
    await loop.run_turn("Python asyncio nedir acikla?", emit=emit, session_id="00000000-0000-0000-0000-000000000001")

    token_deltas = [e.payload["text"] for e in events if e.event_type == SynapseEventType.TOKEN_DELTA]
    assert "Merhaba " in token_deltas
    assert "Cagri!" in token_deltas

    # Turn 2 must preserve byte-for-byte identical system + Turn 1 user/assistant prefix for KV cache hit!
    assert len(recorded_msgs) == 2
    assert recorded_msgs[1][0] == recorded_msgs[0][0]
    assert recorded_msgs[1][1] == recorded_msgs[0][1]
    assert recorded_msgs[1][2] == {"role": "assistant", "content": "Merhaba Cagri!"}
    await loop.close()


@pytest.mark.asyncio
async def test_gemini_cli_tool_cache_hit_and_login_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hippo = _FakeHippocampus()
    hippo.knowledge_hits = [
        {
            "topic": "Qwen3",
            "summary_tr": "Qwen3-30B-A3B 3.3B aktif parametre kullanir.",
            "sources": ["https://qwenlm.github.io"],
            "source_engine": "gemini-cli",
            "similarity": 0.93,
            "hit_count": 2,
        }
    ]
    settings = BrainSettings(gemini_ro_workdir=tmp_path / "ro")

    async def noop_emit(*args: Any, **kwargs: Any) -> None:
        return None

    ctx = ToolContext(
        settings=settings,
        hippocampus=hippo,  # type: ignore[arg-type]
        sandbox=BwrapSandbox(runtime_dir=tmp_path / "rt"),
        session_id="s1",
        turn_id="t1",
        emit=noop_emit,
    )

    cached = await _handle_ask_gemini_cli({"query": "Qwen3 aktif parametre sayisi nedir?"}, ctx)
    assert cached["status"] == "cache_hit"
    assert "3.3B" in cached["summary_tr"]

    # Force refresh -> simulate login_needed exit code 1
    hippo.knowledge_hits = []

    class _FakeProc:
        returncode = 1

        async def communicate(self) -> tuple[bytes, bytes]:
            return b"", b"Please authenticate with Google OAuth credentials first."

    monkeypatch.setattr("shutil.which", lambda _: "/usr/bin/gemini")

    async def fake_exec(*args: Any, **kwargs: Any) -> _FakeProc:
        return _FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    res = await _handle_ask_gemini_cli({"query": "En yeni Vulkan surumu", "force_refresh": True}, ctx)
    assert res["status"] == "login_needed"
    assert res["fallback"] == "search_web_local"
    assert "jarvis-gemini-login" in res["action_for_user"]


@pytest.mark.asyncio
async def test_antigravity_bridge_concurrent_streams(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    import types

    class _FakeResponse:
        def __init__(self) -> None:
            self.thoughts = self._gen(["Analiz yapiliyor"])
            self.tool_calls = self._gen([types.SimpleNamespace(name="edit_file", args={"path": "a.py"})])

        async def _gen(self, items: list[Any]):
            for item in items:
                await asyncio.sleep(0)
                yield item

        def __aiter__(self):
            return self._gen(["Tamam", "landi."])

    class _FakeAgent:
        def __init__(self, cfg: Any) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def chat(self, task: str) -> _FakeResponse:
            return _FakeResponse()

    fake_google = types.ModuleType("google")
    fake_ag = types.ModuleType("google.antigravity")
    fake_ag.Agent = _FakeAgent  # type: ignore[attr-defined]
    fake_ag.LocalAgentConfig = lambda **kw: kw  # type: ignore[attr-defined]
    fake_ag.CapabilitiesConfig = lambda **kw: kw  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.antigravity", fake_ag)

    emitted: list[SynapseEventType] = []

    async def capture(ev: SynapseEventType, payload: dict[str, Any]) -> None:
        emitted.append(ev)

    ctx = ToolContext(
        settings=BrainSettings(workspace_dir=tmp_path),
        hippocampus=None,
        sandbox=BwrapSandbox(runtime_dir=tmp_path / "rt"),
        session_id="s1",
        turn_id="t1",
        emit=capture,
    )
    out = await _handle_antigravity_escalation({"task_spec": "Refactor test"}, ctx)
    assert out["status"] == "completed"
    assert out["output"] == "Tamamlandi."
    assert out["thoughts_count"] == 1
    assert len(out["tool_calls"]) == 1
    assert SynapseEventType.THOUGHT_STEP in emitted
    assert SynapseEventType.TOOL_STARTED in emitted
