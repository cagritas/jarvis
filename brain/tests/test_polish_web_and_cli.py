"""Tests for Phase 1 polish: PDF/binary web filter, newline speech chunks, and voice biometric policy checks."""

from __future__ import annotations

import httpx
import pytest

from brain.api.protocol import SecurityTier
from brain.core.executive_loop import _split_complete_speech_chunks
from brain.security.policy_engine import PolicyEngine
from brain.tools.registry import ToolContext
from brain.tools.web_research import _extract_pdf_text


def test_split_speech_chunks_preserves_newlines() -> None:
    buf = "Selam Cagri!\n1. Birinci madde.\n2. Ikinci madde.\nDevam"
    chunks, rem = _split_complete_speech_chunks(buf)
    assert chunks == [
        ("Selam Cagri!", True),
        ("1. Birinci madde.", True),
        ("2. Ikinci madde.", True),
    ]
    assert rem == "Devam"


def test_policy_blocks_unverified_voice_even_with_valid_hmac_code() -> None:
    policy = PolicyEngine(hmac_secret=b"v" * 32)
    req = policy.create_approval_request(
        tool_name="workspace_fs_git",
        action="delete_file",
        arguments={"action": "delete_file", "path": "/tmp/jarvis-runtime/secret.txt"},
        tier=SecurityTier.TIER2_HMAC_CHALLENGE,
    )
    ok, reason = policy.verify_resolution(
        approval_id=req.approval_id,
        approved=True,
        challenge_code=req.display_challenge_code,
        source_channel="voice",
        speaker_verified=False,
        speaker_score=0.22,
    )
    assert not ok
    assert "Akustik biyometri reddedildi" in reason


def test_pdf_text_extraction_from_minimal_pdf() -> None:
    # Build a minimal single-page valid PDF in memory (no external network required)
    minimal_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        b"4 0 obj << /Length 55 >> stream\n"
        b"BT /F1 18 Tf 20 80 Td (Merhaba Jarvis PDF Testi) Tj ET\n"
        b"endstream endobj\n"
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        b"xref\n0 6\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"0000000241 00000 n \n"
        b"0000000346 00000 n \n"
        b"trailer << /Size 6 /Root 1 0 R >>\n"
        b"startxref\n414\n%%EOF\n"
    )
    pages, text = _extract_pdf_text(minimal_pdf)
    assert pages == 1
    assert "Merhaba Jarvis PDF Testi" in text
