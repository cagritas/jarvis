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

echo "=== JARVIS Antigravity CLI (agy) Kisisel Google Girisi (${TARGET}) ==="
echo "Google artik bireysel OAuth girislerini Antigravity CLI (agy) uzerinden desteklemektedir."
echo "Acilacak ekranda verilen linki MacBook tarayicinizda onaylayin, uretilen kodu terminale yapistirin ve giris bitince /exit yazin."

exec ssh -t -o BatchMode=yes "cagri@${TARGET}" /usr/local/bin/jarvis-gemini-login
