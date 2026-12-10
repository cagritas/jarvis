"""openWakeWord ('Hey Jarvis') + Silero VAD utterance framing & low-latency barge-in detector."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np

try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]

from brain.voice.audio_utils import pcm16_to_float32

FRAME_SAMPLES_16K = 1280  # 80 ms @ 16 kHz (native openWakeWord frame)
VAD_WINDOW_SAMPLES = 512  # 32 ms @ 16 kHz (Silero VAD required chunk size)


class ListenerState(StrEnum):
    IDLE_WAKEWORD = "idle_wakeword"
    LISTENING_SPEECH = "listening_speech"
    AWAITING_APPROVAL = "awaiting_approval"


@dataclass(slots=True)
class FrameStepResult:
    """Events emitted after feeding one 80 ms PCM16 frame."""

    wakeword_detected: bool = False
    wakeword_score: float = 0.0
    barge_in: bool = False
    utterance_pcm16: bytes | None = None
    speech_prob: float = 0.0


def _build_oww_model(model_path: Path) -> Any:
    from openwakeword.model import Model as OWWModel

    try:
        return OWWModel(
            wakeword_models=[str(model_path)],
            inference_framework="onnx",
        )
    except TypeError:
        return OWWModel(
            wakeword_model_paths=[str(model_path)],
            inference_framework="onnx",
        )


class WakeWordVADTracker:
    """Maintains wake-word detection, Silero speech endpointing, and barge-in interruption."""

    def __init__(
        self,
        oww_model_path: Path = Path("/opt/jarvis/models/voice/openwakeword/hey_jarvis_v0.1.onnx"),
        wakeword_threshold: float = 0.50,
        vad_threshold: float = 0.50,
        barge_in_threshold: float = 0.65,
        barge_in_consec_frames: int = 4,
        silence_tail_ms: int = 720,
        max_utterance_s: float = 18.0,
        wake_cooldown_s: float = 1.5,
        oww_model: Any | None = None,
        vad_model: Any | None = None,
    ) -> None:
        self._oww = oww_model if oww_model is not None else _build_oww_model(oww_model_path)
        if vad_model is not None:
            self._vad = vad_model
        else:
            from silero_vad import load_silero_vad

            self._vad = load_silero_vad(onnx=True)

        self.wakeword_threshold = wakeword_threshold
        self.vad_threshold = vad_threshold
        self.barge_in_threshold = barge_in_threshold
        self.barge_in_consec_frames = barge_in_consec_frames
        self.silence_tail_frames = max(2, int(silence_tail_ms / 80))
        self.max_utterance_frames = max(10, int(max_utterance_s * 1000 / 80))
        self.wake_cooldown_s = wake_cooldown_s

        self.state = ListenerState.IDLE_WAKEWORD
        self.assistant_speaking = False
        self.ptt_mode = False

        self._pre_roll: deque[bytes] = deque(maxlen=4)  # 320 ms pre-roll
        self._speech_buf: list[bytes] = []
        self._speech_started = False
        self._silence_frames = 0
        self._consec_barge_vad = 0
        self._vad_tail = np.zeros(0, dtype=np.float32)
        self._last_wake_ts = 0.0

    def reset_to_idle(self) -> None:
        self.state = ListenerState.LISTENING_SPEECH if self.ptt_mode else ListenerState.IDLE_WAKEWORD
        self._speech_buf.clear()
        self._speech_started = False
        self._silence_frames = 0
        self._consec_barge_vad = 0

    def start_listening(self, approval: bool = False) -> None:
        self.state = ListenerState.AWAITING_APPROVAL if approval else ListenerState.LISTENING_SPEECH
        self._speech_buf = list(self._pre_roll) if not approval else []
        self._speech_started = False
        self._silence_frames = 0
        self._consec_barge_vad = 0

    def _max_vad_prob(self, float_chunk: np.ndarray) -> list[float]:
        combined = np.concatenate([self._vad_tail, float_chunk]) if len(self._vad_tail) else float_chunk
        probs: list[float] = []
        idx = 0
        while idx + VAD_WINDOW_SAMPLES <= len(combined):
            win = combined[idx : idx + VAD_WINDOW_SAMPLES]
            if torch is not None:
                with torch.no_grad():
                    p = float(self._vad(torch.from_numpy(win), 16000).item())
            else:
                p = float(self._vad(win, 16000).item())
            probs.append(p)
            idx += VAD_WINDOW_SAMPLES
        self._vad_tail = combined[idx:]
        return probs

    def feed_pcm16_frame(self, pcm_frame: bytes) -> FrameStepResult:
        """Process one 80 ms (2560 byte) 16 kHz mono s16le PCM frame."""
        res = FrameStepResult()
        if len(pcm_frame) < FRAME_SAMPLES_16K * 2:
            return res

        self._pre_roll.append(pcm_frame)
        f32 = pcm16_to_float32(pcm_frame)
        probs = self._max_vad_prob(f32)
        res.speech_prob = max(probs) if probs else 0.0

        # Priority 1: Check sustained speech barge-in if JARVIS is currently speaking
        if self.assistant_speaking:
            for p in probs:
                if p >= self.barge_in_threshold:
                    self._consec_barge_vad += 1
                    if self._consec_barge_vad >= self.barge_in_consec_frames:
                        res.barge_in = True
                        self.assistant_speaking = False
                        self.start_listening(approval=False)
                        self._speech_started = True
                        break
                else:
                    self._consec_barge_vad = 0
            if res.barge_in:
                return res
            # Do not feed assistant echo into wakeword while speaking
            return res

        # Priority 2: Idle state -> check openWakeWord ("Hey Jarvis") unless PTT mode
        if self.state == ListenerState.IDLE_WAKEWORD and not self.ptt_mode:
            i16 = np.frombuffer(pcm_frame[: FRAME_SAMPLES_16K * 2], dtype="<i2")
            preds = self._oww.predict(i16) or {}
            best_score = max((float(v) for v in preds.values()), default=0.0)
            res.wakeword_score = best_score
            now = time.monotonic()
            if best_score >= self.wakeword_threshold and (now - self._last_wake_ts) >= self.wake_cooldown_s:
                self._last_wake_ts = now
                res.wakeword_detected = True
                self.start_listening(approval=False)
            return res

        # Priority 3: Listening / Awaiting Approval -> accumulate speech until trailing silence
        self._speech_buf.append(pcm_frame)
        if res.speech_prob >= self.vad_threshold:
            self._speech_started = True
            self._silence_frames = 0
        else:
            if self._speech_started:
                self._silence_frames += 1

        max_wait_silent_frames = 40  # ~3.2s wait before giving up if user never spoke
        timed_out_empty = (not self._speech_started) and len(self._speech_buf) >= max_wait_silent_frames
        done_speaking = self._speech_started and (
            self._silence_frames >= self.silence_tail_frames
            or len(self._speech_buf) >= self.max_utterance_frames
        )

        if done_speaking or timed_out_empty:
            if self._speech_started:
                res.utterance_pcm16 = b"".join(self._speech_buf)
            self.reset_to_idle()

        return res
