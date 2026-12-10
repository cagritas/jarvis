"""Hybrid Turkish TTS: low-latency neural edge-tts with instant offline Piper fallback."""

from __future__ import annotations

import asyncio
import io
import shutil
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from brain.voice.audio_utils import clean_text_for_tts


@dataclass(slots=True)
class TTSAudioResult:
    wav_bytes: bytes
    sample_rate: int
    engine_used: str
    latency_ms: float


class HybridTurkishTTS:
    """Synthesizes clean Turkish speech via edge-tts or offline Piper ONNX."""

    def __init__(
        self,
        piper_model_path: Path = Path("/opt/jarvis/models/voice/piper/tr_TR-dfki-medium.onnx"),
        edge_voice: str = "tr-TR-AhmetNeural",
        default_mode: str = "auto",
        cloud_timeout_s: float = 3.5,
    ) -> None:
        self._piper_path = piper_model_path
        self._edge_voice = edge_voice
        self._default_mode = default_mode
        self._cloud_timeout_s = cloud_timeout_s
        self._piper_voice: Any = None
        self._piper_lock = asyncio.Lock()

    def ensure_piper_loaded(self) -> None:
        if self._piper_voice is not None:
            return
        from piper import PiperVoice

        self._piper_voice = PiperVoice.load(str(self._piper_path))

    @property
    def piper_loaded(self) -> bool:
        return self._piper_voice is not None

    def _synthesize_piper_sync(self, clean_text: str) -> TTSAudioResult:
        t0 = time.perf_counter()
        self.ensure_piper_loaded()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            self._piper_voice.synthesize_wav(clean_text, wf)
        wav_bytes = buf.getvalue()
        with wave.open(io.BytesIO(wav_bytes), "rb") as rf:
            sr = rf.getframerate()
        return TTSAudioResult(
            wav_bytes=wav_bytes,
            sample_rate=sr,
            engine_used="piper_local",
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
        )

    async def _synthesize_edge(self, clean_text: str) -> TTSAudioResult:
        import edge_tts

        t0 = time.perf_counter()
        comm = edge_tts.Communicate(clean_text, voice=self._edge_voice, rate="+6%")
        mp3_chunks = bytearray()

        async def _collect() -> None:
            async for msg in comm.stream():
                if msg.get("type") == "audio":
                    mp3_chunks.extend(msg["data"])

        await asyncio.wait_for(_collect(), timeout=self._cloud_timeout_s)
        if not mp3_chunks:
            raise RuntimeError("edge-tts bos ses akisi dondurdu.")

        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError("ffmpeg bulunamadi.")

        proc = await asyncio.create_subprocess_exec(
            ffmpeg_bin,
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-f",
            "wav",
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        wav_out, err_out = await asyncio.wait_for(
            proc.communicate(input=bytes(mp3_chunks)),
            timeout=self._cloud_timeout_s,
        )
        if proc.returncode != 0 or len(wav_out) <= 44:
            raise RuntimeError(f"ffmpeg decode hatasi: {err_out.decode(errors='replace')}")

        return TTSAudioResult(
            wav_bytes=wav_out,
            sample_rate=24000,
            engine_used="edge_tts",
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 1),
        )

    async def synthesize(self, text: str, mode: str | None = None) -> TTSAudioResult | None:
        """Synthesize speakable Turkish audio, automatically falling back to offline Piper on failure."""
        clean = clean_text_for_tts(text)
        if not clean:
            return None

        eff_mode = (mode or self._default_mode).lower()
        if eff_mode in ("auto", "cloud"):
            try:
                return await self._synthesize_edge(clean)
            except Exception:
                if eff_mode == "cloud":
                    raise

        async with self._piper_lock:
            return await asyncio.to_thread(self._synthesize_piper_sync, clean)
