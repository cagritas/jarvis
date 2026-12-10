"""Cerrahi AST Repo-Map, symbol slicing, and fast code search for JARVIS DevCompany."""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from brain.security.policy_engine import _SENSITIVE_FILE_PATTERNS

IGNORED_DIRS = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "build",
    "dist",
    "target",
    ".next",
    ".gradle",
})

SUPPORTED_CODE_EXTS = frozenset({
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".java", ".go", ".rs", ".sql", ".sh",
})

_JS_TS_CLASS_RE = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?(class|interface|type|enum)\s+([A-Za-z_][A-Za-z0-9_]*)")
_JS_TS_FN_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)"
    r"|^\s*(?:export\s+)?const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:async\s+)?\(([^)]*)\)\s*=>"
)
_JS_IMPORT_RE = re.compile(r"""(?:from|require\()\s*['"]([^'"]+)['"]""")
_JAVA_TYPE_RE = re.compile(r"^\s*(?:public|private|protected)?\s*(?:static|final|abstract)?\s*(class|interface|enum)\s+([A-Za-z_][A-Za-z0-9_]*)")
_SQL_TABLE_RE = re.compile(r"^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][A-Za-z0-9_.]*)", re.IGNORECASE)


@dataclass(slots=True)
class SymbolInfo:
    """Extracted function, method, or class signature with line range."""

    name: str
    kind: str  # class | function | method | table | type
    signature: str
    start_line: int
    end_line: int
    parent: str | None = None


@dataclass(slots=True)
class FileSummary:
    """Structural summary of a single source file."""

    rel_path: str
    language: str
    line_count: int
    imports: list[str] = field(default_factory=list)
    symbols: list[SymbolInfo] = field(default_factory=list)
    score: float = 0.0


@dataclass(slots=True)
class RepoMap:
    """Budgeted structural map suitable for fitting large repos into local KV context."""

    repo_root: str
    total_files: int
    included_files: int
    estimated_tokens: int
    rendered_map: str


def _is_sensitive_rel(rel_path: str) -> bool:
    norm = "/" + rel_path.lstrip("/")
    return any(pat.search(norm) or pat.search(rel_path) for pat in _SENSITIVE_FILE_PATTERNS)


def _resolve_repo_path(repo_root: Path, rel_path: str) -> Path:
    root = repo_root.resolve()
    candidate = (root / rel_path).resolve()
    root_str = str(root)
    cand_str = str(candidate)
    if cand_str != root_str and not cand_str.startswith(root_str.rstrip("/") + "/"):
        raise PermissionError(f"Gecersiz yol (depo disi erisim engellendi): {rel_path}")
    if _is_sensitive_rel(rel_path) or _is_sensitive_rel(cand_str):
        raise PermissionError(f"Hassas dosya sifir-guven kuraliyla engellendi: {rel_path}")
    return candidate


def _iter_repo_files(repo_root: Path) -> list[Path]:
    root = repo_root.resolve()
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".pytest"))
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.suffix.lower() not in SUPPORTED_CODE_EXTS:
                continue
            rel = str(fpath.relative_to(root)).replace("\\", "/")
            if _is_sensitive_rel(rel):
                continue
            files.append(fpath)
    return files


def _format_py_fn_sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    parts: list[str] = []
    pos_args = list(node.args.posonlyargs) + list(node.args.args)
    for arg in pos_args:
        ann = ast.unparse(arg.annotation) if arg.annotation else ""
        parts.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    if node.args.vararg:
        parts.append(f"*{node.args.vararg.arg}")
    for arg in node.args.kwonlyargs:
        ann = ast.unparse(arg.annotation) if arg.annotation else ""
        parts.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    if node.args.kwarg:
        parts.append(f"**{node.args.kwarg.arg}")
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {node.name}({', '.join(parts)}){ret}"


def _summarize_python_file(rel_path: str, text: str) -> FileSummary:
    lines = text.splitlines()
    summary = FileSummary(rel_path=rel_path, language="python", line_count=len(lines))
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return summary

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                summary.imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                summary.imports.append(node.module)
        elif isinstance(node, ast.ClassDef):
            bases = ", ".join(ast.unparse(b) for b in node.bases) if node.bases else ""
            cls_sig = f"class {node.name}({bases})" if bases else f"class {node.name}"
            summary.symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="class",
                    signature=cls_sig,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                )
            )
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    summary.symbols.append(
                        SymbolInfo(
                            name=f"{node.name}.{item.name}",
                            kind="method",
                            signature=_format_py_fn_sig(item),
                            start_line=item.lineno,
                            end_line=item.end_lineno or item.lineno,
                            parent=node.name,
                        )
                    )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            summary.symbols.append(
                SymbolInfo(
                    name=node.name,
                    kind="function",
                    signature=_format_py_fn_sig(node),
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                )
            )
    return summary


def _summarize_generic_file(rel_path: str, ext: str, text: str) -> FileSummary:
    lines = text.splitlines()
    lang = ext.lstrip(".")
    summary = FileSummary(rel_path=rel_path, language=lang, line_count=len(lines))
    for idx, line in enumerate(lines, start=1):
        for imp in _JS_IMPORT_RE.findall(line):
            summary.imports.append(imp)
        if ext == ".sql":
            m = _SQL_TABLE_RE.match(line)
            if m:
                summary.symbols.append(
                    SymbolInfo(name=m.group(1), kind="table", signature=line.strip().rstrip("{"), start_line=idx, end_line=idx)
                )
            continue
        if ext == ".java":
            m = _JAVA_TYPE_RE.match(line)
            if m:
                summary.symbols.append(
                    SymbolInfo(name=m.group(2), kind=m.group(1), signature=f"{m.group(1)} {m.group(2)}", start_line=idx, end_line=min(len(lines), idx + 40))
                )
            continue
        cm = _JS_TS_CLASS_RE.match(line)
        if cm:
            summary.symbols.append(
                SymbolInfo(name=cm.group(2), kind=cm.group(1), signature=f"{cm.group(1)} {cm.group(2)}", start_line=idx, end_line=min(len(lines), idx + 40))
            )
            continue
        fm = _JS_TS_FN_RE.match(line)
        if fm:
            fname = fm.group(1) or fm.group(3)
            fargs = fm.group(2) if fm.group(1) else (fm.group(4) or "")
            summary.symbols.append(
                SymbolInfo(name=fname, kind="function", signature=f"function {fname}({fargs.strip()})", start_line=idx, end_line=min(len(lines), idx + 30))
            )
    return summary


def summarize_file(repo_root: Path, file_path: Path) -> FileSummary:
    """Summarize a file using Python AST or structural regex extraction."""
    rel = str(file_path.resolve().relative_to(repo_root.resolve())).replace("\\", "/")
    text = file_path.read_text(encoding="utf-8", errors="replace")
    ext = file_path.suffix.lower()
    if ext == ".py":
        return _summarize_python_file(rel, text)
    return _summarize_generic_file(rel, ext, text)


def build_repo_map(
    repo_root: Path,
    max_tokens: int = 2000,
    focus_query: str | None = None,
) -> RepoMap:
    """Build a token-budgeted structural repository map ordered by centrality & relevance."""
    root = repo_root.resolve()
    files = _iter_repo_files(root)
    summaries = [summarize_file(root, fp) for fp in files]

    # Compute simple module stem & dotted import in-degree
    in_degree: dict[str, int] = defaultdict(int)
    for s in summaries:
        for imp in s.imports:
            last_seg = imp.split(".")[-1].split("/")[-1].lower()
            if last_seg:
                in_degree[last_seg] += 1

    focus_tokens = [tok.lower() for tok in re.findall(r"[A-Za-z0-9_]{3,}", focus_query or "")]

    for s in summaries:
        stem = Path(s.rel_path).stem.lower()
        score = float(in_degree.get(stem, 0)) * 2.5
        score += min(len(s.symbols), 12) * 0.25
        if s.rel_path.startswith("tests/") or "/tests/" in s.rel_path:
            score -= 0.5
        if focus_tokens:
            hay = (s.rel_path + " " + " ".join(sym.name for sym in s.symbols)).lower()
            for tok in focus_tokens:
                if tok in hay:
                    score += 4.0
        s.score = score

    ordered = sorted(summaries, key=lambda x: (-x.score, x.rel_path))
    char_budget = max(400, max_tokens * 4)

    lines_out: list[str] = [f"# RepoMap ({root.name} | {len(summaries)} files)"]
    used_chars = len(lines_out[0]) + 1
    included = 0

    for s in ordered:
        block: list[str] = [f"\n## {s.rel_path} ({s.line_count}L)"]
        if s.symbols:
            for sym in s.symbols:
                indent = "  " if sym.parent else ""
                block.append(f"{indent}- L{sym.start_line}-{sym.end_line}: `{sym.signature}`")
        else:
            block.append("- (no top-level symbols)")
        chunk = "\n".join(block) + "\n"
        if used_chars + len(chunk) > char_budget and included > 0:
            continue
        lines_out.append(chunk.rstrip())
        used_chars += len(chunk)
        included += 1

    rendered = "\n".join(lines_out).strip() + "\n"
    return RepoMap(
        repo_root=str(root),
        total_files=len(summaries),
        included_files=included,
        estimated_tokens=max(1, len(rendered) // 4),
        rendered_map=rendered,
    )


def read_symbol(
    repo_root: Path,
    rel_path: str,
    symbol_name: str,
    max_lines: int = 220,
) -> dict[str, Any]:
    """Read exact source lines of a named symbol (class, function, Class.method, or SQL table)."""
    target = _resolve_repo_path(repo_root, rel_path)
    if not target.exists() or not target.is_file():
        return {"error": f"Dosya bulunamadi: {rel_path}"}

    text = target.read_text(encoding="utf-8", errors="replace")
    all_lines = text.splitlines()
    summary = summarize_file(repo_root, target)

    wanted = symbol_name.strip()
    match: SymbolInfo | None = None
    for sym in summary.symbols:
        if sym.name == wanted or sym.name.endswith(f".{wanted}"):
            match = sym
            break

    if match is None:
        return {
            "error": f"'{wanted}' sembolu {rel_path} icinde bulunamadi.",
            "available_symbols": [s.name for s in summary.symbols[:30]],
        }

    start = max(1, match.start_line)
    end = min(len(all_lines), min(match.end_line, start + max_lines - 1))
    numbered = [f"{ln:4d} | {all_lines[ln - 1]}" for ln in range(start, end + 1)]
    return {
        "path": rel_path,
        "symbol": match.name,
        "kind": match.kind,
        "start_line": start,
        "end_line": end,
        "content": "\n".join(numbered),
    }


def search_code(
    repo_root: Path,
    pattern: str,
    max_hits: int = 30,
) -> list[dict[str, Any]]:
    """Fast regex/literal code search respecting ignored directories and sensitive file exclusions."""
    root = repo_root.resolve()
    if not pattern.strip():
        return []

    rg_bin = "/opt/jarvis/bin/rg" if Path("/opt/jarvis/bin/rg").exists() else shutil.which("rg")
    hits: list[dict[str, Any]] = []
    if rg_bin:
        cmd = [
            rg_bin,
            "-n",
            "--no-heading",
            "--color",
            "never",
            "--max-count",
            "5",
        ]
        for ig in sorted(IGNORED_DIRS):
            cmd.extend(["--glob", f"!{ig}/**"])
        cmd.extend([pattern, str(root)])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
            for line in proc.stdout.splitlines():
                parts = line.split(":", 2)
                if len(parts) < 3:
                    continue
                abs_f, line_no_str, snippet = parts
                try:
                    rel = str(Path(abs_f).resolve().relative_to(root)).replace("\\", "/")
                except ValueError:
                    rel = abs_f
                if _is_sensitive_rel(rel):
                    continue
                hits.append({"path": rel, "line": int(line_no_str), "text": snippet.strip()[:220]})
                if len(hits) >= max_hits:
                    break
            return hits
        except Exception:
            hits.clear()

    # Pure Python regex fallback
    try:
        rx = re.compile(pattern)
    except re.error:
        rx = re.compile(re.escape(pattern))

    for fp in _iter_repo_files(root):
        rel = str(fp.relative_to(root)).replace("\\", "/")
        try:
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for idx, line in enumerate(lines, start=1):
            if rx.search(line):
                hits.append({"path": rel, "line": idx, "text": line.strip()[:220]})
                if len(hits) >= max_hits:
                    return hits
    return hits
