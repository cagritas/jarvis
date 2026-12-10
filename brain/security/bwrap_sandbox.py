"""Kernel-enforced read-only Linux bubblewrap (bwrap) sandbox runner."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class SandboxResult:
    """Captured output from a bubblewrap read-only execution."""

    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False


class BwrapSandbox:
    """Executes Tier 0 read-only commands inside an unprivileged read-only namespace."""

    def __init__(self, runtime_dir: Path = Path("/tmp/jarvis-runtime"), default_timeout_s: float = 20.0) -> None:
        self._runtime_dir = runtime_dir
        self._default_timeout_s = default_timeout_s

    @staticmethod
    def is_available() -> bool:
        return shutil.which("bwrap") is not None

    def build_bwrap_argv(self, argv: list[str], cwd: str = "/") -> list[str]:
        """Construct bubblewrap argument vector with strict --ro-bind root."""
        cmd = [
            "bwrap",
            "--ro-bind", "/", "/",
            "--dev", "/dev",
            "--proc", "/proc",
            "--tmpfs", "/tmp",
        ]
        if self._runtime_dir.exists():
            rt = str(self._runtime_dir)
            cmd.extend(["--ro-bind-try", rt, rt])
        cmd.extend([
            "--unshare-pid",
            "--die-with-parent",
            "--chdir", cwd,
            "--",
            *argv,
        ])
        return cmd

    async def run_readonly(
        self,
        argv: list[str],
        cwd: str = "/",
        timeout_s: float | None = None,
    ) -> SandboxResult:
        """Run argv inside bubblewrap --ro-bind / / and return captured stdout/stderr."""
        if not argv:
            return SandboxResult(returncode=1, stdout="", stderr="Bos komut vektörü.")

        effective_timeout = timeout_s or self._default_timeout_s
        bwrap_argv = self.build_bwrap_argv(argv, cwd=cwd)

        proc = await asyncio.create_subprocess_exec(
            *bwrap_argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=effective_timeout)
        except TimeoutError:
            proc.kill()
            await proc.communicate()
            return SandboxResult(
                returncode=124,
                stdout="",
                stderr=f"Komut {effective_timeout}s zaman asimina ugradi.",
                timed_out=True,
            )

        return SandboxResult(
            returncode=proc.returncode or 0,
            stdout=stdout_b.decode("utf-8", errors="replace"),
            stderr=stderr_b.decode("utf-8", errors="replace"),
        )

    @staticmethod
    def _validate_worktree_scope(
        worktree_dir: Path,
        allowed_worktree_roots: tuple[Path, ...] | None = None,
    ) -> Path:
        """Ensure worktree_dir is inside an isolated worktree root and never a system directory."""
        wt = worktree_dir.resolve()
        forbidden = {
            Path("/").resolve(),
            Path("/opt/jarvis").resolve(),
            Path("/opt/jarvis/brain").resolve(),
            Path("/home/cagri").resolve(),
        }
        if wt in forbidden or not wt.exists() or not wt.is_dir():
            raise PermissionError(f"Gecersiz veya yasak worktree dizini: {wt}")

        roots: list[Path] = [Path("/opt/jarvis/workspaces/worktrees"), Path("/tmp")]
        if Path("/private/tmp").exists():
            roots.append(Path("/private/tmp"))
        if Path("/var/folders").exists():
            roots.append(Path("/var/folders"))
        if allowed_worktree_roots:
            roots.extend(allowed_worktree_roots)

        wt_str = str(wt)
        for root in roots:
            try:
                r_str = str(root.resolve())
            except OSError:
                r_str = str(root)
            if wt_str != r_str and wt_str.startswith(r_str.rstrip("/") + "/"):
                return wt

        raise PermissionError(f"Worktree kum havuzu yalnizca izole dizinlerde calisabilir: {wt}")

    def build_worktree_bwrap_argv(
        self,
        argv: list[str],
        worktree_dir: Path,
        cwd: str | None = None,
        allow_network: bool = False,
        allowed_worktree_roots: tuple[Path, ...] | None = None,
    ) -> list[str]:
        """Construct bubblewrap vector: read-only OS root, writable worktree bind only, net isolated."""
        wt = self._validate_worktree_scope(worktree_dir, allowed_worktree_roots)
        wt_str = str(wt)
        py_path = f"{wt_str}:{wt_str}/src" if (wt / "src").is_dir() else wt_str
        exe_bin = str(Path(sys.executable).parent)
        host_path = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")
        env_path = f"{exe_bin}:/opt/jarvis/venv/bin:/opt/jarvis/bin:{host_path}"
        cmd = [
            "bwrap",
            "--ro-bind", "/", "/",
            "--dev", "/dev",
            "--proc", "/proc",
            "--tmpfs", "/tmp",
            "--bind", wt_str, wt_str,
            "--setenv", "HOME", "/tmp",
            "--setenv", "XDG_CACHE_HOME", "/tmp/.cache",
            "--setenv", "RUFF_CACHE_DIR", "/tmp/.ruff_cache",
            "--setenv", "MYPY_CACHE_DIR", "/tmp/.mypy_cache",
            "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
            "--setenv", "PYTHONPATH", py_path,
            "--setenv", "PATH", env_path,
            "--unshare-pid",
            "--die-with-parent",
        ]
        if not allow_network:
            cmd.append("--unshare-net")
        cmd.extend([
            "--chdir", cwd or wt_str,
            "--",
            *argv,
        ])
        return cmd

    async def run_worktree_cmd(
        self,
        argv: list[str],
        worktree_dir: Path,
        cwd: str | None = None,
        timeout_s: float = 60.0,
        allow_network: bool = False,
        allowed_worktree_roots: tuple[Path, ...] | None = None,
    ) -> SandboxResult:
        """Execute test/lint command inside isolated worktree (network-disabled bwrap on Linux)."""
        if not argv:
            return SandboxResult(returncode=1, stdout="", stderr="Bos komut vektörü.")

        wt = self._validate_worktree_scope(worktree_dir, allowed_worktree_roots)
        if self.is_available():
            exec_argv = self.build_worktree_bwrap_argv(
                argv=argv,
                worktree_dir=wt,
                cwd=cwd,
                allow_network=allow_network,
                allowed_worktree_roots=allowed_worktree_roots,
            )
            proc_cwd = None
            proc_env = None
        else:
            exec_argv = list(argv)
            proc_cwd = cwd or str(wt)
            wt_str = str(wt)
            py_path = f"{wt_str}:{wt_str}/src" if (wt / "src").is_dir() else wt_str
            existing_pp = os.environ.get("PYTHONPATH", "")
            proc_env = {
                **os.environ,
                "PYTHONPATH": f"{py_path}:{existing_pp}" if existing_pp else py_path,
                "PYTHONDONTWRITEBYTECODE": "1",
            }

        proc = await asyncio.create_subprocess_exec(
            *exec_argv,
            cwd=proc_cwd,
            env=proc_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except TimeoutError:
            proc.kill()
            await proc.communicate()
            return SandboxResult(
                returncode=124,
                stdout="",
                stderr=f"Worktree komutu {timeout_s}s zaman asimina ugradi.",
                timed_out=True,
            )

        return SandboxResult(
            returncode=proc.returncode or 0,
            stdout=stdout_b.decode("utf-8", errors="replace"),
            stderr=stderr_b.decode("utf-8", errors="replace"),
        )
