"""Automated repository portfolio hygiene checks: zero broken Markdown links, zero legacy clutter, zero leaks."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_HTML_IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']')
_LEGACY_PATH_TOKENS = (
    "3Dprint/",
    "hardware_teardown/",
    "cad/custom_laptop_showcase",
    "Sov_Fotograflari",
    "Alisveris",
    "BENI_OKU",
    "carcasa-",
    ".HEIC",
    ".xlsx",
)
_FORBIDDEN_LEAK_RE = re.compile(
    r"(/Users/cagri|file:///|172\.27\.149\.115|1996993|jarvis_local_pg_2026|cagriitas)"
)


def _git_tracked_files(repo_root: Path) -> list[Path]:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [repo_root / line.strip() for line in res.stdout.splitlines() if line.strip()]


def test_repo_portfolio_integrity() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    if not (repo_root / ".git").exists():
        return  # Installed outside git checkout (e.g., runtime sync dir)

    tracked = _git_tracked_files(repo_root)
    rel_paths = [str(p.relative_to(repo_root)).replace("\\", "/") for p in tracked]

    # 1. No legacy/clutter paths or Turkish asset filenames in tracked files
    for rel in rel_paths:
        assert all(tok not in rel for tok in _LEGACY_PATH_TOKENS), f"Legacy/clutter path still tracked: {rel}"

    # 2. All Markdown relative links & image tags resolve to real tracked/existing paths
    md_files = [p for p in tracked if p.suffix.lower() == ".md" and p.exists()]
    broken_links: list[str] = []
    for md in md_files:
        text = md.read_text(encoding="utf-8", errors="replace")
        for target in [*_MD_LINK_RE.findall(text), *_HTML_IMG_RE.findall(text)]:
            clean = target.split("#", 1)[0].strip()
            if not clean or clean.startswith(("http://", "https://", "mailto:", "badge")):
                continue
            resolved = (md.parent / clean).resolve()
            if not resolved.exists():
                broken_links.append(f"{md.relative_to(repo_root)} -> {target}")

    assert not broken_links, "Broken Markdown links/images found:\n" + "\n".join(broken_links)

    # 3. Zero secret, IP, or local workstation path leaks across text files
    text_exts = {".py", ".md", ".sh", ".yml", ".yaml", ".toml", ".json", ".sql", ".java", ".js", ".css", ".html", ".example"}
    self_rel = "brain/tests/test_repo_portfolio_integrity.py"
    leaks: list[str] = []
    for p in tracked:
        rel = str(p.relative_to(repo_root)).replace("\\", "/")
        if rel == self_rel or p.suffix.lower() not in text_exts or not p.exists():
            continue
        content = p.read_text(encoding="utf-8", errors="replace")
        m = _FORBIDDEN_LEAK_RE.search(content)
        if m:
            leaks.append(f"{rel}: matched {m.group(0)!r}")

    assert not leaks, "Forbidden personal path/IP/secret matched:\n" + "\n".join(leaks)
