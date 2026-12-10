"""Zero-Trust Gatekeeper PolicyEngine: deterministic classification, diff staging, and HMAC 4-digit locks."""

from __future__ import annotations

import difflib
import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from brain.api.protocol import ApprovalRequestPayload, SecurityTier


class PolicyBlockedError(PermissionError):
    """Raised when an operation hits an immutable hard safety rail."""


_CATASTROPHIC_PATHS = (
    "/",
    "/bin",
    "/boot",
    "/boot/efi",
    "/dev",
    "/etc/passwd",
    "/etc/shadow",
    "/etc/sudoers",
    "/lib",
    "/lib64",
    "/proc",
    "/root",
    "/sbin",
    "/sys",
    "/usr",
)

_CATASTROPHIC_CMD_PATTERNS = (
    re.compile(r"\brm\s+-[rRfF]*\s+/(\*|\s|$)"),
    re.compile(r"\bmkfs(\.[a-z0-9]+)?\b"),
    re.compile(r"\bdd\b.*\bof=/dev/(nvme|sd|hd|vd|mmcblk)"),
    re.compile(r":\(\)\s*\{\s*:\|\s*:&\s*\}\s*;"),
    re.compile(r">\s*/dev/(nvme|sd|hd|vd)"),
    re.compile(r"\bshutdown\b|\breboot\b|\bpoweroff\b|\bhalt\b"),
)

_READONLY_WRITE_TOKENS = (
    ">",
    ">>",
    "|",
    ";",
    "&&",
    "||",
    "$(",
    "`",
    "rm ",
    "mv ",
    "cp ",
    "chmod ",
    "chown ",
    "sudo ",
    "tee ",
    "dd ",
    "sed -i",
)

_SENSITIVE_FILE_PATTERNS = (
    re.compile(r"(^|/)\.ssh(/|$)"),
    re.compile(r"(^|/)\.gnupg(/|$)"),
    re.compile(r"(^|/)\.hmac_secret$"),
    re.compile(r"(^|/)\.env(\.|$)"),
    re.compile(r"(^|/)oauth_creds\.json$"),
    re.compile(r"(^|/)gemini-credentials\.json$"),
    re.compile(r"^/etc/(shadow|gshadow|sudoers)"),
    re.compile(r"(^|/)id_(rsa|ed25519|ecdsa|dsa)$"),
    re.compile(r"\.(key|pem|p12|pfx)$", re.IGNORECASE),
)


@dataclass(slots=True)
class PendingApproval:
    """Tracks an in-flight human approval gate."""

    approval_id: str
    tier: SecurityTier
    tool_name: str
    action: str
    arguments: dict[str, Any]
    summary_tr: str
    diff_preview: str | None
    expected_hmac: str | None
    expires_at: datetime
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def _canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _normalize_path(raw_path: str) -> str:
    try:
        return str(Path(raw_path).expanduser().resolve())
    except OSError:
        return os_abspath_fallback(raw_path)


def os_abspath_fallback(raw_path: str) -> str:
    return str(Path(raw_path).expanduser())


class PolicyEngine:
    """Classifies tool calls into Tier 0/1/2 and enforces HMAC challenge verification."""

    def __init__(
        self,
        hmac_secret: bytes,
        allowed_write_roots: tuple[str, ...] = ("/tmp/jarvis-runtime", "/opt/jarvis", "/home/cagri"),
        tier1_timeout_s: float = 120.0,
        tier2_timeout_s: float = 60.0,
    ) -> None:
        self._secret = hmac_secret
        self._allowed_roots = tuple(_normalize_path(r) for r in allowed_write_roots)
        self._tier1_timeout_s = tier1_timeout_s
        self._tier2_timeout_s = tier2_timeout_s
        self._pending: dict[str, PendingApproval] = {}

    def classify(self, tool_name: str, arguments: dict[str, Any]) -> tuple[SecurityTier, str]:
        """Return deterministic (SecurityTier, normalized_action) for a tool call."""
        action = str(arguments.get("action", "")).strip().lower()
        self._check_catastrophic(tool_name, action, arguments)

        if tool_name in {"inspect_own_hardware", "search_web_local", "ask_gemini_cli", "code_intel"}:
            return SecurityTier.TIER0_READONLY, action or "query"

        if tool_name == "memory_graph":
            # Memory upserts/recalls are safe structured DB operations
            return SecurityTier.TIER0_READONLY, action or "recall"

        if tool_name in {"escalate_to_antigravity", "company_ceo_merge"}:
            return SecurityTier.TIER1_DIFF_APPROVAL, action or "escalate"

        if tool_name == "workspace_fs_git":
            if action in {"read_file", "list_dir", "git_status", "git_diff"}:
                return SecurityTier.TIER0_READONLY, action
            if action == "run_readonly_cmd":
                cmd = str(arguments.get("command", ""))
                if any(tok in cmd for tok in _READONLY_WRITE_TOKENS):
                    raise PolicyBlockedError(
                        f"Salt-okunur arac icinde yazma/kabuk operatoru tespit edildi: {cmd!r}"
                    )
                return SecurityTier.TIER0_READONLY, action
            if action in {"write_file", "edit_file", "git_commit"}:
                self._assert_write_scope(arguments)
                return SecurityTier.TIER1_DIFF_APPROVAL, action
            if action in {"delete_file", "run_privileged_cmd"}:
                if action == "delete_file":
                    self._assert_write_scope(arguments)
                return SecurityTier.TIER2_HMAC_CHALLENGE, action
            raise PolicyBlockedError(f"Bilinmeyen workspace_fs_git aksiyonu: {action!r}")

        raise PolicyBlockedError(f"Kayitsiz arac engellendi: {tool_name!r}")

    def _check_catastrophic(self, tool_name: str, action: str, arguments: dict[str, Any]) -> None:
        raw_path = arguments.get("path")
        if isinstance(raw_path, str) and raw_path.strip():
            norm = _normalize_path(raw_path)
            if norm in _CATASTROPHIC_PATHS or norm.startswith("/boot/") or norm.startswith("/dev/"):
                if action in {"write_file", "edit_file", "delete_file"}:
                    raise PolicyBlockedError(f"Kritik sistem yolu kesinlikle yasak: {norm}")
            for pat in _SENSITIVE_FILE_PATTERNS:
                if pat.search(norm) or pat.search(raw_path):
                    raise PolicyBlockedError(
                        f"Gizli/kimlik bilgisi dosyasi sifir-guven kuraliyla engellendi: {norm}"
                    )

        cmd = str(arguments.get("command", ""))
        if cmd:
            for pattern in _CATASTROPHIC_CMD_PATTERNS:
                if pattern.search(cmd):
                    raise PolicyBlockedError(f"Yikici komut kalibi engellendi: {cmd!r}")
            for pat in _SENSITIVE_FILE_PATTERNS:
                if pat.search(cmd):
                    raise PolicyBlockedError(
                        f"Komut icinde hassas kimlik dosyasi erisimi engellendi: {cmd!r}"
                    )

    def _assert_write_scope(self, arguments: dict[str, Any]) -> None:
        raw_path = arguments.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise PolicyBlockedError("Dosya yolu (path) zorunludur.")
        norm = _normalize_path(raw_path)
        if not any(norm == root or norm.startswith(root.rstrip("/") + "/") for root in self._allowed_roots):
            raise PolicyBlockedError(
                f"Hedef yol izin verilen calisma kokleri disinda: {norm}"
            )

    def build_diff_preview(self, tool_name: str, arguments: dict[str, Any]) -> str | None:
        """Compute unified diff for write/edit/delete operations without touching disk."""
        if tool_name == "escalate_to_antigravity":
            task = str(arguments.get("task_spec", arguments.get("prompt", "")))
            ws = str(arguments.get("workspace", "/opt/jarvis"))
            return f"Antigravity Eskalasyonu\nCalisma Alani: {ws}\nGorev:\n{task}"

        if tool_name != "workspace_fs_git":
            return None

        action = str(arguments.get("action", "")).lower()
        raw_path = arguments.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            cmd = str(arguments.get("command", ""))
            return f"$ {cmd}" if cmd else None

        target = Path(_normalize_path(raw_path))
        old_lines = target.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True) if target.exists() and target.is_file() else []

        if action == "write_file":
            new_content = str(arguments.get("content", ""))
            new_lines = new_content.splitlines(keepends=True)
        elif action == "edit_file":
            old_str = str(arguments.get("target", ""))
            new_str = str(arguments.get("replacement", ""))
            current_text = "".join(old_lines)
            if old_str not in current_text:
                return f"[UYARI] '{old_str[:60]}' hedef metni {target} icinde bulunamadi."
            new_lines = current_text.replace(old_str, new_str, 1).splitlines(keepends=True)
        elif action == "delete_file":
            new_lines = []
        else:
            return None

        diff = "".join(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"a/{target}",
                tofile=f"b/{target}",
                n=3,
            )
        )
        return diff or f"(Degisiklik yok: {target})"

    def compute_challenge_code(self, approval_id: str, tool_name: str, arguments: dict[str, Any]) -> str:
        """Generate deterministic 4-digit HMAC-SHA256 challenge code."""
        msg = f"{approval_id}:{tool_name}:{_canonical_json(arguments)}".encode("utf-8")
        digest = hmac.new(self._secret, msg, hashlib.sha256).digest()
        code_num = int.from_bytes(digest[:4], "big") % 10000
        return f"{code_num:04d}"

    def create_approval_request(
        self,
        tool_name: str,
        action: str,
        arguments: dict[str, Any],
        tier: SecurityTier,
        summary_override: str | None = None,
        diff_override: str | None = None,
    ) -> ApprovalRequestPayload:
        """Register a pending Tier 1 or Tier 2 approval and return the bus payload."""
        approval_id = uuid4().hex[:12]
        ttl = self._tier2_timeout_s if tier == SecurityTier.TIER2_HMAC_CHALLENGE else self._tier1_timeout_s
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
        diff_preview = diff_override if diff_override is not None else self.build_diff_preview(tool_name, arguments)

        challenge_code: str | None = None
        if tier == SecurityTier.TIER2_HMAC_CHALLENGE:
            challenge_code = self.compute_challenge_code(approval_id, tool_name, arguments)

        path_hint = arguments.get("path") or arguments.get("command") or tool_name
        tier_label = "Seviye 2 (Kriptografik Kilit)" if tier == SecurityTier.TIER2_HMAC_CHALLENGE else "Seviye 1 (Onayli Degisiklik)"
        summary_tr = summary_override or f"{tier_label}: {tool_name}.{action} -> {path_hint}"

        self._pending[approval_id] = PendingApproval(
            approval_id=approval_id,
            tier=tier,
            tool_name=tool_name,
            action=action,
            arguments=arguments,
            summary_tr=summary_tr,
            diff_preview=diff_preview,
            expected_hmac=challenge_code,
            expires_at=expires_at,
        )

        return ApprovalRequestPayload(
            approval_id=approval_id,
            tier=tier,
            tool_name=tool_name,
            action=action,
            arguments=arguments,
            summary_tr=summary_tr,
            diff_preview=diff_preview,
            display_challenge_code=challenge_code,
            expires_at=expires_at,
        )

    def verify_resolution(
        self,
        approval_id: str,
        approved: bool,
        challenge_code: str | None = None,
        source_channel: str = "cli",
        speaker_verified: bool = False,
        speaker_score: float | None = None,
    ) -> tuple[bool, str]:
        """Validate user's resolution decision, voice biometrics (if voice), and HMAC code if Tier 2."""
        pending = self._pending.pop(approval_id, None)
        if pending is None:
            return False, "Onay istegi bulunamadi veya zaten islendi."

        if datetime.now(timezone.utc) > pending.expires_at:
            return False, "Onay suresi doldu (zaman asimi)."

        if not approved:
            return False, "Kullanici islemi reddetti."

        if source_channel == "voice" and not speaker_verified:
            score_txt = f"{speaker_score:.3f}" if speaker_score is not None else "N/A"
            return (
                False,
                f"Akustik biyometri reddedildi (skor={score_txt}): Yalnizca Cagri'nin dogrulanmis sesi Seviye 1/2 onay verebilir!",
            )

        if pending.tier == SecurityTier.TIER2_HMAC_CHALLENGE:
            supplied = (challenge_code or "").strip()
            expected = pending.expected_hmac or ""
            if not supplied or not hmac.compare_digest(supplied, expected):
                return False, "Hatali 4 haneli HMAC guvenlik kodu!"

        return True, "Onaylandi."
