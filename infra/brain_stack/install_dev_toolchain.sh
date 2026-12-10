#!/usr/bin/env bash
set -euo pipefail

# Install local static analysis & search tools for JARVIS DevCompany (no sudo required).
export PATH="/opt/jarvis/bin:/opt/jarvis/venv/bin:$PATH"

mkdir -p /opt/jarvis/bin /opt/jarvis/workspaces/projects /opt/jarvis/workspaces/worktrees

echo "=== 1. Installing Python static analysis & test packages into /opt/jarvis/venv ==="
/opt/jarvis/venv/bin/pip install --upgrade -q ruff mypy pytest pytest-cov

echo "=== 2. Ensuring ripgrep (rg) is available at /opt/jarvis/bin/rg ==="
if ! command -v rg >/dev/null 2>&1; then
  RG_VERSION="14.1.1"
  ARCH="$(uname -m)"
  if [ "$ARCH" = "x86_64" ]; then
    RG_TARGET="x86_64-unknown-linux-musl"
  elif [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then
    RG_TARGET="aarch64-unknown-linux-gnu"
  else
    echo "Unsupported architecture for static ripgrep binary: $ARCH" >&2
    exit 1
  fi
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  TARBALL="ripgrep-${RG_VERSION}-${RG_TARGET}.tar.gz"
  URL="https://github.com/BurntSushi/ripgrep/releases/download/${RG_VERSION}/${TARBALL}"
  curl -fsSL "$URL" -o "${TMP_DIR}/${TARBALL}"
  tar -xzf "${TMP_DIR}/${TARBALL}" -C "$TMP_DIR"
  cp "${TMP_DIR}/ripgrep-${RG_VERSION}-${RG_TARGET}/rg" /opt/jarvis/bin/rg
  chmod +x /opt/jarvis/bin/rg
fi

echo "=== 3. Toolchain versions ==="
rg --version | head -n 1
/opt/jarvis/venv/bin/ruff --version
/opt/jarvis/venv/bin/mypy --version
/opt/jarvis/venv/bin/pytest --version
