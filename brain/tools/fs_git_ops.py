"""Tier 0 (bwrap RO) + Tier 1 (diff approval) + Tier 2 (HMAC challenge) filesystem & git operations."""

from __future__ import annotations

import asyncio
import shlex
from pathlib import Path
from typing import Any

from brain.tools.registry import ToolContext, ToolDefinition


async def _run_host_argv(argv: list[str], cwd: str, timeout_s: float = 20.0) -> dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(
        *argv,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.communicate()
        return {"returncode": 124, "stdout": "", "stderr": "Komut zaman asimina ugradi."}
    return {
        "returncode": proc.returncode or 0,
        "stdout": out_b.decode("utf-8", errors="replace"),
        "stderr": err_b.decode("utf-8", errors="replace"),
    }


async def _handle_fs_git(args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    action = str(args.get("action", "")).strip().lower()
    raw_path = str(args.get("path", "")).strip()
    target = Path(raw_path).expanduser().resolve() if raw_path else ctx.settings.workspace_dir

    # --- Tier 0: Enforced inside kernel bwrap --ro-bind / / ---
    if action == "read_file":
        res = await ctx.sandbox.run_readonly(["cat", str(target)])
        if res.returncode != 0:
            return {"error": res.stderr.strip() or f"Okunamadi: {target}"}
        return {"path": str(target), "content": res.stdout[:16000]}

    if action == "list_dir":
        res = await ctx.sandbox.run_readonly(["ls", "-la", str(target)])
        return {"path": str(target), "returncode": res.returncode, "entries": res.stdout, "stderr": res.stderr}

    if action == "git_status":
        res = await ctx.sandbox.run_readonly(["git", "-C", str(target), "status", "--short", "--branch"])
        return {"repo": str(target), "returncode": res.returncode, "output": res.stdout, "stderr": res.stderr}

    if action == "git_diff":
        res = await ctx.sandbox.run_readonly(["git", "-C", str(target), "diff"])
        return {"repo": str(target), "returncode": res.returncode, "diff": res.stdout[:16000], "stderr": res.stderr}

    if action == "run_readonly_cmd":
        cmd_str = str(args.get("command", "")).strip()
        argv = shlex.split(cmd_str)
        cwd = str(target if target.is_dir() else ctx.settings.workspace_dir)
        res = await ctx.sandbox.run_readonly(argv, cwd=cwd)
        return {
            "returncode": res.returncode,
            "stdout": res.stdout[:12000],
            "stderr": res.stderr[:4000],
            "sandboxed_ro": True,
        }

    # --- Tier 1 (Only executed AFTER explicit Gatekeeper approval) ---
    if action == "write_file":
        content = str(args.get("content", ""))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"status": "written", "path": str(target), "bytes": len(content.encode("utf-8"))}

    if action == "edit_file":
        if not target.exists():
            return {"error": f"Hedef dosya bulunamadi: {target}"}
        old_text = target.read_text(encoding="utf-8")
        target_snip = str(args.get("target", ""))
        replacement = str(args.get("replacement", ""))
        if target_snip not in old_text:
            return {"error": f"Degistirilecek metin blok {target} icinde bulunamadi."}
        updated = old_text.replace(target_snip, replacement, 1)
        target.write_text(updated, encoding="utf-8")
        return {"status": "edited", "path": str(target)}

    if action == "git_commit":
        repo_dir = str(target if target.is_dir() else ctx.settings.workspace_dir)
        msg = str(args.get("message", "jarvis: update")).strip()
        add_res = await _run_host_argv(["git", "-C", repo_dir, "add", "-A"], cwd=repo_dir)
        if add_res["returncode"] != 0:
            return add_res
        return await _run_host_argv(["git", "-C", repo_dir, "commit", "-m", msg], cwd=repo_dir)

    # --- Tier 2 (Only executed AFTER 4-digit HMAC verification) ---
    if action == "delete_file":
        if not target.exists():
            return {"error": f"Silinecek dosya mevcut degil: {target}"}
        if target.is_dir():
            return {"error": "Guvenlik geregi klasor silme yerine tekil dosya belirtin."}
        target.unlink()
        return {"status": "deleted", "path": str(target)}

    if action == "run_privileged_cmd":
        cmd_str = str(args.get("command", "")).strip()
        argv = shlex.split(cmd_str)
        cwd = str(target if target.is_dir() else ctx.settings.workspace_dir)
        return await _run_host_argv(argv, cwd=cwd)

    return {"error": f"Desteklenmeyen action: {action}"}


WORKSPACE_FS_GIT_TOOL = ToolDefinition(
    name="workspace_fs_git",
    description=(
        "Dosya okuma/listeleme/git inceleme (Seviye 0 salt-okunur bwrap kafesi), "
        "dosya yazma/duzenleme/commit (Seviye 1 diff onayi gerektirir) ve dosya silme "
        "(Seviye 2 4 haneli HMAC guvenlik kodu gerektirir)."
    ),
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "read_file",
                    "list_dir",
                    "git_status",
                    "git_diff",
                    "run_readonly_cmd",
                    "write_file",
                    "edit_file",
                    "git_commit",
                    "delete_file",
                    "run_privileged_cmd",
                ],
            },
            "path": {"type": "string", "description": "Hedef dosya veya klasor yolu."},
            "content": {"type": "string", "description": "write_file icin yeni dosya icerigi."},
            "target": {"type": "string", "description": "edit_file icin degistirilecek eski metin."},
            "replacement": {"type": "string", "description": "edit_file icin yerine konacak yeni metin."},
            "command": {"type": "string", "description": "Calistirilacak komut."},
            "message": {"type": "string", "description": "git_commit mesaji."},
        },
        "required": ["action"],
        "additionalProperties": False,
    },
    handler=_handle_fs_git,
)
