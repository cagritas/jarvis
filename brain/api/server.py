"""FastAPI + SynapseBus real-time WebSocket, Voice Engine (/ws/voice), & REST server for JARVIS Brain."""

from __future__ import annotations

import asyncio
import base64
import hmac
import ipaddress
import json
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from brain import __version__
from brain.api.protocol import (
    ApprovalResolutionPayload,
    ChatRequest,
    SynapseEnvelope,
    SynapseEventType,
)
from brain.company.orchestrator import CompanyOrchestrator
from brain.company.specs import CompanyMissionRequest, CompanyProjectRequest
from brain.config import BrainSettings, ensure_hmac_secret, ensure_hud_token, get_settings
from brain.core.cortex_router import CortexRouter
from brain.core.executive_loop import ExecutiveLoop
from brain.core.proprioception import get_cached_telemetry
from brain.memory.embedder import LocalEmbedder
from brain.memory.hippocampus import Hippocampus
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyEngine
from brain.tools.antigravity_bridge import ANTIGRAVITY_TOOL
from brain.tools.code_intel_ops import CODE_INTEL_TOOL
from brain.tools.fs_git_ops import WORKSPACE_FS_GIT_TOOL
from brain.tools.gemini_research import GEMINI_CLI_TOOL
from brain.tools.hardware_ops import HARDWARE_TOOL
from brain.tools.memory_ops import MEMORY_GRAPH_TOOL
from brain.tools.registry import ToolRegistry
from brain.tools.web_research import WEB_RESEARCH_TOOL


class VoiceEnrollRequest(BaseModel):
    """REST /v1/voice/enroll payload."""

    speaker_id: str = "cagri"
    samples_b64: list[str] = Field(min_length=1)
    replace: bool = False


class VoiceTTSRequest(BaseModel):
    """REST /v1/voice/tts payload."""

    text: str
    mode: str | None = None


class DeviceHeartbeatRequest(BaseModel):
    """REST /v1/devices/heartbeat payload from Android HUD / mobile clients."""

    device_id: str
    model: str = "unknown"
    battery_pct: int | None = None
    charging: bool | None = None
    temp_c: float | None = None
    has_ir: bool = False
    mode: str = "hud"


class HudEffectRequest(BaseModel):
    """REST /v1/hud/effect payload to trigger boot/shutdown/standby HUD animations."""

    phase: str = Field(pattern="^(boot|shutdown|standby|wake)$")
    message: str | None = None


def _is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    if host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host in {"localhost"}


def _is_allowed_lan_host(host: str | None, cidrs: tuple[str, ...]) -> bool:
    if _is_loopback_host(host):
        return True
    if not host:
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    for cidr in cidrs:
        try:
            if addr in ipaddress.ip_network(cidr, strict=False):
                return True
        except ValueError:
            continue
    return False


def _authorize_client(
    host: str | None,
    supplied_token: str | None,
    allowed_cidrs: tuple[str, ...],
    expected_token: str,
    require_token_on_lan: bool = True,
) -> tuple[bool, str]:
    if not _is_allowed_lan_host(host, allowed_cidrs):
        return False, f"Yetkisiz IP erisimi engellendi: {host}"
    if _is_loopback_host(host) or not require_token_on_lan:
        return True, "ok"
    token = (supplied_token or "").strip()
    if not token or not hmac.compare_digest(token, expected_token):
        return False, "Gecersiz veya eksik X-Jarvis-Token."
    return True, "ok"


class SynapseBus:
    """In-memory pub/sub hub pushing SynapseEnvelopes to active WebSocket clients and HUD mirrors."""

    def __init__(self) -> None:
        self._by_session: dict[str, set[WebSocket]] = defaultdict(set)
        self._hud_sockets: set[WebSocket] = set()
        self._all_sockets: set[WebSocket] = set()

    def connect(self, ws: WebSocket, session_id: str | None = None, hud_mirror: bool = False) -> None:
        self._all_sockets.add(ws)
        if hud_mirror:
            self._hud_sockets.add(ws)
        if session_id:
            self._by_session[session_id].add(ws)

    def bind_session(self, ws: WebSocket, session_id: str) -> None:
        self._by_session[session_id].add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._all_sockets.discard(ws)
        self._hud_sockets.discard(ws)
        for subs in self._by_session.values():
            subs.discard(ws)

    async def publish(self, env: SynapseEnvelope) -> None:
        raw = env.model_dump(mode="json")
        if env.event_type in {
            SynapseEventType.TELEMETRY_TICK,
            SynapseEventType.SYSTEM_LIFECYCLE,
            SynapseEventType.COMPANY_STAGE,
        }:
            targets = set(self._all_sockets)
        else:
            targets = set(self._by_session.get(env.session_id, ())) | set(self._hud_sockets)
        for ws in list(targets):
            try:
                await ws.send_json(raw)
            except Exception:
                self.disconnect(ws)


def build_default_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(HARDWARE_TOOL)
    reg.register(GEMINI_CLI_TOOL)
    reg.register(WEB_RESEARCH_TOOL)
    reg.register(WORKSPACE_FS_GIT_TOOL)
    reg.register(CODE_INTEL_TOOL)
    reg.register(MEMORY_GRAPH_TOOL)
    reg.register(ANTIGRAVITY_TOOL)
    return reg


class BrainRuntime:
    """Holds initialized Brain and Voice subsystems attached to FastAPI app.state."""

    def __init__(self, settings: BrainSettings) -> None:
        self.settings = settings
        self.hud_token = ensure_hud_token(settings.hud_token_path)
        self.device_states: dict[str, dict[str, Any]] = {}
        self.bus = SynapseBus()
        self.embedder = LocalEmbedder(
            base_url=settings.embed_base_url,
            model_name=settings.embed_model_name,
            expected_dim=settings.embed_dim,
        )
        self.hippocampus = Hippocampus(settings.postgres_dsn, self.embedder)
        secret = ensure_hmac_secret(settings.hmac_secret_path)
        self.policy = PolicyEngine(
            hmac_secret=secret,
            allowed_write_roots=settings.allowed_write_roots,
            tier1_timeout_s=settings.tier1_timeout_s,
            tier2_timeout_s=settings.tier2_timeout_s,
        )
        self.sandbox = BwrapSandbox(
            runtime_dir=settings.runtime_dir,
            default_timeout_s=settings.bwrap_timeout_s,
        )
        self.registry = build_default_registry()
        self.loop = ExecutiveLoop(
            settings=settings,
            registry=self.registry,
            policy=self.policy,
            sandbox=self.sandbox,
            hippocampus=self.hippocampus,
            router=CortexRouter(),
        )
        self.company = CompanyOrchestrator(
            settings=settings,
            policy=self.policy,
            sandbox=self.sandbox,
            hippocampus=self.hippocampus,
            emit=self.bus.publish,
        )
        self.voice: Any = None
        if settings.enable_voice:
            from brain.voice.session_controller import VoiceRuntime

            self.voice = VoiceRuntime(settings)
        self._telemetry_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        schema_path = Path(__file__).resolve().parent.parent / "memory" / "schema.sql"
        await self.hippocampus.connect(schema_path=schema_path)
        self._telemetry_task = asyncio.create_task(self._telemetry_loop())

    async def stop(self) -> None:
        if self.bus._all_sockets:
            try:
                await self.bus.publish(
                    SynapseEnvelope(
                        session_id="global",
                        event_type=SynapseEventType.SYSTEM_LIFECYCLE,
                        payload={
                            "phase": "shutdown",
                            "message": "JARVIS cekirdegi guvenli kapatiliyor...",
                        },
                    )
                )
                await asyncio.sleep(0.35)
            except Exception:
                pass
        if self._telemetry_task:
            self._telemetry_task.cancel()
            try:
                await self._telemetry_task
            except asyncio.CancelledError:
                pass
        await self.company.close()
        await self.loop.close()
        await self.hippocampus.close()
        await self.embedder.close()

    async def _telemetry_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(self.settings.telemetry_interval_s)
                if not self.bus._all_sockets:
                    continue
                snap = await get_cached_telemetry(self.settings.telemetry_interval_s)
                await self.bus.publish(
                    SynapseEnvelope(
                        session_id="global",
                        event_type=SynapseEventType.TELEMETRY_TICK,
                        payload=snap,
                    )
                )
            except asyncio.CancelledError:
                break
            except Exception:
                pass


def create_app(settings: BrainSettings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    runtime = BrainRuntime(cfg)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await runtime.start()
        try:
            yield
        finally:
            await runtime.stop()

    app = FastAPI(title=f"JARVIS Brain v{__version__}", version=__version__, lifespan=lifespan)
    app.state.runtime = runtime

    @app.middleware("http")
    async def _lan_zero_trust_guard(request: Request, call_next):
        client_host = request.client.host if request.client else None
        is_hud_asset = request.url.path == "/hud" or request.url.path.startswith("/hud/")
        supplied = request.headers.get("X-Jarvis-Token") or request.query_params.get("token")
        allowed, reason = _authorize_client(
            host=client_host,
            supplied_token=supplied,
            allowed_cidrs=cfg.allowed_lan_cidrs,
            expected_token=runtime.hud_token,
            require_token_on_lan=not is_hud_asset,
        )
        if not allowed:
            return JSONResponse(status_code=403, content={"detail": reason})
        return await call_next(request)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        telemetry = await get_cached_telemetry(cfg.telemetry_interval_s)
        deps: dict[str, str] = {"postgres": "unknown", "llm": "unknown", "embed": "unknown", "searxng": "unknown"}
        try:
            pool = runtime.hippocampus._require_pool()
            async with pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            deps["postgres"] = "ok"
        except Exception as exc:
            deps["postgres"] = f"err: {exc}"

        async with httpx.AsyncClient(timeout=2.5) as client:
            probes = [
                ("llm", f"{cfg.llm_base_url.removesuffix('/v1')}/health"),
                ("embed", f"{cfg.embed_base_url.removesuffix('/v1')}/health"),
                ("searxng", f"{cfg.searxng_url.rstrip('/')}/healthz"),
            ]
            if cfg.enable_fast_llm:
                probes.insert(1, ("fast_llm", f"{cfg.fast_llm_base_url.removesuffix('/v1')}/health"))
            for name, url in probes:
                try:
                    r = await client.get(url)
                    deps[name] = "ok" if r.status_code < 400 else f"http_{r.status_code}"
                except Exception as exc:
                    deps[name] = f"err: {type(exc).__name__}"

        return {
            "status": "ok",
            "version": __version__,
            "ai_mode": cfg.ai_mode,
            "models": {
                "primary": cfg.llm_model_name,
                "fast": cfg.fast_llm_model_name if cfg.enable_fast_llm else None,
                "embed": cfg.embed_model_name,
            },
            "dependencies": deps,
            "voice": runtime.voice.status() if runtime.voice is not None else {"enabled": False, "paused": True},
            "devices": runtime.device_states,
            "telemetry": telemetry,
        }

    @app.post("/v1/devices/heartbeat")
    async def device_heartbeat(req: DeviceHeartbeatRequest) -> dict[str, Any]:
        entry = {
            **req.model_dump(),
            "last_seen": datetime.now(UTC).isoformat(),
        }
        runtime.device_states[req.device_id] = entry
        return {"status": "ok", "device": entry}

    @app.post("/v1/hud/effect")
    async def trigger_hud_effect(req: HudEffectRequest) -> dict[str, Any]:
        env = SynapseEnvelope(
            session_id="global",
            event_type=SynapseEventType.SYSTEM_LIFECYCLE,
            payload={
                "phase": req.phase,
                "message": req.message or f"JARVIS {req.phase.upper()} sekansi tetiklendi.",
            },
        )
        await runtime.bus.publish(env)
        return {"status": "broadcast", "phase": req.phase}

    @app.post("/v1/chat")
    async def chat_endpoint(req: ChatRequest) -> dict[str, Any]:
        sid = await runtime.hippocampus.ensure_session(req.session_id, channel=req.channel)
        out = await runtime.loop.run_turn(
            user_message=req.message,
            emit=runtime.bus.publish,
            session_id=sid,
            channel=req.channel,
            allow_antigravity=req.allow_antigravity,
        )
        return {
            "session_id": out.session_id,
            "turn_id": out.turn_id,
            "gear": out.gear,
            "response": out.response_text,
            "ttft_ms": out.ttft_ms,
            "timings": out.timings,
            "tool_history": out.tool_history,
        }

    @app.post("/v1/approvals/{approval_id}")
    async def resolve_approval_endpoint(approval_id: str, body: ApprovalResolutionPayload) -> dict[str, Any]:
        if body.approval_id != approval_id:
            body = ApprovalResolutionPayload(
                approval_id=approval_id,
                approved=body.approved,
                challenge_code=body.challenge_code,
                reason=body.reason,
                source_channel=body.source_channel,
                speaker_verified=body.speaker_verified,
                speaker_score=body.speaker_score,
            )
        found = runtime.loop.resolve_approval(body) or await runtime.company.resolve_approval(body)
        if not found:
            raise HTTPException(status_code=404, detail="Aktif onay istegi bulunamadi.")
        return {"status": "submitted", "approval_id": approval_id}

    @app.post("/v1/company/projects")
    async def register_company_project(req: CompanyProjectRequest) -> dict[str, Any]:
        return await runtime.company.register_project(
            slug=req.slug,
            repo_path=req.repo_path,
            default_branch=req.default_branch,
            test_cmd=req.test_cmd,
            lint_cmd=req.lint_cmd,
        )

    @app.get("/v1/company/projects")
    async def list_company_projects() -> dict[str, Any]:
        return {"projects": await runtime.company.list_projects()}

    @app.post("/v1/company/missions")
    async def create_company_mission(req: CompanyMissionRequest) -> dict[str, Any]:
        try:
            return await runtime.company.start_mission(
                project_slug=req.project_slug,
                title=req.title,
                brief=req.brief,
                background=True,
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/v1/company/missions")
    async def list_company_missions(limit: int = 20) -> dict[str, Any]:
        return {"missions": await runtime.company.list_missions(limit=max(1, min(100, limit)))}

    @app.get("/v1/company/missions/{mission_id}")
    async def get_company_mission(mission_id: str) -> dict[str, Any]:
        mission = await runtime.company.get_mission(mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Sirket gorevi bulunamadi.")
        return mission

    @app.post("/v1/company/missions/{mission_id}/approve")
    async def approve_company_mission(mission_id: str, body: dict[str, Any]) -> dict[str, Any]:
        approved = bool(body.get("approved", True))
        reason = body.get("reason")
        ok = await runtime.company.approve_mission(
            mission_id=mission_id,
            approved=approved,
            reason=str(reason) if reason is not None else None,
            source_channel=str(body.get("source_channel", "rest")),
        )
        if not ok:
            raise HTTPException(status_code=404, detail="Onay bekleyen sirket gorevi bulunamadi.")
        return {"status": "submitted", "mission_id": mission_id, "approved": approved}

    @app.post("/v1/company/missions/{mission_id}/cancel")
    async def cancel_company_mission(mission_id: str) -> dict[str, Any]:
        await runtime.company.cancel_mission(mission_id)
        return {"status": "cancelled", "mission_id": mission_id}

    @app.get("/v1/voice/status")
    async def voice_status() -> dict[str, Any]:
        if runtime.voice is None:
            return {"enabled": False, "paused": True}
        from brain.voice.local_daemon import probe_local_capture_device_sync

        mic_probe = await asyncio.to_thread(probe_local_capture_device_sync)
        return {**runtime.voice.status(), "local_mic_probe": mic_probe}

    @app.post("/v1/voice/enroll")
    async def voice_enroll(req: VoiceEnrollRequest) -> dict[str, Any]:
        if runtime.voice is None:
            raise HTTPException(status_code=503, detail="Ses motoru su anda gecici olarak durduruldu.")
        raw_items = [base64.b64decode(b) for b in req.samples_b64]
        try:
            return await runtime.voice.biometrics.enroll(req.speaker_id, raw_items, replace=req.replace)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/v1/voice/enroll/{speaker_id}")
    async def voice_enroll_delete(speaker_id: str) -> dict[str, Any]:
        if runtime.voice is None:
            raise HTTPException(status_code=503, detail="Ses motoru su anda gecici olarak durduruldu.")
        deleted = runtime.voice.biometrics.delete_profile(speaker_id)
        return {"speaker_id": speaker_id, "deleted": deleted}

    @app.post("/v1/voice/tts")
    async def voice_tts(req: VoiceTTSRequest) -> Response:
        if runtime.voice is None:
            raise HTTPException(status_code=503, detail="Ses motoru su anda gecici olarak durduruldu.")
        res = await runtime.voice.tts.synthesize(req.text, mode=req.mode)
        if res is None:
            raise HTTPException(status_code=400, detail="Bos TTS metni.")
        return Response(
            content=res.wav_bytes,
            media_type="audio/wav",
            headers={
                "X-Jarvis-TTS-Engine": res.engine_used,
                "X-Jarvis-TTS-Latency-Ms": str(res.latency_ms),
            },
        )

    @app.websocket("/ws/synapse")
    async def ws_synapse(
        ws: WebSocket,
        session_id: str | None = None,
        mode: str = "session",
        token: str | None = None,
    ) -> None:
        client_host = ws.client.host if ws.client else None
        supplied = ws.headers.get("X-Jarvis-Token") or token
        allowed, _ = _authorize_client(
            host=client_host,
            supplied_token=supplied,
            allowed_cidrs=cfg.allowed_lan_cidrs,
            expected_token=runtime.hud_token,
            require_token_on_lan=True,
        )
        if not allowed:
            await ws.close(code=4403)
            return

        await ws.accept()
        hud_mirror = mode.strip().lower() == "hud"
        sid = await runtime.hippocampus.ensure_session(session_id, channel="hud" if hud_mirror else "ws")
        runtime.bus.connect(ws, sid, hud_mirror=hud_mirror)
        active_tasks: set[asyncio.Task[Any]] = set()

        try:
            tele = await get_cached_telemetry(cfg.telemetry_interval_s)
            await ws.send_json(
                SynapseEnvelope(
                    session_id=sid,
                    event_type=SynapseEventType.TELEMETRY_TICK,
                    payload=tele,
                ).model_dump(mode="json")
            )
            if hud_mirror:
                await ws.send_json(
                    SynapseEnvelope(
                        session_id="global",
                        event_type=SynapseEventType.SYSTEM_LIFECYCLE,
                        payload={
                            "phase": "boot",
                            "model": cfg.llm_model_name,
                            "fast_model": cfg.fast_llm_model_name if cfg.enable_fast_llm else None,
                            "ai_mode": cfg.ai_mode,
                            "hybrid_engine": "Antigravity CLI" if cfg.ai_mode == "hybrid" else "100% Local MoE+Fast",
                            "uptime_seconds": tele.get("uptime_seconds"),
                            "message": "JARVIS Cekirdegi Cevrimici",
                        },
                    ).model_dump(mode="json")
                )
            while True:
                msg = await ws.receive_json()
                mtype = msg.get("type")
                payload = msg.get("payload") or {}

                if mtype == "approval.resolve":
                    res = ApprovalResolutionPayload(**payload)
                    if not runtime.loop.resolve_approval(res):
                        await runtime.company.resolve_approval(res)
                elif mtype == "user.input":
                    prompt_text = str(payload.get("message", "")).strip()
                    if not prompt_text:
                        continue
                    allow_ag = bool(payload.get("allow_antigravity", True))
                    channel = str(payload.get("channel", "cli"))

                    async def _run(
                        msg_txt: str = prompt_text,
                        ch: str = channel,
                        allow: bool = allow_ag,
                    ) -> None:
                        try:
                            await runtime.loop.run_turn(
                                user_message=msg_txt,
                                emit=runtime.bus.publish,
                                session_id=sid,
                                channel=ch,
                                allow_antigravity=allow,
                            )
                        except Exception as exc:
                            await runtime.bus.publish(
                                SynapseEnvelope(
                                    session_id=sid,
                                    event_type=SynapseEventType.ERROR,
                                    payload={"error": str(exc)},
                                )
                            )

                    task = asyncio.create_task(_run())
                    active_tasks.add(task)
                    task.add_done_callback(active_tasks.discard)
        except WebSocketDisconnect:
            pass
        finally:
            runtime.bus.disconnect(ws)
            for t in list(active_tasks):
                t.cancel()

    @app.websocket("/ws/voice")
    async def ws_voice(ws: WebSocket, session_id: str | None = None) -> None:
        await ws.accept()
        if runtime.voice is None:
            await ws.send_json({"type": "voice.disabled", "reason": "Ses motoru gecici olarak duraklatildi (JARVIS_ENABLE_VOICE=false)."})
            await ws.close(code=1000)
            return
        from brain.voice.session_controller import VoiceSession

        sid = await runtime.hippocampus.ensure_session(session_id, channel="voice")
        vsession = VoiceSession(
            ws=ws,
            session_id=sid,
            runtime=runtime.voice,
            loop=runtime.loop,
            hippocampus=runtime.hippocampus,
            bus_publish=runtime.bus.publish,
        )
        try:
            await vsession.send_event(
                {
                    "type": "voice.ready",
                    "session_id": sid,
                    "voice": runtime.voice.status(),
                }
            )
            while True:
                packet = await ws.receive()
                if packet.get("type") == "websocket.disconnect":
                    break
                if packet.get("bytes"):
                    await vsession.feed_pcm_chunk(packet["bytes"])
                    continue
                if packet.get("text"):
                    msg = json.loads(packet["text"])
                    mtype = msg.get("type")
                    if mtype == "audio.pcm":
                        await vsession.feed_pcm_chunk(base64.b64decode(msg["pcm_b64"]))
                    elif mtype == "voice.utterance_b64":
                        raw = base64.b64decode(msg["wav_b64"])
                        await vsession.process_utterance(raw, force_text=msg.get("force_text"))
                    elif mtype == "voice.control":
                        act = msg.get("action")
                        if act == "set_ptt":
                            vsession.tracker.ptt_mode = bool(msg.get("enabled", True))
                            vsession.tracker.reset_to_idle()
                            await vsession.send_event({"type": "voice.state", "ptt": vsession.tracker.ptt_mode})
                        elif act == "start_listening":
                            vsession.tracker.start_listening(approval=bool(msg.get("approval", False)))
                            await vsession.send_event({"type": "voice.state", "listening": True})
                        elif act == "barge_in":
                            await vsession.trigger_barge_in()
        except WebSocketDisconnect:
            pass
        finally:
            await vsession.close()

    hud_dir = Path(__file__).resolve().parent.parent / "hud"
    hud_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/hud", StaticFiles(directory=str(hud_dir), html=True), name="hud")

    return app


app = create_app()
