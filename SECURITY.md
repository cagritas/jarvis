# Security Architecture & Threat Model

**JARVIS** is engineered under a **Zero-Trust Local AI** threat model: quantized local LLMs and autonomous coding agents are treated as untrusted code generators that can hallucinate destructive commands or unsafe paths.

## 1. Defense-in-Depth Layers

| Layer | Enforcement Mechanism | Source |
|---|---|---|
| **Network & API Boundary** | LAN CIDR allowlisting (`allowed_lan_cidrs`) + constant-time `hmac.compare_digest` verification of `X-Jarvis-Token` on non-loopback REST & WebSocket requests | [`brain/api/server.py`](brain/api/server.py) |
| **Sensitive Path Rail** | Hard-blocks reads/writes targeting `.ssh`, `.gnupg`, `.env`, `.hmac_secret`, `.hud_token`, `oauth_creds.json`, `/etc/shadow`, and private keys (`*.key`, `*.pem`, `*.p12`) | [`brain/security/policy_engine.py`](brain/security/policy_engine.py) |
| **Catastrophic Command Guard** | Rejects `rm -rf /`, `mkfs`, raw `dd`, fork bombs, and shutdown sequences before execution | [`brain/security/policy_engine.py`](brain/security/policy_engine.py) |
| **Tier 0 Read-Only Kernel Cage** | Autonomous inspections & `code_intel` run inside `bubblewrap` (`bwrap --ro-bind / / --unshare-pid --die-with-parent`) | [`brain/security/bwrap_sandbox.py`](brain/security/bwrap_sandbox.py) |
| **Two-Zone DevCompany Isolation** | Multi-agent coding & QA auto-fix execute strictly inside disposable `git worktree` branches; tests run under `bwrap --ro-bind / / --bind <worktree> <worktree> --unshare-net` (zero network egress) | [`brain/company/worktree_sandbox.py`](brain/company/worktree_sandbox.py) |
| **Tier 1 Human Merge / Diff Gate** | Every workspace mutation or DevCompany branch merge pauses execution for human inspection of a unified `diff` | [`brain/core/executive_loop.py`](brain/core/executive_loop.py) |
| **Tier 2 `HMAC-SHA256` Lock** | Deletions & privileged commands require a single-use 4-digit `HMAC-SHA256` challenge code verified in HUD/CLI (+ optional `ECAPA-TDNN` speaker verification in voice mode) | [`brain/security/policy_engine.py`](brain/security/policy_engine.py) |
| **Immutable Audit Trail** | Every allowed, approved, denied, or blocked action is permanently logged to PostgreSQL (`audit_trail`) | [`brain/memory/schema.sql`](brain/memory/schema.sql) |

## 2. Secret Handling Policy

- Never commit `.env`, `.hud_token`, `.hmac_secret`, SSH keys, or database passwords. Host secrets live exclusively in `/opt/jarvis/.env` (`chmod 0600`).
- Local automated tests and CI assert zero credential leaks and verify `bwrap --unshare-net` host write & socket isolation directly.
