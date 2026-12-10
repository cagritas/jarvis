#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "ERROR: Run install_voice_models.sh with sudo." >&2
  exit 1
fi

echo "=== 1. APT AUDIO LIBRARIES & ALC236 SPEAKER UNMUTE ==="
DEBIAN_FRONTEND=noninteractive apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  libsndfile1 portaudio19-dev espeak-ng ffmpeg alsa-utils pulseaudio-utils

amixer -c 1 sset Speaker 80% unmute 2>/dev/null || true

echo "=== 2. DIRECTORIES & PERMISSIONS ==="
mkdir -p /opt/jarvis/models/voice/{openwakeword,piper,whisper-small-ct2,ecapa-voxceleb}
mkdir -p /opt/jarvis/data/voiceprints
chown -R cagri:cagri /opt/jarvis/models/voice /opt/jarvis/data/voiceprints
chmod 700 /opt/jarvis/data/voiceprints

echo "=== 3. INSTALL CPU-ONLY PYTORCH + PHASE 2 VOICE PACKAGES IN /opt/jarvis/venv ==="
sudo -u cagri /opt/jarvis/venv/bin/pip install --upgrade pip -q
sudo -u cagri /opt/jarvis/venv/bin/pip install -q \
  --index-url https://download.pytorch.org/whl/cpu \
  torch torchaudio

sudo -u cagri /opt/jarvis/venv/bin/pip install -q \
  "huggingface-hub>=0.24,<1.0" \
  "pypdf>=5.0.0" \
  "faster-whisper>=1.1.0" \
  "onnxruntime>=1.18.0" \
  "scikit-learn>=1.5.0" \
  "tqdm>=4.66.0" \
  "silero-vad>=5.1" \
  "edge-tts>=7.0.0" \
  "piper-tts>=1.8.0" \
  "speechbrain>=1.0.0" \
  "soundfile>=0.12.1" \
  "scipy>=1.13.0" \
  "numpy>=1.26.0"

# Install openwakeword without tflite-runtime (unreleased on Python 3.12; we use ONNX runtime)
sudo -u cagri /opt/jarvis/venv/bin/pip install -q --no-deps "openwakeword>=0.6.0"

echo "=== 4. DOWNLOAD OPENWAKEWORD ONNX MODELS ==="
OWW_DIR="/opt/jarvis/models/voice/openwakeword"
for f in melspectrogram.onnx embedding_model.onnx hey_jarvis_v0.1.onnx; do
  if [ ! -s "${OWW_DIR}/${f}" ]; then
    sudo -u cagri curl -fL --retry 3 -o "${OWW_DIR}/${f}" \
      "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/${f}"
  fi
done

sudo -u cagri /opt/jarvis/venv/bin/python - <<'PY'
import shutil
from pathlib import Path
import openwakeword

pkg_models = Path(openwakeword.__file__).resolve().parent / "resources" / "models"
pkg_models.mkdir(parents=True, exist_ok=True)
src_dir = Path("/opt/jarvis/models/voice/openwakeword")
for fname in ("melspectrogram.onnx", "embedding_model.onnx", "hey_jarvis_v0.1.onnx"):
    shutil.copy2(src_dir / fname, pkg_models / fname)
print("Copied openWakeWord ONNX models into:", pkg_models)
PY

echo "=== 5. DOWNLOAD PIPER OFFLINE TURKISH TTS VOICE ==="
PIPER_DIR="/opt/jarvis/models/voice/piper"
for ext in onnx onnx.json; do
  if [ ! -s "${PIPER_DIR}/tr_TR-dfki-medium.${ext}" ]; then
    sudo -u cagri curl -fL --retry 3 -o "${PIPER_DIR}/tr_TR-dfki-medium.${ext}" \
      "https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR/dfki/medium/tr_TR-dfki-medium.${ext}"
  fi
done

echo "=== 6. DOWNLOAD & WARM-LOAD WHISPER, SILERO VAD, ECAPA-TDNN & PIPER ==="
sudo -u cagri /opt/jarvis/venv/bin/python - <<'PY'
import io
import wave
import torch
import torchaudio

# Compatibility shim for SpeechBrain on newer torchaudio builds
if not hasattr(torchaudio, "list_audio_backends"):
    torchaudio.list_audio_backends = lambda: ["soundfile"]

from huggingface_hub import snapshot_download
from faster_whisper import WhisperModel
from piper import PiperVoice
from silero_vad import load_silero_vad
from openwakeword.model import Model as OWWModel
from speechbrain.inference.speaker import EncoderClassifier

whisper_dir = "/opt/jarvis/models/voice/whisper-small-ct2"
print("Downloading Systran/faster-whisper-small...")
snapshot_download(
    repo_id="Systran/faster-whisper-small",
    local_dir=whisper_dir,
)
print("Loading WhisperModel (int8 CPU)...")
w = WhisperModel(whisper_dir, device="cpu", compute_type="int8", cpu_threads=6)
del w

print("Warm-loading Silero VAD (onnx=True)...")
vad = load_silero_vad(onnx=True)
del vad

print("Warm-loading openWakeWord hey_jarvis_v0.1...")
oww = OWWModel(
    wakeword_models=["/opt/jarvis/models/voice/openwakeword/hey_jarvis_v0.1.onnx"],
    inference_framework="onnx",
)
del oww

print("Warm-loading Piper tr_TR-dfki-medium...")
pv = PiperVoice.load("/opt/jarvis/models/voice/piper/tr_TR-dfki-medium.onnx")
buf = io.BytesIO()
with wave.open(buf, "wb") as wf:
    pv.synthesize_wav("Merhaba Jarvis", wf)
print("Piper test WAV bytes:", len(buf.getvalue()))
del pv

print("Warm-loading SpeechBrain ECAPA-TDNN...")
enc = EncoderClassifier.from_hparams(
    source="speechbrain/spkrec-ecapa-voxceleb",
    savedir="/opt/jarvis/models/voice/ecapa-voxceleb",
    run_opts={"device": "cpu"},
)
emb = enc.encode_batch(torch.zeros(1, 16000))
print("ECAPA embedding shape:", tuple(emb.shape))
del enc
PY

echo "=== ALL PHASE 2 VOICE MODELS INSTALLED & VERIFIED ==="
