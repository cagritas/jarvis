# J.A.R.V.I.S. — Project Roadmap

This roadmap tracks every phase from raw laptop teardown and 3D CAD fabrication through local MoE model benchmarking, zero-trust runtime engineering, and autonomous multi-agent software orchestration.

---

## Phase 0: Hardware Teardown, Linux Hardening & 3D Wall Case *(Completed)*
- [x] Full disassembly and measurement of HP 89FC (`AMD Ryzen 7 5825U`, `Radeon Vega 8`) motherboard, cooling heatpipe, Wi-Fi antennas, and I/O ports ([`hardware_teardown/`](hardware_teardown/))
- [x] Xubuntu 24.04.5 LTS Minimal (`X11`, Linux `7.0.0-44-generic`) installation, display hotplug without internal eDP panel, passwordless LightDM kiosk setup, `zram0`, `2 GB tmpfs`, and PipeWire AEC ([`infra/phase0_bootstrap.sh`](infra/phase0_bootstrap.sh))
- [x] Linux-native UEFI BIOS update (`F.17` → **`F.23`, `EC 12.19`**) without Windows
- [x] Custom parametric `build123d` panoramic PETG showcase chassis + `3 mm` laser-cut acrylic panel + Wi-Fi dual-antenna integration (`-52 dBm`) ([`3Dprint/`](3Dprint/), [`cad/`](cad/))
- [x] **`32 GB DDR4-3200`** upgrade (`Slot 1`) and kernel **`24,576 MiB` (`24 GiB`) Vulkan GTT** unlock

---

## Phase 1: Local Cognitive Brain, Memory & Security Kernel *(Completed)*
- [x] Vulkan 1.4 `RADV RENOIR` inference stack (`llama-server` with Flash Attention, `q8_0` KV cache, `--load-mode none`)
- [x] 3-gear deterministic cognitive routing ([`brain/core/cortex_router.py`](brain/core/cortex_router.py)) + multi-step ReAct execution loop ([`brain/core/executive_loop.py`](brain/core/executive_loop.py))
- [x] Zero-Trust 3-tier Gatekeeper ([`brain/security/policy_engine.py`](brain/security/policy_engine.py), [`brain/security/bwrap_sandbox.py`](brain/security/bwrap_sandbox.py)):
  - **Tier 0:** Kernel `bubblewrap` (`--ro-bind / /`) read-only sandbox + sensitive file blocking
  - **Tier 1:** Execution pauses for unified `diff` preview approval
  - **Tier 2:** Ephemeral 4-digit `HMAC-SHA256` verification + immutable PostgreSQL `audit_trail`
- [x] 3-layer Hippocampus memory ([`brain/memory/hippocampus.py`](brain/memory/hippocampus.py), [`brain/memory/schema.sql`](brain/memory/schema.sql)):
  - Working memory + live hardware proprioception
  - Episodic & semantic vector search (`PostgreSQL 16 + pgvector` HNSW + local `bge-m3` `1024-dim`)
  - Temporal Knowledge Graph (`valid_from` / `superseded_by` fact evolution)
- [x] FastAPI + bidirectional `SynapseBus` WebSocket server & interactive CLI (`jarvis-cli`)

---

## Phase 2: Offline Voice Engine & Acoustic Biometrics *(Built, Verified & Toggleable)*
- [x] Wake-word detection (`openWakeWord`) + `Silero VAD` ([`brain/voice/`](brain/voice/))
- [x] Local Turkish STT (`faster-whisper-small` `int8`) + hybrid TTS (`edge-tts` / offline `Piper` `~340–430 ms`) + barge-in interruption
- [x] `SpeechBrain` (`spkrec-ecapa-voxceleb` 192-dim embedding) biometric gatekeeper (`0.8337` enrolled vs `0.3033` imposter cosine similarity)
- [x] Runtime toggle via `JARVIS_ENABLE_VOICE=false` to dedicate maximum RAM/CPU to local coding LLMs

---

## Phase 2.5 & 2.6: Inference Speedup, Model Tournament & Local-Only Foundation *(Completed)*
- [x] Immutable KV-cache session prefix preservation, concurrent `asyncio.gather` memory recall, `knowledge_cache`, and `procedural_playbooks`
- [x] Automated 7-dimension LLM benchmark suite across 13 model/config runs ([`docs/MODEL_BENCHMARK_REPORT.md`](docs/MODEL_BENCHMARK_REPORT.md))
- [x] **Crowned Dual-Model Fleet:**
  - Primary (`port 8081`): **`Qwen3-Coder-30B-A3B-Instruct (IQ4_XS)`** — **`35/35` score**, `10.42–11.31 tok/s`, `--parallel 2 --kv-unified`, persistent `--slot-save-path`
  - Sidecar (`port 8084`): **`Qwen3-1.7B (Q4_K_M)`** — **`173.9 ms` TTFT**, `17.75–18.45 tok/s` reflex & log compression (`19.22 / 24.0 GiB` combined GTT)
- [x] **`ai_mode="local_only"` default**: zero unprompted cloud dependencies, APU shared-PPT tuning, `sysctl` + `PostgreSQL` tuning, and `24/24` passing tests

---

## Phase 3: Native OpenGL ES 2.0 Android Kiosk HUD & USB Plug-and-Play *(Completed)*
- [x] Full-screen crimson living neural core interface with live cognitive state shifts (Crimson Idle → Amber Thinking → Cyan Deep Research → Crimson-White Streaming → Red Alert Gatekeeper)
- [x] Rebuilt from scratch as a **zero-WebView, `40 KB` Native OpenGL ES 2.0 APK** ([`android_hud/`](android_hud/)): **`60.85 FPS`**, **`18.5 MB` PSS RAM**, **`0.00%` janky frames** on Alcatel 1T 7 (`Mali-400 MP2`)
- [x] Direct USB `adb reverse tcp:8000` watchdog service (`jarvis-hud-usb.service`) with automatic APK version upgrade and LAN Zero-Trust token guard
- [ ] **Samsung Galaxy Note 3 IR Companion *(Hardware Standby)*:** `ConsumerIrManager` bridge already implemented inside `MainActivity.java`; ready for IR room/appliance control once docked

---

## Phase 4: Local AI Software Company Orchestration & CAD/GUI Automation *(Core Orchestrator Completed)*
- [x] **Code Intelligence & Isolated Sandbox Tools (`v4.6.0`):** AST Repo-Map generator (`code_intel`), `ripgrep` code search, `git worktree` isolated task branches, and network-disabled `bwrap --unshare-net` lint/test verification (`pytest`, `ruff`, `mypy`)
- [x] **JARVIS DevCompany Multi-Agent Orchestrator (`v5.0.0`, `brain/company/`):** PostgreSQL-backed persistent jobs (`Architect → Parallel Coders [2 slots] → 1.7B Analyst + QA Auto-Fix Loop [<=4 rounds] → Principal Reviewer → CEO Merge Gate`) driven 100% locally with compounding `engineering_lessons` and live Alcatel HUD state mirroring
- [ ] **Phase 5 (`v5.1.0`) Active Bridges:** `/studio` Web Mission Control UI & MacBook IDE MCP + OpenAI local model gateway
- [ ] **Parametric CAD (`build123d`) & Nightly Growth Mode (`v5.2.0`)**

---

## Phase 5: Presence Perception & Smart Home Integration *(Planned)*
- [ ] USB camera `MediaPipe` + `InsightFace` presence detection, proactive briefings & privacy screen blur
- [ ] Home Assistant / MQTT + Note 3 IR room automation & Dell homelab server orchestration

---

## Phase 6: Autonomous Nightly Growth Mode *(Planned)*
- [ ] Analyze `friction_logs` failures overnight, prototype new verified tools/skills in isolated `growth/*` branches, and present passing candidates for review
