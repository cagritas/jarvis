# Autonomous Local AI Software Company (`brain/company/`)

## 1. Engineering Motivation & APU Physics Constraints

Generic multi-agent frameworks (AutoGen, CrewAI, LangGraph defaults) assume fast cloud prefill (`>5,000 tok/s`) and massive context windows. On single-channel DDR4-3200 hardware (`~100 tok/s` prompt evaluation, `32,768` unified KV tokens split across `--parallel 2` slots -> `16,384` tokens/slot), naive agent handoffs that re-write system prompts and paste entire source trees + raw pytest logs cause severe **KV-cache thrashing** (`3–5 min` latency spikes per step).

**JARVIS DevCompany** solves this directly at the systems layer:

1. **Pinned Shared Mission Prefix ([`prompts.py`](../brain/company/prompts.py)):**
   Every role (`Architect`, `Coder`, `QA Engineer`, `Principal Reviewer`) receives the **byte-identical leading context**:
   - System constitution
   - Project brief + recalled `engineering_lessons`
   - Token-budgeted AST [`RepoMap`](../brain/company/code_intel.py) (`<2,000` tokens)
   Because `llama-server` matches prefixes cleanly with `cache_prompt: true`, switching from Architect to Coder to Reviewer skips re-prefilling the codebase context.
2. **Import-Centrality AST Code Intelligence ([`code_intel.py`](../brain/company/code_intel.py)):**
   Parses Python ASTs (and structural TS/JS/Java/Go/Rust/SQL signatures), computes module import in-degree, boosts files matching the mission query, and formats compact `file -> Class.method(args) -> ReturnType` skeletons. Agents read only targeted line ranges via `read_symbol` or `target_files` (and dependent tasks automatically receive read-only copies of upstream task files).
3. **1.7B Sidecar Log Distillation ([`orchestrator.py`](../brain/company/orchestrator.py)):**
   Raw `ruff` / `mypy` / `pytest` failure tracebacks (`4,000+` tokens) are summarized on **`Qwen3-1.7B` (`port 8084`)** in `~1.2 s` into a compact JSON `QADiagnostic` (`<350` tokens) before reaching the 30B QA Auto-Fix loop.

---

## 2. Two-Zone Zero-Trust Sandbox & Workflow

```mermaid
flowchart LR
    M["POST /v1/company/missions"] --> WT["Create Isolated git worktree (jarvis/id-slug)"]
    WT --> A["1. Architect: ArchitectureSpec + Topological TaskDAG"]
    A --> C["2. Parallel Coders: asyncio.Semaphore(2) on Dual Slots"]
    C --> V["3. Autonomous Verification inside bwrap (--ro-bind / / --unshare-net)"]
    V -->|Fail| F["Qwen3-1.7B Failure Compressor -> QA Auto-Fix (<=4 rounds)"]
    F --> V
    V -->|Pass| L["Persist Solved Bugfix to pgvector engineering_lessons"]
    L --> R["4. Principal Reviewer (0-100 Score, 1 Revision Loop if < 85)"]
    R -->|"Single Approved Package"| G["5. Tier-1 CEO Merge Gate (git merge --no-ff -> base branch)"]
```

### Why Two Zones Eliminate Approval Fatigue Without Compromising Safety
- **Zone 1 (Autonomous Isolated Worktree):** Coders and QA can edit multiple files and run `ruff` / `mypy` / `pytest` autonomously up to `4` rounds inside `/opt/jarvis/workspaces/worktrees/<mission_id>`. Every verification command executes inside `bubblewrap` with `--ro-bind / /` (host OS & base repo immutable), `--unshare-pid`, `--unshare-net` (zero network egress), and explicit `PYTHONPATH` isolation. Every Python edit is validated via `ast.parse()` before touching disk.
- **Zone 2 (Single Human CEO Merge Gate):** Only after all checks pass cleanly and `Principal Reviewer` scores `>= 85/100` with zero blockers does execution pause for **one unified `diff` approval** (`company_ceo_merge` via REST, CLI, or Android HUD).

---

## 3. PostgreSQL Persistent State Machine

Schema in [`brain/memory/schema.sql`](../brain/memory/schema.sql) tracks every mission durably:
- `company_projects`: registered git repositories, default branches, `lint_cmd`, and `test_cmd`.
- `company_missions`: full FSM state (`queued` -> `architecting` -> `coding` -> `qa_fixing` -> `reviewing` -> `awaiting_ceo` -> `merged` | `rejected` | `failed` | `cancelled`), `arch_spec`, `qa_rounds`, `review_score`, `review_verdict`, and `final_diff`.
- `company_tasks`: topological DAG nodes with `depends_on` wave tracking and active worker slot assignments (`0` or `1`).
- `engineering_lessons`: `1024-dim` `bge-m3` vectors indexed via HNSW. Whenever QA fixes an error across rounds `r -> r+1`, the root cause and fix pattern are embedded and automatically injected into future missions on that codebase.

---

## 4. Measured Live End-to-End Acceptance Run (`ai_mode="local_only"`)

Executed completely offline on `Qwen3-Coder-30B-A3B` + `Qwen3-1.7B` against an intentionally buggy rate-limiter repository (`token_guard`, zero cloud calls):

| Elapsed Time | Stage | Observed Result |
|---|---|---|
| `0.0s -> 2.0s` | `queued -> architecting` | Worktree created; `ArchitectureSpec` & 3-task DAG planned (`t1`, `t2` parallel -> `t3` tests) |
| `54.2s -> 194.7s` | `coding` (`2` slots) | Fixed `TokenBucket.allow` cap & input validation (`t1`), added `LimiterMetrics` (`t2`), updated `tests/test_token_guard.py` (`t3`) |
| `194.7s` | `qa_fixing (round 1)` -> `reviewing` | `ruff check --fix`, `ruff check`, and `pytest` inside `--unshare-net` `bwrap` passed on first verification pass |
| `238.9s` | `awaiting_ceo` | Principal Reviewer scored **`92 / 100`** (`5,771 B` unified diff) |
| **`239.4s`** | **`merged`** | CEO Gate approved `--no-ff` merge to `main`; post-merge `ruff check` & `pytest -v` (**`5/5` passed in `0.02s`**) |
