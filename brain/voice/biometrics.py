"""Acoustic speaker verification (192-dim SpeechBrain ECAPA-TDNN on CPU) for Gatekeeper voice lock."""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

try:
    import torch
    import torchaudio

    # SpeechBrain <=1.1.x probes torchaudio.list_audio_backends() at import time
    if not hasattr(torchaudio, "list_audio_backends"):
        torchaudio.list_audio_backends = lambda: ["soundfile"]
except ImportError:
    torch = None  # type: ignore[assignment]
    torchaudio = None  # type: ignore[assignment]

from brain.voice.audio_utils import pcm16_to_float32, wav_bytes_to_pcm16_16k


@dataclass(slots=True)
class SpeakerCheckResult:
    verified: bool
    score: float
    threshold: float
    speaker_id: str
    enrolled: bool
    reason: str


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


class SpeakerVerifier:
    """Enrolls and verifies Çağrı's voiceprint using SpeechBrain ECAPA-TDNN embeddings."""

    def __init__(
        self,
        model_dir: Path = Path("/opt/jarvis/models/voice/ecapa-voxceleb"),
        voiceprints_dir: Path = Path("/opt/jarvis/data/voiceprints"),
        default_threshold: float = 0.65,
    ) -> None:
        self._model_dir = model_dir
        self._voiceprints_dir = voiceprints_dir
        self._default_threshold = default_threshold
        self._classifier: Any = None
        self._lock = asyncio.Lock()

    def ensure_loaded(self) -> None:
        if self._classifier is not None:
            return
        if torch is None:
            raise RuntimeError("PyTorch (brain[voice]) is required for ECAPA-TDNN biometrics.")
        try:
            from speechbrain.inference.speaker import EncoderClassifier
        except ImportError:
            from speechbrain.pretrained import EncoderClassifier  # type: ignore[no-redef]

        self._classifier = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb",
            savedir=str(self._model_dir),
            run_opts={"device": "cpu"},
        )

    @property
    def is_loaded(self) -> bool:
        return self._classifier is not None

    def _voiceprint_path(self, speaker_id: str) -> Path:
        safe = "".join(ch for ch in speaker_id.lower() if ch.isalnum() or ch in ("_", "-"))
        if not safe:
            raise ValueError("Gecersiz speaker_id.")
        return self._voiceprints_dir / f"{safe}.json"

    def _extract_embedding_sync(self, pcm16_16k: bytes) -> np.ndarray:
        self.ensure_loaded()
        f32 = pcm16_to_float32(pcm16_16k)
        if len(f32) < 8000:
            raise ValueError("Ses kaydi konusmaci dogrulamasi icin cok kisa (<0.5s).")
        wav_t = torch.from_numpy(f32).unsqueeze(0)
        with torch.no_grad():
            emb = self._classifier.encode_batch(wav_t)
        vec = emb.squeeze().cpu().numpy().astype(np.float32)
        norm = float(np.linalg.norm(vec))
        return (vec / norm) if norm > 0.0 else vec

    def get_profile_info(self, speaker_id: str = "cagri") -> dict[str, Any]:
        p = self._voiceprint_path(speaker_id)
        if not p.exists():
            return {"speaker_id": speaker_id, "enrolled": False, "sample_count": 0}
        data = json.loads(p.read_text(encoding="utf-8"))
        return {
            "speaker_id": speaker_id,
            "enrolled": True,
            "sample_count": len(data.get("embeddings", [])),
            "embedding_dim": len(data.get("centroid", [])),
            "updated_at": data.get("updated_at"),
        }

    def delete_profile(self, speaker_id: str) -> bool:
        p = self._voiceprint_path(speaker_id)
        if p.exists():
            p.unlink()
            return True
        return False

    def _enroll_sync(self, speaker_id: str, audio_items: list[bytes], replace: bool = False) -> dict[str, Any]:
        self._voiceprints_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self._voiceprints_dir, 0o700)
        except OSError:
            pass

        p = self._voiceprint_path(speaker_id)
        existing_embs: list[list[float]] = []
        if p.exists() and not replace:
            existing_embs = json.loads(p.read_text(encoding="utf-8")).get("embeddings", [])

        added = 0
        for item in audio_items:
            pcm = wav_bytes_to_pcm16_16k(item)
            if len(pcm) < 16000 * 2 * 1:  # >= 1.0s
                continue
            vec = self._extract_embedding_sync(pcm)
            existing_embs.append([float(x) for x in vec])
            added += 1

        if added == 0 or not existing_embs:
            raise ValueError("Kayit icin en az 1 saniye uzunlugunda gecerli bir ses ornegi gerekli.")

        mat = np.asarray(existing_embs, dtype=np.float32)
        centroid = mat.mean(axis=0)
        norm = float(np.linalg.norm(centroid))
        if norm > 0.0:
            centroid = centroid / norm

        payload = {
            "speaker_id": speaker_id,
            "embedding_dim": int(len(centroid)),
            "embeddings": existing_embs[-12:],  # Keep latest 12 enrollment samples max
            "centroid": [float(x) for x in centroid],
            "updated_at": datetime.now(UTC).isoformat(),
        }
        p.write_text(json.dumps(payload), encoding="utf-8")
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass

        return {
            "speaker_id": speaker_id,
            "enrolled": True,
            "samples_added": added,
            "total_samples": len(payload["embeddings"]),
            "embedding_dim": payload["embedding_dim"],
        }

    def _verify_sync(
        self,
        audio_bytes: bytes,
        speaker_id: str = "cagri",
        threshold: float | None = None,
    ) -> SpeakerCheckResult:
        eff_thresh = self._default_threshold if threshold is None else threshold
        p = self._voiceprint_path(speaker_id)
        if not p.exists():
            return SpeakerCheckResult(
                verified=False,
                score=0.0,
                threshold=eff_thresh,
                speaker_id=speaker_id,
                enrolled=False,
                reason=f"'{speaker_id}' icin ses izi kaydi bulunamadi. Once `jarvis-voice enroll` calistirin.",
            )

        data = json.loads(p.read_text(encoding="utf-8"))
        centroid = np.asarray(data["centroid"], dtype=np.float32)
        pcm = wav_bytes_to_pcm16_16k(audio_bytes)
        probe_vec = self._extract_embedding_sync(pcm)
        score = round(_cosine_similarity(probe_vec, centroid), 4)
        ok = score >= eff_thresh
        reason = (
            f"Ses dogrulandi (skor={score:.3f} >= {eff_thresh:.2f})"
            if ok
            else f"Ses eslesmedi (skor={score:.3f} < {eff_thresh:.2f})"
        )
        return SpeakerCheckResult(
            verified=ok,
            score=score,
            threshold=eff_thresh,
            speaker_id=speaker_id,
            enrolled=True,
            reason=reason,
        )

    async def enroll(self, speaker_id: str, audio_items: list[bytes], replace: bool = False) -> dict[str, Any]:
        async with self._lock:
            return await asyncio.to_thread(self._enroll_sync, speaker_id, audio_items, replace)

    async def verify(
        self,
        audio_bytes: bytes,
        speaker_id: str = "cagri",
        threshold: float | None = None,
    ) -> SpeakerCheckResult:
        async with self._lock:
            return await asyncio.to_thread(self._verify_sync, audio_bytes, speaker_id, threshold)
