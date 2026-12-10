#!/usr/bin/env bash
set -euo pipefail

LAN_HOST="192.168.1.12"
MDNS_HOST="jarvis.local"
ZT_HOST="172.27.149.115"

if ssh -o ConnectTimeout=2 -o BatchMode=yes "cagri@${LAN_HOST}" true 2>/dev/null; then
  TARGET="$LAN_HOST"
elif ssh -o ConnectTimeout=2 -o BatchMode=yes "cagri@${MDNS_HOST}" true 2>/dev/null; then
  TARGET="$MDNS_HOST"
elif ssh -o ConnectTimeout=4 -o BatchMode=yes "cagri@${ZT_HOST}" true 2>/dev/null; then
  TARGET="$ZT_HOST"
else
  echo "Hata: Jarvis'e LAN (${LAN_HOST}), mDNS (${MDNS_HOST}) veya ZeroTier (${ZT_HOST}) uzerinden erisilemedi." >&2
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

exec ssh ${TTY_FLAG[@]+"${TTY_FLAG[@]}"} -o BatchMode=yes "cagri@${TARGET}" "/opt/jarvis/venv/bin/jarvis-cli${ESCAPED_ARGS}"
