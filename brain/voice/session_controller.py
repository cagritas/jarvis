"""Bidirectional WS /ws/voice orchestrator: wake word/VAD, STT, streaming TTS, barge-in, & biometric Gatekeeper."""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from typing import Any

from fastapi import WebSocket

from brain.api.protocol import (
    ApprovalResolutionPayload,
    SecurityTier,
    SynapseEnvelope,
    SynapseEventType,
)
from brain.config import BrainSettings
from brain.core.executive_loop import ExecutiveLoop
from brain.memory.hippocampus import Hippocampus
from brain.voice.audio_utils import (
    parse_turkish_approval_intent,
    parse_turkish_spoken_digits,
    wav_bytes_to_pcm16_16k,
)
from brain.voice.biometrics import SpeakerVerifier
from brain.voice.stt import TurkishSTTEngine
from brain.voice.tts import HybridTurkishTTS
from brain.voice.wakeword_vad import FRAME_SAMPLES_16K, WakeWordVADTracker


class VoiceRuntime:
    """Shared voice models (Whisper, Piper/Edge TTS, ECAPA-TDNN) owned by BrainRuntime."""

    def __init__(self, settings: BrainSettings) -> None:
        self.settings = settings
        models_dir = settings.voice_models_dir
        self.stt = TurkishSTTEngine(
            model_dir=models_dir / "whisper-small-ct2",
            cpu_threads=settings.voice_whisper_threads,
        )
        self.tts = HybridTurkishTTS(
            piper_model_path=models_dir / "piper" / "tr_TR-dfki-medium.onnx",
            edge_voice=settings.voice_tts_edge_voice,
            default_mode=settings.voice_tts_mode,
        )
        self.biometrics = SpeakerVerifier(
            model_dir=models_dir / "ecapa-voxceleb",
            voiceprints_dir=settings.voiceprints_dir,
            default_threshold=settings.voice_speaker_threshold,
        )
        self.oww_model_path = models_dir / "openwakeword" / "hey_jarvis_v0.1.onnx"

    def status(self) -> dict[str, Any]:
        return {
            "whisper_model_exists": (self.settings.voice_models_dir / "whisper-small-ct2" / "model.bin").exists(),
            "whisper_loaded": self.stt.is_loaded,
            "piper_model_exists": (self.settings.voice_models_dir / "piper" / "tr_TR-dfki-medium.onnx").exists(),
            "piper_loaded": self.tts.piper_loaded,
            "openwakeword_model_exists": self.oww_model_path.exists(),
            "ecapa_loaded": self.biometrics.is_loaded,
            "tts_mode": self.settings.voice_tts_mode,
            "speaker_profile": self.biometrics.get_profile_info(self.settings.voice_speaker_id),
        }


class VoiceSession:
    """Handles one active /ws/voice WebSocket connection with barge-in and spoken Gatekeeper approvals."""

    def __init__(
        self,
        ws: WebSocket,
        session_id: str,
        runtime: VoiceRuntime,
        loop: ExecutiveLoop,
        hippocampus: Hippocampus | None = None,
        bus_publish: Any = None,
    ) -> None:
        self.ws = ws
        self.session_id = session_id
        self.runtime = runtime
        self.loop = loop
        self.hippocampus = hippocampus
        self.bus_publish = bus_publish

        self.tracker = WakeWordVADTracker(
            oww_model_path=runtime.oww_model_path,
            wakeword_threshold=runtime.settings.voice_wakeword_threshold,
            vad_threshold=runtime.settings.voice_vad_threshold,
        )
        self._pcm_remainder = b""
        self._turn_task: asyncio.Task[None] | None = None
        self._tts_queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        self._tts_worker_task = asyncio.create_task(self._tts_worker())
        self._send_lock = asyncio.Lock()
        self._closed = False

    async def send_event(self, payload: dict[str, Any]) -> None:
        if self._closed:
            return
        async with self._send_lock:
            try:
                await self.ws.send_json(payload)
            except Exception:
                self._closed = True

    async def close(self) -> None:
        self._closed = True
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            try:
                await self._turn_task
            except asyncio.CancelledError:
                pass
        self._tts_worker_task.cancel()
        try:
            await self._tts_worker_task
        except asyncio.CancelledError:
            pass

    def _clear_tts_queue(self) -> None:
        while not self._tts_queue.empty():
            try:
                self._tts_queue.get_nowait()
                self._tts_queue.task_done()
            except asyncio.QueueEmpty:
                break

    async def trigger_barge_in(self) -> None:
        """Stop assistant speech & cancel active turn immediately when user interrupts."""
        self.tracker.assistant_speaking = False
        self._clear_tts_queue()
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            try:
                await self._turn_task
            except asyncio.CancelledError:
                pass
        await self.send_event({"type": "voice.barge_in"})

    async def _tts_worker(self) -> None:
        try:
            while not self._closed:
                turn_id, sentence = await self._tts_queue.get()
                try:
                    self.tracker.assistant_speaking = True
                    audio = await self.runtime.tts.synthesize(sentence)
                    if audio is not None and not self._closed:
                        await self.send_event(
                            {
                                "type": "voice.tts_chunk",
                                "turn_id": turn_id,
                                "text": sentence,
                                "sample_rate": audio.sample_rate,
                                "engine": audio.engine_used,
                                "latency_ms": audio.latency_ms,
                                "audio_b64": base64.b64encode(audio.wav_bytes).decode("ascii"),
                            }
                        )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    await self.send_event({"type": "voice.error", "error": f"TTS hatasi: {exc}"})
                finally:
                    self._tts_queue.task_done()
                    if self._tts_queue.empty() and (self._turn_task is None or self._turn_task.done()):
                        self.tracker.assistant_speaking = False
        except asyncio.CancelledError:
            pass

    async def feed_pcm_chunk(self, raw_pcm: bytes) -> None:
        """Split arbitrary incoming byte stream into strict 80 ms frames for WakeWord + VAD."""
        data = self._pcm_remainder + raw_pcm
        frame_bytes = FRAME_SAMPLES_16K * 2  # 2560 bytes
        offset = 0
        while offset + frame_bytes <= len(data):
            frame = data[offset : offset + frame_bytes]
            offset += frame_bytes
            step = self.tracker.feed_pcm16_frame(frame)
            if step.barge_in:
                await self.trigger_barge_in()
            if step.wakeword_detected:
                await self.send_event(
                    {
                        "type": "voice.wakeword",
                        "score": round(step.wakeword_score, 4),
                    }
                )
            if step.utterance_pcm16:
                await self.process_utterance(step.utterance_pcm16)
        self._pcm_remainder = data[offset:]

    async def process_utterance(self, audio_bytes: bytes, force_text: str | None = None) -> None:
        """Transcribe utterance and dispatch either as Gatekeeper voice approval or new Jarvis turn."""
        pcm16 = wav_bytes_to_pcm16_16k(audio_bytes)
        pending = self.loop.get_pending_for_session(self.session_id)

        if force_text is not None:
            transcript = force_text
            stt_ms = 0.0
        else:
            stt_res = await self.runtime.stt.transcribe(pcm16)
            transcript = stt_res.text.strip()
            stt_ms = stt_res.latency_ms

        await self.send_event(
            {
                "type": "voice.stt",
                "text": transcript,
                "stt_ms": stt_ms,
                "for_approval": pending is not None,
            }
        )
        if not transcript:
            return

        if pending is not None:
            await self._resolve_voice_approval(pending.approval_id, int(pending.tier), transcript, pcm16)
            return

        await self._start_voice_turn(transcript)

    async def _resolve_voice_approval(
        self,
        approval_id: str,
        tier: int,
        transcript: str,
        pcm16: bytes,
    ) -> None:
        bio = await self.runtime.biometrics.verify(
            pcm16,
            speaker_id=self.runtime.settings.voice_speaker_id,
            threshold=self.runtime.settings.voice_speaker_threshold,
        )
        await self.send_event(
            {
                "type": "voice.biometric_check",
                "approval_id": approval_id,
                "verified": bio.verified,
                "score": bio.score,
                "threshold": bio.threshold,
                "enrolled": bio.enrolled,
                "reason": bio.reason,
            }
        )

        if tier == int(SecurityTier.TIER2_HMAC_CHALLENGE):
            digits = parse_turkish_spoken_digits(transcript)
            intent = parse_turkish_approval_intent(transcript)
            if intent is False and digits is None:
                res = ApprovalResolutionPayload(
                    approval_id=approval_id,
                    approved=False,
                    reason="Sesli iptal",
                    source_channel="voice",
                    speaker_verified=bio.verified,
                    speaker_score=bio.score,
                )
            else:
                res = ApprovalResolutionPayload(
                    approval_id=approval_id,
                    approved=True,
                    challenge_code=digits or "",
                    source_channel="voice",
                    speaker_verified=bio.verified,
                    speaker_score=bio.score,
                )
        else:
            intent = parse_turkish_approval_intent(transcript)
            approved = bool(intent is True)
            res = ApprovalResolutionPayload(
                approval_id=approval_id,
                approved=approved,
                reason="Sesli onay" if approved else "Sesli red",
                source_channel="voice",
                speaker_verified=bio.verified,
                speaker_score=bio.score,
            )

        self.loop.resolve_approval(res)
        self.tracker.reset_to_idle()

    async def _start_voice_turn(self, prompt_text: str) -> None:
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            try:
                await self._turn_task
            except asyncio.CancelledError:
                pass
        self._clear_tts_queue()

        async def emit(env: SynapseEnvelope) -> None:
            if self.bus_publish:
                await self.bus_publish(env)
            await self.send_event({"type": "synapse.event", "envelope": env.model_dump(mode="json")})

            et = env.event_type
            pl = env.payload
            if et == SynapseEventType.SPEECH_CHUNK:
                txt = str(pl.get("text", "")).strip()
                if txt:
                    await self._tts_queue.put((env.turn_id, txt))
            elif et == SynapseEventType.APPROVAL_REQUIRED:
                tier = int(pl.get("tier", 1))
                code = pl.get("display_challenge_code")
                if tier == 2 and code:
                    spaced = ", ".join(list(str(code)))
                    ask_tr = f"Çağrı, bu kritik işlem için dört haneli onay kodunu sesli söyle: {spaced}"
                else:
                    ask_tr = "Çağrı, bu değişiklik için sesli onayın gerekiyor. Onaylıyor musun?"
                self.tracker.start_listening(approval=True)
                await self._tts_queue.put((env.turn_id, ask_tr))
            elif et == SynapseEventType.FINAL_RESPONSE:
                # Wait briefly for any enqueued TTS chunks if not cancelled
                if self._tts_queue.empty():
                    self.tracker.assistant_speaking = False

        async def _runner() -> None:
            try:
                await self.loop.run_turn(
                    user_message=prompt_text,
                    emit=emit,
                    session_id=self.session_id,
                    channel="voice",
                    allow_antigravity=True,
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await self.send_event({"type": "voice.error", "error": str(exc)})

        self._turn_task = asyncio.create_task(_runner())
