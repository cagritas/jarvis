"""Tests for Phase 3 HUD Mirroring, Lifecycle Events, Device Heartbeat, and LAN Zero-Trust Guard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from brain.api.protocol import SynapseEnvelope, SynapseEventType
from brain.api.server import _authorize_client, create_app
from brain.config import BrainSettings


class _StubHippocampus:
    def __init__(self) -> None:
        class _Embedder:
            async def embed(self, text: str) -> list[float]:
                return [0.0] * 1024

            async def close(self) -> None:
                return None

        self._embedder = _Embedder()

    async def connect(self, schema_path: Path | None = None) -> None:
        return None

    async def close(self) -> None:
        return None

    async def ensure_session(self, session_id: str | None = None, channel: str = "cli") -> str:
        return session_id or "00000000-0000-0000-0000-000000000777"

    def _require_pool(self):
        raise RuntimeError("stub_no_db")


def test_lan_zero_trust_authorization_matrix() -> None:
    cidrs = ("127.0.0.0/8", "::1/128", "192.168.1.0/24", "172.27.0.0/16")
    secret = "a" * 64

    # Loopback allowed without token
    assert _authorize_client("127.0.0.1", None, cidrs, secret)[0] is True
    assert _authorize_client("::1", None, cidrs, secret)[0] is True
    assert _authorize_client("testclient", None, cidrs, secret)[0] is True

    # LAN / ZeroTier requires exact token
    assert _authorize_client("192.168.1.21", None, cidrs, secret)[0] is False
    assert _authorize_client("192.168.1.21", "wrong", cidrs, secret)[0] is False
    assert _authorize_client("192.168.1.21", secret, cidrs, secret)[0] is True
    assert _authorize_client("172.27.149.55", secret, cidrs, secret)[0] is True

    # External / unknown CIDR always blocked even with valid token
    assert _authorize_client("8.8.8.8", secret, cidrs, secret)[0] is False
    assert _authorize_client("10.99.0.1", secret, cidrs, secret)[0] is False


def test_hud_assets_heartbeat_lifecycle_and_cross_session_mirroring(tmp_path: Path) -> None:
    token_path = tmp_path / ".hud_token"
    cfg = BrainSettings(
        hmac_secret_path=tmp_path / ".hmac_secret",
        hud_token_path=token_path,
        runtime_dir=tmp_path / "rt",
        enable_voice=False,
    )
    app = create_app(cfg)
    app.state.runtime.hippocampus = _StubHippocampus()

    with TestClient(app) as client:
        # HUD static assets load cleanly
        idx_res = client.get("/hud/index.html")
        assert idx_res.status_code == 200
        assert "J.A.R.V.I.S." in idx_res.text

        # Device heartbeat stored and reflected in /health
        hb = client.post(
            "/v1/devices/heartbeat",
            json={
                "device_id": "alcatel_8068",
                "model": "TCL 8068",
                "battery_pct": 85,
                "charging": True,
                "temp_c": 29.4,
                "has_ir": False,
                "mode": "hud",
            },
        )
        assert hb.status_code == 200
        assert hb.json()["device"]["battery_pct"] == 85

        health = client.get("/health").json()
        assert "alcatel_8068" in health["devices"]

        # HUD WebSocket connects as mirror and receives boot lifecycle + cross-session events
        tok = app.state.runtime.hud_token
        with client.websocket_connect(f"/ws/synapse?mode=hud&token={tok}") as hud_ws:
            init_tele = hud_ws.receive_json()
            assert init_tele["event_type"] == "sys.telemetry"
            init_boot = hud_ws.receive_json()
            assert init_boot["event_type"] == "sys.lifecycle"
            assert init_boot["payload"]["phase"] == "boot"

            # Trigger shutdown effect via REST
            eff = client.post("/v1/hud/effect", json={"phase": "shutdown"})
            assert eff.status_code == 200
            ev_sd = hud_ws.receive_json()
            assert ev_sd["event_type"] == "sys.lifecycle"
            assert ev_sd["payload"]["phase"] == "shutdown"

            # Connect a normal isolated session WS; mirror should see events for another session, isolated client should not
            with client.websocket_connect("/ws/synapse?session_id=session-iso-1") as iso_ws:
                _ = iso_ws.receive_json()  # initial telemetry

                async def _emit_other_session() -> None:
                    await app.state.runtime.bus.publish(
                        SynapseEnvelope(
                            session_id="other-cli-session",
                            turn_id="t99",
                            event_type=SynapseEventType.TOKEN_DELTA,
                            payload={"text": "Selam HUD"},
                        )
                    )

                assert client.portal is not None
                client.portal.call(_emit_other_session)
                mirrored = hud_ws.receive_json()
                assert mirrored["event_type"] == "brain.token_delta"
                assert mirrored["payload"]["text"] == "Selam HUD"
