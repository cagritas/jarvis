"""Kernel-enforced read-only Linux bubblewrap (bwrap) sandbox runner."""

from __future__ import annotations

import asyncio
import shutil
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
        except asyncio.TimeoutError:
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
