# J.A.R.V.I.S. — 32 GB Local AI Wall-PC & OpenGL Neural Core HUD

[![Version v5.0.0](https://img.shields.io/badge/Version-v5.0.0-ff1f3d.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-ff1f3d.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](https://www.python.org/)
[![Vulkan 1.4](https://img.shields.io/badge/Vulkan-1.4%20RADV%20Renoir-AC162C.svg)](infra/brain_stack/systemd/jarvis-llm.service)
[![OpenGL ES 2.0](https://img.shields.io/badge/Android%20HUD-OpenGL%20ES%202.0%20%40%2061%20FPS-00e5ff.svg)](docs/ANDROID_OPENGL_HUD.md)
[![PostgreSQL pgvector](https://img.shields.io/badge/Memory-PostgreSQL%2016%20%2B%20pgvector-336791.svg)](brain/memory/schema.sql)
[![Tests](https://img.shields.io/badge/Tests-24%2F24%20Passing-00c48c.svg)](brain/tests/)

**JARVIS** is my end-to-end, self-hosted AI engineering workstation built by transforming a laptop motherboard (**AMD Ryzen 7 5825U + Radeon Vega 8**) into a **32 GB DDR4 (`24 GiB` Vulkan GTT) panoramic wall-mounted showcase PC**, paired with a **zero-cloud-dependency dual-LLM brain**, **Zero-Trust `bubblewrap` + HMAC Gatekeeper**, **3-layer `pgvector` temporal memory**, and a **custom 40 KB Native OpenGL ES 2.0 Android Kiosk HUD running at 61 FPS**.

---

## Visual Showcase

<p align="center">
  <img src="docs/images/hud_opengl_alcatel.png" alt="JARVIS Native OpenGL ES 2.0 Android HUD at 61 FPS" width="49%" />
  <img src="docs/images/case_01_panoramic.png" alt="3D-Printed Panoramic Wall Showcase Case Render" width="49%" />
</p>
<p align="center">
  <img src="docs/images/case_02_exploded.png" alt="Exploded CAD Assembly" width="49%" />
  <img src="docs/images/case_05_wall_view.png" alt="Wall-Mounted Frame Aesthetic" width="49%" />
</p>

> *Left:* Live capture from the USB-tethered Alcatel 1T 7 kiosk running the zero-WebView OpenGL ES 2.0 HUD (`60.85 FPS`, `18.5 MB` RAM, `0.00%` janky frames). *Right & Bottom:* Custom parametric PETG wall showcase chassis (`STL` / `STEP` / `DXF` included in [`3Dprint/`](3Dprint/)).

---

## Key Engineering Highlights

| Subsystem | Implementation | Measured Production Metric |
|---|---|---|
| **Primary Engineering Brain** | [`Qwen3-Coder-30B-A3B-Instruct (IQ4_XS)`](docs/MODEL_BENCHMARK_REPORT.md) on `llama.cpp` Vulkan `port 8081` (`--parallel 2 --kv-unified`) | **`35 / 35` benchmark score**, `10.42–11.31 tok/s`, `100.37 tok/s` prompt eval |
| **Fast Reflex & Log-Compressor** | [`Qwen3-1.7B (Q4_K_M)`](docs/MODEL_BENCHMARK_REPORT.md) co-resident sidecar on `port 8084` | **`173.9 ms` cold TTFT**, **`17.75–18.45 tok/s`**, `19.22 / 24.0 GiB` combined GTT |
| **Embeddings & Search** | Local `bge-m3-Q8_0` (`1024-dim`, `port 8083`) + containerized `SearXNG` (`port 8082`) | `82–182 ms` concurrent 1024-dim embedding, zero cloud search dependency |
| **Temporal & Self-Learning Memory** | [`PostgreSQL 16 + pgvector` HNSW](brain/memory/schema.sql) | Working + Episodic + Temporal Knowledge Graph (`valid_from` / `superseded_by`) + Playbooks |
| **Zero-Trust Gatekeeper** | Kernel [`bubblewrap` (`--ro-bind / /`)](brain/security/bwrap_sandbox.py) + 3-Tier Policy + 4-digit `HMAC-SHA256` | Autonomous Tier-0 reads, Diff-gated Tier-1 writes, Cryptographic Tier-2 deletes |
| **Autonomous AI Software Company** | [`brain/company/`](brain/company/) (`Architect → 2x Parallel Coders → 1.7B Analyst + QA → Principal Reviewer → CEO Gate`) | 100% offline `git worktree` + `--unshare-net` `bwrap`, compounding `pgvector` `engineering_lessons` |
| **Native OpenGL ES 2.0 HUD** | [`android_hud/`](android_hud/) pure Java + GLSL (`4` draw calls/frame, `40 KB` APK, `v5.0`) | **`60.85 FPS`** locked on Mali-400 MP2, **`18.5 MB` RAM**, live DevCompany stage mirroring |
| **Hardware & Wall Chassis** | HP 89FC (`BIOS F.23` updated on Linux), `32 GB DDR4-3200`, `amdgpu.gttsize=24576` | `47.8°C` idle (`0 RPM` passive silent), `63.9°C` under full dual-LLM stress |

---

## System Architecture

```mermaid
flowchart TB
    User["Clients: CLI / WebSocket / Voice / Android HUD"] -->|"LAN Zero-Trust CIDR + X-Jarvis-Token"| API["FastAPI + SynapseBus (port 8000)"]
    API --> Router["CortexRouter (<1ms deterministic, ai_mode=local_only)"]

    Router -->|"Trivial Reflex & Log Compression"| FastLLM["llama-server: Qwen3-1.7B-Q4_K_M (Vulkan0 :8084)"]
    Router -->|"Engineering, Tools & Multi-Step ReAct"| PrimaryLLM["llama-server: Qwen3-Coder-30B-A3B IQ4_XS (Vulkan0 :8081, --parallel 2)"]
    Router -->|"Explicit Cloud Escalation (Opt-In)"| Cloud["Antigravity / Gemini CLI (Read-Only Sandbox)"]

    PrimaryLLM --> Gate["Zero-Trust Gatekeeper (Tier 0 bwrap RO | Tier 1 Diff | Tier 2 HMAC-SHA256)"]
    Gate --> Tools["Tools: Hardware Telemetry, SearXNG+PDF, Workspace/Git, Memory Graph"]

    API <--> Hippo["Hippocampus Memory (bge-m3 :8083 + PostgreSQL 16 pgvector HNSW)"]
    API -->|"SynapseBus ?mode=hud + sys.lifecycle"| HUD["Native OpenGL ES 2.0 Android HUD (USB adb reverse / LAN)"]
```

---

## Repository Structure

```text
.
├── brain/                       # Python 3.12 Async Cognitive Brain, API, Memory & Security Kernel
│   ├── api/                     # FastAPI server, SynapseBus WebSocket hub, wire protocol
│   ├── core/                    # CortexRouter, ExecutiveLoop, Persona, Hardware Proprioception
│   ├── memory/                  # PostgreSQL + pgvector HNSW schema, bge-m3 embedder, temporal graph
│   ├── security/                # 3-Tier PolicyEngine, HMAC-SHA256 challenge, bwrap kernel sandbox
│   ├── tools/                   # Hardware inspector, SearXNG+PDF, fs/git ops, memory ops, cloud bridge
│   ├── voice/                   # Optional offline Turkish pipeline (openWakeWord, Whisper, Piper, ECAPA)
│   ├── hud/                     # Browser fallback HUD assets (/hud/)
│   └── tests/                   # 24 automated unit & integration tests (pytest)
├── android_hud/                 # Pure Native OpenGL ES 2.0 Android Kiosk APK (40 KB, minSdk 21)
│   └── src/com/jarvis/hud/      # JarvisGLRenderer (GLSL), SynapseWsClient (RFC-6455), MainActivity, IR ready
├── infra/                       # System provisioning, Vulkan llama.cpp setup, udev & systemd services
│   ├── phase0_bootstrap.sh      # Host OS hardening, zram0, tmpfs, AppArmor bwrap, PipeWire AEC
│   └── brain_stack/             # Docker Compose (pgvector + SearXNG), bench_models.py, systemd units
├── cad/ & 3Dprint/              # Parametric build123d CAD scripts, STL/STEP/DXF laser files, print guides
├── hardware_teardown/           # Teardown measurement spreadsheets and assembly guides
└── docs/                        # Deep-dive technical documentation, benchmarks & visual gallery
```

---

## Documentation Deep-Dives

- **[Architecture & Zero-Trust Design](docs/ARCHITECTURE.md)** — Dual-LLM routing (`local_only`), `SynapseBus`, `bubblewrap` kernel sandboxing, Tier 1/2 Gatekeeper, and temporal knowledge graphs.
- **[Local LLM Tournament & Stress Benchmark Report](docs/MODEL_BENCHMARK_REPORT.md)** — Full 13-run empirical comparison across `Qwen3-Coder-30B-A3B`, `gpt-oss-20b`, `Qwen3-30B-2507`, `Gemma-4-26B`, `GLM-4.7-Flash`, `Qwen3.5-35B`, and 4B/1.7B sidecars, plus APU power & OS tuning.
- **[Native OpenGL ES 2.0 Android HUD](docs/ANDROID_OPENGL_HUD.md)** — Eliminating WebView stalls on low-end ARMv7 tablets with 4 batched GLSL draw calls (`61 FPS` / `18.5 MB` RAM) + USB plug-and-play `adb reverse`.
- **[Hardware Teardown, BIOS Flash & 3D Case](docs/HARDWARE_AND_CASE.md)** — Converting an HP 89FC laptop, Linux UEFI BIOS flashing, `24 GiB` GTT unlock, and PETG wall showcase fabrication.
- **[Offline Voice Engine & Speaker Biometrics](docs/VOICE_AND_BIOMETRICS.md)** — `openWakeWord`, `faster-whisper-small`, `Piper` TTS, barge-in, and `ECAPA-TDNN` 192-dim acoustic authentication.
- **[Project Roadmap](ROADMAP.md)** — Completed phases and upcoming Multi-Agent Local Software Company orchestration (`Architect → Coder → QA → Reviewer`).
- **[Changelog & Release History](CHANGELOG.md)** — Semantic Versioning milestone log from initial hardware conversion (`v0.1.0`) through the Dual-LLM Local Fleet (`v4.5.0`).

---

## Quickstart & Deployment

### 1. Host Prerequisites & Configuration
```bash
cp .env.example .env
# Edit .env with your PostgreSQL password and preferred settings
```

- Run [`infra/phase0_bootstrap.sh`](infra/phase0_bootstrap.sh) and [`infra/brain_stack/preflight_32gb_and_uma.sh`](infra/brain_stack/preflight_32gb_and_uma.sh) on Ubuntu/Xubuntu 24.04+ to unlock `amdgpu.gttsize=24576`, `zram0`, and `bwrap` AppArmor rules.
- Build/install `llama-server` with Vulkan support via [`infra/brain_stack/install_llama_vulkan.sh`](infra/brain_stack/install_llama_vulkan.sh).

### 2. Deploy Brain Stack & Services
```bash
# Sync brain package, PostgreSQL + pgvector + SearXNG containers, and systemd services
./infra/brain_stack/deploy_brain.sh
```

### 3. Build & Install Native OpenGL Android HUD
```bash
# Compiles with Android SDK build-tools (aapt2 + javac + d8 + zipalign + apksigner) -> 40 KB APK
./android_hud/build_and_install.sh
```

### 4. Run Automated Tests & Model Benchmark Suite
```bash
# Run the full 24-test unit & integration suite
pytest brain/tests -v

# Re-run the 7-dimension LLM benchmark suite against any GGUF model
python3 infra/brain_stack/bench_models.py --slug my_model --model /opt/jarvis/models/model.gguf
```

---

## Author

**Cagri Tas** — [@cagritas](https://github.com/cagritas) · `tascagri@icloud.com`
