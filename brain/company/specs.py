"""Pydantic contracts, balanced JSON extraction, and topological DAG scheduling for DevCompany."""

from __future__ import annotations

import json
import re
from collections import deque
from typing import Any, Literal

from pydantic import BaseModel, Field

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
_CODE_FENCE_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class TaskNode(BaseModel):
    """Single executable unit of work in an ArchitectureSpec DAG."""

    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    target_files: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)


class ArchitectureSpec(BaseModel):
    """Structured design + DAG output produced by the Architect agent."""

    summary_tr: str
    design_notes: list[str] = Field(default_factory=list)
    tasks: list[TaskNode] = Field(min_length=1, max_length=8)
    acceptance_criteria: list[str] = Field(default_factory=list)


class QADiagnostic(BaseModel):
    """Compressed failure summary produced by Qwen3-1.7B Analyst."""

    failing_target: str = ""
    file_hint: str = ""
    root_cause_tr: str = ""
    fix_hint_tr: str = ""


class ReviewIssue(BaseModel):
    """Individual issue flagged by the Principal Reviewer."""

    severity: Literal["blocker", "warning", "nit"] = "warning"
    file: str = ""
    detail_tr: str = ""


class ReviewVerdict(BaseModel):
    """Structured gate verdict emitted by the Principal Reviewer."""

    score: int = Field(ge=0, le=100)
    approved: bool
    summary_tr: str
    blocking_issues: list[ReviewIssue] = Field(default_factory=list)
    praise_tr: list[str] = Field(default_factory=list)


class CompanyProjectRequest(BaseModel):
    """REST payload to register a local git repository as a DevCompany project."""

    slug: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    repo_path: str | None = None
    default_branch: str = "main"
    test_cmd: list[str] = Field(default_factory=lambda: ["pytest", "-q"])
    lint_cmd: list[str] = Field(default_factory=lambda: ["ruff", "check", "."])


class CompanyMissionRequest(BaseModel):
    """REST payload to launch an autonomous multi-agent engineering mission."""

    project_slug: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=2, max_length=200)
    brief: str = Field(min_length=5)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Strip <think> blocks and extract the first valid JSON object from LLM output."""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    m_fence = _CODE_FENCE_JSON_RE.search(cleaned)
    if m_fence:
        try:
            obj = json.loads(m_fence.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    # Balanced-brace scan to isolate outermost JSON object
    start = cleaned.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for idx in range(start, len(cleaned)):
            ch = cleaned[idx]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = cleaned[start : idx + 1]
                    try:
                        obj = json.loads(candidate)
                        if isinstance(obj, dict):
                            return obj
                    except json.JSONDecodeError:
                        break
        start = cleaned.find("{", start + 1)

    raise ValueError(f"Gecerli JSON nesnesi cikarilamadi: {cleaned[:240]}")


def topological_task_layers(tasks: list[TaskNode]) -> list[list[TaskNode]]:
    """Validate DAG dependencies and group tasks into parallel execution waves."""
    by_id: dict[str, TaskNode] = {}
    for t in tasks:
        if t.id in by_id:
            raise ValueError(f"Tekrarlanan gorev kimligi (id): {t.id}")
        by_id[t.id] = t

    indegree: dict[str, int] = {t.id: 0 for t in tasks}
    dependents: dict[str, list[str]] = {t.id: [] for t in tasks}
    for t in tasks:
        for dep in t.depends_on:
            if dep not in by_id:
                raise ValueError(f"Gorev '{t.id}' tanimsiz bagimliliga isaret ediyor: '{dep}'")
            if dep == t.id:
                raise ValueError(f"Gorev kendisine bagimli olamaz: '{t.id}'")
            indegree[t.id] += 1
            dependents[dep].append(t.id)

    queue: deque[str] = deque(t.id for t in tasks if indegree[t.id] == 0)
    layers: list[list[TaskNode]] = []
    visited = 0

    while queue:
        wave_ids = list(queue)
        queue.clear()
        layers.append([by_id[tid] for tid in wave_ids])
        for tid in wave_ids:
            visited += 1
            for nxt in dependents[tid]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

    if visited != len(tasks):
        raise ValueError("TaskDAG icinde dongusel bagimlilik (cycle) tespit edildi.")
    return layers
