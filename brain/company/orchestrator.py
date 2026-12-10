"""JARVIS DevCompany Multi-Agent Orchestrator: Architect -> Parallel Coders -> 1.7B Analyst + QA -> Reviewer -> CEO Gate."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable
from uuid import uuid4

import httpx

from brain.api.protocol import (
    ApprovalRequestPayload,
    ApprovalResolutionPayload,
    SecurityTier,
    SynapseEnvelope,
    SynapseEventType,
)
from brain.company.code_intel import build_repo_map
from brain.company.prompts import (
    build_analyst_compress_prompt,
    build_architect_turn,
    build_coder_turn,
    build_qa_autofix_turn,
    build_reviewer_turn,
    build_shared_mission_prefix,
    format_review_issues_feedback,
)
from brain.company.specs import (
    ArchitectureSpec,
    QADiagnostic,
    ReviewVerdict,
    TaskNode,
    extract_json_object,
    topological_task_layers,
)
from brain.company.worktree_sandbox import (
    VerificationReport,
    WorktreeHandle,
    WorktreeManager,
    parse_agent_file_ops,
)
from brain.config import BrainSettings
from brain.memory.hippocampus import Hippocampus
from brain.security.bwrap_sandbox import BwrapSandbox
from brain.security.policy_engine import PolicyEngine

EmitFn = Callable[[SynapseEnvelope], Awaitable[None]]

_THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


@dataclass(slots=True)
class InMemoryMissionState:
    """Fallback & live state cache used alongside PostgreSQL persistence."""

    id: str
    project_slug: str
    title: str
    brief: str
    status: str = "queued"
    branch_name: str = ""
    worktree_path: str = ""
    arch_spec: dict[str, Any] = field(default_factory=dict)
    tasks: list[dict[str, Any]] = field(default_factory=list)
    qa_rounds: int = 0
    review_score: int | None = None
    review_verdict: dict[str, Any] = field(default_factory=dict)
    final_diff: str = ""
    approval_id: str | None = None
    error_message: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    handle: WorktreeHandle | None = None
    merge_result: dict[str, Any] = field(default_factory=dict)


class CompanyOrchestrator:
    """Coordinates local dual-LLM software engineering teams with strict worktree & CEO gating."""

    def __init__(
        self,
        settings: BrainSettings,
        policy: PolicyEngine,
        sandbox: BwrapSandbox,
        hippocampus: Hippocampus | None = None,
        worktree_mgr: WorktreeManager | None = None,
        llm_client: httpx.AsyncClient | None = None,
        fast_llm_client: httpx.AsyncClient | None = None,
        emit: EmitFn | None = None,
    ) -> None:
        self._settings = settings
        self._policy = policy
        self._sandbox = sandbox
        self._hippocampus = hippocampus
        self._wt = worktree_mgr or WorktreeManager(settings.company_worktrees_dir)
        self._emit_fn = emit

        self._owns_llm = llm_client is None
        self._llm = llm_client or httpx.AsyncClient(
            base_url=settings.llm_base_url.rstrip("/"),
            timeout=httpx.Timeout(max(180.0, settings.llm_timeout_s), connect=10.0),
        )
        self._owns_fast = fast_llm_client is None and llm_client is None and settings.enable_fast_llm
        if fast_llm_client is not None:
            self._fast_llm: httpx.AsyncClient | None = fast_llm_client
        elif self._owns_fast:
            self._fast_llm = httpx.AsyncClient(
                base_url=settings.fast_llm_base_url.rstrip("/"),
                timeout=httpx.Timeout(45.0, connect=3.0),
            )
        else:
            self._fast_llm = None

        self._local_projects: dict[str, dict[str, Any]] = {}
        self._missions: dict[str, InMemoryMissionState] = {}
        self._bg_tasks: dict[str, asyncio.Task[Any]] = {}
        self._approval_to_mission: dict[str, str] = {}
        self._pending_ceo_futures: dict[str, asyncio.Future[ApprovalResolutionPayload]] = {}

    async def close(self) -> None:
        for t in list(self._bg_tasks.values()):
            if not t.done():
                t.cancel()
        if self._owns_llm:
            await self._llm.aclose()
        if self._owns_fast and self._fast_llm is not None:
            await self._fast_llm.aclose()

    async def _publish(self, mission_id: str, event_type: SynapseEventType, payload: dict[str, Any]) -> None:
        if self._emit_fn is None:
            return
        await self._emit_fn(
            SynapseEnvelope(
                session_id="global",
                turn_id=mission_id[:10],
                event_type=event_type,
                payload={"mission_id": mission_id, **payload},
            )
        )

    async def _emit_stage(self, mission_id: str, stage: str, label_tr: str, extra: dict[str, Any] | None = None) -> None:
        payload = {"stage": stage, "label_tr": label_tr}
        if extra:
            payload.update(extra)
        await self._publish(mission_id, SynapseEventType.COMPANY_STAGE, payload)

    async def register_project(
        self,
        slug: str,
        repo_path: str | None = None,
        default_branch: str = "main",
        test_cmd: list[str] | None = None,
        lint_cmd: list[str] | None = None,
    ) -> dict[str, Any]:
        target_path = Path(repo_path).expanduser() if repo_path else (self._settings.company_projects_dir / slug)
        actual_branch = await self._wt.ensure_git_repo(target_path, default_branch=default_branch)
        proj = {
            "slug": slug,
            "repo_path": str(target_path.resolve()),
            "default_branch": default_branch or actual_branch,
            "test_cmd": test_cmd or ["pytest", "-q"],
            "lint_cmd": lint_cmd or ["ruff", "check", "."],
        }
        self._local_projects[slug] = proj
        if self._hippocampus:
            return await self._hippocampus.upsert_company_project(
                slug=proj["slug"],
                repo_path=proj["repo_path"],
                default_branch=proj["default_branch"],
                test_cmd=proj["test_cmd"],
                lint_cmd=proj["lint_cmd"],
            )
        return proj

    async def get_project(self, slug: str) -> dict[str, Any] | None:
        if self._hippocampus:
            proj = await self._hippocampus.get_company_project(slug)
            if proj:
                return proj
        return self._local_projects.get(slug)

    async def list_projects(self) -> list[dict[str, Any]]:
        if self._hippocampus:
            return await self._hippocampus.list_company_projects()
        return list(self._local_projects.values())

    async def start_mission(self, project_slug: str, title: str, brief: str, background: bool = True) -> dict[str, Any]:
        proj = await self.get_project(project_slug)
        if proj is None:
            raise ValueError(f"Kayitli proje bulunamadi: '{project_slug}'")

        if self._hippocampus:
            mission_id = await self._hippocampus.create_company_mission(project_slug, title, brief)
        else:
            mission_id = str(uuid4())

        st = InMemoryMissionState(id=mission_id, project_slug=project_slug, title=title, brief=brief)
        self._missions[mission_id] = st

        if background:
            task = asyncio.create_task(self.run_mission_lifecycle(mission_id, proj))
            self._bg_tasks[mission_id] = task
            return {"mission_id": mission_id, "status": "queued", "project_slug": project_slug, "title": title}

        await self.run_mission_lifecycle(mission_id, proj)
        return await self.get_mission(mission_id) or {"mission_id": mission_id, "status": st.status}

    async def get_mission(self, mission_id: str) -> dict[str, Any] | None:
        mem = self._missions.get(mission_id)
        if self._hippocampus:
            db_row = await self._hippocampus.get_company_mission(mission_id)
            if db_row:
                db_row["tasks"] = await self._hippocampus.get_company_tasks(mission_id)
                if mem and mem.merge_result:
                    db_row["merge_result"] = mem.merge_result
                return db_row
        if mem is None:
            return None
        return {
            "id": mem.id,
            "project_slug": mem.project_slug,
            "title": mem.title,
            "brief": mem.brief,
            "status": mem.status,
            "branch_name": mem.branch_name,
            "worktree_path": mem.worktree_path,
            "arch_spec": mem.arch_spec,
            "tasks": mem.tasks,
            "qa_rounds": mem.qa_rounds,
            "review_score": mem.review_score,
            "review_verdict": mem.review_verdict,
            "final_diff": mem.final_diff,
            "approval_id": mem.approval_id,
            "error_message": mem.error_message,
            "merge_result": mem.merge_result,
            "created_at": mem.created_at,
            "updated_at": mem.updated_at,
        }

    async def list_missions(self, limit: int = 20) -> list[dict[str, Any]]:
        if self._hippocampus:
            return await self._hippocampus.list_company_missions(limit=limit)
        items = [await self.get_mission(mid) for mid in list(self._missions.keys())[-limit:]]
        return [i for i in items if i is not None]

    async def _set_mission_state(self, mission_id: str, **fields: Any) -> None:
        mem = self._missions.get(mission_id)
        if mem is not None:
            for k, v in fields.items():
                if hasattr(mem, k):
                    setattr(mem, k, v)
            mem.updated_at = datetime.now(timezone.utc).isoformat()
        if self._hippocampus:
            await self._hippocampus.update_company_mission(mission_id, **fields)

    async def resolve_approval(self, resolution: ApprovalResolutionPayload) -> bool:
        """Forward a CEO approval/rejection decision to the waiting mission."""
        fut = self._pending_ceo_futures.get(resolution.approval_id)
        if fut is not None and not fut.done():
            fut.set_result(resolution)
            return True

        # Fallback: mission resumed/approved asynchronously via API after restart or non-waiting state
        mission_id = self._approval_to_mission.get(resolution.approval_id)
        if not mission_id:
            return False
        mem = self._missions.get(mission_id)
        if mem is None or mem.status != "awaiting_ceo":
            return False
        return await self.approve_mission(mission_id, approved=resolution.approved, reason=resolution.reason)

    async def approve_mission(
        self,
        mission_id: str,
        approved: bool = True,
        reason: str | None = None,
        source_channel: str = "cli",
    ) -> bool:
        """Approve or reject a mission at the CEO Merge Gate."""
        mem = self._missions.get(mission_id)
        approval_id = mem.approval_id if mem else None
        if not approval_id and self._hippocampus:
            db_m = await self._hippocampus.get_company_mission(mission_id)
            if db_m:
                approval_id = db_m.get("approval_id")
                if mem is None:
                    mem = InMemoryMissionState(
                        id=mission_id,
                        project_slug=db_m["project_slug"],
                        title=db_m["title"],
                        brief=db_m["brief"],
                        status=db_m["status"],
                        branch_name=db_m["branch_name"],
                        worktree_path=db_m["worktree_path"],
                        approval_id=approval_id,
                    )
                    proj = await self.get_project(db_m["project_slug"])
                    if proj and db_m["worktree_path"]:
                        mem.handle = WorktreeHandle(
                            mission_id=mission_id,
                            repo_path=Path(proj["repo_path"]),
                            worktree_path=Path(db_m["worktree_path"]),
                            branch_name=db_m["branch_name"],
                            base_branch=proj["default_branch"],
                        )
                    self._missions[mission_id] = mem

        if not approval_id:
            return False

        fut = self._pending_ceo_futures.get(approval_id)
        if fut is not None and not fut.done():
            fut.set_result(
                ApprovalResolutionPayload(
                    approval_id=approval_id,
                    approved=approved,
                    reason=reason,
                    source_channel=source_channel,
                )
            )
            return True

        # Direct merge/reject when future is not currently awaited
        ok, verify_reason = self._policy.verify_resolution(
            approval_id,
            approved=approved,
            source_channel=source_channel,
        )
        await self._publish(
            mission_id,
            SynapseEventType.APPROVAL_RESOLVED,
            {"approval_id": approval_id, "approved": ok, "reason": verify_reason},
        )
        if mem and mem.handle is not None:
            if ok:
                merge_res = await self._wt.merge_into_base(
                    mem.handle,
                    commit_message=f"feat(company): {mem.title}",
                )
                mem.merge_result = merge_res
                await self._set_mission_state(mission_id, status="merged")
                await self._emit_stage(mission_id, "merged", "CEO ONAYLADI // ANA DALA BİRLEŞTİRİLDİ")
            else:
                await self._wt.cleanup_worktree(mem.handle, delete_branch=False)
                await self._set_mission_state(mission_id, status="rejected", error_message=verify_reason)
                await self._emit_stage(mission_id, "rejected", "CEO REDDETTİ // DAL KORUNDU")
        return True

    async def cancel_mission(self, mission_id: str) -> bool:
        bg = self._bg_tasks.get(mission_id)
        if bg and not bg.done():
            bg.cancel()
        mem = self._missions.get(mission_id)
        if mem and mem.handle:
            await self._wt.cleanup_worktree(mem.handle, delete_branch=False)
        await self._set_mission_state(mission_id, status="cancelled")
        await self._emit_stage(mission_id, "cancelled", "GÖREV İPTAL EDİLDİ")
        return True

    async def _call_primary(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 3072,
    ) -> str:
        resp = await self._llm.post(
            "/chat/completions",
            json={
                "model": self._settings.llm_model_name,
                "messages": messages,
                "stream": False,
                "cache_prompt": True,
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        raw = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
        return _THINK_RE.sub("", raw).strip()

    async def _compress_failure(self, raw_log: str) -> str:
        prompt = build_analyst_compress_prompt(raw_log)
        clients: list[tuple[httpx.AsyncClient, str]] = []
        if self._fast_llm is not None:
            clients.append((self._fast_llm, self._settings.fast_llm_model_name))
        clients.append((self._llm, self._settings.llm_model_name))

        for cli, model_name in clients:
            try:
                resp = await cli.post(
                    "/chat/completions",
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                        "temperature": 0.0,
                        "max_tokens": 380,
                    },
                )
                resp.raise_for_status()
                raw = (((resp.json().get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
                cleaned = _THINK_RE.sub("", raw).strip()
                try:
                    diag = QADiagnostic.model_validate(extract_json_object(cleaned))
                    return json.dumps(diag.model_dump(), ensure_ascii=False)
                except Exception:
                    return cleaned[:1000]
            except Exception:
                continue
        return raw_log[:1000]

    def _read_worktree_files(self, handle: WorktreeHandle, paths: list[str], fallback_scan: bool = False) -> dict[str, str]:
        files: dict[str, str] = {}
        wt = handle.worktree_path.resolve()
        for rel in paths:
            cleaned = rel.strip().lstrip("./")
            if not cleaned:
                continue
            p = (wt / cleaned).resolve()
            if str(p).startswith(str(wt) + "/") and p.exists() and p.is_file():
                files[cleaned] = p.read_text(encoding="utf-8", errors="replace")[:14000]
            else:
                files[cleaned] = ""
        if fallback_scan and not any(files.values()):
            for p in sorted(wt.rglob("*.py"))[:8]:
                if ".git" in p.parts:
                    continue
                rel = str(p.relative_to(wt)).replace("\\", "/")
                files[rel] = p.read_text(encoding="utf-8", errors="replace")[:10000]
        return files

    @staticmethod
    def _extract_error_signature(raw_log: str) -> str:
        for line in raw_log.splitlines():
            s = line.strip()
            if s.startswith("E ") or "Error" in s or "FAILED" in s:
                return s[:300]
        return raw_log.strip().splitlines()[-1][:300] if raw_log.strip() else "verification_failure"

    async def _run_coders_for_spec(
        self,
        mission_id: str,
        handle: WorktreeHandle,
        shared_prefix: list[dict[str, str]],
        arch_spec: ArchitectureSpec,
        extra_feedback: str = "",
    ) -> None:
        waves = topological_task_layers(arch_spec.tasks)
        sem = asyncio.Semaphore(max(1, self._settings.company_max_parallel_coders))
        write_lock = asyncio.Lock()
        tasks_by_id = {t.id: t for t in arch_spec.tasks}

        async def _execute_task(task: TaskNode, slot_idx: int) -> None:
            async with sem:
                if self._hippocampus:
                    await self._hippocampus.update_company_task(mission_id, task.id, status="running", worker_slot=slot_idx)
                dep_files = list(
                    dict.fromkeys(
                        fp
                        for dep_id in task.depends_on
                        if dep_id in tasks_by_id
                        for fp in tasks_by_id[dep_id].target_files
                    )
                )
                async with write_lock:
                    existing = self._read_worktree_files(handle, task.target_files)
                    ref_files = self._read_worktree_files(handle, dep_files) if dep_files else {}
                coder_msg = build_coder_turn(
                    arch_spec,
                    task,
                    existing,
                    extra_feedback=extra_feedback,
                    reference_files=ref_files,
                )
                default_target = task.target_files[0] if len(task.target_files) == 1 else None
                raw = await self._call_primary([*shared_prefix, coder_msg], temperature=0.15, max_tokens=3072)

                if "<<<NO_CHANGES>>>" in raw and not parse_agent_file_ops(raw, default_target):
                    summary = "Degisiklik gerekmedi (<<<NO_CHANGES>>>)"
                    if self._hippocampus:
                        await self._hippocampus.update_company_task(
                            mission_id,
                            task.id,
                            status="done",
                            worker_slot=slot_idx,
                            result_summary=summary,
                        )
                    return

                ops = parse_agent_file_ops(raw, default_target_path=default_target)
                if not ops:
                    retry_msg = build_coder_turn(
                        arch_spec,
                        task,
                        existing,
                        extra_feedback=(
                            "Onceki yanitinda gecerli <<<FILE_WRITE path=\"...\">>> veya <<<FILE_EDIT>>> (hem <<<SEARCH>>> hem <<<REPLACE>>> iceren) blogu "
                            "bulunamadi. Lutfen tum guncel dosyayi <<<FILE_WRITE path=\"...\">>> ... <<<END_FILE_WRITE>>> ile dondur."
                        ),
                        reference_files=ref_files,
                    )
                    raw_retry = await self._call_primary([*shared_prefix, retry_msg], temperature=0.1, max_tokens=3072)
                    if "<<<NO_CHANGES>>>" in raw_retry and not parse_agent_file_ops(raw_retry, default_target):
                        if self._hippocampus:
                            await self._hippocampus.update_company_task(
                                mission_id,
                                task.id,
                                status="done",
                                worker_slot=slot_idx,
                                result_summary="Degisiklik gerekmedi (<<<NO_CHANGES>>>)",
                            )
                        return
                    ops = parse_agent_file_ops(raw_retry, default_target_path=default_target)
                if not ops:
                    raise RuntimeError(f"Kodlayici '{task.id}' gecerli FILE_WRITE/FILE_EDIT blogu uretmedi.")

                async with write_lock:
                    try:
                        applied = self._wt.apply_file_ops(handle, ops)
                    except (ValueError, FileNotFoundError) as exc:
                        # Refresh existing file contents & let coder retry once on SEARCH/syntax mismatch
                        existing_latest = self._read_worktree_files(handle, task.target_files)
                        fix_msg = build_coder_turn(
                            arch_spec,
                            task,
                            existing_latest,
                            extra_feedback=f"Dosya yamasi uygulanamadi ({exc}). Guncel dosya icerigine gore TAM <<<FILE_WRITE>>> ver.",
                        )
                        raw_fix = await self._call_primary([*shared_prefix, fix_msg], temperature=0.1, max_tokens=3072)
                        ops2 = parse_agent_file_ops(raw_fix, default_target_path=default_target)
                        if not ops2:
                            raise
                        applied = self._wt.apply_file_ops(handle, ops2)

                summary = f"{len(applied)} dosya guncellendi: {[a['path'] for a in applied]}"
                if self._hippocampus:
                    await self._hippocampus.update_company_task(
                        mission_id,
                        task.id,
                        status="done",
                        worker_slot=slot_idx,
                        result_summary=summary,
                    )

        for wave in waves:
            coros = [_execute_task(task, idx % max(1, self._settings.company_max_parallel_coders)) for idx, task in enumerate(wave)]
            await asyncio.gather(*coros)

    async def _run_qa_loop(
        self,
        mission_id: str,
        handle: WorktreeHandle,
        proj: dict[str, Any],
        shared_prefix: list[dict[str, str]],
        arch_spec: ArchitectureSpec,
        task_files: list[str],
    ) -> VerificationReport:
        lint_cmd = list(proj.get("lint_cmd") or [])
        test_cmd = list(proj.get("test_cmd") or [])
        max_rounds = max(1, self._settings.company_max_qa_rounds)

        prev_diag: QADiagnostic | None = None
        prev_sig = ""
        last_report = VerificationReport(passed=False)

        for r in range(1, max_rounds + 1):
            await self._set_mission_state(mission_id, status="qa_fixing", qa_rounds=r)
            await self._emit_stage(mission_id, "qa_fixing", f"QA // DOĞRULAMA & OTO-TAMİR (TUR {r}/{max_rounds})")

            report = await self._wt.run_verification(
                handle,
                sandbox=self._sandbox,
                lint_cmd=lint_cmd,
                test_cmd=test_cmd,
                compress_fn=self._compress_failure,
            )
            last_report = report

            if report.passed:
                if prev_diag is not None and self._hippocampus:
                    await self._hippocampus.record_engineering_lesson(
                        project_slug=proj["slug"],
                        error_signature=prev_sig,
                        root_cause_tr=prev_diag.root_cause_tr or prev_sig,
                        fix_pattern_tr=prev_diag.fix_hint_tr or f"QA tur {r - 1} duzeltmesiyle cozuldu.",
                    )
                return report

            if r == max_rounds:
                break

            diag_text = report.compressed_summary or report.raw_failure_log[:1000]
            try:
                prev_diag = QADiagnostic.model_validate(extract_json_object(diag_text))
            except Exception:
                prev_diag = QADiagnostic(root_cause_tr=diag_text[:400])
            prev_sig = self._extract_error_signature(report.raw_failure_log)

            candidate_paths = list(dict.fromkeys([*task_files, *( [prev_diag.file_hint.split(":")[0]] if prev_diag.file_hint else [] )]))
            relevant = self._read_worktree_files(handle, candidate_paths, fallback_scan=True)
            qa_msg = build_qa_autofix_turn(arch_spec, diag_text, report.raw_failure_log, relevant, round_idx=r)
            raw_fix = await self._call_primary([*shared_prefix, qa_msg], temperature=0.1, max_tokens=3072)
            ops = parse_agent_file_ops(raw_fix)
            if ops:
                try:
                    self._wt.apply_file_ops(handle, ops)
                except Exception as exc:
                    report.raw_failure_log += f"\nQA yama uygulama hatasi: {exc}"

        return last_report

    async def _run_review_once(
        self,
        mission_id: str,
        handle: WorktreeHandle,
        shared_prefix: list[dict[str, str]],
        arch_spec: ArchitectureSpec,
        report: VerificationReport,
    ) -> tuple[ReviewVerdict, str]:
        await self._set_mission_state(mission_id, status="reviewing")
        await self._emit_stage(mission_id, "reviewing", "BAŞ DENETÇİ // KOD & GÜVENLİK İNCELİYOR")

        diff_txt = await self._wt.collect_unified_diff(handle)
        steps_txt = "\n".join(
            f"- {s.name} (`{' '.join(s.command)}`): {'PASS' if s.passed else f'FAIL ({s.returncode})'}"
            for s in report.steps
        )
        rev_msg = build_reviewer_turn(
            arch_spec,
            diff_txt,
            steps_txt,
            min_score=self._settings.company_min_review_score,
        )
        raw_rev = await self._call_primary([*shared_prefix, rev_msg], temperature=0.1, max_tokens=1536)
        verdict = ReviewVerdict.model_validate(extract_json_object(raw_rev))
        approved_eff = bool(
            verdict.approved
            and verdict.score >= self._settings.company_min_review_score
            and len(verdict.blocking_issues) == 0
        )
        if not approved_eff and verdict.approved:
            verdict = verdict.model_copy(update={"approved": False})
        return verdict, diff_txt

    async def run_mission_lifecycle(self, mission_id: str, proj: dict[str, Any]) -> None:
        """Full autonomous pipeline ending at the single Tier-1 CEO Merge Gate."""
        handle: WorktreeHandle | None = None
        try:
            mem = self._missions[mission_id]
            repo_path = Path(proj["repo_path"])
            handle = await self._wt.create_worktree(
                repo_path=repo_path,
                mission_id=mission_id,
                slug=mem.title,
                base_branch=proj.get("default_branch", "main"),
            )
            mem.handle = handle
            await self._set_mission_state(
                mission_id,
                status="architecting",
                branch_name=handle.branch_name,
                worktree_path=str(handle.worktree_path),
            )
            await self._emit_stage(mission_id, "architecting", "BAŞ MİMAR // PLANLIYOR")

            repo_map = build_repo_map(handle.worktree_path, max_tokens=1800, focus_query=mem.brief).rendered_map
            lessons: list[dict[str, Any]] = []
            if self._hippocampus:
                try:
                    lessons = await self._hippocampus.recall_engineering_lessons(
                        mem.brief, project_slug=proj["slug"], limit=3
                    )
                except Exception:
                    lessons = []

            shared_prefix = build_shared_mission_prefix(
                project_slug=proj["slug"],
                title=mem.title,
                brief=mem.brief,
                repo_map=repo_map,
                lessons=lessons,
            )

            # 1. Architect Stage
            raw_arch = await self._call_primary([*shared_prefix, build_architect_turn()], temperature=0.15, max_tokens=2048)
            arch_spec = ArchitectureSpec.model_validate(extract_json_object(raw_arch))
            topological_task_layers(arch_spec.tasks)  # Validate DAG before dispatching

            task_rows = [
                {
                    "id": t.id,
                    "title": t.title,
                    "target_files": t.target_files,
                    "depends_on": t.depends_on,
                    "status": "pending",
                    "worker_slot": None,
                    "result_summary": "",
                }
                for t in arch_spec.tasks
            ]
            mem.tasks = task_rows
            await self._set_mission_state(mission_id, arch_spec=arch_spec.model_dump())
            if self._hippocampus:
                await self._hippocampus.replace_company_tasks(mission_id, task_rows)

            all_target_files = list(
                dict.fromkeys(f for t in arch_spec.tasks for f in t.target_files)
            )

            # 2. Parallel Coders + 3. QA Auto-Fix Loop
            await self._set_mission_state(mission_id, status="coding")
            await self._emit_stage(mission_id, "coding", f"KODLAMA EKİBİ // {min(2, len(arch_spec.tasks))} SLOT ÇALIŞIYOR")
            await self._run_coders_for_spec(mission_id, handle, shared_prefix, arch_spec)

            report = await self._run_qa_loop(mission_id, handle, proj, shared_prefix, arch_spec, all_target_files)
            if not report.passed:
                raise RuntimeError(
                    f"QA oto-tamir {self._settings.company_max_qa_rounds} tur sonunda testleri gecemedi:\n{report.compressed_summary or report.raw_failure_log[:1200]}"
                )

            # 4. Principal Reviewer (with up to 1 revision loop if rejected)
            verdict, diff_txt = await self._run_review_once(mission_id, handle, shared_prefix, arch_spec, report)
            if not verdict.approved:
                feedback = format_review_issues_feedback(verdict.blocking_issues, verdict.summary_tr)
                await self._set_mission_state(mission_id, status="coding")
                await self._emit_stage(mission_id, "coding", "REVİZYON // DENETÇİ BULGULARI DÜZELTİLİYOR")
                revision_targets = list(
                    dict.fromkeys([i.file for i in verdict.blocking_issues if i.file] or all_target_files[:2])
                )
                rev_task = TaskNode(
                    id="rev_1",
                    title="Denetci bulgularini gider",
                    description=feedback,
                    target_files=revision_targets,
                )
                rev_existing = self._read_worktree_files(handle, rev_task.target_files, fallback_scan=True)
                raw_rev_fix = await self._call_primary(
                    [*shared_prefix, build_coder_turn(arch_spec, rev_task, rev_existing, extra_feedback=feedback)],
                    temperature=0.1,
                    max_tokens=3072,
                )
                rev_ops = parse_agent_file_ops(raw_rev_fix)
                if rev_ops:
                    self._wt.apply_file_ops(handle, rev_ops)
                report = await self._run_qa_loop(mission_id, handle, proj, shared_prefix, arch_spec, all_target_files)
                if not report.passed:
                    raise RuntimeError("Revizyon sonrasi QA dogrulamasi basarisiz oldu.")
                verdict, diff_txt = await self._run_review_once(mission_id, handle, shared_prefix, arch_spec, report)

            await self._wt.commit_all(handle, f"feat(company): {mem.title}")
            diff_txt = await self._wt.collect_unified_diff(handle)

            if not diff_txt.strip():
                # Compare against base branch directly if everything was already committed inside worktree
                _, diff_txt, _ = await self._wt._run_git(
                    handle.repo_path,
                    ["diff", f"{handle.base_branch}..{handle.branch_name}"],
                )
                diff_txt = diff_txt[:32000]

            # 5. CEO Merge Gate (Single Tier-1 Approval)
            summary_tr = (
                f"CEO Birleştirme Onayı ({proj['slug']}): {mem.title} | "
                f"Denetçi Puanı: {verdict.score}/100 | QA: PASS"
            )
            req: ApprovalRequestPayload = self._policy.create_approval_request(
                tool_name="company_ceo_merge",
                action="merge_branch",
                arguments={
                    "mission_id": mission_id,
                    "project_slug": proj["slug"],
                    "branch": handle.branch_name,
                    "base_branch": handle.base_branch,
                    "review_score": verdict.score,
                },
                tier=SecurityTier.TIER1_DIFF_APPROVAL,
                summary_override=summary_tr,
                diff_override=diff_txt,
            )
            self._approval_to_mission[req.approval_id] = mission_id

            await self._set_mission_state(
                mission_id,
                status="awaiting_ceo",
                review_score=verdict.score,
                review_verdict=verdict.model_dump(),
                final_diff=diff_txt,
                approval_id=req.approval_id,
            )
            await self._emit_stage(
                mission_id,
                "awaiting_ceo",
                f"CEO ONAYI BEKLENİYOR ({verdict.score}/100)",
                extra={"approval_id": req.approval_id, "review_score": verdict.score},
            )

            fut: asyncio.Future[ApprovalResolutionPayload] = asyncio.get_running_loop().create_future()
            self._pending_ceo_futures[req.approval_id] = fut
            await self._publish(mission_id, SynapseEventType.APPROVAL_REQUIRED, req.model_dump(mode="json"))

            try:
                resolution = await asyncio.wait_for(fut, timeout=self._settings.company_ceo_timeout_s)
            finally:
                self._pending_ceo_futures.pop(req.approval_id, None)

            ok, verify_reason = self._policy.verify_resolution(
                req.approval_id,
                approved=resolution.approved,
                challenge_code=resolution.challenge_code,
                source_channel=resolution.source_channel,
                speaker_verified=resolution.speaker_verified,
                speaker_score=resolution.speaker_score,
            )
            await self._publish(
                mission_id,
                SynapseEventType.APPROVAL_RESOLVED,
                {"approval_id": req.approval_id, "approved": ok, "reason": verify_reason},
            )
            if ok:
                merge_res = await self._wt.merge_into_base(handle, commit_message=f"feat(company): {mem.title}")
                mem.merge_result = merge_res
                await self._set_mission_state(mission_id, status="merged")
                await self._emit_stage(mission_id, "merged", "CEO ONAYLADI // ANA DALA BİRLEŞTİRİLDİ")
            else:
                await self._wt.cleanup_worktree(handle, delete_branch=False)
                await self._set_mission_state(mission_id, status="rejected", error_message=verify_reason)
                await self._emit_stage(mission_id, "rejected", "CEO REDDETTİ // DAL KORUNDU")

        except asyncio.CancelledError:
            if handle is not None:
                await self._wt.cleanup_worktree(handle, delete_branch=False)
            await self._set_mission_state(mission_id, status="cancelled")
            raise
        except Exception as exc:
            await self._set_mission_state(mission_id, status="failed", error_message=str(exc)[:2000])
            await self._emit_stage(mission_id, "failed", f"ŞİRKET GÖREV HATASI: {str(exc)[:120]}")
