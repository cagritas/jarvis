"""ExecutiveLoop: Multi-step ReAct cognitive engine, sentence-chunked streaming, and Gatekeeper suspension."""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx

from brain.api.protocol import (
    ApprovalRequestPayload,
    ApprovalResolutionPayload,
    SecurityTier,
    SynapseEnvelope,
    SynapseEventType,
)
from brain.config import BrainSettings
from brain.core.cortex_router import CortexRouter
from brain.core.persona import build_static_system_prompt, build_turn_context
from brain.core.proprioception import get_cached_telemetry
from brain.memory.hippocampus import Hippocampus, MemoryContext
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyBlockedError, PolicyEngine
from brain.tools.registry import ToolContext, ToolRegistry

EmitFn = Callable[[SynapseEnvelope], Awaitable[None]]

_CHUNK_BOUNDARY_RE = re.compile(r"(?<=[!?])[ \t]+|(?<=\D\.)[ \t]+|\r?\n")
_FALLBACK_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
_INLINE_THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def _split_complete_speech_chunks(buf: str) -> tuple[list[tuple[str, bool]], str]:
    """Split accumulated text into (clean_chunk, ended_with_newline) pairs plus trailing remainder."""
    emitted: list[tuple[str, bool]] = []
    last_end = 0
    for m in _CHUNK_BOUNDARY_RE.finditer(buf):
        segment = buf[last_end:m.start()].strip()
        is_newline = "\n" in m.group(0)
        if segment:
            emitted.append((segment, is_newline))
        last_end = m.end()
    return emitted, buf[last_end:]


@dataclass(slots=True)
class LLMStreamResult:
    """Accumulated response from one streaming /v1/chat/completions call."""

    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    ttft_ms: float | None = None
    timings: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class TurnOutput:
    """Structured final result of an ExecutiveLoop turn."""

    session_id: str
    turn_id: str
    gear: int
    response_text: str
    ttft_ms: float | None
    timings: dict[str, Any]
    tool_history: list[dict[str, Any]] = field(default_factory=list)


class ExecutiveLoop:
    """Orchestrates routing, memory recall, streaming MoE inference, and Gatekeeper approvals."""

    def __init__(
        self,
        settings: BrainSettings,
        registry: ToolRegistry,
        policy: PolicyEngine,
        sandbox: BwrapSandbox,
        hippocampus: Hippocampus | None = None,
        router: CortexRouter | None = None,
        llm_client: httpx.AsyncClient | None = None,
        fast_llm_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._policy = policy
        self._sandbox = sandbox
        self._hippocampus = hippocampus
        self._router = router or CortexRouter()
        self._owns_client = llm_client is None
        self._llm = llm_client or httpx.AsyncClient(
            base_url=settings.llm_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.llm_timeout_s, connect=10.0),
        )
        self._owns_fast_client = fast_llm_client is None and llm_client is None and settings.enable_fast_llm
        if fast_llm_client is not None:
            self._fast_llm: httpx.AsyncClient | None = fast_llm_client
        elif self._owns_fast_client:
            self._fast_llm = httpx.AsyncClient(
                base_url=settings.fast_llm_base_url.rstrip("/"),
                timeout=httpx.Timeout(30.0, connect=2.0),
            )
        else:
            self._fast_llm = None
        self._pending_futures: dict[str, asyncio.Future[ApprovalResolutionPayload]] = {}
        self._session_pending_req: dict[str, ApprovalRequestPayload] = {}
        self._session_kv_history: dict[str, list[dict[str, Any]]] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._llm.aclose()
        if self._owns_fast_client and self._fast_llm is not None:
            await self._fast_llm.aclose()

    def get_pending_for_session(self, session_id: str) -> ApprovalRequestPayload | None:
        """Return active pending approval request for session_id, if any."""
        return self._session_pending_req.get(session_id)

    def resolve_approval(self, resolution: ApprovalResolutionPayload) -> bool:
        """Resolve an active Gatekeeper suspension future from WebSocket/REST."""
        fut = self._pending_futures.get(resolution.approval_id)
        if fut is not None and not fut.done():
            fut.set_result(resolution)
            return True
        return False

    async def run_turn(
        self,
        user_message: str,
        emit: EmitFn,
        session_id: str | None = None,
        channel: str = "cli",
        allow_antigravity: bool = True,
    ) -> TurnOutput:
        """Execute a complete user turn with streaming speech chunks and Gatekeeper safety."""
        turn_id = uuid4().hex[:10]
        if self._hippocampus:
            session_id = await self._hippocampus.ensure_session(session_id, channel=channel)
        else:
            session_id = session_id or uuid4().hex

        async def _emit(event_type: SynapseEventType, payload: dict[str, Any]) -> None:
            await emit(
                SynapseEnvelope(
                    session_id=session_id,
                    turn_id=turn_id,
                    event_type=event_type,
                    payload=payload,
                )
            )

        await _emit(SynapseEventType.USER_INPUT, {"text": user_message, "channel": channel})

        decision = self._router.route(
            user_message,
            allow_antigravity=allow_antigravity,
            ai_mode=self._settings.ai_mode,
        )
        await _emit(
            SynapseEventType.ROUTER_GEAR,
            {
                "gear": decision.gear,
                "reason": decision.reason,
                "tools": decision.tool_names,
                "use_fast_model": decision.use_fast_model and (self._fast_llm is not None),
            },
        )

        telemetry: dict[str, Any] = {}
        memory = MemoryContext()
        knowledge_hits: list[dict[str, Any]] = []
        playbooks: list[dict[str, Any]] = []
        query_vec: list[float] | None = None
        user_save_task: asyncio.Task[int] | None = None

        if self._hippocampus:
            try:
                if session_id not in self._session_kv_history:
                    self._session_kv_history[session_id] = await self._hippocampus.get_recent_messages(session_id, limit=8)

                if not decision.skip_memory_embed and len(user_message.strip()) >= 4:
                    query_vec = await self._hippocampus._embedder.embed(user_message)

                async def _load_telemetry() -> dict[str, Any]:
                    return await get_cached_telemetry(self._settings.telemetry_interval_s)

                async def _load_memory() -> MemoryContext:
                    if query_vec is None:
                        return MemoryContext()
                    return await self._hippocampus.recall_context(
                        query=user_message,
                        top_facts=5,
                        top_episodes=3,
                        exclude_session_id=session_id,
                        precomputed_vec=query_vec,
                    )

                async def _load_knowledge() -> list[dict[str, Any]]:
                    if query_vec is None or decision.gear < 2:
                        return []
                    return await self._hippocampus.search_knowledge_cache(
                        query=user_message,
                        min_similarity=self._settings.knowledge_cache_sim_threshold,
                        limit=2,
                        precomputed_vec=query_vec,
                    )

                async def _load_playbooks() -> list[dict[str, Any]]:
                    if query_vec is None or decision.gear < 2:
                        return []
                    return await self._hippocampus.recall_playbooks(
                        query=user_message,
                        min_similarity=self._settings.playbook_sim_threshold,
                        limit=2,
                        precomputed_vec=query_vec,
                    )

                telemetry, memory, knowledge_hits, playbooks = await asyncio.gather(
                    _load_telemetry(),
                    _load_memory(),
                    _load_knowledge(),
                    _load_playbooks(),
                )
                user_save_task = asyncio.create_task(
                    self._hippocampus.append_message(
                        session_id,
                        "user",
                        user_message,
                        embed_text=(query_vec is not None),
                        precomputed_vec=query_vec,
                    )
                )
            except Exception as exc:
                telemetry = await get_cached_telemetry(self._settings.telemetry_interval_s)
                await _emit(SynapseEventType.THOUGHT_STEP, {"text": f"Hafiza okuma uyarisi: {exc}"})
        else:
            telemetry = await get_cached_telemetry(self._settings.telemetry_interval_s)

        prior_history = self._session_kv_history.get(session_id, [])
        if len(prior_history) > 24:
            prior_history = prior_history[-24:]
            self._session_kv_history[session_id] = list(prior_history)

        system_prompt = build_static_system_prompt()
        turn_ctx = build_turn_context(
            telemetry=telemetry,
            memory=memory,
            gear=decision.gear,
            include_telemetry=decision.needs_telemetry,
            knowledge_hits=knowledge_hits,
            playbooks=playbooks,
        )
        user_turn_msg: dict[str, Any] = {
            "role": "user",
            "content": f"{turn_ctx}\n\n### Cagri'nin mesaji\n{user_message}",
        }
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}, *prior_history, user_turn_msg]

        if decision.gear == 2:
            await _emit(
                SynapseEventType.THOUGHT_STEP,
                {"text": "Vites 2 aktif: Gerekli arac adimlari planlanip sifir-guven denetimiyle yurutulecek."},
            )
        elif decision.gear == 3:
            await _emit(
                SynapseEventType.THOUGHT_STEP,
                {"text": "Vites 3 aktif: Gorev ust-akil Antigravity ajanina hazirlaniyor (Seviye 1 onayli)."},
            )

        use_fast = decision.use_fast_model and (self._fast_llm is not None)
        tool_schemas = [] if use_fast else self._registry.openai_schemas(decision.tool_names)
        tool_ctx = ToolContext(
            settings=self._settings,
            hippocampus=self._hippocampus,
            sandbox=self._sandbox,
            session_id=session_id,
            turn_id=turn_id,
            emit=_emit,
        )

        final_text = ""
        first_ttft_ms: float | None = None
        last_timings: dict[str, Any] = {}
        tool_history: list[dict[str, Any]] = []

        for step in range(self._settings.max_react_steps):
            if step == 0 and use_fast and self._fast_llm is not None:
                try:
                    llm_res = await self._stream_llm_turn(
                        messages,
                        [],
                        _emit,
                        client=self._fast_llm,
                        model_name=self._settings.fast_llm_model_name,
                        max_tokens=512,
                    )
                except Exception:
                    tool_schemas = self._registry.openai_schemas(decision.tool_names)
                    llm_res = await self._stream_llm_turn(messages, tool_schemas, _emit)
            else:
                llm_res = await self._stream_llm_turn(messages, tool_schemas, _emit)
            if first_ttft_ms is None and llm_res.ttft_ms is not None:
                first_ttft_ms = llm_res.ttft_ms
            if llm_res.timings:
                last_timings = llm_res.timings

            if not llm_res.tool_calls:
                final_text = llm_res.content.strip()
                break

            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": llm_res.content or "",
                "tool_calls": llm_res.tool_calls,
            }
            messages.append(assistant_msg)

            for tc in llm_res.tool_calls:
                fn = tc["function"]
                tool_name = fn["name"]
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                    if not isinstance(args, dict):
                        args = {"raw": args}
                except json.JSONDecodeError as exc:
                    args = {}
                    result = {"error": f"Gecersiz JSON arac argumani ({exc}); lutfen gecerli JSON ile tekrar dene."}
                else:
                    result = await self._execute_with_gatekeeper(
                        tool_name=tool_name,
                        args=args,
                        tool_ctx=tool_ctx,
                        emit=_emit,
                        trigger_prompt=user_message,
                    )

                tool_history.append({"step": step + 1, "tool": tool_name, "args": args, "result": result})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "name": tool_name,
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
        else:
            final_text = "Maksimum dusunme/arac adimi (6) sinirina ulasildi; su ana kadar elde edilen bulgular yukaridaki arac ciktilarinda yer aliyor."
            if self._hippocampus:
                await self._hippocampus.log_friction(
                    trigger_prompt=user_message,
                    failure_type="error",
                    diagnostic_context={"reason": "max_react_steps_exceeded", "tool_history": tool_history[-3:]},
                )

        if user_save_task is not None:
            try:
                await user_save_task
            except Exception:
                pass

        # Preserve immutable KV-cache transcript prefix for multi-turn cache hits
        kv_tail = self._session_kv_history.setdefault(session_id, [])
        kv_tail.append(user_turn_msg)
        if final_text:
            kv_tail.append({"role": "assistant", "content": final_text})
        if len(kv_tail) > 24:
            self._session_kv_history[session_id] = kv_tail[-24:]

        if self._hippocampus and final_text:
            try:
                await self._hippocampus.append_message(
                    session_id,
                    "assistant",
                    final_text,
                    embed_text=(not decision.skip_memory_embed),
                )
            except Exception:
                pass

        if self._hippocampus and decision.gear >= 2 and tool_history:
            all_ok = all(
                not isinstance(item.get("result"), dict) or not item["result"].get("error")
                for item in tool_history
            )
            if all_ok:
                chain = [
                    {
                        "tool": item["tool"],
                        "action": item["args"].get("action") if isinstance(item.get("args"), dict) else None,
                    }
                    for item in tool_history
                ]
                try:
                    await self._hippocampus.record_playbook(
                        intent_pattern=user_message,
                        tool_chain=chain,
                        notes_tr=f"Vites {decision.gear} basarili zincir ({len(chain)} adim)",
                        success=True,
                        precomputed_vec=query_vec,
                    )
                except Exception:
                    pass

        await _emit(
            SynapseEventType.FINAL_RESPONSE,
            {
                "text": final_text,
                "gear": decision.gear,
                "ttft_ms": first_ttft_ms,
                "timings": last_timings,
                "tool_count": len(tool_history),
            },
        )

        return TurnOutput(
            session_id=session_id,
            turn_id=turn_id,
            gear=decision.gear,
            response_text=final_text,
            ttft_ms=first_ttft_ms,
            timings=last_timings,
            tool_history=tool_history,
        )

    async def compress_text_fast(self, prompt: str, max_tokens: int = 512) -> str:
        """Compress noisy logs/diffs using the fast reflex sidecar, falling back to primary LLM."""
        clients: list[tuple[httpx.AsyncClient, str]] = []
        if self._fast_llm is not None:
            clients.append((self._fast_llm, self._settings.fast_llm_model_name))
        clients.append((self._llm, self._settings.llm_model_name))
        last_exc: Exception | None = None
        for client, model_name in clients:
            try:
                resp = await client.post(
                    "/chat/completions",
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                        "temperature": 0.0,
                        "max_tokens": max_tokens,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                raw = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
                return _INLINE_THINK_RE.sub("", raw).strip()
            except Exception as exc:
                last_exc = exc
        raise RuntimeError(f"compress_text_fast failed: {last_exc}")

    async def _stream_llm_turn(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        emit: Callable[[SynapseEventType, dict[str, Any]], Awaitable[None]],
        client: httpx.AsyncClient | None = None,
        model_name: str | None = None,
        max_tokens: int = 2048,
    ) -> LLMStreamResult:
        """Stream chat completions from llama-server and emit sentence-sized speech chunks."""
        target_client = client or self._llm
        body: dict[str, Any] = {
            "model": model_name or self._settings.llm_model_name,
            "messages": messages,
            "stream": True,
            "cache_prompt": True,
            "temperature": 0.4,
            "max_tokens": max_tokens,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        t0 = time.perf_counter()
        ttft_ms: float | None = None
        full_content: list[str] = []
        speech_buf = ""
        tc_acc: dict[int, dict[str, Any]] = {}
        timings: dict[str, Any] = {}
        inside_tool_tag = False
        inside_think_tag = False
        emitted_reasoning_step = False

        async with target_client.stream("POST", "/chat/completions", json=body) as resp:
            resp.raise_for_status()
            async for raw_line in resp.aiter_lines():
                line = raw_line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break

                chunk = json.loads(data_str)
                if "timings" in chunk and isinstance(chunk["timings"], dict):
                    timings = chunk["timings"]

                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}

                rc = delta.get("reasoning_content")
                if rc:
                    if ttft_ms is None:
                        ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    if not emitted_reasoning_step:
                        emitted_reasoning_step = True
                        await emit(SynapseEventType.THOUGHT_STEP, {"text": "Derin analiz yurutuluyor..."})

                piece = delta.get("content")
                if piece:
                    if ttft_ms is None:
                        ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    full_content.append(piece)
                    raw_so_far = "".join(full_content)
                    if not inside_think_tag and "<think>" in raw_so_far and "</think>" not in raw_so_far:
                        inside_think_tag = True
                        piece = ""
                    elif inside_think_tag:
                        if "</think>" in raw_so_far:
                            inside_think_tag = False
                            piece = raw_so_far.split("</think>", 1)[1].lstrip()
                        else:
                            piece = ""
                    elif "<think>" in piece:
                        piece = _INLINE_THINK_RE.sub("", piece)
                    if piece:
                        speech_buf += piece
                        if "<tool_call>" in speech_buf:
                            inside_tool_tag = True
                        if not inside_tool_tag:
                            await emit(SynapseEventType.TOKEN_DELTA, {"text": piece})
                            chunks_to_emit, speech_buf = _split_complete_speech_chunks(speech_buf)
                            for clean_s, is_nl in chunks_to_emit:
                                await emit(SynapseEventType.SPEECH_CHUNK, {"text": clean_s, "newline": is_nl})

                for tc in delta.get("tool_calls") or []:
                    if ttft_ms is None:
                        ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    idx = int(tc.get("index", 0))
                    slot = tc_acc.setdefault(
                        idx,
                        {"id": tc.get("id") or f"call_{uuid4().hex[:8]}", "type": "function", "function": {"name": "", "arguments": ""}},
                    )
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        slot["function"]["name"] += fn["name"]
                    if fn.get("arguments"):
                        slot["function"]["arguments"] += fn["arguments"]

        joined = _INLINE_THINK_RE.sub("", "".join(full_content)).strip()
        tool_calls = [tc_acc[i] for i in sorted(tc_acc)]

        # Fallback parse if model emitted <tool_call>{...}</tool_call> inline text
        if not tool_calls and "<tool_call>" in joined:
            for match in _FALLBACK_TOOL_CALL_RE.finditer(joined):
                try:
                    parsed = json.loads(match.group(1))
                    tool_calls.append(
                        {
                            "id": f"call_{uuid4().hex[:8]}",
                            "type": "function",
                            "function": {
                                "name": parsed["name"],
                                "arguments": json.dumps(parsed.get("arguments", {}), ensure_ascii=False),
                            },
                        }
                    )
                except Exception:
                    pass
            joined = _FALLBACK_TOOL_CALL_RE.sub("", joined).strip()
        elif not tool_calls and speech_buf.strip():
            await emit(SynapseEventType.SPEECH_CHUNK, {"text": speech_buf.strip(), "newline": True})

        return LLMStreamResult(content=joined, tool_calls=tool_calls, ttft_ms=ttft_ms, timings=timings)

    async def _execute_with_gatekeeper(
        self,
        tool_name: str,
        args: dict[str, Any],
        tool_ctx: ToolContext,
        emit: Callable[[SynapseEventType, dict[str, Any]], Awaitable[None]],
        trigger_prompt: str,
    ) -> dict[str, Any]:
        """Classify tool call, enforce Tier 1/2 suspension gates, execute, and write audit_trail."""
        tool_def = self._registry.get(tool_name)
        if tool_def is None:
            if self._hippocampus:
                await self._hippocampus.log_friction(
                    trigger_prompt=trigger_prompt,
                    failure_type="missing_tool",
                    diagnostic_context={"tool_name": tool_name, "arguments": args},
                )
            return {"error": f"'{tool_name}' isminde kayitli bir arac bulunamadi."}

        try:
            tier, action = self._policy.classify(tool_name, args)
        except PolicyBlockedError as exc:
            if self._hippocampus:
                await self._hippocampus.log_audit(
                    tool_ctx.session_id,
                    tool_name,
                    int(SecurityTier.BLOCKED),
                    args,
                    "denied",
                    str(exc),
                )
            return {"error": f"Guvenlik Politikasi Engeli: {exc}"}

        audit_decision = "auto_allowed"
        if tier in (SecurityTier.TIER1_DIFF_APPROVAL, SecurityTier.TIER2_HMAC_CHALLENGE):
            req: ApprovalRequestPayload = self._policy.create_approval_request(tool_name, action, args, tier)
            fut: asyncio.Future[ApprovalResolutionPayload] = asyncio.get_running_loop().create_future()
            self._pending_futures[req.approval_id] = fut
            self._session_pending_req[tool_ctx.session_id] = req

            await emit(SynapseEventType.APPROVAL_REQUIRED, req.model_dump(mode="json"))

            ttl = self._settings.tier2_timeout_s if tier == SecurityTier.TIER2_HMAC_CHALLENGE else self._settings.tier1_timeout_s
            try:
                resolution = await asyncio.wait_for(fut, timeout=ttl)
                ok, reason = self._policy.verify_resolution(
                    req.approval_id,
                    approved=resolution.approved,
                    challenge_code=resolution.challenge_code,
                    source_channel=resolution.source_channel,
                    speaker_verified=resolution.speaker_verified,
                    speaker_score=resolution.speaker_score,
                )
            except TimeoutError:
                self._policy.verify_resolution(req.approval_id, approved=False)
                ok, reason = False, f"Onay suresi doldu ({int(ttl)} sn)."
            finally:
                self._pending_futures.pop(req.approval_id, None)
                if self._session_pending_req.get(tool_ctx.session_id) is req:
                    self._session_pending_req.pop(tool_ctx.session_id, None)

            await emit(
                SynapseEventType.APPROVAL_RESOLVED,
                {"approval_id": req.approval_id, "approved": ok, "reason": reason},
            )
            if not ok:
                if self._hippocampus:
                    await self._hippocampus.log_audit(tool_ctx.session_id, tool_name, int(tier), args, "denied", reason)
                return {
                    "status": "gatekeeper_denied",
                    "reason": reason,
                    "assistant_rule": (
                        "Islem Gatekeeper onay penceresinde reddedildi/iptal oldu. "
                        "Kullaniciya yalnizca islemin onaylanmadigini kisaca bildir; "
                        "ASLA sohbet mesajina kod yazmasini isteme. "
                        "Kullanici sonraki mesajda islemi tekrar isterse araci MUTLAKA yeniden cagir."
                    ),
                }
            audit_decision = "approved"

        await emit(SynapseEventType.TOOL_STARTED, {"tool": tool_name, "tier": int(tier), "arguments": args})
        try:
            result = await tool_def.handler(args, tool_ctx)
        except Exception as exc:
            if self._hippocampus:
                await self._hippocampus.log_audit(tool_ctx.session_id, tool_name, int(tier), args, "failed", str(exc))
                await self._hippocampus.log_friction(
                    trigger_prompt=trigger_prompt,
                    failure_type="error",
                    diagnostic_context={"tool": tool_name, "args": args, "error": str(exc)},
                )
            err_res = {"error": f"Arac calisirken hata olustu: {exc}"}
            await emit(SynapseEventType.TOOL_RESULT, {"tool": tool_name, "result": err_res})
            return err_res

        if self._hippocampus:
            await self._hippocampus.log_audit(tool_ctx.session_id, tool_name, int(tier), args, audit_decision, "ok")
        await emit(SynapseEventType.TOOL_RESULT, {"tool": tool_name, "result": result})
        return result
