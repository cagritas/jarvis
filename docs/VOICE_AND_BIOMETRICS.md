# Offline Voice Pipeline & Acoustic Speaker Biometrics (`brain/voice/`)

JARVIS includes a full local Turkish voice and acoustic security module (`JARVIS_ENABLE_VOICE=false` by default when dedicating RAM to 30B local engineering models, toggleable via `.env` / `systemd`):

1. **Low-CPU Wake Word & VAD ([`audio_io.py`](../brain/voice/audio_io.py)):** `openWakeWord` (`hey_jarvis_v0.1.onnx`) gated by `Silero VAD` (`threshold=0.50`) + saturation protection against unattached dmic noise.
2. **Offline Turkish Speech-to-Text:** `faster-whisper-small` (`int8`, `6` CPU threads) tuned for `~1.52–1.74s` warm transcription latency.
3. **Hybrid Turkish Text-to-Speech ([`tts_engine.py`](../brain/voice/tts_engine.py)):** Supports `edge-tts` (`tr-TR-AhmetNeural`) and fully offline **`Piper` (`tr_TR-dfki-medium`, `~341–432 ms` latency)** with sentence-chunked streaming and instant user **barge-in** cancellation.
4. **Acoustic Biometric Gatekeeper ([`biometrics.py`](../brain/voice/biometrics.py)):** Uses `SpeechBrain` (`spkrec-ecapa-voxceleb`, `192-dim` speaker embeddings) to enforce two-factor voice + cryptographic PIN approval on Tier 1/2 security actions (measured cosine separation: **`0.8337`** enrolled owner vs **`0.3033`** imposter speaker).
