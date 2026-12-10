"""Tests for kernel bubblewrap RO sandbox and Gatekeeper Tier 0/1/2 HMAC policy enforcement."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from brain.api.protocol import SecurityTier
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyBlockedError, PolicyEngine


def test_policy_classifications_and_blocks() -> None:
    policy = PolicyEngine(hmac_secret=b"x" * 32)

    assert policy.classify("inspect_own_hardware", {"action": "summary"})[0] == SecurityTier.TIER0_READONLY
    assert policy.classify("search_web_local", {"query": "linux"})[0] == SecurityTier.TIER0_READONLY
    assert policy.classify("workspace_fs_git", {"action": "read_file", "path": "/etc/hostname"})[0] == SecurityTier.TIER0_READONLY
    assert policy.classify("workspace_fs_git", {"action": "write_file", "path": "/tmp/jarvis-runtime/a.txt"})[0] == SecurityTier.TIER1_DIFF_APPROVAL
    assert policy.classify("workspace_fs_git", {"action": "delete_file", "path": "/tmp/jarvis-runtime/a.txt"})[0] == SecurityTier.TIER2_HMAC_CHALLENGE
    assert policy.classify("escalate_to_antigravity", {"task_spec": "refactor"})[0] == SecurityTier.TIER1_DIFF_APPROVAL

    # Read-only shell injection must be blocked
    with pytest.raises(PolicyBlockedError):
        policy.classify("workspace_fs_git", {"action": "run_readonly_cmd", "command": "ls /; rm -rf /tmp/x"})

    # Catastrophic paths must be blocked
    with pytest.raises(PolicyBlockedError):
        policy.classify("workspace_fs_git", {"action": "delete_file", "path": "/etc/shadow"})

    # Out-of-scope write path must be blocked
    with pytest.raises(PolicyBlockedError):
        policy.classify("workspace_fs_git", {"action": "write_file", "path": "/var/www/evil.txt"})


def test_tier2_hmac_challenge_verification() -> None:
    policy = PolicyEngine(hmac_secret=b"k" * 32)
    req = policy.create_approval_request(
        tool_name="workspace_fs_git",
        action="delete_file",
        arguments={"action": "delete_file", "path": "/tmp/jarvis-runtime/t.txt"},
        tier=SecurityTier.TIER2_HMAC_CHALLENGE,
    )
    assert req.display_challenge_code is not None
    assert len(req.display_challenge_code) == 4
    assert req.display_challenge_code.isdigit()

    wrong_code = "0000" if req.display_challenge_code != "0000" else "9999"
    ok_wrong, msg_wrong = policy.verify_resolution(req.approval_id, approved=True, challenge_code=wrong_code)
    assert not ok_wrong
    assert "Hatali" in msg_wrong

    # Re-create and test exact HMAC code
    req2 = policy.create_approval_request(
        tool_name="workspace_fs_git",
        action="delete_file",
        arguments={"action": "delete_file", "path": "/tmp/jarvis-runtime/t.txt"},
        tier=SecurityTier.TIER2_HMAC_CHALLENGE,
    )
    ok_right, _ = policy.verify_resolution(
        req2.approval_id,
        approved=True,
        challenge_code=req2.display_challenge_code,
    )
    assert ok_right


@pytest.mark.asyncio
async def test_bwrap_kernel_readonly_blocks_writes_and_deletes(tmp_path: Path) -> None:
    if not BwrapSandbox.is_available():
        pytest.skip("bwrap binary not installed on this host")

    sandbox = BwrapSandbox(runtime_dir=Path("/tmp/jarvis-runtime"))
    probe_home = Path(os.path.expanduser("~/bwrap_should_fail.txt"))

    # 1. Attempt touch in $HOME inside bwrap -> must fail with Read-only file system
    res_home = await sandbox.run_readonly(["touch", str(probe_home)])
    assert res_home.returncode != 0
    assert "Read-only file system" in res_home.stderr or "Permission denied" in res_home.stderr
    assert not probe_home.exists()

    # 2. Attempt touch in /etc -> must fail with Read-only file system
    res_etc = await sandbox.run_readonly(["touch", "/etc/bwrap_should_fail"])
    assert res_etc.returncode != 0
    assert "Read-only file system" in res_etc.stderr or "Permission denied" in res_etc.stderr

    # 3. Attempt touch in /tmp/jarvis-runtime -> must ALSO fail because bound --ro-bind-try
    rt_probe = Path("/tmp/jarvis-runtime/bwrap_ro_probe.txt")
    if Path("/tmp/jarvis-runtime").exists():
        res_rt = await sandbox.run_readonly(["touch", str(rt_probe)])
        assert res_rt.returncode != 0
        assert not rt_probe.exists()

    # 4. Reading /etc/hostname works cleanly inside bwrap
    res_read = await sandbox.run_readonly(["cat", "/etc/hostname"])
    assert res_read.returncode == 0
    assert len(res_read.stdout.strip()) > 0
