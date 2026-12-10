"""Tests for Phase 2 voice stack: Turkish digit/intent parser, VAD barge-in, Piper+Whisper, & ECAPA-TDNN."""

from __future__ import annotations

import math
import struct
import uuid
from pathlib import Path

import pytest

from brain.voice.audio_utils import (
    clean_text_for_tts,
    is_rail_saturated_or_dead,
    parse_turkish_approval_intent,
    parse_turkish_spoken_digits,
    wav_bytes_to_pcm16_16k,
)
from brain.voice.biometrics import SpeakerVerifier
from brain.voice.stt import TurkishSTTEngine
from brain.voice.tts import HybridTurkishTTS
from brain.voice.wakeword_vad import FRAME_SAMPLES_16K, WakeWordVADTracker


def test_turkish_spoken_digits_and_approval_intent() -> None:
    assert parse_turkish_spoken_digits("8 3 2 8") == "8328"
    assert parse_turkish_spoken_digits("Onay kodu: sekiz üç iki sekiz.") == "8328"
    assert parse_turkish_spoken_digits("seksen üç yirmi sekiz") == "8328"
    assert parse_turkish_spoken_digits("sıfır bir iki üç") == "0123"
    assert parse_turkish_spoken_digits("on iki otuz dört") == "1234"
    assert parse_turkish_spoken_digits("Onay kodu 8 3 2 8, 3 boyutlu yazici") == "8328"
    assert parse_turkish_spoken_digits("kod yok") is None

    assert parse_turkish_approval_intent("Evet onaylıyorum yap") is True
    assert parse_turkish_approval_intent("Hayır iptal et, reddet") is False
    assert parse_turkish_approval_intent("bugün hava nasıl") is None


def test_clean_text_for_tts_and_mic_rail_detection() -> None:
    cleaned = clean_text_for_tts("**CPU**: `45.2°C`, RAM %70, https://example.com")
    assert "45.2 derece" in cleaned
    assert "yüzde 70" in cleaned
    assert "https://" not in cleaned
    assert "**" not in cleaned

    # Detached ACP_DMIC floats near full-scale +-32768
    saturated = struct.pack("<800h", *([32767, -32768] * 400))
    is_bad, reason = is_rail_saturated_or_dead(saturated)
    assert is_bad
    assert "rail_saturated" in reason

    healthy = struct.pack("<800h", *[int(3000 * math.sin(i * 0.2)) for i in range(800)])
    is_bad_h, _ = is_rail_saturated_or_dead(healthy)
    assert not is_bad_h


def test_barge_in_cancels_assistant_speaking() -> None:
    class FakeOWW:
        def predict(self, _arr):
            return {"hey_jarvis": 0.0}

    class FakeVAD:
        def __init__(self, prob: float) -> None:
            self.prob = prob

        def __call__(self, _tensor, _sr):
            class _Item:
                def __init__(self, v: float) -> None:
                    self._v = v

                def item(self) -> float:
                    return self._v

            return _Item(self.prob)

    vad = FakeVAD(0.92)
    tracker = WakeWordVADTracker(oww_model=FakeOWW(), vad_model=vad, barge_in_consec_frames=4)
    tracker.assistant_speaking = True
    frame = struct.pack(f"<{FRAME_SAMPLES_16K}h", *([1500] * FRAME_SAMPLES_16K))

    # Each 80ms frame has two 32ms VAD windows -> 2 frames (4 windows >= 0.65) triggers barge_in
    r1 = tracker.feed_pcm16_frame(frame)
    r2 = tracker.feed_pcm16_frame(frame)
    assert r1.barge_in or r2.barge_in
    assert not tracker.assistant_speaking


@pytest.mark.asyncio
async def test_local_piper_tts_whisper_stt_and_ecapa_biometrics() -> None:
    piper_path = Path("/opt/jarvis/models/voice/piper/tr_TR-dfki-medium.onnx")
    whisper_dir = Path("/opt/jarvis/models/voice/whisper-small-ct2")
    ecapa_dir = Path("/opt/jarvis/models/voice/ecapa-voxceleb")
    if not (piper_path.exists() and (whisper_dir / "model.bin").exists() and ecapa_dir.exists()):
        pytest.skip("Phase 2 voice models are only installed on jarvis host")

    # 0. Real openWakeWord ONNX + Silero VAD tracker instantiation and 80ms frame processing
    tracker = WakeWordVADTracker(oww_model_path=Path("/opt/jarvis/models/voice/openwakeword/hey_jarvis_v0.1.onnx"))
    silence_frame = b"\x00" * (FRAME_SAMPLES_16K * 2)
    step = tracker.feed_pcm16_frame(silence_frame)
    assert not step.wakeword_detected
    assert not step.barge_in

    # 1. Local Piper Turkish TTS -> WAV
    tts = HybridTurkishTTS(piper_model_path=piper_path, default_mode="local")
    tts_res1 = await tts.synthesize("Merhaba Jarvis, bugun sistem sicakligini kontrol et.", mode="local")
    assert tts_res1 is not None and len(tts_res1.wav_bytes) > 4000
    assert tts_res1.engine_used == "piper_local"

    # 2. faster-whisper Turkish STT round-trip
    stt = TurkishSTTEngine(model_dir=whisper_dir, cpu_threads=4)
    pcm_owner_1 = wav_bytes_to_pcm16_16k(tts_res1.wav_bytes)
    stt_res = await stt.transcribe(pcm_owner_1)
    norm_txt = stt_res.text.lower()
    assert "sistem" in norm_txt or "kontrol" in norm_txt or "merhaba" in norm_txt

    # 3. SpeechBrain ECAPA-TDNN enrollment + genuine vs distinct voice separation
    verifier = SpeakerVerifier(model_dir=ecapa_dir, voiceprints_dir=Path("/opt/jarvis/data/voiceprints"))
    test_spk = f"pytest_spk_{uuid.uuid4().hex[:8]}"
    try:
        tts_res2 = await tts.synthesize("Uc boyutlu yazici ve Linux guvenlik ayarlarini hazirla.", mode="local")
        assert tts_res2 is not None
        pcm_owner_2 = wav_bytes_to_pcm16_16k(tts_res2.wav_bytes)
        await verifier.enroll(test_spk, [pcm_owner_1, pcm_owner_2], replace=True)

        # Probe with a 3rd sentence from the SAME voice -> must VERIFY
        tts_probe_same = await tts.synthesize("Dort haneli guvenlik kodunu simdi onayliyorum.", mode="local")
        assert tts_probe_same is not None
        same_res = await verifier.verify(wav_bytes_to_pcm16_16k(tts_probe_same.wav_bytes), speaker_id=test_spk)
        assert same_res.enrolled
        assert same_res.verified, f"Same speaker expected verified, got {same_res}"

        # Probe with synthetic mismatched pitch/formant voice wave -> must REJECT
        impostor_samples = []
        for i in range(16000 * 2):
            v = int(6000 * math.sin(2 * math.pi * 310.0 * i / 16000.0) * (0.5 + 0.5 * math.sin(2 * math.pi * 6.0 * i / 16000.0)))
            impostor_samples.append(v)
        impostor_pcm = struct.pack(f"<{len(impostor_samples)}h", *impostor_samples)
        imp_res = await verifier.verify(impostor_pcm, speaker_id=test_spk)
        assert not imp_res.verified, f"Impostor expected rejected, got {imp_res}"
        assert (same_res.score - imp_res.score) >= 0.15
    finally:
        verifier.delete_profile(test_spk)
