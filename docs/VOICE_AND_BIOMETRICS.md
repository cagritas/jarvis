# Offline Voice Pipeline & Acoustic Speaker Biometrics (`brain/voice/`)

JARVIS includes a full local wake-word, speech-to-text, text-to-speech, and acoustic speaker authentication pipeline (`JARVIS_ENABLE_VOICE=false` by default when dedicating RAM to 30B local engineering models, toggleable via `/opt/jarvis/.env` or `brain[voice]` extras):

1. **Low-CPU Wake Word, Silero VAD & Barge-In ([`wakeword_vad.py`](../brain/voice/wakeword_vad.py), [`audio_utils.py`](../brain/voice/audio_utils.py)):**
   `openWakeWord` (`hey_jarvis_v0.1.onnx`) gated by `Silero VAD` (`threshold=0.50`) + rail-saturation detection (`is_rail_saturated_or_dead`) to reject noisy disconnected DMIC channels, plus consecutive-frame barge-in cancellation while TTS is playing.
2. **Offline Turkish Speech-to-Text ([`stt.py`](../brain/voice/stt.py)):**
   `faster-whisper-small` (`int8`, `6` CPU threads) tuned for `~1.52–1.74 s` warm transcription latency, paired with spoken-digit parsing (`parse_turkish_spoken_digits`) for hands-free PIN challenge resolution.
3. **Hybrid Neural & Offline Text-to-Speech ([`tts.py`](../brain/voice/tts.py), [`session_controller.py`](../brain/voice/session_controller.py)):**
   Supports low-latency neural `edge-tts` (`tr-TR-AhmetNeural`) and 100% offline **`Piper` (`tr_TR-dfki-medium`, `~341–432 ms` latency)** with sentence-chunked streaming.
4. **Acoustic Biometric Gatekeeper ([`biometrics.py`](../brain/voice/biometrics.py)):**
   Uses `SpeechBrain` (`spkrec-ecapa-voxceleb`, `192-dim` speaker embeddings) to enforce two-factor voice + cryptographic PIN approval on Tier 1/2 security actions (measured cosine separation: **`0.8337`** enrolled owner vs **`0.3033`** imposter speaker).
