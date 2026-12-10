#!/usr/bin/env bash
set -euo pipefail

JARVIS_USER="${JARVIS_USER:-cagri}"
LAN_HOST="${JARVIS_LAN_HOST:-192.168.1.12}"
MDNS_HOST="${JARVIS_MDNS_HOST:-jarvis.local}"
ZT_HOST="${JARVIS_ZT_HOST:-}"

if ssh -o ConnectTimeout=2 -o BatchMode=yes "${JARVIS_USER}@${LAN_HOST}" true 2>/dev/null; then
  TARGET="$LAN_HOST"
elif ssh -o ConnectTimeout=2 -o BatchMode=yes "${JARVIS_USER}@${MDNS_HOST}" true 2>/dev/null; then
  TARGET="$MDNS_HOST"
elif [[ -n "$ZT_HOST" ]] && ssh -o ConnectTimeout=4 -o BatchMode=yes "${JARVIS_USER}@${ZT_HOST}" true 2>/dev/null; then
  TARGET="$ZT_HOST"
else
  echo "Error: Could not reach JARVIS over LAN (${LAN_HOST}) or mDNS (${MDNS_HOST})." >&2
  echo "Tip: Set JARVIS_LAN_HOST / JARVIS_USER / JARVIS_ZT_HOST environment variables." >&2
  exit 1
fi

ESCAPED_ARGS=""
for arg in "$@"; do
  ESCAPED_ARGS+=" $(printf '%q' "$arg")"
done

TTY_FLAG=()
if [ -t 0 ] && [ -t 1 ]; then
  case " $* " in
    *" --prompt "*) ;;
    *) TTY_FLAG=(-t) ;;
  esac
fi

exec ssh ${TTY_FLAG[@]+"${TTY_FLAG[@]}"} -o BatchMode=yes "${JARVIS_USER}@${TARGET}" "/opt/jarvis/venv/bin/jarvis-cli${ESCAPED_ARGS}"
