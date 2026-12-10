"""PCM/WAV utilities, rail-saturation mic detection, TTS markdown sanitizer, and Turkish spoken digit/intent parsers."""

from __future__ import annotations

import io
import math
import re
import wave
from math import gcd

import numpy as np
from scipy.signal import resample_poly

_TR_TRANS = str.maketrans("çğıöşüÇĞIİÖŞÜ", "cgiosucgiiosu")

_UNITS: dict[str, int] = {
    "sifir": 0,
    "bir": 1,
    "iki": 2,
    "uc": 3,
    "dort": 4,
    "bes": 5,
    "alti": 6,
    "yedi": 7,
    "sekiz": 8,
    "dokuz": 9,
}

_TENS: dict[str, int] = {
    "on": 10,
    "yirmi": 20,
    "otuz": 30,
    "kirk": 40,
    "elli": 50,
    "altmis": 60,
    "yetmis": 70,
    "seksen": 80,
    "doksan": 90,
}

_APPROVE_KEYWORDS = (
    "onayliyorum",
    "onayla",
    "evet",
    "kabul",
    "tamam",
    "uygula",
    "olur",
    "yap",
)

_REJECT_KEYWORDS = (
    "reddet",
    "red",
    "iptal",
    "hayir",
    "vazgec",
    "yapma",
    "onaylamiyorum",
    "istemiyorum",
)


def normalize_tr(text: str) -> str:
    """Lowercase and transliterate Turkish diacritics for resilient intent/digit matching."""
    return text.lower().translate(_TR_TRANS)


def pcm16_to_float32(pcm_bytes: bytes) -> np.ndarray:
    """Convert little-endian s16le PCM bytes to normalized [-1.0, 1.0] float32 mono array."""
    if not pcm_bytes:
        return np.zeros(0, dtype=np.float32)
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    arr = np.frombuffer(pcm_bytes[:usable], dtype="<i2").astype(np.float32)
    return arr / 32768.0


def float32_to_pcm16(arr: np.ndarray) -> bytes:
    """Convert [-1.0, 1.0] float32 audio samples to little-endian s16le PCM bytes."""
    clipped = np.clip(arr, -1.0, 0.999969)
    return (clipped * 32768.0).astype("<i2").tobytes()


def resample_pcm16(pcm_bytes: bytes, orig_sr: int, target_sr: int = 16000) -> bytes:
    """Resample mono s16le PCM from orig_sr to target_sr using polyphase filtering."""
    if orig_sr == target_sr or not pcm_bytes:
        return pcm_bytes
    samples = pcm16_to_float32(pcm_bytes)
    if len(samples) == 0:
        return b""
    g = gcd(orig_sr, target_sr)
    up = target_sr // g
    down = orig_sr // g
    resampled = resample_poly(samples, up, down)
    return float32_to_pcm16(resampled)


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    """Wrap raw s16le PCM into an in-memory RIFF WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def wav_bytes_to_pcm16_16k(audio_bytes: bytes) -> bytes:
    """Decode WAV bytes (or return raw PCM if no RIFF header) into mono 16 kHz s16le PCM."""
    if audio_bytes[:4] == b"RIFF":
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            frames = wf.readframes(wf.getnframes())
        if sw != 2:
            raise ValueError(f"Desteklenmeyen ornek genisligi: {sw * 8}-bit (16-bit bekleniyor)")
        arr = np.frombuffer(frames, dtype="<i2")
        if ch > 1:
            arr = arr.reshape(-1, ch).mean(axis=1).astype("<i2")
        pcm = arr.tobytes()
        return resample_pcm16(pcm, sr, 16000)
    return audio_bytes


def is_rail_saturated_or_dead(pcm_bytes: bytes) -> tuple[bool, str]:
    """Detect unplugged floating mics stuck at rail saturation (e.g., detached ACP_DMIC) or pure dead zero."""
    if len(pcm_bytes) < 640:
        return True, "insufficient_samples"
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    samples = np.frombuffer(pcm_bytes[:usable], dtype="<i2").astype(np.float64)
    rms = float(math.sqrt(np.mean(samples * samples)))
    peak = int(np.max(np.abs(samples)))
    dc_offset = abs(float(np.mean(samples)))
    if peak == 0 or (rms < 1.5 and peak <= 15):
        return True, f"dead_or_unplugged (rms={rms:.1f}, peak={peak})"
    if rms > 28000.0 and (peak >= 32760 or dc_offset > 20000.0):
        return True, f"rail_saturated (rms={rms:.1f}, peak={peak}, dc={dc_offset:.1f})"
    return False, f"ok (rms={rms:.1f}, peak={peak})"


def clean_text_for_tts(markdown_text: str) -> str:
    """Strip markdown syntax, code blocks, and URLs into natural speakable Turkish text."""
    text = re.sub(r"```[\s\S]*?```", " kod bloğu ", markdown_text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"(\d+(?:[.,]\d+)?)\s*°\s*[cC]", r"\1 derece", text)
    text = re.sub(r"\bGiB\b", "gigabayt", text)
    text = re.sub(r"\bMiB\b", "megabayt", text)
    text = re.sub(r"%(\d+)", r"yüzde \1", text)
    text = re.sub(r"(\d+)%", r"yüzde \1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_turkish_spoken_digits(text: str) -> str | None:
    """Extract a 4-digit PIN from numeric or spoken Turkish utterances."""
    digits_only = "".join(ch for ch in text if ch.isdigit())
    if len(digits_only) == 4:
        return digits_only

    tokens = re.findall(r"[a-z0-9]+", normalize_tr(text))
    extracted: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.isdigit():
            extracted.append(tok)
            i += 1
            continue
        if tok in _TENS:
            val = _TENS[tok]
            if i + 1 < len(tokens) and tokens[i + 1] in _UNITS:
                val += _UNITS[tokens[i + 1]]
                i += 2
            else:
                i += 1
            extracted.append(f"{val:02d}")
            continue
        if tok in _UNITS:
            extracted.append(str(_UNITS[tok]))
        i += 1

    joined = "".join(extracted)
    if len(joined) == 4:
        return joined
    if len(digits_only) > 4:
        m_spaced = re.search(r"(?<!\d)(\d(?:\s+\d){3})(?!\d)", text)
        if m_spaced:
            return re.sub(r"\s+", "", m_spaced.group(1))
        m = re.search(r"\b(\d{4})\b", text)
        if m:
            return m.group(1)
    return None


def parse_turkish_approval_intent(text: str) -> bool | None:
    """Return True if affirmative Turkish intent, False if negative, None if unclear."""
    norm = normalize_tr(text)
    words = set(re.findall(r"[a-z]+", norm))
    has_reject = any(k in words or k in norm for k in _REJECT_KEYWORDS)
    has_approve = any(k in words or k in norm for k in _APPROVE_KEYWORDS)
    if has_reject and not has_approve:
        return False
    if has_approve and not has_reject:
        return True
    if "hayir" in words or "iptal" in words or "reddet" in words:
        return False
    return None
