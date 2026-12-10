# J.A.R.V.I.S. — Autonomous Local AI Software Company & Edge Systems Workstation

[![CI](https://img.shields.io/github/actions/workflow/status/cagritas/jarvis/ci.yml?branch=main&label=CI&color=00c48c)](https://github.com/cagritas/jarvis/actions/workflows/ci.yml)
[![Version v5.0.1](https://img.shields.io/badge/Version-v5.0.1-ff1f3d.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-3776AB.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](https://www.python.org/)
[![Vulkan 1.4 MoE](https://img.shields.io/badge/Vulkan-1.4%20RADV%20Renoir-AC162C.svg)](infra/brain_stack/systemd/jarvis-llm.service)
[![OpenGL ES 2.0](https://img.shields.io/badge/Android%20HUD-OpenGL%20ES%202.0%20%40%2061%20FPS-00e5ff.svg)](docs/ANDROID_OPENGL_HUD.md)
[![PostgreSQL pgvector](https://img.shields.io/badge/Memory-PostgreSQL%2016%20%2B%20pgvector-336791.svg)](brain/memory/schema.sql)

**JARVIS** is a full-stack, zero-cloud-dependency **Autonomous AI Software Company & Local LLM Workstation** that I architected, benchmarked, and built from raw hardware up through kernel optimization, multi-agent orchestration, bi-temporal vector memory, acoustic biometrics, and a custom **61 FPS OpenGL ES 2.0** kiosk interface.

> **Engineering Goal:** Eliminate cloud AI lock-in by running an autonomous **`Architect -> 2x Parallel Coders -> 1.7B Log Analyst + QA Auto-Fix -> Principal Reviewer -> CEO Merge Gate`** engineering pipeline on a single **32 GB shared-memory AMD Ryzen 7 5825U APU** mounted inside a custom **3D-printed panoramic wall showcase**, with kernel-enforced `bubblewrap` sandboxing (`--unshare-net`) and deterministic hardware telemetry.

---

## Visual Showcase

<p align="center">
  <img src="docs/images/hud_opengl_alcatel.png" alt="JARVIS Native OpenGL ES 2.0 Android HUD at 61 FPS" width="49%" />
  <img src="docs/images/chassis_01_panoramic.png" alt="Parametric 3D-Printed Panoramic Wall-PC Chassis" width="49%" />
</p>
<p align="center">
  <img src="docs/images/chassis_02_exploded.png" alt="Exploded Multi-Layer CAD Assembly" width="49%" />
  <img src="docs/images/chassis_05_wall_profile.png" alt="Wall-Mounted Showcase Profile" width="49%" />
</p>

> *Top-Left:* Live 61 FPS capture from a USB-tethered Alcatel 1T 7 (`Mali-400 MP2`, `18.5 MB` RAM, `0.00%` jank) driven by 4 batched GLSL ES 1.00 draw calls. *Right & Bottom:* Parametric PETG wall chassis (`~242 g` support-free print) with dust-shielded exhaust chimney and mechanical side-cam power plunger ([`hardware/`](hardware/)).

---

## Key AI & Systems Engineering Highlights

| Domain | Architecture & Implementation | Verified Production Metrics |
|---|---|---|
| **Dual-LLM MoE Fleet** | [`Qwen3-Coder-30B-A3B-Instruct (IQ4_XS)`](docs/MODEL_BENCHMARK_REPORT.md) (`:8081`, `--parallel 2 --kv-unified`) + co-resident [`Qwen3-1.7B (Q4_K_M)`](docs/MODEL_BENCHMARK_REPORT.md) (`:8084`) | **`35 / 35` score** across 13 empirical runs · `10.42–11.31 tok/s` (`30B`) + **`173.9 ms` TTFT** / `18.45 tok/s` (`1.7B`) · `19.22 / 24.0 GiB` combined GTT |
| **5-Agent DevCompany** | [`brain/company/`](brain/company/) (`Architect -> 2x Coders -> QA -> Reviewer -> CEO Gate`) with shared leading KV-prefix (`cache_prompt: true`) | Live offline E2E mission (`token_guard`): **completed in `239.4 s`** · **`92 / 100` Principal Reviewer score** · `ruff` + `5/5` `pytest` passing on merged `main` |
| **AST Code Intelligence** | [`code_intel.py`](brain/company/code_intel.py) + [`code_intel_ops.py`](brain/tools/code_intel_ops.py) (`build_repo_map`, `read_symbol`, `search_code`) | Ranks files by import centrality & slices exact AST symbol ranges to fit large repositories cleanly inside `16K`/slot local KV budgets |
| **Two-Zone Zero-Trust Sandbox** | [`worktree_sandbox.py`](brain/company/worktree_sandbox.py) + [`bwrap_sandbox.py`](brain/security/bwrap_sandbox.py) + [`policy_engine.py`](brain/security/policy_engine.py) | Isolated `git worktree` + `bwrap --ro-bind / / --unshare-net` during autonomous coding/QA; single **Tier-1 CEO Merge Gate** & **Tier-2 `HMAC-SHA256`** locks |
| **3-Layer Temporal Memory** | [`PostgreSQL 16 + pgvector`](brain/memory/schema.sql) HNSW + local `bge-m3-Q8_0` (`1024-dim`, `:8083`) | Bi-temporal facts (`valid_from` / `superseded_by`), `knowledge_cache`, `procedural_playbooks`, and self-learning **`engineering_lessons`** |
| **Offline Voice & Biometrics** | [`brain/voice/`](brain/voice/) (`openWakeWord`, `Silero VAD`, `faster-whisper`, `Piper TTS`, `ECAPA-TDNN`) | Full-duplex barge-in, `~341–432 ms` offline TTS, **`0.8337` vs `0.3033`** 192-dim cosine speaker auth |
| **61 FPS OpenGL ES 2.0 HUD** | [`android_hud/`](android_hud/) pure Java + GLSL ES 1.00 (`4` batched draw calls, `40 KB` APK) | **`60.85 FPS`**, **`18.96 MB` PSS RAM**, `0.00%` jank, custom RFC-6455 WebSocket client, USB `adb reverse` daemon |
| **Hardware & Kernel Tuning** | HP `89FC` (`Ryzen 7 5825U`), Linux UEFI BIOS flash (`F.23`), `amdgpu.gttsize=24576`, `EPP=balance_performance` | `47.8°C` idle (`0 RPM` passive) · `63.9°C` under full dual-LLM + embedding stress |

---

## System Architecture

```mermaid
flowchart TB
    User["Clients: WebSocket CLI / IDE / REST / Android HUD"] -->|"LAN CIDR + X-Jarvis-Token"| API["FastAPI + SynapseBus (:8000)"]
    API --> Router["CortexRouter (<1 ms deterministic, ai_mode=local_only)"]
    API --> Company["DevCompany Orchestrator (PostgreSQL FSM + KV Prefix Pinning)"]

    Router -->|"Gear 1 Reflex"| FastLLM["llama-server: Qwen3-1.7B Q4_K_M (:8084)"]
    Router -->|"Gear 2 Tools & CodeIntel"| PrimaryLLM["llama-server: Qwen3-Coder-30B-A3B IQ4_XS (:8081, --parallel 2)"]
    Router -->|"Gear 3 Opt-In Cloud"| Cloud["Optional Cloud Bridge (Read-Only Sandbox)"]

    Company -->|"Architect / 2x Coders / QA / Reviewer"| PrimaryLLM
    Company -->|"Noisy Log Distillation (<350 tok)"| FastLLM
    Company -->|"Isolated Branch + --unshare-net"| Sandbox["Git Worktree + Bubblewrap RO Cage"]
    PrimaryLLM --> Gate["Zero-Trust Gatekeeper (Tier 0 RO | Tier 1 Diff | Tier 2 HMAC-SHA256)"]
    Sandbox -->|"Single Approved Merge"| Gate

    API <--> Hippo["Hippocampus (bge-m3 :8083 + pgvector HNSW + engineering_lessons)"]
    API -->|"SynapseBus (?mode=hud & company.stage)"| HUD["61 FPS Native OpenGL ES 2.0 Android HUD"]
```

---

## Build It Yourself — 15-Minute Software Quickstart

You do **not** need the custom 3D wall case or Android tablet to run JARVIS. All core AI, memory, sandboxing, and multi-agent engineering capabilities run on any Ubuntu/Debian Linux host with `16 GB` or `32 GB+` RAM (or on macOS/Linux in unit-test/API mode):

```bash
# 1. Clone and install core Python brain + dev tools (Ruff, pytest, mypy)
git clone https://github.com/cagritas/jarvis.git
cd jarvis
make setup

# 2. Configure local environment
cp .env.example .env
# Edit .env with your PostgreSQL password

# 3. Start PostgreSQL 16 + pgvector & SearXNG containers
make docker-up

# 4. Run full automated test & lint suite (no GPU or GGUF weights needed — mocked inference + real git worktree/bwrap tests)
make lint && make test
```

**To run live 100% local LLM inference on Ubuntu/Linux:**
1. *(Optional AMD Ryzen APU)* Run `sudo ./infra/phase0_bootstrap.sh` and `sudo ./infra/brain_stack/preflight_32gb_and_uma.sh` to unlock `24 GiB` Vulkan GTT (`amdgpu.gttsize=24576`), `zram0`, and `bwrap` AppArmor.
2. Build Vulkan `llama-server` (`./infra/brain_stack/install_llama_vulkan.sh`) and install `ripgrep`/`ruff`/`mypy` (`./infra/brain_stack/install_dev_toolchain.sh`).
3. Download the quantized GGUF fleet (`--tier 32gb` or `--tier 16gb`):
   ```bash
   ./infra/brain_stack/download_gguf_models.sh --tier 32gb --dest /opt/jarvis/models
   ```
4. Deploy systemd units (`./infra/brain_stack/deploy_brain.sh`) or start the FastAPI brain directly (`PYTHONPATH=. .venv/bin/uvicorn brain.api.server:app --port 8000`).

### Run an Autonomous AI Software Company Mission

```bash
# Register any local git repository
curl -X POST http://127.0.0.1:8000/v1/company/projects \
  -H "Content-Type: application/json" \
  -d '{"slug":"my_service","repo_path":"/opt/jarvis/workspaces/projects/my_service","test_cmd":["pytest","-q"],"lint_cmd":["ruff","check","."]}'

# Launch a multi-agent engineering mission (Architect -> 2x Coders -> 1.7B + QA -> Reviewer)
curl -X POST http://127.0.0.1:8000/v1/company/missions \
  -H "Content-Type: application/json" \
  -d '{"project_slug":"my_service","title":"Fix bucket cap & add metrics","brief":"Fix refill cap overflow in limiter.py, add metrics.py, and update pytest coverage."}'

# Inspect progress, diff & Principal Reviewer score -> approve final merge at the CEO Gate
curl -s http://127.0.0.1:8000/v1/company/missions/<MISSION_ID>
curl -X POST http://127.0.0.1:8000/v1/company/missions/<MISSION_ID>/approve \
  -H "Content-Type: application/json" -d '{"approved":true}'
```

For full walkthroughs across `16 GB`, `32 GB`, and `64 GB+` systems, see **[Step-by-Step DIY Build Guide](docs/DIY_BUILD_GUIDE.md)**.

---

## Repository Structure

```text
.
├── .github/workflows/ci.yml     # Automated Ruff lint + pytest CI on push & pull requests
├── Makefile                     # One-command setup, lint, test, model download & APK build
├── brain/                       # Python 3.12 Async Cognitive Brain, DevCompany & Security Kernel
│   ├── api/                     # FastAPI server, SynapseBus WebSocket hub, wire protocol
│   ├── company/                 # 5-agent DevCompany orchestrator, AST RepoMap, Git Worktree sandbox
│   ├── core/                    # Deterministic CortexRouter, ExecutiveLoop, Persona, Proprioception
│   ├── memory/                  # PostgreSQL 16 + pgvector HNSW schema, bge-m3 embedder, temporal graph
│   ├── security/                # 3-Tier PolicyEngine, HMAC-SHA256 challenge, bwrap kernel sandbox
│   ├── tools/                   # code_intel, hardware telemetry, SearXNG+PDF, fs/git, memory graph
│   ├── voice/                   # Optional offline Turkish pipeline (openWakeWord, Whisper, Piper, ECAPA)
│   ├── hud/                     # Browser fallback HUD assets (/hud/)
│   └── tests/                   # 35+ unit, sandbox, orchestrator & repo-integrity tests (pytest)
├── android_hud/                 # Pure Native OpenGL ES 2.0 Android Kiosk APK (40 KB, minSdk 21)
├── hardware/                    # Single clean CAD/STL/STEP/DXF source + DIY build BOM & guide
├── infra/                       # OS bootstrap, Vulkan llama.cpp builder, GGUF downloader & systemd units
└── docs/                        # Deep-dive technical docs, benchmarks & curated architecture renders
```

---

## Technical Documentation Deep-Dives

- **[Step-by-Step DIY Build Guide](docs/DIY_BUILD_GUIDE.md)** — Turnkey instructions (`16 GB` / `32 GB` / `64 GB+` hardware tiers, software-only track, Android HUD pairing, voice setup, and optional chassis).
- **[Autonomous Local AI Software Company](docs/AI_SOFTWARE_COMPANY.md)** — KV-prefix pinning math, AST centrality `RepoMap`, `--unshare-net` `bubblewrap` + `git worktree` isolation, `Qwen3-1.7B` log compression, and self-learning `engineering_lessons`.
- **[Architecture & Zero-Trust Design](docs/ARCHITECTURE.md)** — Dual-LLM routing (`local_only`), `SynapseBus`, `bubblewrap` kernel sandboxing, Tier 1/2 Gatekeeper, and bi-temporal knowledge graphs.
- **[Local LLM Tournament & Stress Benchmark Report](docs/MODEL_BENCHMARK_REPORT.md)** — 13-run empirical evaluation (`Qwen3-Coder-30B-A3B`, `gpt-oss-20b`, `Gemma-4-26B`, `GLM-4.7-Flash`, sidecars), APU shared-PPT discovery, and stress telemetry.
- **[Native OpenGL ES 2.0 Android HUD](docs/ANDROID_OPENGL_HUD.md)** — Replacing Chromium WebView with 4 batched GLSL draw calls (`60.85 FPS`, `18.5 MB` RAM) + USB `adb reverse` watchdog.
- **[Hardware Conversion & 3D Wall Case](docs/HARDWARE_AND_CASE.md)** & **[`hardware/README.md`](hardware/README.md)** — HP `89FC` teardown, Linux UEFI BIOS flash (`F.23`), `24 GiB` GTT unlock, and parametric PETG wall enclosure.
- **[Offline Voice Engine & Speaker Biometrics](docs/VOICE_AND_BIOMETRICS.md)** — `openWakeWord`, `faster-whisper`, offline `Piper`, barge-in, and `ECAPA-TDNN` acoustic authentication.
- **[Project Roadmap](ROADMAP.md)** · **[Changelog & Releases](CHANGELOG.md)** · **[Security Model](SECURITY.md)** · **[Contributing](CONTRIBUTING.md)**

---

## Author

**Cagri Tas** — [@cagritas](https://github.com/cagritas) · `tascagri@icloud.com`
