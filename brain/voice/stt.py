"""Turkish local Speech-to-Text backed by faster-whisper large-v3-turbo (int8 CPU)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from brain.voice.audio_utils import pcm16_to_float32


@dataclass(slots=True)
class STTResult:
    text: str
    language: str
    duration_s: float
    latency_ms: float


class TurkishSTTEngine:
    """Thread-safe lazy/warm wrapper around faster-whisper small CT2 int8 model."""

    def __init__(
        self,
        model_dir: Path = Path("/opt/jarvis/models/voice/whisper-small-ct2"),
        cpu_threads: int = 6,
    ) -> None:
        self._model_dir = model_dir
        self._cpu_threads = cpu_threads
        self._model: Any = None
        self._lock = asyncio.Lock()

    def ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from faster_whisper import WhisperModel

        self._model = WhisperModel(
            str(self._model_dir),
            device="cpu",
            compute_type="int8",
            cpu_threads=self._cpu_threads,
        )

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _transcribe_sync(self, pcm16_16k: bytes) -> STTResult:
        self.ensure_loaded()
        audio = pcm16_to_float32(pcm16_16k)
        duration_s = round(len(audio) / 16000.0, 2)
        if duration_s < 0.2:
            return STTResult(text="", language="tr", duration_s=duration_s, latency_ms=0.0)

        t0 = time.perf_counter()
        segments, info = self._model.transcribe(
            audio,
            language="tr",
            beam_size=1,
            temperature=0.0,
            without_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=False,
            initial_prompt="Merhaba Jarvis, Çağrı konuşuyor. Gatekeeper onay kodu, Python, Linux, PETG.",
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return STTResult(
            text=text,
            language=getattr(info, "language", "tr"),
            duration_s=duration_s,
            latency_ms=latency_ms,
        )

    async def transcribe(self, pcm16_16k: bytes) -> STTResult:
        async with self._lock:
            return await asyncio.to_thread(self._transcribe_sync, pcm16_16k)
