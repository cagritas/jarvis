# Empirical Local LLM Tournament & Stress Benchmark Report

## Objective & Hardware Constraints
- **Target Host:** `AMD Ryzen 7 5825U` (8C / 16T), `Radeon Vega 8` (Vulkan 1.4 `RADV RENOIR`), `30.69 GiB` usable DDR4-3200 (`24.00 GiB` shared Vulkan GTT), `1 TB NVMe` (`836 GiB` free), `llama-server 1.1.0-dev` (commit `ee46715`).
- **Bandwidth Physics:** Single-channel DDR4-3200 (`~22–25 GB/s`) limits dense model token generation proportionally to active weight size per token, making **Mixture-of-Experts (MoE)** architectures (`3B–4B` active per token) the clear sweet spot for 32 GB hardware.
- **Reproducible Harness:** [`infra/brain_stack/bench_models.py`](../infra/brain_stack/bench_models.py)

---

## 1. Automated 7-Dimension Primary Evaluation Suite (`/35`)

All Tier-1 candidates ran under identical settings (`Vulkan0 -ngl 99`, `ctx=32768`, `--parallel 2 --kv-unified`, `-ctk q8_0 -ctv q8_0`, `fa=on`, `--load-mode none --jinja`):

- **B1 — Speed & KV Prefix Cache:** ~1,600-token cold prefill + warm cached follow-up TTFT & `tok/s`.
- **B2 — Executable Python Engineering (`0–8` pts):** Implement an stdlib-only `AsyncTaskDAG` (cycle detection before execution, missing dependency check, bounded `max_concurrency`, retries); graded by 8 real subprocess `asyncio` tests.
- **B3 — Multi-Bug Code Fixing (`0–6` pts):** Fix mutable default args, path traversal (`../` & absolute path escape), and negative token consume accounting in a buggy Python module; graded by 6 unit tests.
- **B4 — Native Tool Calling (`0–6` pts):** Real OpenAI schemas (`workspace_fs_git`, `memory_graph`) including multiline `\n` string escaping inside `edit_file` JSON arguments.
- **B5 — Software Architect Spec (`0–5` pts):** Strictly valid structured JSON output following exact schema constraints.
- **B6 — Turkish Technical Adherence (`0–5` pts):** Pure Turkish explanation adhering to strict negative constraints (exact 4 numbered bullets, no markdown tables, zero CJK leakage).
- **B7 — `17K–20K` Long-Context Cross-File Bug Trace (`0–5` pts):** Locate mismatching auth signing header (`X-Jarvis-Sig-V2`), middleware header (`X-Jarvis-Signature-V1`), and timeout constant (`173`) inside a ~18K-token multi-file repository dump.

### Tier-1 Leaderboard (8 Runs)

| Rank | Model & Quantization | Quality (`/35`) | B2 DAG (`/8`) | B3 Bugfix (`/6`) | B4 Tools (`/6`) | B5 Arch (`/5`) | B6 Turkish (`/5`) | B7 ~18K (`/5`) | Gen Speed (`tok/s`) | 18K Prefill (`tok/s`) | Idle GTT (`GiB`) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **1** | **`Qwen3-Coder-30B-A3B-Instruct` (`IQ4_XS`)** | **`35 / 35`** | **`8`** | **`6`** | **`6`** | **`5`** | **`5`** | **`5`** | **`10.42–11.31`** | `34.3` | `17.37` | **Selected (Primary)** |
| **2** | `gpt-oss-20b` (`Q4_K_M`, `--reasoning-effort low`) | `33 / 35` *(eff. 35)* | `8` | `6` | `6` | `5` | `5` | `3` *(U+2011 `-`)* | `8.48–8.64` | **`69.2`** | `11.94` | Runner-up (`-24%` slower gen) |
| **3** | `Qwen3-30B-A3B-Instruct-2507` (`UD-Q3_K_XL`) | `31 / 35` | `8` | `6` | `5` | `5` | `2` | `5` | `10.00–10.64` | `35.8` | `15.19` | Eliminated (missed `target` & table rule) |
| **4** | `Qwen3-Coder-30B-A3B-Instruct` (`UD-Q3_K_XL`) | `29 / 35` | `8` | `0` | `6` | `5` | `5` | `5` | `10.14–10.76` | `35.8` | `15.17` | Quant-upgraded to `IQ4_XS` |
| **5** | `gemma-4-26B-A4B-it` (`UD-IQ4_XS`) | `27 / 35` | `0` *(deadlock)* | `6` | `6` | `5` | `5` | `5` (`20.7K`) | `6.11–6.23` | `68.0` | `14.57` | Eliminated (4B active too slow) |
| **6** | `GLM-4.7-Flash` (`UD-Q3_K_XL`) | `26 / 35` | `4` | `6` | `6` | `5` | `5` | `0` *(timeout)* | `5.69–7.05` | `10.8` | `14.34` | Eliminated (MLA Vulkan bottleneck) |
| **7** | `Qwen3.5-35B-A3B` (`UD-Q3_K_XL`) | `24 / 35` | `0` *(fence)* | `6` | `5` | `5` | `3` | `5` (`18.4K`) | `7.43–7.50` | **`72.4`** | `16.51` | Eliminated |
| **8** | `Qwen3-30B-A3B-Instruct-2507` (`Q4_K_M`) | `23 / 35` | `0` | `6` | `5` | `5` | `2` | `5` | `9.76–10.23` | `37.7` | `19.60` | Eliminated (high GTT) |

> **Bounded Thinking Check:** Re-testing `Qwen3.5-35B-A3B` and `gemma-4-26B-A4B-it` with `--reasoning on --reasoning-budget 512` on `B2+B3` scored `6/14` on both without closing the speed gap (`7.47` and `6.18 tok/s`).
>
> **Quantization Insight:** Stepping `Qwen3-Coder-30B-A3B` from 3-bit (`UD-Q3_K_XL`, `29/35`) to 4-bit dynamic (`IQ4_XS`, `15.25 GiB` disk / `17.37 GiB` GTT) resolved the path-check bugfix failure and lifted its score to a flawless **`35 / 35`**, while retaining `~6.6 GiB` GTT headroom.

---

## 2. Co-Resident Fast Sidecar Tournament (`port 8084`)

Tested **while `Qwen3-Coder-30B-A3B (IQ4_XS)` remained loaded on `port 8081` (`32K` unified KV)**:

| Candidate | Placement | Cold TTFT | Warm TTFT | Gen Speed (`tok/s`) | Pytest Log Compression | Combined GTT (`8081+8084`) | Free RAM | Decision |
|---|---|---|---|---|---|---|---|---|
| **`Qwen3-1.7B` (`Q4_K_M`)** | `Vulkan0` | **`173.9 ms`** | **`238.7 ms`** | **`17.75–18.45`** | **`4 / 5`** | **`19.18 GiB`** | **`9.83 GiB`** | **Selected (Sidecar)** |
| `Qwen3-4B-Instruct-2507` (`Q4_K_M`) | `Vulkan0` | `480.0 ms` | `561.5 ms` | `8.46–8.54` | `4 / 5` | `20.70 GiB` | `8.38 GiB` | Eliminated (persona drift, 2× slower) |
| `Qwen3-4B-Instruct-2507` (`Q4_K_M`) | `CPU (-ngl 0 -t 6)` | `785.0 ms` | `934.8 ms` | `6.13` | `4 / 5` | `19.81 GiB` | `8.62 GiB` | Eliminated |
| `Qwen3.5-4B` (`Q4_K_M`) | `Vulkan0` | `1034.6 ms` | `1181.5 ms` | `7.16` | `4 / 5` | `20.74 GiB` | `8.30 GiB` | Eliminated |
| `gemma-4-E4B-it` (`Q4_K_M`) | `Vulkan0` | `746.8 ms` | `778.3 ms` | `6.82` | `5 / 5` | `22.63 GiB` | `6.32 GiB` | Eliminated (excessive GTT) |

---

## 3. Vulkan Runtime, APU Power & OS/DB Tuning

1. **Thread & Micro-Batch Sweep (`Qwen3-Coder-30B-A3B-IQ4_XS`):**
   - `t6_tb8_ub512`: `96.10 tok/s` prompt / `10.47 tok/s` gen
   - `t8_tb12_ub512`: `95.56 tok/s` prompt / `10.47 tok/s` gen
   - `t8_tb16_ub1024`: `99.97 tok/s` prompt / `10.41 tok/s` gen
   - **`t6_tb12_ub1024` (Selected):** **`100.37 tok/s` prompt** / `10.42 tok/s` gen
2. **APU Shared PPT Discovery:**
   - With `EPP=balance_performance` + `DPM=auto`: **`11.31 tok/s`**.
   - Forcing CPU `EPP=performance`: dropped to **`10.05 tok/s` (`-11%`)** because higher CPU clock boost consumes shared 15–25W APU PPT budget away from the Vega 8 iGPU.
3. **Kernel & Database Hygiene:**
   - `/etc/sysctl.d/99-jarvis-ai.conf`: `vm.swappiness=15`, `vm.vfs_cache_pressure=50` (keep weights resident and prefer `zram0`).
   - `PostgreSQL`: `shared_buffers=512MB`, `effective_cache_size=4GB`, `work_mem=32MB`.
   - Persistent slot cache enabled via `--slot-save-path /opt/jarvis/data/kv_slots`.

---

## 4. Production Concurrent Multi-Slot Stress Verification (`137.1s`, 8 Rounds)

Simultaneous load per round: **2 concurrent `8081` coding requests (`--parallel 2`) + 1 `8084` log compression + 2 `8083` (`bge-m3`) embeddings**:
- **Primary (`8081` × 2 slots):** `6.29–6.34 tok/s` per slot (`~12.66 tok/s` aggregate)
- **Sidecar (`8084`):** `9.23–9.92 tok/s` simultaneous (`17.67–18.45 tok/s` solo)
- **Embeddings (`8083` × 2):** `82.8–182.5 ms` (`1024-dim`)
- **Steady-State Resource Usage:** **`19.12 GiB` GTT**, **`9.73 GiB` free RAM**, `181.7 MiB` `zram` swap, `NVMe 31.9°C`, `Tctl 63.9°C`, `iGPU 58.0°C`, **0 errors across all 8 rounds**.
