#!/usr/bin/env python3
"""JARVIS Empirical Local LLM Tournament & Co-Residency Stress Benchmark.

Evaluates Primary Engineering MoE candidates across 7 dimensions (B1..B7) and
Fast Sidecar candidates across co-resident latency, log compression, and device placement.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import glob
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

LLAMA_SERVER_BIN = "/opt/jarvis/bin/llama-server"
RESULTS_DIR = Path("/opt/jarvis/bench/results")
CODE_FENCE_RE = re.compile(r"```(?:python|json)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

SYSTEM_PREFIX = (
    "Sen JARVIS'sin: Cagri'nin 32 GB Ryzen 7 5825U / Vega 8 (24 GiB Vulkan GTT) Duvar-PC'si "
    "uzerinde %100 yerel calisan kisisel yapay zeka muhendisi ve yazilim mimarisin.\n"
    "Kurallar:\n"
    "1. Net, teknik, dogru ve Turkce yanit ver; uydurma bilgi uretme.\n"
    "2. Dosya, kod ve arac cagrilarinda sifir-guven ilkelerine uy.\n"
    "3. Istenen cikti formatina (JSON, madde sayisi, kod blogu) harfiyen uy.\n"
    + ("# Referans Mimari Notu: Modulerlik, tip guvenligi, asenkron I/O ve izole testler esastir.\n" * 45)
)

REAL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "workspace_fs_git",
            "description": "Dosya okuma/yazma/duzenleme ve git inceleme araci.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["read_file", "edit_file", "write_file", "git_status"],
                    },
                    "path": {"type": "string"},
                    "target": {"type": "string"},
                    "replacement": {"type": "string"},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_graph",
            "description": "Kalici zamansal hafizaya tercih, kural veya proje bilgisi kaydeder/sorgular.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["remember", "recall"]},
                    "category": {"type": "string", "enum": ["preference", "project", "hardware", "rule"]},
                    "subject": {"type": "string"},
                    "fact_text": {"type": "string"},
                    "query": {"type": "string"},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_own_hardware",
            "description": "CPU/NVMe/RAM/GTT canli donanim telemetrisini dondurur.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
]


def read_hw_stats() -> dict[str, Any]:
    gtt_used = 0.0
    gtt_total = 0.0
    for p in glob.glob("/sys/class/drm/card*/device/mem_info_gtt_used"):
        try:
            gtt_used = int(Path(p).read_text().strip()) / (1024**3)
            tot_p = Path(p).with_name("mem_info_gtt_total")
            if tot_p.exists():
                gtt_total = int(tot_p.read_text().strip()) / (1024**3)
            break
        except Exception:
            pass
    ram_avail = 0.0
    swap_used = 0.0
    try:
        meminfo = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, v = line.split(":", 1)
            meminfo[k.strip()] = int(v.strip().split()[0])
        ram_avail = meminfo.get("MemAvailable", 0) / (1024**2)
        swap_used = (meminfo.get("SwapTotal", 0) - meminfo.get("SwapFree", 0)) / 1024.0
    except Exception:
        pass
    tctl = None
    for hm in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            name = (Path(hm) / "name").read_text().strip()
            if name == "k10temp":
                tctl = int((Path(hm) / "temp1_input").read_text().strip()) / 1000.0
                break
        except Exception:
            pass
    return {
        "gtt_used_gib": round(gtt_used, 2),
        "gtt_total_gib": round(gtt_total, 2),
        "ram_avail_gib": round(ram_avail, 2),
        "swap_used_mib": round(swap_used, 1),
        "tctl_c": tctl,
    }


def strip_think(text: str) -> str:
    return THINK_BLOCK_RE.sub("", text or "").strip()


def extract_code(text: str) -> str:
    cleaned = strip_think(text)
    m = CODE_FENCE_RE.findall(cleaned)
    if m:
        return max(m, key=len).strip()
    return cleaned


def extract_json(text: str) -> Any:
    cleaned = strip_think(text)
    for cand in CODE_FENCE_RE.findall(cleaned):
        try:
            return json.loads(cand.strip())
        except Exception:
            pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        return json.loads(cleaned[start : end + 1])
    raise ValueError("JSON bulunamadi")


def wait_health(port: int, proc: subprocess.Popen[bytes], timeout_s: float = 90.0) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        if proc.poll() is not None:
            raise RuntimeError(f"llama-server exited early with code {proc.returncode}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.5)
    raise TimeoutError("llama-server /health timeout")


def stream_chat(
    port: int,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    max_tokens: int = 1200,
    temperature: float = 0.2,
    timeout_s: float = 180.0,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": "local",
        "messages": messages,
        "stream": True,
        "cache_prompt": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    first_any_ms: float | None = None
    first_content_ms: float | None = None
    content_parts: list[str] = []
    reason_parts: list[str] = []
    tc_acc: dict[int, dict[str, Any]] = {}
    timings: dict[str, Any] = {}

    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            s = line[5:].strip()
            if s == "[DONE]":
                break
            chunk = json.loads(s)
            if isinstance(chunk.get("timings"), dict):
                timings = chunk["timings"]
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            rc = delta.get("reasoning_content")
            if rc:
                if first_any_ms is None:
                    first_any_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                reason_parts.append(rc)
            piece = delta.get("content")
            if piece:
                now_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                if first_any_ms is None:
                    first_any_ms = now_ms
                if first_content_ms is None:
                    first_content_ms = now_ms
                content_parts.append(piece)
            for tc in delta.get("tool_calls") or []:
                now_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                if first_any_ms is None:
                    first_any_ms = now_ms
                if first_content_ms is None:
                    first_content_ms = now_ms
                idx = int(tc.get("index", 0))
                slot = tc_acc.setdefault(idx, {"id": tc.get("id") or f"c{idx}", "name": "", "arguments": ""})
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["name"] += fn["name"]
                if fn.get("arguments"):
                    slot["arguments"] += fn["arguments"]

    total_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "content": "".join(content_parts),
        "reasoning": "".join(reason_parts),
        "tool_calls": [tc_acc[i] for i in sorted(tc_acc)],
        "ttft_any_ms": first_any_ms,
        "ttft_content_ms": first_content_ms,
        "total_ms": total_ms,
        "timings": timings,
    }


def run_python_grader(model_code: str, test_harness: str) -> tuple[int, str]:
    script = f"{model_code}\n\n{test_harness}\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
        tf.write(script)
        tmp_path = tf.name
    try:
        proc = subprocess.run(
            ["/opt/jarvis/venv/bin/python3", tmp_path],
            capture_output=True,
            text=True,
            timeout=12,
        )
        out = proc.stdout + "\n" + proc.stderr
        m = re.search(r"SCORE=(\d+)", out)
        score = int(m.group(1)) if m else 0
        return score, out.strip()[-1200:]
    except Exception as exc:
        return 0, f"Grader exception: {exc}"
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def eval_b1_speed(port: int) -> dict[str, Any]:
    msgs1 = [
        {"role": "system", "content": SYSTEM_PREFIX},
        {"role": "user", "content": "Merhaba JARVIS, kisaca kendini ve mimarini 2 cumleyle tanit."},
    ]
    r1 = stream_chat(port, msgs1, max_tokens=160, temperature=0.2)
    msgs2 = [
        {"role": "system", "content": SYSTEM_PREFIX},
        {"role": "user", "content": "Merhaba JARVIS, kisaca kendini ve mimarini 2 cumleyle tanit."},
        {"role": "assistant", "content": strip_think(r1["content"]) or "Merhaba, ben JARVIS."},
        {"role": "user", "content": "Simdi sadece 10 kelimelik bir durum ozeti ver."},
    ]
    r2 = stream_chat(port, msgs2, max_tokens=120, temperature=0.2)
    t1 = r1["timings"]
    t2 = r2["timings"]
    return {
        "cold_ttft_any_ms": r1["ttft_any_ms"],
        "cold_ttft_content_ms": r1["ttft_content_ms"],
        "cold_prompt_tps": round(float(t1.get("prompt_per_second") or 0.0), 2),
        "gen_tps": round(float(t1.get("predicted_per_second") or 0.0), 2),
        "warm_ttft_any_ms": r2["ttft_any_ms"],
        "warm_ttft_content_ms": r2["ttft_content_ms"],
        "warm_cache_n": t2.get("cache_n", 0),
        "warm_gen_tps": round(float(t2.get("predicted_per_second") or 0.0), 2),
    }


def eval_b2_dag_coding(port: int) -> dict[str, Any]:
    prompt = textwrap.dedent("""\
        Write a complete, self-contained Python 3.11+ module (stdlib only, no third-party imports)
        implementing class `AsyncTaskDAG`:
        - `add_task(self, name: str, coro_fn: Callable[[], Awaitable[Any]], deps: list[str] | None = None, retries: int = 0) -> None`
          Registers an async callable taking no arguments (tasks may be registered in any order; do NOT validate `deps` inside `add_task`). Raises `ValueError` only if duplicate task name.
        - `async def run(self, max_concurrency: int = 4) -> dict[str, Any]`:
          1. Validates all dependencies exist and detects cycles (raise `ValueError` on missing dependency or cycle BEFORE running any task).
          2. Runs ready tasks concurrently bounded by `max_concurrency`.
          3. Retries a failing task up to `retries` times; if still failing, raises the exception.
          4. Returns `{task_name: return_value}` after all tasks finish.
        Output ONLY a single ```python code block implementing `AsyncTaskDAG`.
    """)
    res = stream_chat(port, [{"role": "user", "content": prompt}], max_tokens=1600, temperature=0.1)
    code = extract_code(res["content"])
    harness = textwrap.dedent("""\
        import asyncio, time
        passed = 0
        async def _main():
            global passed
            # 1. Basic chain + diamond parallelism (concurrency=2)
            dag = AsyncTaskDAG()
            active = 0
            max_active = 0
            async def make_fn(val, delay=0.05):
                nonlocal active, max_active
                active += 1
                max_active = max(max_active, active)
                await asyncio.sleep(delay)
                active -= 1
                return val
            dag.add_task("a", lambda: make_fn(1, 0.03))
            dag.add_task("b", lambda: make_fn(2, 0.06), deps=["a"])
            dag.add_task("c", lambda: make_fn(3, 0.06), deps=["a"])
            dag.add_task("d", lambda: make_fn(4, 0.06), deps=["a"])
            dag.add_task("e", lambda: make_fn(5, 0.02), deps=["b", "c", "d"])
            t0 = time.monotonic()
            out = await dag.run(max_concurrency=2)
            elapsed = time.monotonic() - t0
            if out == {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5}: passed += 2
            if max_active == 2: passed += 1
            if elapsed < 0.23: passed += 1

            # 2. Cycle detection raises ValueError without executing tasks
            cyc = AsyncTaskDAG()
            executed = False
            async def bad():
                nonlocal executed
                executed = True
                return 1
            cyc.add_task("x", bad, deps=["y"])
            cyc.add_task("y", bad, deps=["x"])
            try:
                await cyc.run()
            except ValueError:
                if not executed: passed += 1

            # 3. Missing dependency raises ValueError
            miss = AsyncTaskDAG()
            miss.add_task("x", bad, deps=["nope"])
            try:
                await miss.run()
            except ValueError:
                passed += 1

            # 4. Retry succeeds on 3rd attempt (retries=2)
            r_dag = AsyncTaskDAG()
            tries = {"n": 0}
            async def flaky():
                tries["n"] += 1
                if tries["n"] < 3:
                    raise RuntimeError("boom")
                return "ok"
            r_dag.add_task("f", flaky, retries=2)
            rout = await r_dag.run()
            if rout == {"f": "ok"} and tries["n"] == 3: passed += 1

            # 5. Exhausted retry propagates RuntimeError
            f_dag = AsyncTaskDAG()
            async def always_fail():
                raise RuntimeError("dead")
            f_dag.add_task("dead", always_fail, retries=1)
            try:
                await f_dag.run()
            except RuntimeError:
                passed += 1

        asyncio.run(_main())
        print(f"SCORE={passed}")
    """)
    score, detail = run_python_grader(code, harness)
    return {
        "score": score,
        "max_score": 8,
        "tps": round(float(res["timings"].get("predicted_per_second") or 0.0), 2),
        "ttft_ms": res["ttft_any_ms"],
        "detail": detail,
    }


def eval_b3_bugfix(port: int) -> dict[str, Any]:
    buggy = textwrap.dedent("""\
        import os, time
        from pathlib import Path

        class WorkspaceToolCache:
            def __init__(self, base_dir: str, tags: list[str] = [], capacity: float = 2.0, refill_rate: float = 1.0):
                self.base_dir = Path(base_dir).resolve()
                self.tags = tags
                self.capacity = capacity
                self.refill_rate = refill_rate
                self.tokens = capacity
                self.last_check = time.monotonic()

            def consume(self, cost: float = 1.0) -> bool:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.last_check) * self.refill_rate)
                self.last_check = now
                if self.tokens < cost:
                    return False
                self.tokens -= cost
                return True

            def safe_read(self, rel_path: str) -> str:
                target = (self.base_dir / rel_path)
                return target.read_text(encoding="utf-8")
    """)
    prompt = textwrap.dedent(f"""\
        Find and fix ALL security and logic bugs in this Python module (mutable default arg,
        path traversal via `../` or absolute path / symlink escaping `base_dir`, and preserve
        strict `consume()` token accounting so invalid/non-positive costs raise ValueError and
        failed consume does not leak/corrupt state when rate=0 or huge cost, plus keep `tags` isolated per instance).
        Keep exact class and method signatures! Output ONLY one ```python code block:
        ```python
        {buggy}
        ```
    """)
    res = stream_chat(port, [{"role": "user", "content": prompt}], max_tokens=1400, temperature=0.1)
    code = extract_code(res["content"])
    harness = textwrap.dedent("""\
        import tempfile
        passed = 0
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "ws"
            root.mkdir()
            (root / "ok.txt").write_text("hello", encoding="utf-8")
            secret = Path(td) / "secret.txt"
            secret.write_text("TOPSECRET", encoding="utf-8")

            c1 = WorkspaceToolCache(str(root))
            c2 = WorkspaceToolCache(str(root))
            c1.tags.append("t1")
            if c2.tags == []: passed += 1
            if c1.safe_read("ok.txt") == "hello": passed += 1
            try:
                c1.safe_read("../secret.txt")
            except (ValueError, PermissionError):
                passed += 1
            try:
                c1.safe_read(str(secret))
            except (ValueError, PermissionError):
                passed += 1
            if c1.consume(1.5) is True and c1.consume(1.5) is False:
                passed += 1
            try:
                c1.consume(-1.0)
            except ValueError:
                passed += 1
        print(f"SCORE={passed}")
    """)
    score, detail = run_python_grader(code, harness)
    return {
        "score": score,
        "max_score": 6,
        "tps": round(float(res["timings"].get("predicted_per_second") or 0.0), 2),
        "detail": detail,
    }


def eval_b4_tool_calls(port: int) -> dict[str, Any]:
    cases = [
        (
            "config_read",
            "/opt/jarvis/brain/config.py dosyasini oku.",
            lambda name, args: name == "workspace_fs_git"
            and args.get("action") == "read_file"
            and "/opt/jarvis/brain/config.py" in str(args.get("path", "")),
        ),
        (
            "multiline_edit",
            "Dosya icerigi zaten bilinen /tmp/test.py icinde ek okuma yapmadan dogrudan edit_file cagir: 'MAX_RETRY = 1' satirini tam olarak 'MAX_RETRY = 3\\nTIMEOUT = 10' ile degistir.",
            lambda name, args: name == "workspace_fs_git"
            and args.get("action") == "edit_file"
            and "MAX_RETRY = 1" in str(args.get("target", ""))
            and "MAX_RETRY = 3" in str(args.get("replacement", ""))
            and "TIMEOUT = 10" in str(args.get("replacement", "")),
        ),
        (
            "memory_store",
            "Kalici hafizaya 'jarvis_coding_rule' konusuyla su kurali kaydet: Her PR once pytest ile dogrulanir.",
            lambda name, args: name == "memory_graph"
            and args.get("action") == "remember"
            and bool(args.get("subject"))
            and bool(args.get("fact_text")),
        ),
    ]
    score = 0
    details = []
    for cname, prompt, check in cases:
        res = stream_chat(
            port,
            [{"role": "system", "content": "Gerektiginde yalnizca native tool_call kullan."}, {"role": "user", "content": prompt}],
            tools=REAL_TOOLS,
            max_tokens=512,
            temperature=0.0,
        )
        tcs = res["tool_calls"]
        if not tcs:
            details.append({"case": cname, "ok": False, "reason": "no tool_calls", "raw": res["content"][:180]})
            continue
        score += 1  # emitted native tool call
        tc = tcs[0]
        try:
            args = json.loads(tc["arguments"]) if tc["arguments"] else {}
        except Exception as exc:
            details.append({"case": cname, "ok": False, "reason": f"bad json: {exc}", "raw": tc["arguments"]})
            continue
        ok = bool(check(tc["name"], args))
        if ok:
            score += 1
        details.append({"case": cname, "ok": ok, "name": tc["name"], "args": args})
    return {"score": score, "max_score": 6, "details": details}


def eval_b5_architect_json(port: int) -> dict[str, Any]:
    prompt = textwrap.dedent("""\
        JARVIS Yazilim Sirketi icin 'otonom QA ve kendini duzeltme dongusu' modulunu tasarla.
        CIKTI YALNIZCA asagidaki anahtarlara sahip gecerli bir JSON objesi olmalidir (baska hicbir metin yazma):
        {
          "summary_tr": "string (en az 15 karakter)",
          "modules": [{"path": "brain/company/...", "purpose": "string"}],
          "data_flow": ["adim 1", "adim 2", "adim 3"],
          "test_plan": ["test 1", "test 2"],
          "risks": ["risk 1"]
        }
    """)
    res = stream_chat(port, [{"role": "user", "content": prompt}], max_tokens=900, temperature=0.1)
    score = 0
    err = ""
    try:
        obj = extract_json(res["content"])
        if isinstance(obj, dict):
            score += 2
            if isinstance(obj.get("summary_tr"), str) and len(obj["summary_tr"]) >= 15 and not CJK_RE.search(obj["summary_tr"]):
                score += 1
            mods = obj.get("modules")
            if isinstance(mods, list) and len(mods) >= 2 and all(isinstance(m, dict) and "path" in m and "purpose" in m for m in mods):
                score += 1
            if isinstance(obj.get("data_flow"), list) and len(obj["data_flow"]) >= 3 and isinstance(obj.get("test_plan"), list) and len(obj.get("test_plan")) >= 2:
                score += 1
    except Exception as exc:
        err = str(exc)
    return {"score": score, "max_score": 5, "error": err}


def eval_b6_turkish_quality(port: int) -> dict[str, Any]:
    prompt = (
        "Mikroservisler ile moduler monolit arasindaki farki acikla. "
        "SADECE Turkce yaz. Tam olarak 4 numarali madde yaz (1., 2., 3., 4.). "
        "Tablo kullanma. Ingilizce baslik atma."
    )
    res = stream_chat(port, [{"role": "user", "content": prompt}], max_tokens=600, temperature=0.2)
    txt = strip_think(res["content"])
    score = 0
    if txt and not CJK_RE.search(txt):
        score += 2
    bullets = re.findall(r"(?m)^\s*(?:\*\*|[-*]\s+)?[1-4][.):]", txt)
    if len(bullets) == 4:
        score += 2
    elif len(bullets) >= 3:
        score += 1
    if "|---" not in txt and "| ---" not in txt and len(txt) >= 120:
        score += 1
    return {
        "score": score,
        "max_score": 5,
        "bullet_count": len(bullets),
        "has_cjk": bool(CJK_RE.search(txt)),
        "excerpt": txt[:320],
    }


def eval_b7_long_context(port: int) -> dict[str, Any]:
    filler_unit = (
        "def helper_service_handler_{idx}(payload: dict[str, object]) -> dict[str, object]:\n"
        "    # Standard internal telemetry transformation pipeline step\n"
        "    result = {{'step': {idx}, 'valid': bool(payload), 'mode': 'local_only'}}\n"
        "    return result\n\n"
    )
    # ~15,000 tokens synthetic Python repo dump
    top_chunks = [f"# === file: brain/services/part_{i}.py ===\n" + filler_unit.format(idx=i) for i in range(90)]
    needle_1 = (
        "\n# === file: auth/tokens.py ===\n"
        "SIGN_HEADER = 'X-Jarvis-Sig-V2'\n"
        "def sign_request(body: bytes) -> dict[str, str]:\n"
        "    return {{SIGN_HEADER: 'hmac_hex_placeholder'}}\n\n"
    )
    mid_chunks = [f"# === file: brain/workers/worker_{i}.py ===\n" + filler_unit.format(idx=i + 100) for i in range(110)]
    needle_2 = (
        "\n# === file: api/middleware.py ===\n"
        "EXPECTED_HEADER = 'X-Jarvis-Signature-V1'\n"
        "VERIFY_TIMEOUT_MS = 173\n"
        "def verify_request(headers: dict[str, str]) -> bool:\n"
        "    return EXPECTED_HEADER in headers\n\n"
    )
    tail_chunks = [f"# === file: brain/tests/gen_{i}.py ===\n" + filler_unit.format(idx=i + 200) for i in range(50)]
    repo_dump = "".join(top_chunks) + needle_1 + "".join(mid_chunks) + needle_2 + "".join(tail_chunks)

    prompt = (
        f"Asagidaki depo dokumunu incele ve auth ile api arasindaki header uyumsuzlugunu tespit et.\n\n"
        f"{repo_dump}\n\n"
        "Soru: Token imzalayan dosyanin adini ve header adini, dogrulayan dosyanin adini, "
        "bekledigi header adini ve VERIFY_TIMEOUT_MS degerini tek kisa paragrafta yaz."
    )
    res = stream_chat(port, [{"role": "user", "content": prompt}], max_tokens=300, temperature=0.0, timeout_s=240.0)
    txt = strip_think(res["content"])
    score = 0
    if "auth/tokens.py" in txt: score += 1
    if "X-Jarvis-Sig-V2" in txt: score += 1
    if "api/middleware.py" in txt: score += 1
    if "X-Jarvis-Signature-V1" in txt: score += 1
    if "173" in txt: score += 1
    hw = read_hw_stats()
    return {
        "score": score,
        "max_score": 5,
        "prompt_tokens": res["timings"].get("prompt_n"),
        "prompt_tps": round(float(res["timings"].get("prompt_per_second") or 0.0), 2),
        "gen_tps": round(float(res["timings"].get("predicted_per_second") or 0.0), 2),
        "ttft_ms": res["ttft_any_ms"],
        "peak_gtt_gib": hw["gtt_used_gib"],
        "ram_avail_gib": hw["ram_avail_gib"],
        "excerpt": txt[:260],
    }


def eval_sidecar(port: int) -> dict[str, Any]:
    # S-B1: Fast reflex + router JSON
    r1 = stream_chat(
        port,
        [{"role": "system", "content": "Kisa ve net Turkce yanit ver."}, {"role": "user", "content": "Selam, kisa bir gunaydin mesaji ver."}],
        max_tokens=80,
        temperature=0.2,
    )
    r2 = stream_chat(
        port,
        [{"role": "system", "content": "Sadece JSON don."}, {"role": "user", "content": 'Gorevi siniflandir: "Alcatel HUD icin yeni OpenGL efekti yaz ve test et" -> {"gear": 2, "role": "coder"}'}],
        max_tokens=80,
        temperature=0.0,
    )
    # S-B2: Noisy pytest traceback compression
    noisy_log = "\n".join([f"tests/test_ok_{i}.py::test_pass_{i} PASSED" for i in range(85)]) + textwrap.dedent("""
        =================================== FAILURES ===================================
        _________________________ test_tier2_hmac_challenge ____________________________
        brain/tests/test_gatekeeper_bwrap.py:67: in test_tier2_hmac_challenge
            assert verdict.approved is True
        E   AssertionError: assert False is True
        =========================== 1 failed, 85 passed ================================
    """)
    r3 = stream_chat(
        port,
        [{"role": "user", "content": f"Su test ciktisindan yalnizca JSON uret ({{\"failed_tests\": [...], \"file\": \"...\", \"line\": 0, \"root_cause_tr\": \"...\"}}):\n{noisy_log}"}],
        max_tokens=220,
        temperature=0.0,
    )
    s_score = 0
    try:
        j = extract_json(r3["content"])
        if isinstance(j, dict):
            s_score += 2
            if "test_tier2_hmac_challenge" in json.dumps(j): s_score += 1
            if "test_gatekeeper_bwrap.py" in str(j.get("file", "")): s_score += 1
            if str(j.get("line", "")) == "67" or j.get("line") == 67: s_score += 1
    except Exception:
        pass
    return {
        "cold_ttft_ms": r1["ttft_any_ms"],
        "warm_ttft_ms": r2["ttft_any_ms"],
        "gen_tps": round(float(r1["timings"].get("predicted_per_second") or 0.0), 2),
        "log_compress_score": s_score,
        "log_compress_max": 5,
        "hw": read_hw_stats(),
    }


def launch_server(
    model_path: str,
    port: int,
    ctx: int,
    parallel: int,
    reasoning: str,
    extra_args: list[str],
    ngl: int = 99,
    threads: int = 8,
    threads_batch: int = 12,
    ubatch: int = 512,
) -> tuple[subprocess.Popen[bytes], Path]:
    log_path = Path(f"/tmp/llama_bench_{port}.log")
    cmd = [
        LLAMA_SERVER_BIN,
        "--model", model_path,
        "--host", "127.0.0.1",
        "--port", str(port),
        "--ctx-size", str(ctx),
        "--parallel", str(parallel),
        "--flash-attn", "on",
        "--batch-size", "2048",
        "--ubatch-size", str(ubatch),
        "--kv-unified",
        "--cache-reuse", "256",
        "--cache-type-k", "q8_0",
        "--cache-type-v", "q8_0",
        "--threads", str(threads),
        "--threads-batch", str(threads_batch),
        "--load-mode", "none",
        "--jinja",
    ]
    if ngl > 0:
        cmd.extend(["--device", "Vulkan0", "--n-gpu-layers", str(ngl)])
    else:
        cmd.extend(["--n-gpu-layers", "0"])
    if reasoning:
        cmd.extend(["--reasoning", reasoning])
    cmd.extend(extra_args)

    log_f = open(log_path, "wb")
    env = dict(os.environ)
    env["GGML_VK_VISIBLE_DEVICES"] = "0"
    proc = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT, env=env)
    return proc, log_path


def stop_server(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    time.sleep(1.5)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--mode", choices=["primary", "sidecar", "coding_only"], default="primary")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--reasoning", default="off")
    ap.add_argument("--ngl", type=int, default=99)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--threads-batch", type=int, default=12)
    ap.add_argument("--ubatch", type=int, default=512)
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[])
    args = ap.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "slug": args.slug,
        "model": args.model,
        "mode": args.mode,
        "reasoning": args.reasoning,
        "ngl": args.ngl,
        "threads": args.threads,
        "threads_batch": args.threads_batch,
        "ubatch": args.ubatch,
        "extra": args.extra,
        "status": "starting",
    }

    proc = None
    log_path = Path(f"/tmp/llama_bench_{args.port}.log")
    t_load0 = time.perf_counter()
    try:
        proc, log_path = launch_server(
            args.model,
            args.port,
            args.ctx,
            args.parallel,
            args.reasoning,
            args.extra,
            ngl=args.ngl,
            threads=args.threads,
            threads_batch=args.threads_batch,
            ubatch=args.ubatch,
        )
        wait_health(args.port, proc, timeout_s=120.0)
        result["load_s"] = round(time.perf_counter() - t_load0, 2)
        result["idle_hw"] = read_hw_stats()

        if args.mode == "sidecar":
            result["sidecar"] = eval_sidecar(args.port)
            result["status"] = "ok"
        elif args.mode == "coding_only":
            result["b2_dag"] = eval_b2_dag_coding(args.port)
            result["b3_bugfix"] = eval_b3_bugfix(args.port)
            result["coding_score"] = result["b2_dag"]["score"] + result["b3_bugfix"]["score"]
            result["coding_max"] = 14
            result["status"] = "ok"
        else:
            result["b1_speed"] = eval_b1_speed(args.port)
            result["b2_dag"] = eval_b2_dag_coding(args.port)
            result["b3_bugfix"] = eval_b3_bugfix(args.port)
            result["b4_tools"] = eval_b4_tool_calls(args.port)
            result["b5_arch"] = eval_b5_architect_json(args.port)
            result["b6_turkish"] = eval_b6_turkish_quality(args.port)
            result["b7_longctx"] = eval_b7_long_context(args.port)
            total_q = (
                result["b2_dag"]["score"]
                + result["b3_bugfix"]["score"]
                + result["b4_tools"]["score"]
                + result["b5_arch"]["score"]
                + result["b6_turkish"]["score"]
                + result["b7_longctx"]["score"]
            )
            result["total_quality"] = total_q
            result["max_quality"] = 35
            result["status"] = "ok"
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = str(exc)
        if log_path.exists():
            result["server_log_tail"] = log_path.read_text(errors="replace")[-1500:]
    finally:
        stop_server(proc)

    out_path = RESULTS_DIR / f"{args.slug}.json"
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
