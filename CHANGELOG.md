# Changelog

All notable changes to **J.A.R.V.I.S.** are documented in this file.

The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Planned (Phase 5 / 6)
- `/studio` Web Mission Control UI and MacBook IDE MCP bridge (`v5.1.0`).
- Compounding `engineering_lessons` analytics and autonomous nightly R&D (`v5.2.0`).

---

## [5.0.1] - 2026-12-10

Portfolio Overhaul, English Reorganization, Turnkey DIY Guide & Automated CI

### Added
- **Step-by-Step DIY Build & AI Architecture Guides** ([`docs/DIY_BUILD_GUIDE.md`](docs/DIY_BUILD_GUIDE.md), [`docs/AI_SOFTWARE_COMPANY.md`](docs/AI_SOFTWARE_COMPANY.md), [`hardware/README.md`](hardware/README.md)): Added turnkey hardware-tier installation tracks (`16 GB` / `32 GB` / `64 GB+`), Linux AppArmor/Vulkan setup steps, live DevCompany API demo snippets, and deep-dive engineering documentation.
- **Automated GGUF Downloader, `Makefile` & GitHub Actions CI** ([`infra/brain_stack/download_gguf_models.sh`](infra/brain_stack/download_gguf_models.sh), [`Makefile`](Makefile), [`.github/workflows/ci.yml`](.github/workflows/ci.yml)): Added one-command GGUF model downloaders (`32gb`/`16gb` tiers), developer automation targets (`setup`, `lint`, `test`, `build-hud`), and CI enforcing Ruff lint + full pytest + Markdown link & leak integrity ([`brain/tests/test_repo_portfolio_integrity.py`](brain/tests/test_repo_portfolio_integrity.py)).
- **Security & Contribution Policies** ([`SECURITY.md`](SECURITY.md), [`CONTRIBUTING.md`](CONTRIBUTING.md)).

### Changed
- **Consolidated Hardware Assets into Clean English [`hardware/`](hardware/) Structure**: Unified `cad/`, `stl/`, `step/`, and `laser_cut/` with standardized English part names (`frame_left`, `frame_right`, `base_left_honeycomb`, `base_right_honeycomb`, `power_side_slider`, `power_button_plunger`, `acrylic_window_3mm`), removed triplicate STLs/STEPs and bulky generated HTML viewers, and refreshed all showcase renders in [`docs/images/`](docs/images/) with English technical overlays.
- **Zero-Warning Lint Hygiene & Clean Optional Dependencies** ([`brain/pyproject.toml`](brain/pyproject.toml)): Split optional `dev`, `voice`, and `cad` extras, added lazy PyTorch guards for lightweight CI test execution, resolved all `58+` Ruff warnings (`ruff check brain/` -> `0` errors), and parameterized workstation/host scripts ([`infra/brain_stack/`](infra/brain_stack/), [`SynapseWsClient.java`](android_hud/src/com/jarvis/hud/SynapseWsClient.java)).

---

## [5.0.0] - 2026-12-10

Autonomous 5-Agent Local AI Software Company & OpenGL HUD v3

### Added
- **PostgreSQL DevCompany State Machine & Self-Learning Lessons** ([`brain/memory/schema.sql`](brain/memory/schema.sql), [`brain/memory/hippocampus.py`](brain/memory/hippocampus.py)): Added `company_projects`, `company_missions`, `company_tasks`, and `pgvector` HNSW-indexed `engineering_lessons` tables so every QA auto-fix teaches future Architect and Coder runs.
- **5-Agent Local Orchestrator (`Architect → 2x Parallel Coders → 1.7B Analyst + QA Auto-Fix → Principal Reviewer → CEO Gate`)** ([`brain/company/orchestrator.py`](brain/company/orchestrator.py), [`brain/company/specs.py`](brain/company/specs.py), [`brain/company/prompts.py`](brain/company/prompts.py)):
  - Shares an immutable leading `RepoMap` + constitution prefix across roles (`cache_prompt: true`) to prevent KV-cache thrashing on dual-slot `Qwen3-Coder-30B-A3B`.
  - Schedules validated topological DAG waves concurrently across `--parallel 2` slots, compresses test/lint failures via `Qwen3-1.7B` (`port 8084`), loops QA auto-fix up to 4 rounds inside `--unshare-net` `bubblewrap`, runs Principal Reviewer audits (with 1 automatic revision cycle if blocking issues are found), and converges on a single Tier-1 `company_ceo_merge` approval gate.
- **DevCompany REST APIs, CLI & Live OpenGL HUD v3 (`versionCode=3`)** ([`brain/api/server.py`](brain/api/server.py), [`brain/api/protocol.py`](brain/api/protocol.py), [`brain/cli/jarvis_cli.py`](brain/cli/jarvis_cli.py), [`android_hud/src/com/jarvis/hud/MainActivity.java`](android_hud/src/com/jarvis/hud/MainActivity.java)): Added `/v1/company/projects`, `/v1/company/missions`, `/approve`, `/cancel`, `company.stage` SynapseBus broadcasts, and updated the `40 KB` OpenGL ES 2.0 Android HUD (`5.0-opengl`) to display live DevCompany department transitions at 60+ FPS.
- **Orchestrator Integration Suite & Live Offline E2E Verification** ([`brain/tests/test_company_orchestrator.py`](brain/tests/test_company_orchestrator.py)): Verified DAG cycle detection, parallel 2-slot coding, 1.7B failure compression + QA auto-fix, reviewer revision loop, CEO `--no-ff` merge, and a 100% offline (`ai_mode="local_only"`) multi-file engineering mission on `jarvis`.

---

## [4.6.0] - 2026-12-10

CodeIntel AST Engine & Isolated Worktree + Bubblewrap Verification Sandbox

### Added
- **Budgeted AST Code Intelligence Engine** ([`brain/company/code_intel.py`](brain/company/code_intel.py), [`brain/tools/code_intel_ops.py`](brain/tools/code_intel_ops.py)): Implemented token-budgeted `build_repo_map` (Python `ast` + structural JS/TS/Java/SQL symbol extraction ordered by import centrality), surgical `read_symbol`, and `ripgrep`-backed `search_code` as a Tier-0 read-only tool (`code_intel`) registered in `CortexRouter` and `PolicyEngine`.
- **Isolated Git Worktree & Unprivileged `bwrap --unshare-net` Test Sandbox** ([`brain/company/worktree_sandbox.py`](brain/company/worktree_sandbox.py), [`brain/security/bwrap_sandbox.py`](brain/security/bwrap_sandbox.py)): Added `WorktreeManager` with per-mission branch isolation (`jarvis/<id>-<slug>`), fuzzy-indentation `apply_file_ops` with immediate Python `ast.parse` syntax validation, network-disabled `bwrap` lint/test runner, unified diff collection, and clean `--no-ff` base branch merge.
- **Automated Static Analysis & Search Toolchain Setup** ([`infra/brain_stack/install_dev_toolchain.sh`](infra/brain_stack/install_dev_toolchain.sh)): Unprivileged installer for `ripgrep 14.1.1`, `ruff`, `mypy`, and `pytest-cov` on the workstation.
- **Automated Unit & Sandbox Enforcement Tests** ([`brain/tests/test_code_intel_and_worktree.py`](brain/tests/test_code_intel_and_worktree.py)): Verified AST `RepoMap`, symbol path-traversal guards, fuzzy block patching, `bwrap --unshare-net` host write/network isolation on Linux, and git worktree `--no-ff` merges.

---

## [4.5.0] - 2026-12-10

Dual-LLM Local Engineering Fleet & 13-Run Empirical Tournament

### Added
- **7-Dimension Reproducible LLM Benchmark Harness** ([`infra/brain_stack/bench_models.py`](infra/brain_stack/bench_models.py)): Automated evaluation suite scoring KV-cache speed (`B1`), executable `AsyncTaskDAG` generation (`B2`), security & logic bugfixing (`B3`), native tool calling (`B4`), architect JSON planning (`B5`), Turkish constrained reasoning (`B6`), and ~18K-token cross-file needle detection (`B7`).
- **Co-Resident Fast Reflex & Log-Compression Sidecar** ([`infra/brain_stack/systemd/jarvis-fast-llm.service`](infra/brain_stack/systemd/jarvis-fast-llm.service)): Always-on `Qwen3-1.7B-Q4_K_M` instance on Vulkan `port 8084` achieving `173.9 ms` cold TTFT and `17.75–18.45 tok/s`, powering `ExecutiveLoop.compress_text_fast()` and Gear-1 low-latency replies with seamless automatic fallback to the primary model ([`brain/tests/test_model_foundation.py`](brain/tests/test_model_foundation.py)).
- **Comprehensive Portfolio Documentation & Release Tooling**: Added [`README.md`](README.md), [`ROADMAP.md`](ROADMAP.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/MODEL_BENCHMARK_REPORT.md`](docs/MODEL_BENCHMARK_REPORT.md), [`docs/ANDROID_OPENGL_HUD.md`](docs/ANDROID_OPENGL_HUD.md), [`docs/HARDWARE_AND_CASE.md`](docs/HARDWARE_AND_CASE.md), [`docs/VOICE_AND_BIOMETRICS.md`](docs/VOICE_AND_BIOMETRICS.md), [`.env.example`](.env.example), [`VERSION`](VERSION), and [`CHANGELOG.md`](CHANGELOG.md).

### Changed
- **Primary Engineering Brain Upgraded to `Qwen3-Coder-30B-A3B-Instruct-IQ4_XS`** ([`infra/brain_stack/systemd/jarvis-llm.service`](infra/brain_stack/systemd/jarvis-llm.service)): Crowned tournament winner (`35 / 35` score, `10.42–11.31 tok/s` generation, `100.37 tok/s` prompt eval) on `port 8081` with `--threads 6 --threads-batch 12 --ubatch-size 1024 --parallel 2 --kv-unified`.
- **Local-First Default Routing** ([`brain/config.py`](brain/config.py), [`brain/core/cortex_router.py`](brain/core/cortex_router.py)): Switched `BrainSettings.ai_mode` default to `"local_only"` so cloud bridges (`Antigravity` / `Gemini CLI`) remain strictly opt-in upon explicit user instruction.
- **APU Power, OS & PostgreSQL Tuning**: Tuned Ryzen 7 5825U `EPP=balance_performance` (`amdgpu DPM=auto`), Linux VM parameters (`vm.swappiness=15`, `vm.vfs_cache_pressure=50`), and PostgreSQL 16 `pgvector` memory buffers (`shared_buffers=512MB`, `effective_cache_size=4GB`, `work_mem=32MB`).
- **Unified Semantic Versioning**: Synchronized `4.5.0` across `VERSION`, [`brain/__init__.py`](brain/__init__.py), [`brain/pyproject.toml`](brain/pyproject.toml), [`brain/api/server.py`](brain/api/server.py), and `/health` endpoint with automated test verification.

### Security
- **Secrets Externalized**: Moved all runtime secrets and database passwords out of source defaults into host-only `/opt/jarvis/.env` (`0600`) with `.env.example` templates and strict `.gitignore` rules.

---

## [4.4.0] - 2026-12-10

Native OpenGL ES 2.0 Android Kiosk HUD (61 FPS)

### Added
- **Zero-WebView Native OpenGL ES 2.0 Android HUD** ([`android_hud/`](android_hud/), [`docs/ANDROID_OPENGL_HUD.md`](docs/ANDROID_OPENGL_HUD.md)): Pure Java + GLSL ES 1.00 kiosk APK (`40 KB`) rendering 10 concentric neural-core rings, a 3D Fibonacci sphere, orbit nodes, and a 48-bar polar spectrum in 4 batched draw calls—achieving `60.85 FPS`, `18.5 MB` PSS RAM, and `0.00%` janky frames on Mali-400 MP2.
- **Zero-Dependency RFC-6455 WebSocket Client & USB Plug-and-Play Daemon** ([`android_hud/src/com/jarvis/hud/SynapseWsClient.java`](android_hud/src/com/jarvis/hud/SynapseWsClient.java), [`infra/brain_stack/jarvis_hud_usb_watch.sh`](infra/brain_stack/jarvis_hud_usb_watch.sh)): Real-time `sys.lifecycle` boot/standby/shutdown animations over `adb reverse` + automatic APK upgrade watcher via `udev` and `systemd`.

---

## [4.0.0] - 2026-12-08

KV-Cache Prefix Engine, Streaming & Self-Learning Memory

### Added
- **Immutable KV-Cache Prompt Prefix Engine**: Achieved `91.8%+` KV-cache hit rate and `14.5x` turn-2 acceleration across multi-turn engineering sessions.
- **Real-Time `TOKEN_DELTA` Streaming & Self-Learning Playbooks** ([`brain/memory/hippocampus.py`](brain/memory/hippocampus.py)): Added semantic `knowledge_cache` and `procedural_playbooks` extraction alongside token-by-token HUD streaming.

### Security
- **Hardened Tier-0 Blocklist & LAN Zero-Trust Guard** ([`brain/security/policy_engine.py`](brain/security/policy_engine.py), [`brain/api/server.py`](brain/api/server.py)): Blocked sensitive host files (`.ssh`, `.gnupg`, `.env`, `.git-credentials`, `*token*`, `*secret*`, `/etc/shadow`) from reads and enforced LAN CIDR allowlisting + `X-Jarvis-Token` validation across HTTP and WebSocket endpoints.

---

## [2.0.0] - 2026-12-03

Offline Turkish Voice Engine & Speaker Biometrics

### Added
- **100% Offline Turkish Voice Pipeline** ([`brain/voice/`](brain/voice/), [`docs/VOICE_AND_BIOMETRICS.md`](docs/VOICE_AND_BIOMETRICS.md)): Integrated `openWakeWord`, `Silero VAD`, `faster-whisper-small`, `Piper` TTS, and full-duplex barge-in cancellation.
- **Acoustic Speaker Authentication**: Integrated `SpeechBrain ECAPA-TDNN` 192-dimensional cosine speaker verification to biometrically gate voice-triggered Tier-1/Tier-2 approvals.

---

## [1.0.0] - 2026-12-03

32 GB Vulkan Brain Core, Temporal Hippocampus & Zero-Trust Gatekeeper

### Added
- **Async Cognitive Brain & 3-Gear Deterministic Router** ([`brain/core/executive_loop.py`](brain/core/executive_loop.py), [`brain/core/cortex_router.py`](brain/core/cortex_router.py)): Python 3.12 ReAct orchestration with `<1 ms` deterministic routing and `SynapseBus` WebSocket event streaming.
- **3-Layer Temporal `pgvector` Hippocampus** ([`brain/memory/schema.sql`](brain/memory/schema.sql), [`brain/memory/embedder.py`](brain/memory/embedder.py)): Working, Episodic, and bi-temporal Knowledge Graph (`valid_from` / `valid_until` / `superseded_by`) backed by PostgreSQL 16 HNSW and local `bge-m3` embeddings.
- **Zero-Trust Gatekeeper & Kernel Sandbox** ([`brain/security/bwrap_sandbox.py`](brain/security/bwrap_sandbox.py), [`brain/security/policy_engine.py`](brain/security/policy_engine.py)): Read-only `bubblewrap` (`--ro-bind / /`) sandboxing for Tier-0 inspection, diff-gated Tier-1 writes, and 4-digit `HMAC-SHA256` challenge approvals for Tier-2 destructive actions.

---

## [0.1.0] - 2026-12-02

Hardware Conversion, Linux BIOS Flash & 3D Panoramic Wall Chassis

### Added
- **Motherboard Conversion & Vulkan Memory Unlock** ([`hardware/README.md`](hardware/README.md), [`infra/phase0_bootstrap.sh`](infra/phase0_bootstrap.sh), [`docs/HARDWARE_AND_CASE.md`](docs/HARDWARE_AND_CASE.md)): HP 89FC (`Ryzen 7 5825U`) conversion to a `32 GB DDR4-3200` headless server, UEFI capsule BIOS update (`F.19 -> F.23`) from Linux, and `amdgpu.gttsize=24576` (`24 GiB` Vulkan GTT) unlock.
- **Parametric PETG & Acrylic Wall Showcase Chassis** ([`hardware/cad/generate_showcase_case.py`](hardware/cad/generate_showcase_case.py), [`hardware/stl/`](hardware/stl/)): Full `build123d` CAD assembly, sliced `STL` / `STEP` parts, laser-cut `DXF` acrylic panel, and assembly guides.

---

[Unreleased]: https://github.com/cagritas/jarvis/compare/v5.0.1...HEAD
[5.0.1]: https://github.com/cagritas/jarvis/releases/tag/v5.0.1
[5.0.0]: https://github.com/cagritas/jarvis/releases/tag/v5.0.0
[4.6.0]: https://github.com/cagritas/jarvis/releases/tag/v4.6.0
[4.5.0]: https://github.com/cagritas/jarvis/releases/tag/v4.5.0
[4.4.0]: https://github.com/cagritas/jarvis/tree/v4.5.0/android_hud
[4.0.0]: https://github.com/cagritas/jarvis/tree/v4.5.0/brain
[2.0.0]: https://github.com/cagritas/jarvis/tree/v4.5.0/brain/voice
[1.0.0]: https://github.com/cagritas/jarvis/tree/v4.5.0/brain/security
[0.1.0]: https://github.com/cagritas/jarvis/tree/v5.0.1/hardware
