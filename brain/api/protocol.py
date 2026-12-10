"""SynapseBus WebSocket and REST event schemas (compatible with CLI, TV HUD, and Mobile PWA)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import IntEnum, StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class SynapseEventType(StrEnum):
    """Canonical event types emitted across the SynapseBus."""

    USER_INPUT = "user.input"
    ROUTER_GEAR = "brain.gear_selected"       # gear=1|2|3
    THOUGHT_STEP = "brain.thought_step"       # Plan & intermediate reasoning steps
    TOKEN_DELTA = "brain.token_delta"         # Low-latency raw token delta for streaming UI
    SPEECH_CHUNK = "brain.speech_chunk"       # Clean Turkish sentence chunk for TTS / display
    FINAL_RESPONSE = "brain.final_response"   # Complete assistant turn summary + timings
    TOOL_STARTED = "tool.started"
    TOOL_RESULT = "tool.result"
    APPROVAL_REQUIRED = "gate.approval_req"   # tier=1 (diff) | tier=2 (4-digit challenge)
    APPROVAL_RESOLVED = "gate.approval_res"
    TELEMETRY_TICK = "sys.telemetry"          # CPU/NVMe °C, GTT VRAM, RAM, tok/s
    SYSTEM_LIFECYCLE = "sys.lifecycle"        # Boot / shutdown / standby animations for HUD
    COMPANY_STAGE = "company.stage"           # DevCompany phase updates for CLI/HUD/Studio
    ERROR = "sys.error"


class SecurityTier(IntEnum):
    """Gatekeeper zero-trust security levels."""

    TIER0_READONLY = 0
    TIER1_DIFF_APPROVAL = 1
    TIER2_HMAC_CHALLENGE = 2
    BLOCKED = 99


class SynapseEnvelope(BaseModel):
    """Standard WebSocket / bus message envelope."""

    event_id: str = Field(default_factory=lambda: uuid4().hex)
    session_id: str
    turn_id: str = ""
    event_type: SynapseEventType
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: dict[str, Any] = Field(default_factory=dict)


class ApprovalRequestPayload(BaseModel):
    """Payload published when Gatekeeper pauses execution for human approval."""

    approval_id: str
    tier: SecurityTier
    tool_name: str
    action: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    summary_tr: str
    diff_preview: str | None = None
    display_challenge_code: str | None = None
    expires_at: datetime


class ApprovalResolutionPayload(BaseModel):
    """User decision submitted to resolve a pending Gatekeeper request."""

    approval_id: str
    approved: bool
    challenge_code: str | None = None
    reason: str | None = None
    source_channel: str = "cli"
    speaker_verified: bool = False
    speaker_score: float | None = None


class ChatRequest(BaseModel):
    """REST /v1/chat input payload."""

    message: str
    session_id: str | None = None
    channel: str = "cli"
    allow_antigravity: bool = True
