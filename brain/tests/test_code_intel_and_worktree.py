"""Tests for Phase 4A: CodeIntel AST RepoMap, symbol slicing, code search, and isolated worktree + bwrap sandbox."""

from __future__ import annotations

from pathlib import Path

import pytest

from brain.company.code_intel import build_repo_map, read_symbol, search_code
from brain.company.worktree_sandbox import FileEditOp, WorktreeManager, parse_agent_file_ops
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyEngine


def _make_sample_repo(repo_dir: Path) -> None:
    (repo_dir / "pkg").mkdir(parents=True, exist_ok=True)
    (repo_dir / "tests").mkdir(parents=True, exist_ok=True)
    (repo_dir / ".env").write_text("SECRET_TOKEN=must_never_leak\n", encoding="utf-8")
    (repo_dir / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "pkg" / "core.py").write_text(
        '''"""Core calculator module."""


class RateLimiter:
    """Simple counter-based limiter."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.count = 0

    def allow(self) -> bool:
        if self.count >= self.limit:
            return False
        self.count += 1
        return True
''',
        encoding="utf-8",
    )
    (repo_dir / "pkg" / "service.py").write_text(
        '''"""Service entrypoint using RateLimiter."""

from pkg.core import RateLimiter


def handle_request(limiter: RateLimiter, user: str) -> str:
    if not limiter.allow():
        return f"blocked:{user}"
    return f"ok:{user}"
''',
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_service.py").write_text(
        '''from pkg.core import RateLimiter
from pkg.service import handle_request


def test_handle_request() -> None:
    lim = RateLimiter(1)
    assert handle_request(lim, "cagri") == "ok:cagri"
    assert handle_request(lim, "cagri") == "blocked:cagri"
''',
        encoding="utf-8",
    )


def test_code_intel_repomap_symbol_and_search(tmp_path: Path) -> None:
    repo = tmp_path / "sample_repo"
    _make_sample_repo(repo)

    rm = build_repo_map(repo, max_tokens=1500, focus_query="RateLimiter allow")
    assert rm.included_files == 4
    assert "pkg/core.py" in rm.rendered_map
    assert "class RateLimiter" in rm.rendered_map
    assert "def allow(self) -> bool" in rm.rendered_map
    assert ".env" not in rm.rendered_map
    assert "must_never_leak" not in rm.rendered_map

    sym = read_symbol(repo, "pkg/core.py", "RateLimiter.allow")
    assert "def allow(self) -> bool:" in sym["content"]
    assert "self.count += 1" in sym["content"]

    with pytest.raises(PermissionError):
        read_symbol(repo, ".env", "SECRET_TOKEN")
    with pytest.raises(PermissionError):
        read_symbol(repo, "../outside.py", "foo")

    hits = search_code(repo, r"RateLimiter")
    assert len(hits) >= 2
    assert all(".env" not in h["path"] for h in hits)

    policy = PolicyEngine(hmac_secret=b"a" * 32)
    tier, act = policy.classify("code_intel", {"action": "repo_map"})
    assert int(tier) == 0
    assert act == "repo_map"


def test_parse_agent_file_ops() -> None:
    raw = """
```
<<<FILE_WRITE path="pkg/new_mod.py">>>
def greet(name: str) -> str:
    return f"hello {name}"
<<<END_FILE_WRITE>>>

<<<FILE_EDIT path="pkg/core.py">>>
<<<SEARCH>>>
    def allow(self) -> bool:
        if self.count >= self.limit:
            return False
<<<REPLACE>>>
    def allow(self) -> bool:
        if self.count >= self.limit:
            return False
<<<END_FILE_EDIT>>>
```
"""
    ops = parse_agent_file_ops(raw)
    assert len(ops) == 2
    assert ops[0].kind == "write"
    assert ops[0].path == "pkg/new_mod.py"
    assert ops[1].kind == "edit"
    assert ops[1].path == "pkg/core.py"

    # Also handle mismatched 2-bracket LLM output + nested fences cleanly
    relaxed = (
        '<<<FILE_WRITE path="pkg/x.py">>\n'
        "```python\n"
        "def ping() -> str:\n"
        '    return "pong"\n'
        "```\n"
        "<<<END_FILE_WRITE>>\n\n"
        '<<FILE_EDIT path="pkg/core.py">>\n'
        "<<SEARCH>>\n"
        "old()\n"
        "<<REPLACE>>\n"
        "new()\n"
        "<<<END_FILE_EDIT>>\n"
    )
    ops2 = parse_agent_file_ops(relaxed)
    assert len(ops2) == 2
    assert ops2[0].kind == "write"
    assert ops2[0].path == "pkg/x.py"
    assert ops2[0].content.startswith("def ping() -> str:")
    assert ops2[1].kind == "edit"
    assert ops2[1].replace == "new()"


@pytest.mark.asyncio
async def test_worktree_isolation_fuzzy_edit_bwrap_and_merge(tmp_path: Path) -> None:
    repo = tmp_path / "proj"
    _make_sample_repo(repo)
    wt_root = tmp_path / "worktrees"

    mgr = WorktreeManager(worktrees_root=wt_root)
    base_branch = await mgr.ensure_git_repo(repo, default_branch="main")
    assert base_branch == "main"

    handle = await mgr.create_worktree(repo, mission_id="m12345678", slug="feature-limit", base_branch="main")
    assert handle.worktree_path.exists()
    assert handle.branch_name.startswith("jarvis/m1234567")

    # Apply fuzzy-indentation edit inside worktree (base repo stays untouched)
    ops = [
        FileEditOp(
            kind="edit",
            path="pkg/service.py",
            search='def handle_request(limiter: RateLimiter, user: str) -> str:\n    if not limiter.allow():\n        return f"blocked:{user}"\n    return f"ok:{user}"',
            replace='def handle_request(limiter: RateLimiter, user: str) -> str:\n    if not limiter.allow():\n        return f"denied:{user}"\n    return f"allowed:{user}"',
        ),
        FileEditOp(
            kind="write",
            path="tests/test_service.py",
            content=(
                'from pkg.core import RateLimiter\n'
                'from pkg.service import handle_request\n\n\n'
                'def test_handle_request() -> None:\n'
                '    lim = RateLimiter(1)\n'
                '    assert handle_request(lim, "cagri") == "allowed:cagri"\n'
                '    assert handle_request(lim, "cagri") == "denied:cagri"\n'
            ),
        ),
    ]
    applied = mgr.apply_file_ops(handle, ops)
    assert len(applied) == 2

    # Base repo main branch must still have original content
    assert 'return f"ok:{user}"' in (repo / "pkg" / "service.py").read_text(encoding="utf-8")

    # Syntax errors must fail immediately before touching disk
    with pytest.raises(ValueError):
        mgr.apply_file_ops(handle, [FileEditOp(kind="write", path="pkg/bad.py", content="def broken(:\n")])
    assert not (handle.worktree_path / "pkg" / "bad.py").exists()

    sandbox = BwrapSandbox(runtime_dir=tmp_path)
    report = await mgr.run_verification(
        handle,
        sandbox=sandbox,
        test_cmd=["python3", "-m", "pytest", "-q"],
    )
    assert report.passed is True

    # On Linux (jarvis) verify bwrap truly blocks host writes & network inside worktree sandbox
    if sandbox.is_available():
        probe = await sandbox.run_worktree_cmd(
            [
                "python3",
                "-c",
                (
                    "import socket; from pathlib import Path\n"
                    "try:\n"
                    "    Path('/opt/jarvis/brain/_forbidden_probe').write_text('x')\n"
                    "    raise SystemExit(2)\n"
                    "except OSError:\n"
                    "    pass\n"
                    "s = socket.socket()\n"
                    "s.settimeout(0.5)\n"
                    "try:\n"
                    "    s.connect(('1.1.1.1', 80))\n"
                    "    raise SystemExit(3)\n"
                    "except OSError:\n"
                    "    print('SANDBOX_ENFORCED')\n"
                ),
            ],
            worktree_dir=handle.worktree_path,
            allow_network=False,
            allowed_worktree_roots=(wt_root,),
        )
        assert probe.returncode == 0
        assert "SANDBOX_ENFORCED" in probe.stdout

    diff_txt = await mgr.collect_unified_diff(handle)
    assert "allowed:{user}" in diff_txt

    merge_res = await mgr.merge_into_base(handle, commit_message="feat: update response prefix")
    assert merge_res["status"] == "merged"
    assert not handle.worktree_path.exists()
    assert 'return f"allowed:{user}"' in (repo / "pkg" / "service.py").read_text(encoding="utf-8")
