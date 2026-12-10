"""Central configuration for JARVIS Brain v3.0."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BrainSettings(BaseSettings):
    """Runtime settings for JARVIS local brain services and security bounds."""

    model_config = SettingsConfigDict(
        env_prefix="JARVIS_",
        env_file=("/opt/jarvis/.env", ".env"),
        extra="ignore",
    )

    # Inference & Embedding endpoints
    llm_base_url: str = "http://127.0.0.1:8081/v1"
    llm_model_name: str = "qwen3-coder-30b-a3b"
    fast_llm_base_url: str = "http://127.0.0.1:8084/v1"
    fast_llm_model_name: str = "qwen3-1.7b-fast"
    enable_fast_llm: bool = True
    ai_mode: str = "local_only"  # local_only | hybrid
    embed_base_url: str = "http://127.0.0.1:8083/v1"
    embed_model_name: str = "bge-m3"
    embed_dim: int = 1024

    # PostgreSQL + pgvector (override via .env / JARVIS_POSTGRES_DSN)
    postgres_dsn: str = "postgresql://jarvis:changeme_local_pg@127.0.0.1:5432/jarvis_brain"

    # SearXNG local search
    searxng_url: str = "http://127.0.0.1:8082"

    # FastAPI & SynapseBus server (0.0.0.0 guarded by LAN CIDR + .hud_token)
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    telemetry_interval_s: float = 5.0
    hud_token_path: Path = Path("/opt/jarvis/.hud_token")
    allowed_lan_cidrs: tuple[str, ...] = Field(
        default=(
            "127.0.0.0/8",
            "::1/128",
            "192.168.1.0/24",
            "172.27.0.0/16",
        )
    )

    # Directories & secrets
    runtime_dir: Path = Path("/tmp/jarvis-runtime")
    staging_dir: Path = Path("/opt/jarvis/staging")
    workspace_dir: Path = Path("/opt/jarvis")
    hmac_secret_path: Path = Path("/opt/jarvis/.hmac_secret")

    # Cognitive loop & security timeouts
    max_react_steps: int = 6
    tier1_timeout_s: float = 120.0
    tier2_timeout_s: float = 60.0
    llm_timeout_s: float = 120.0
    bwrap_timeout_s: float = 20.0

    # Allowed local roots for filesystem tools
    allowed_write_roots: tuple[str, ...] = Field(
        default=(
            "/tmp/jarvis-runtime",
            "/opt/jarvis",
            "/home/cagri",
        )
    )

    # Phase 2: Voice Engine & Acoustic Biometrics (paused via flag until Phase 2.1 resumes)
    enable_voice: bool = False
    voice_models_dir: Path = Path("/opt/jarvis/models/voice")
    voiceprints_dir: Path = Path("/opt/jarvis/data/voiceprints")
    voice_speaker_id: str = "cagri"
    voice_speaker_threshold: float = 0.65
    voice_wakeword_threshold: float = 0.50
    voice_vad_threshold: float = 0.50
    voice_tts_mode: str = "auto"  # auto | cloud | local
    voice_tts_edge_voice: str = "tr-TR-AhmetNeural"
    voice_whisper_threads: int = 6

    # Phase 4: Hybrid Research & Self-Learning (Antigravity CLI OAuth + Synaptic Cache)
    gemini_cli_bin: str = "/usr/local/bin/agy"
    gemini_cli_timeout_s: float = 60.0
    gemini_ro_workdir: Path = Path("/tmp/jarvis-runtime/gemini_ro")
    enable_knowledge_distill: bool = True
    knowledge_cache_ttl_days: int = 7
    knowledge_cache_sim_threshold: float = 0.86
    playbook_sim_threshold: float = 0.84

    # Phase 4A/4B: Local AI Software Company & Isolated Worktree Sandbox
    company_projects_dir: Path = Path("/opt/jarvis/workspaces/projects")
    company_worktrees_dir: Path = Path("/opt/jarvis/workspaces/worktrees")
    company_max_parallel_coders: int = 2
    company_max_qa_rounds: int = 4
    company_min_review_score: int = 85
    company_ceo_timeout_s: float = 86400.0


def ensure_hmac_secret(secret_path: Path) -> bytes:
    """Load or create a persistent 32-byte HMAC secret with 0600 permissions."""
    if secret_path.exists():
        data = secret_path.read_bytes()
        if len(data) >= 32:
            return data
    try:
        secret_path.parent.mkdir(parents=True, exist_ok=True)
        secret = os.urandom(32)
        secret_path.write_bytes(secret)
        os.chmod(secret_path, 0o600)
        return secret
    except OSError:
        # Ephemeral fallback when running unprivileged unit tests
        return os.urandom(32)


def ensure_hud_token(token_path: Path) -> str:
    """Load or create a persistent 32-byte hex HUD/LAN token with 0600 permissions."""
    if token_path.exists():
        raw = token_path.read_text(encoding="utf-8").strip()
        if len(raw) >= 32:
            return raw
    token = os.urandom(32).hex()
    try:
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(token + "\n", encoding="utf-8")
        os.chmod(token_path, 0o600)
        return token
    except OSError:
        return token


@lru_cache(maxsize=1)
def get_settings() -> BrainSettings:
    """Return cached BrainSettings instance."""
    return BrainSettings()
