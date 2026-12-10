#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TARGET_HOST="${JARVIS_SSH:-cagri@192.168.1.12}"

echo "=== 1. Syncing brain/ and infra/brain_stack/ to $TARGET_HOST:/opt/jarvis/ ==="
rsync -avz --delete \
  --exclude '.venv' --exclude '__pycache__' --exclude '*.pyc' --exclude '.pytest_cache' \
  "$REPO_ROOT/brain/" "$TARGET_HOST:/opt/jarvis/brain/"

rsync -avz --delete \
  "$REPO_ROOT/infra/brain_stack/" "$TARGET_HOST:/opt/jarvis/infra/brain_stack/"

echo "=== 2. Setting up Python venv, applying schema.sql, installing systemd units ==="
ssh -t -o ConnectTimeout=5 "$TARGET_HOST" "sudo bash -s" <<'EOF'
set -euo pipefail

chown -R cagri:cagri /opt/jarvis/brain /opt/jarvis/infra
chmod +x /opt/jarvis/infra/brain_stack/*.sh

if [ ! -d /opt/jarvis/venv ]; then
  sudo -u cagri python3 -m venv /opt/jarvis/venv
fi
sudo -u cagri /opt/jarvis/venv/bin/pip install --upgrade pip -q
sudo -u cagri /opt/jarvis/venv/bin/pip install -e /opt/jarvis/brain -q
ln -sf /opt/jarvis/venv/bin/jarvis-cli /usr/local/bin/jarvis-cli
ln -sf /opt/jarvis/venv/bin/jarvis-cli /usr/local/bin/jarvis
ln -sf /opt/jarvis/venv/bin/jarvis-voice /usr/local/bin/jarvis-voice
cat <<'LOGIN_EOF' > /usr/local/bin/jarvis-gemini-login
#!/usr/bin/env bash
set -euo pipefail
mkdir -p /tmp/jarvis-runtime/gemini_ro
cd /tmp/jarvis-runtime/gemini_ro
UID_NUM="$(id -u)"
if [ -S "/run/user/${UID_NUM}/bus" ]; then
  export XDG_RUNTIME_DIR="/run/user/${UID_NUM}"
  export DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/${UID_NUM}/bus"
fi
export PATH="/usr/local/bin:$HOME/.local/bin:$PATH"
exec agy --mode plan
LOGIN_EOF
chmod +x /usr/local/bin/jarvis-gemini-login
cp -f /usr/local/bin/jarvis-gemini-login /usr/local/bin/jarvis-gemini-login-remote
chmod +x /usr/local/bin/jarvis-gemini-login-remote

docker compose -f /opt/jarvis/infra/brain_stack/docker-compose.brain.yml up -d
for i in $(seq 1 20); do
  if docker exec jarvis-pgvector pg_isready -U jarvis -d jarvis_brain >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
docker exec -i jarvis-pgvector psql -U jarvis -d jarvis_brain < /opt/jarvis/brain/memory/schema.sql

cp -f /opt/jarvis/infra/brain_stack/systemd/*.service /etc/systemd/system/
mkdir -p /etc/udev/rules.d
cp -f /opt/jarvis/infra/brain_stack/udev/*.rules /etc/udev/rules.d/
udevadm control --reload-rules || true
udevadm trigger || true
if [ ! -f /opt/jarvis/.hud_token ]; then
  python3 -c 'import os; open("/opt/jarvis/.hud_token", "w").write(os.urandom(32).hex() + "\n")'
fi
chown cagri:cagri /opt/jarvis/.hud_token
chmod 0600 /opt/jarvis/.hud_token
systemctl daemon-reload

systemctl enable --now jarvis-embed.service || true
systemctl restart jarvis-embed.service || true
if [ -f /opt/jarvis/models/Qwen3-Coder-30B-A3B-Instruct-IQ4_XS.gguf ]; then
  systemctl enable --now jarvis-llm.service
  systemctl restart jarvis-llm.service
  if [ -f /opt/jarvis/models/Qwen3-1.7B-Q4_K_M.gguf ]; then
    systemctl enable --now jarvis-fast-llm.service
    systemctl restart jarvis-fast-llm.service
  fi
  systemctl enable --now jarvis-brain.service
  systemctl restart jarvis-brain.service
fi
systemctl enable --now jarvis-hud-usb.service || true
systemctl restart jarvis-hud-usb.service || true
if [ "${JARVIS_ENABLE_VOICE:-0}" = "1" ]; then
  systemctl enable --now jarvis-voice.service
  systemctl restart jarvis-voice.service
else
  systemctl disable --now jarvis-voice.service || true
fi
EOF

echo "=== Deploy complete ==="
