#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
LOCAL_VENV="$HOME/.cache/jarvis-voice-venv"
JARVIS_USER="${JARVIS_USER:-cagri}"
LAN_HOST="${JARVIS_LAN_HOST:-192.168.1.12}"
MDNS_HOST="${JARVIS_MDNS_HOST:-jarvis.local}"
ZT_HOST="${JARVIS_ZT_HOST:-}"

if [ ! -x "${LOCAL_VENV}/bin/python" ]; then
  echo "Preparing lightweight local voice client venv (${LOCAL_VENV})..."
  python3 -m venv "${LOCAL_VENV}"
  "${LOCAL_VENV}/bin/pip" install --upgrade pip -q
  "${LOCAL_VENV}/bin/pip" install -q websockets httpx rich pydantic pydantic-settings
fi

if ssh -o ConnectTimeout=2 -o BatchMode=yes "${JARVIS_USER}@${LAN_HOST}" true 2>/dev/null; then
  TARGET="$LAN_HOST"
elif ssh -o ConnectTimeout=2 -o BatchMode=yes "${JARVIS_USER}@${MDNS_HOST}" true 2>/dev/null; then
  TARGET="$MDNS_HOST"
elif [[ -n "$ZT_HOST" ]] && ssh -o ConnectTimeout=4 -o BatchMode=yes "${JARVIS_USER}@${ZT_HOST}" true 2>/dev/null; then
  TARGET="$ZT_HOST"
else
  echo "Error: Could not reach JARVIS over LAN (${LAN_HOST}) or mDNS (${MDNS_HOST})." >&2
  exit 1
fi

LOCAL_PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"

ssh -N -L "${LOCAL_PORT}:127.0.0.1:8000" -o ExitOnForwardFailure=yes -o BatchMode=yes "${JARVIS_USER}@${TARGET}" &
TUNNEL_PID=$!
trap 'kill "${TUNNEL_PID}" 2>/dev/null || true' EXIT INT TERM

for _ in $(seq 1 30); do
  if python3 -c "import socket; s=socket.socket(); s.settimeout(0.2); s.connect(('127.0.0.1', ${LOCAL_PORT})); s.close()" 2>/dev/null; then
    break
  fi
  sleep 0.1
done

PYTHONPATH="${REPO_ROOT}" exec "${LOCAL_VENV}/bin/python" -m brain.cli.jarvis_voice_cli \
  --http-url "http://127.0.0.1:${LOCAL_PORT}" "$@"
