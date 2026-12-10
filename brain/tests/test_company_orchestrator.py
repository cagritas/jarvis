"""End-to-end unit & integration tests for Phase 4B: Local AI Software Company Orchestrator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from brain.api.protocol import SynapseEnvelope, SynapseEventType
from brain.company.orchestrator import CompanyOrchestrator
from brain.company.specs import TaskNode, extract_json_object, topological_task_layers
from brain.company.worktree_sandbox import WorktreeManager
from brain.config import BrainSettings
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyEngine


def test_topological_task_layers_and_cycle_detection() -> None:
    t1 = TaskNode(id="t1", title="Core module")
    t2 = TaskNode(id="t2", title="Metrics module")
    t3 = TaskNode(id="t3", title="Unit tests", depends_on=["t1", "t2"])

    waves = topological_task_layers([t1, t2, t3])
    assert len(waves) == 2
    assert {t.id for t in waves[0]} == {"t1", "t2"}
    assert [t.id for t in waves[1]] == ["t3"]

    c1 = TaskNode(id="a", title="A", depends_on=["b"])
    c2 = TaskNode(id="b", title="B", depends_on=["a"])
    with pytest.raises(ValueError, match="dongusel"):
        topological_task_layers([c1, c2])


def test_extract_json_object_strips_think() -> None:
    raw = '<think>planlama...</think>\n```json\n{"score": 91, "approved": true, "summary_tr": "Temiz"}\n```'
    parsed = extract_json_object(raw)
    assert parsed["score"] == 91
    assert parsed["approved"] is True


def _create_mini_repo(repo: Path) -> None:
    (repo / "app").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)
    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b  # buggy\n",
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_company_orchestrator_parallel_qa_autofix_and_ceo_merge(tmp_path: Path) -> None:
    repo = tmp_path / "mini_repo"
    _create_mini_repo(repo)
    wt_root = tmp_path / "worktrees"

    events: list[SynapseEnvelope] = []
    review_calls = {"count": 0}
    fast_calls: list[dict[str, Any]] = []

    async def emit(env: SynapseEnvelope) -> None:
        events.append(env)

    async def primary_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        user_prompt = body["messages"][-1]["content"]

        if "[ROL: BAS MIMAR (ARCHITECT)]" in user_prompt:
            payload = json.dumps(
                {
                    "summary_tr": "add duzeltmesi, stats modulu ve testler",
                    "design_notes": ["Tip guvenli ekleme"],
                    "tasks": [
                        {
                            "id": "t1",
                            "title": "Fix add",
                            "description": "Fix add bug in app/calc.py",
                            "target_files": ["app/calc.py"],
                            "depends_on": [],
                        },
                        {
                            "id": "t2",
                            "title": "Add stats",
                            "description": "Create app/stats.py",
                            "target_files": ["app/stats.py"],
                            "depends_on": [],
                        },
                        {
                            "id": "t3",
                            "title": "Write tests",
                            "description": "Add tests/test_calc.py",
                            "target_files": ["tests/test_calc.py"],
                            "depends_on": ["t1", "t2"],
                        },
                    ],
                    "acceptance_criteria": ["pytest pass"],
                },
                ensure_ascii=False,
            )
            return httpx.Response(200, json={"choices": [{"message": {"content": payload}}]})

        if "SANA ATANAN GOREV (t1):" in user_prompt:
            txt = (
                '<<<FILE_WRITE path="app/calc.py">>>\n'
                "def add(a: int, b: int) -> int:\n"
                "    return a + b\n"
                "<<<END_FILE_WRITE>>>"
            )
            return httpx.Response(200, json={"choices": [{"message": {"content": txt}}]})

        if "SANA ATANAN GOREV (t2):" in user_prompt:
            # Deliberately leave subtle bug so QA Auto-Fix loop must fix it after pytest fails!
            txt = (
                '<<<FILE_WRITE path="app/stats.py">>>\n'
                "def mean(vals: list[int]) -> float:\n"
                "    return sum(vals) / (len(vals) + 1)\n"
                "<<<END_FILE_WRITE>>>"
            )
            return httpx.Response(200, json={"choices": [{"message": {"content": txt}}]})

        if "SANA ATANAN GOREV (t3):" in user_prompt:
            txt = (
                '<<<FILE_WRITE path="tests/test_calc.py">>>\n'
                "from app.calc import add\n"
                "from app.stats import mean\n\n\n"
                "def test_all() -> None:\n"
                "    assert add(2, 3) == 5\n"
                "    assert mean([2, 4]) == 3.0\n"
                "<<<END_FILE_WRITE>>>"
            )
            return httpx.Response(200, json={"choices": [{"message": {"content": txt}}]})

        if "[ROL: QA MUHENDISI" in user_prompt:
            txt = (
                '<<<FILE_EDIT path="app/stats.py">>>\n'
                "<<<SEARCH>>>\n"
                "def mean(vals: list[int]) -> float:\n"
                "    return sum(vals) / (len(vals) + 1)\n"
                "<<<REPLACE>>>\n"
                "def mean(vals: list[int]) -> float:\n"
                "    if not vals:\n"
                "        return 0.0\n"
                "    return sum(vals) / len(vals)\n"
                "<<<END_FILE_EDIT>>>"
            )
            return httpx.Response(200, json={"choices": [{"message": {"content": txt}}]})

        if "[ROL: BAS DENETCI" in user_prompt:
            review_calls["count"] += 1
            if review_calls["count"] == 1:
                # First review requests 1 minor revision to test review->revision loop
                verdict = {
                    "score": 78,
                    "approved": False,
                    "summary_tr": "Bos liste testi eksik.",
                    "blocking_issues": [
                        {"severity": "blocker", "file": "tests/test_calc.py", "detail_tr": "mean([]) testi eklenmeli."}
                    ],
                    "praise_tr": ["Temiz kod"],
                }
            else:
                verdict = {
                    "score": 94,
                    "approved": True,
                    "summary_tr": "Tum kosullar eksiksiz karsilandi.",
                    "blocking_issues": [],
                    "praise_tr": ["Bos liste kenar durumu test edildi."],
                }
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(verdict, ensure_ascii=False)}}]})

        if "SANA ATANAN GOREV (rev_1):" in user_prompt:
            txt = (
                '<<<FILE_WRITE path="tests/test_calc.py">>>\n'
                "from app.calc import add\n"
                "from app.stats import mean\n\n\n"
                "def test_all() -> None:\n"
                "    assert add(2, 3) == 5\n"
                "    assert mean([2, 4]) == 3.0\n"
                "    assert mean([]) == 0.0\n"
                "<<<END_FILE_WRITE>>>"
            )
            return httpx.Response(200, json={"choices": [{"message": {"content": txt}}]})

        raise AssertionError(f"Beklenmeyen prompt: {user_prompt[:200]}")

    async def fast_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        fast_calls.append(body)
        diag = {
            "failing_target": "tests/test_calc.py::test_all",
            "file_hint": "app/stats.py:2",
            "root_cause_tr": "Paydada len(vals) + 1 kullanilmis.",
            "fix_hint_tr": "Paydayi len(vals) yap ve bos liste kontrolu ekle.",
        }
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(diag, ensure_ascii=False)}}]})

    settings = BrainSettings(
        runtime_dir=tmp_path,
        company_worktrees_dir=wt_root,
        company_max_qa_rounds=3,
        company_min_review_score=85,
        enable_fast_llm=True,
    )
    orch = CompanyOrchestrator(
        settings=settings,
        policy=PolicyEngine(hmac_secret=b"b" * 32),
        sandbox=BwrapSandbox(runtime_dir=tmp_path),
        hippocampus=None,
        worktree_mgr=WorktreeManager(worktrees_root=wt_root),
        llm_client=httpx.AsyncClient(base_url="http://primary/v1", transport=httpx.MockTransport(primary_handler)),
        fast_llm_client=httpx.AsyncClient(base_url="http://fast/v1", transport=httpx.MockTransport(fast_handler)),
        emit=emit,
    )

    await orch.register_project(
        slug="mini",
        repo_path=str(repo),
        default_branch="main",
        test_cmd=["python3", "-m", "pytest", "-q"],
        lint_cmd=[],
    )

    # Start mission in background so we can approve at the CEO Merge Gate
    started = await orch.start_mission("mini", "Fix add and add stats", "add ve stats ozellikleri", background=True)
    mid = started["mission_id"]

    # Wait until approval_req reaches SynapseBus (status == awaiting_ceo)
    import asyncio

    for _ in range(100):
        st = await orch.get_mission(mid)
        if st and st["status"] == "awaiting_ceo":
            break
        if st and st["status"] == "failed":
            raise AssertionError(f"Mission failed unexpectedly: {st['error_message']}")
        await asyncio.sleep(0.05)

    st_gate = await orch.get_mission(mid)
    assert st_gate is not None
    assert st_gate["status"] == "awaiting_ceo"
    assert st_gate["review_score"] == 94
    assert len(fast_calls) >= 1  # 1.7B fast sidecar compressed QA failure!
    assert "return a + b" in st_gate["final_diff"]

    # Approve via CEO Merge Gate
    assert await orch.approve_mission(mid, approved=True) is True
    for _ in range(60):
        st_done = await orch.get_mission(mid)
        if st_done and st_done["status"] == "merged":
            break
        await asyncio.sleep(0.05)

    st_done = await orch.get_mission(mid)
    assert st_done is not None
    assert st_done["status"] == "merged"
    assert (repo / "app" / "stats.py").exists()
    assert "assert mean([]) == 0.0" in (repo / "tests" / "test_calc.py").read_text(encoding="utf-8")
    assert any(e.event_type == SynapseEventType.COMPANY_STAGE and e.payload.get("stage") == "merged" for e in events)
    await orch.close()
