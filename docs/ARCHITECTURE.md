# JARVIS Technical Architecture

## 1. Cognitive & Inference Layer (`brain/core/`)

JARVIS splits cognitive workload across two co-resident local Vulkan engines while keeping cloud escalation strictly opt-in (`ai_mode="local_only"` by default).

### 3-Gear Deterministic Router ([`cortex_router.py`](../brain/core/cortex_router.py))
| Gear | Trigger Profile | Active Model | Exposed Tools (`local_only`) |
|---|---|---|---|
| **Gear 1 (Reflex)** | Trivial greetings & fast conversational turns | **`Qwen3-1.7B-Q4_K_M`** (`:8084`, `174 ms` TTFT) with seamless fallback to `:8081` | `[]` (trivial) or `inspect_own_hardware`, `memory_graph` |
| **Gear 2 (Plan & Execute)** | Code analysis, multi-step tooling, local search, file edits | **`Qwen3-Coder-30B-A3B-IQ4_XS`** (`:8081`, `--parallel 2`) | `inspect_own_hardware`, `search_web_local`, `code_intel`, `workspace_fs_git`, `memory_graph` |
| **Gear 3 (Explicit Cloud Escalation)** | Only triggered in `hybrid` mode or explicit `"antigravity"` / `"gemini"` prompt | Local planner → `escalate_to_antigravity` / `ask_gemini_cli` | Cloud bridge + `workspace_fs_git` + `memory_graph` |

### KV-Cache Stability & Stream Hygiene ([`executive_loop.py`](../brain/core/executive_loop.py))
1. **Immutable System Prefix:** [`persona.py`](../brain/core/persona.py) separates the deterministic system prompt from dynamic per-turn context (clock, conditional telemetry, recalled memory) so `llama.cpp` preserves KV cache across turns (`cache_n ≈ 1700–2350`).
2. **Reasoning Tag Sanitization:** `_stream_llm_turn` tracks `reasoning_content` deltas separately from user-facing text and strips inline `<think>...</think>` spans—even across token boundaries—so streaming outputs and tool arguments remain clean.
3. **Log Compression Helper:** `compress_text_fast()` dispatches verbose tracebacks or diffs to the `1.7B` sidecar with automatic primary fallback.

---

## 2. Three-Layer Hippocampus Memory ([`brain/memory/`](../brain/memory/))

Schema defined in [`brain/memory/schema.sql`](../brain/memory/schema.sql) running on **PostgreSQL 16 + `pgvector`**:

1. **Working Memory & Hardware Proprioception:** Cached real-time sensor polling (`Tctl`, `NVMe`, `iGPU PPT`, `GTT`, `RAM`, Wi-Fi dBm via [`proprioception.py`](../brain/core/proprioception.py)) injected conditionally when hardware thresholds trigger or telemetry is requested.
2. **Episodic & Semantic Vector Recall:** Every non-trivial message is embedded locally via **`bge-m3-Q8_0`** (`1024` dimensions on CPU port `8083`) and indexed with `pgvector` **HNSW** (`vector_cosine_ops`).
3. **Temporal Knowledge Graph & Self-Learning:**
   - `temporal_facts`: Stores user preferences, hardware specs, and engineering rules with `valid_from`, `valid_until`, and `superseded_by` pointers so changed decisions retain chronological history without stale conflicts.
   - `knowledge_cache` & `procedural_playbooks`: Caches distilled research results and successful multi-step tool chains for faster recall.
   - `audit_trail` & `friction_logs`: Immutable security ledger and failure diagnostics.

---

## 3. Zero-Trust Security Kernel ([`brain/security/`](../brain/security/))

Every tool call from the LLM passes through [`PolicyEngine.classify()`](../brain/security/policy_engine.py) before execution:

- **Sensitive Path Protection:** Any access targeting `.ssh`, `.env`, `.hmac_secret`, `.hud_token`, `oauth_creds.json`, `/etc/shadow`, or `*.key`/`*.pem` raises `PolicyBlockedError` immediately.
- **Tier 0 (Autonomous Read-Only):** File reads, directory listings, `git status/diff`, and read-only commands execute inside a kernel-isolated **`bubblewrap` (`bwrap --ro-bind / /`)** filesystem cage ([`bwrap_sandbox.py`](../brain/security/bwrap_sandbox.py)).
- **Tier 1 (Diff-Gated Writes):** File creations, edits, and commits suspend execution in `ExecutiveLoop`, generate a unified `diff` preview, broadcast `gate.approval_req` on `SynapseBus`, and wait up to `120s` for explicit approval.
- **Tier 2 (Cryptographic Lock):** File deletions and privileged commands generate a dynamic 4-digit **`HMAC-SHA256`** challenge code verified in the Android HUD numpad or CLI before execution, logged permanently to `audit_trail`.

---

## 4. Event Nervous System (`SynapseBus` & LAN Zero-Trust Guard)

[`server.py`](../brain/api/server.py) exposes REST (`/v1/chat`, `/v1/approvals/{id}`, `/v1/devices/heartbeat`, `/v1/hud/effect`, `/health`) and WebSocket (`/ws/synapse`).
- Clients connecting with `?mode=hud` mirror cognitive state events across sessions without mixing chat transcripts.
- Non-loopback requests are guarded by CIDR allowlists (`allowed_lan_cidrs`) and constant-time `hmac.compare_digest` verification of `X-Jarvis-Token` / `?token=`.

---

## 5. Local AI Software Company (`brain/company/`, v5.0+)

Designed specifically for single-channel APU KV-cache physics (`~100 tok/s` prefill, `32,768` unified context across `--parallel 2` slots) — see [`AI_SOFTWARE_COMPANY.md`](AI_SOFTWARE_COMPANY.md) for the complete architecture:

1. **Pinned Shared Mission Prefix (`prompts.py`):** Every role (`Architect`, `Coder`, `QA`, `Principal Reviewer`) receives the identical leading system constitution + `<2,000`-token AST `RepoMap` (`code_intel.py`) + recalled `engineering_lessons` before its role turn, preserving `llama-server` KV cache across handoffs.
2. **Parallel Slot Coding (`orchestrator.py`):** Independent DAG waves run concurrently across `Qwen3-Coder-30B-A3B` `--parallel 2` slots while writing atomically into an isolated `git worktree` (`jarvis/<id>-<slug>`).
3. **Two-Zone Zero-Trust Sandbox (`worktree_sandbox.py`, `bwrap_sandbox.py`):** `lint` + `pytest` run autonomously inside `bwrap --ro-bind / / --bind <worktree> <worktree> --unshare-net`. On any failure, `Qwen3-1.7B` (`port 8084`) distills noisy logs into a compact `QADiagnostic` JSON for the QA Auto-Fix loop (`<=4` rounds), persisting resolved bug patterns to `engineering_lessons` (`pgvector` HNSW).
4. **Single CEO Merge Gate:** Once QA passes and `Principal Reviewer` scores `>= 85/100`, a single unified diff + audit verdict is emitted as a Tier-1 approval (`company_ceo_merge`) on SynapseBus (`REST`, `CLI`, and `61 FPS` Android HUD).
