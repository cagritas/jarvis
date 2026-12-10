#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "ERROR: phase0_bootstrap.sh must be run as root (use sudo)." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

TARGET_USER="${TARGET_USER:-cagri}"
TARGET_HOME="$(getent passwd "${TARGET_USER}" | cut -d: -f6 || true)"
if [[ -z "${TARGET_HOME}" || ! -d "${TARGET_HOME}" ]]; then
  echo "ERROR: Could not resolve home directory for user '${TARGET_USER}'." >&2
  exit 1
fi

echo "==> [1/12] Updating APT packages and installing Phase 0 dependencies..."
apt-get update -y
apt-get upgrade -y
apt-get install -y \
  lm-sensors nvme-cli smartmontools upower acpi \
  mesa-va-drivers vainfo mesa-vulkan-drivers vulkan-tools \
  bubblewrap xdotool scrot wmctrl x11-xserver-utils x11vnc \
  avahi-daemon avahi-utils iw jq btop htop tmux curl wget unzip git \
  build-essential python3-venv python3-pip python3-dev pipx \
  zram-tools libspa-0.2-modules pulseaudio-utils

echo "==> [2/12] Installing native .deb Google Chrome Stable (Snap-free Kiosk browser)..."
if ! command -v google-chrome-stable >/dev/null 2>&1; then
  wget -qO /tmp/chrome.deb "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"
  apt-get install -y /tmp/chrome.deb
  rm -f /tmp/chrome.deb
else
  echo "    google-chrome-stable already installed."
fi

echo "==> [3/12] Installing RustDesk .deb (non-fatal if GitHub release fetch fails)..."
if ! command -v rustdesk >/dev/null 2>&1; then
  RUSTDESK_URL="$(
    curl -fsSL --max-time 20 "https://api.github.com/repos/rustdesk/rustdesk/releases/latest" \
      | python3 -c '
import json, re, sys
data = json.load(sys.stdin)
for asset in data.get("assets", []):
    url = asset.get("browser_download_url", "")
    name = asset.get("name", "")
    if re.match(r"^rustdesk-[0-9].*-x86_64\.deb$", name) and not any(x in name.lower() for x in ("sciter", "nightly", "armv7", "aarch64")):
        print(url)
        break
' 2>/dev/null || true
  )"
  if [[ -n "${RUSTDESK_URL}" ]]; then
    if wget -qO /tmp/rustdesk.deb "${RUSTDESK_URL}" && apt-get install -y /tmp/rustdesk.deb; then
      echo "    RustDesk installed from ${RUSTDESK_URL}"
    else
      echo "    [WARN] RustDesk download/install failed; x11vnc remains available." >&2
    fi
    rm -f /tmp/rustdesk.deb
  else
    echo "    [WARN] Could not resolve RustDesk release URL; x11vnc remains available." >&2
  fi
else
  echo "    rustdesk already installed."
fi

echo "==> [4/12] Installing uv package manager for ${TARGET_USER}..."
if [[ ! -x "${TARGET_HOME}/.local/bin/uv" ]]; then
  su - "${TARGET_USER}" -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
else
  echo "    uv already installed at ${TARGET_HOME}/.local/bin/uv."
fi

echo "==> [5/12] Configuring user groups for ${TARGET_USER}..."
GROUPS_TO_ADD=()
for grp in docker video render audio dialout plugdev input; do
  if getent group "${grp}" >/dev/null 2>&1; then
    GROUPS_TO_ADD+=("${grp}")
  fi
done
if [[ ${#GROUPS_TO_ADD[@]} -gt 0 ]]; then
  usermod -aG "$(IFS=,; echo "${GROUPS_TO_ADD[*]}")" "${TARGET_USER}"
fi

echo "==> [6/12] Configuring AppArmor profile for bubblewrap (bwrap)..."
cat > /etc/apparmor.d/bwrap << 'EOF'
abi <abi/4.0>,
include <tunables/global>

profile bwrap /usr/bin/bwrap flags=(unconfined) {
  userns,
  include if exists <local/bwrap>
}
EOF
apparmor_parser -r /etc/apparmor.d/bwrap

echo "==> [7/12] Configuring LightDM keyboardless auto-login..."
groupadd -f autologin
usermod -aG nopasswdlogin,autologin "${TARGET_USER}" 2>/dev/null || true
mkdir -p /etc/lightdm/lightdm.conf.d
rm -f /etc/lightdm/lightdm.conf.d/50-jarvis-autologin.conf
cat > /etc/lightdm/lightdm.conf << EOF
[Seat:*]
autologin-user=${TARGET_USER}
autologin-user-timeout=0
autologin-guest=false
user-session=xubuntu
EOF
cp /etc/lightdm/lightdm.conf /etc/lightdm/lightdm.conf.d/99-jarvis-autologin.conf

echo "==> [8/12] Disabling sleep/suspend/hibernate and lid switch triggers..."
systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
mkdir -p /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/99-jarvis-nosleep.conf << 'EOF'
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
HandlePowerKey=poweroff
IdleAction=ignore
EOF

echo "==> [9/12] Configuring Xorg TearFree and GRUB headless HDMI-A-1 KMS..."
mkdir -p /etc/X11/xorg.conf.d
cat > /etc/X11/xorg.conf.d/20-amdgpu-jarvis.conf << 'EOF'
Section "OutputClass"
    Identifier "AMDgpuJarvis"
    MatchDriver "amdgpu"
    Driver "amdgpu"
    Option "TearFree" "true"
EndSection
EOF

python3 - << 'PYEOF'
from pathlib import Path
import re

grub_path = Path("/etc/default/grub")
lines = grub_path.read_text().splitlines()

required_tokens = [
    "quiet",
    "fsck.mode=auto",
    "fsck.repair=yes",
]

seen = set()
new_lines = []
for line in lines:
    if line.startswith("GRUB_TIMEOUT="):
        new_lines.append("GRUB_TIMEOUT=2")
        seen.add("GRUB_TIMEOUT")
    elif line.startswith("GRUB_RECORDFAIL_TIMEOUT="):
        new_lines.append("GRUB_RECORDFAIL_TIMEOUT=2")
        seen.add("GRUB_RECORDFAIL_TIMEOUT")
    elif line.startswith("GRUB_CMDLINE_LINUX_DEFAULT="):
        m = re.match(r'^GRUB_CMDLINE_LINUX_DEFAULT=(["\'])(.*)\1\s*$', line)
        existing = m.group(2).split() if m else []
        merged = [
            tok for tok in existing
            if not tok.startswith("video=HDMI-A-1:")
            and tok != "splash"
            and not tok.startswith("fsck.mode=")
            and not tok.startswith("fsck.repair=")
        ]
        for tok in required_tokens:
            if tok not in merged:
                merged.append(tok)
        new_lines.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{" ".join(merged)}"')
        seen.add("GRUB_CMDLINE_LINUX_DEFAULT")
    else:
        new_lines.append(line)

if "GRUB_TIMEOUT" not in seen:
    new_lines.append("GRUB_TIMEOUT=2")
if "GRUB_RECORDFAIL_TIMEOUT" not in seen:
    new_lines.append("GRUB_RECORDFAIL_TIMEOUT=2")
if "GRUB_CMDLINE_LINUX_DEFAULT" not in seen:
    new_lines.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{" ".join(required_tokens)}"')

grub_path.write_text("\n".join(new_lines) + "\n")
PYEOF
update-grub

echo "==> [10/12] Configuring XFCE power, screensaver, and X11 display autostart..."
cat > /usr/local/bin/jarvis-x11-session-setup.sh << 'EOF'
#!/usr/bin/env bash
set -u
export DISPLAY="${DISPLAY:-:0}"
export XAUTHORITY="${XAUTHORITY:-${TARGET_HOME}/.Xauthority}"
xset s off -dpms s noblank 2>/dev/null || true
XR="$(xrandr --query 2>/dev/null || true)"
HDMI_OUT="$(awk '/^HDMI.* connected/{print $1; exit}' <<<"$XR")"
EDP_OUT="$(awk '/^eDP.* connected/{print $1; exit}' <<<"$XR")"
if [[ -n "${HDMI_OUT}" && -n "${EDP_OUT}" ]]; then
  xrandr --output "${EDP_OUT}" --auto --pos 0x0 --primary --output "${HDMI_OUT}" --auto --pos 0x0 2>/dev/null || true
elif [[ -n "${HDMI_OUT}" ]]; then
  xrandr --output "${HDMI_OUT}" --auto --pos 0x0 --primary 2>/dev/null || true
elif [[ -n "${EDP_OUT}" ]]; then
  xrandr --output "${EDP_OUT}" --auto --pos 0x0 --primary 2>/dev/null || true
fi
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/dpms-enabled -n -t bool -s false 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/blank-on-ac -n -t int -s 0 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/blank-on-battery -n -t int -s 0 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/dpms-on-ac-sleep -n -t int -s 0 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/dpms-on-ac-off -n -t int -s 0 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/inactivity-sleep-mode-on-ac -n -t int -s 0 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/inactivity-sleep-mode-on-battery -n -t int -s 0 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/lock-screen-suspend-hibernate -n -t bool -s false 2>/dev/null || true
xfconf-query -c xfce4-power-manager -p /xfce4-power-manager/logind-handle-lid-switch -n -t bool -s true 2>/dev/null || true
xfconf-query -c xfce4-screensaver -p /saver/enabled -n -t bool -s false 2>/dev/null || true
xfconf-query -c xfce4-screensaver -p /lock/enabled -n -t bool -s false 2>/dev/null || true
EOF
chmod 0755 /usr/local/bin/jarvis-x11-session-setup.sh

cat > /etc/udev/rules.d/95-jarvis-hdmi-hotplug.rules << EOF
ACTION=="change", SUBSYSTEM=="drm", RUN+="/bin/su ${TARGET_USER} -c '/usr/local/bin/jarvis-x11-session-setup.sh'"
EOF
udevadm control --reload-rules

mkdir -p "${TARGET_HOME}/.config/autostart"
cat > "${TARGET_HOME}/.config/autostart/jarvis-x11-session-setup.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Version=1.0
Name=Jarvis X11 Session Setup
Comment=Disable DPMS/screensaver and configure dual/headless X11 display
Exec=/usr/local/bin/jarvis-x11-session-setup.sh
OnlyShowIn=XFCE;
RunHook=0
StartupNotify=false
Terminal=false
Hidden=false
EOF
chown -R "${TARGET_USER}:${TARGET_USER}" "${TARGET_HOME}/.config/autostart"

TARGET_UID="$(id -u "${TARGET_USER}")"
if [[ -S "/run/user/${TARGET_UID}/bus" ]]; then
  su - "${TARGET_USER}" -c "DISPLAY=:0 DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/${TARGET_UID}/bus' /usr/local/bin/jarvis-x11-session-setup.sh" || true
fi

echo "==> [11/12] Disabling Wi-Fi powersave and installing self-healing network watchdog..."
mkdir -p /etc/NetworkManager/conf.d
cat > /etc/NetworkManager/conf.d/default-wifi-powersave-on.conf << 'EOF'
[connection]
wifi.powersave = 2
EOF
iw dev wlo1 set power_save off 2>/dev/null || true
systemctl reload NetworkManager 2>/dev/null || true

cat > /usr/local/bin/jarvis-net-watchdog.sh << 'EOF'
#!/usr/bin/env bash
set -u

systemctl is-active --quiet zerotier-one || systemctl restart zerotier-one || true
systemctl is-active --quiet avahi-daemon || systemctl restart avahi-daemon || true

if ip link show wlo1 >/dev/null 2>&1; then
  iw dev wlo1 set power_save off 2>/dev/null || true
fi

GW="$(ip route show default 2>/dev/null | awk '/default/{print $3; exit}')"
if [[ -z "${GW}" ]]; then
  nmcli radio wifi on 2>/dev/null || true
  nmcli dev connect wlo1 2>/dev/null || true
  exit 0
fi

if ! ping -c 1 -W 3 "${GW}" >/dev/null 2>&1; then
  sleep 10
  if ! ping -c 1 -W 3 "${GW}" >/dev/null 2>&1; then
    nmcli radio wifi on 2>/dev/null || true
    nmcli dev connect wlo1 2>/dev/null || true
  fi
fi
EOF
chmod 0755 /usr/local/bin/jarvis-net-watchdog.sh

cat > /etc/systemd/system/jarvis-net-watchdog.service << 'EOF'
[Unit]
Description=Jarvis Self-Healing Network and ZeroTier Watchdog
After=network-online.target zerotier-one.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/jarvis-net-watchdog.sh
EOF

cat > /etc/systemd/system/jarvis-net-watchdog.timer << 'EOF'
[Unit]
Description=Run Jarvis Network Watchdog every 2 minutes

[Timer]
OnBootSec=60s
OnUnitActiveSec=2min
AccuracySec=15s

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now jarvis-net-watchdog.timer
systemctl enable --now avahi-daemon

echo "==> [12/12] Hardening Crucial P3 SSD (zram, tmpfs, journald, Docker logs, fstrim) & PipeWire AEC..."
cat > /etc/default/zramswap << 'EOF'
ALGO=zstd
PERCENT=25
PRIORITY=100
EOF
systemctl enable --now zramswap
systemctl restart zramswap

cat > /etc/sysctl.d/99-jarvis-memory.conf << 'EOF'
vm.swappiness=10
EOF
sysctl --system >/dev/null

mkdir -p /tmp/jarvis-runtime
chmod 1777 /tmp/jarvis-runtime
python3 - << 'PYEOF'
from pathlib import Path

fstab = Path("/etc/fstab")
entry = "tmpfs /tmp/jarvis-runtime tmpfs defaults,noatime,nosuid,nodev,mode=1777,size=2G 0 0"
lines = [l for l in fstab.read_text().splitlines() if "/tmp/jarvis-runtime" not in l]
lines.append(entry)
fstab.write_text("\n".join(lines) + "\n")
PYEOF
systemctl daemon-reload
mountpoint -q /tmp/jarvis-runtime || mount /tmp/jarvis-runtime

mkdir -p /etc/systemd/journald.conf.d
cat > /etc/systemd/journald.conf.d/99-jarvis.conf << 'EOF'
[Journal]
SystemMaxUse=200M
RuntimeMaxUse=100M
EOF
systemctl restart systemd-journald

mkdir -p /etc/docker
cat > /etc/docker/daemon.json << 'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
EOF
systemctl restart docker
systemctl enable --now fstrim.timer

mkdir -p "${TARGET_HOME}/.config/pipewire/pipewire.conf.d"
cat > "${TARGET_HOME}/.config/pipewire/pipewire.conf.d/99-jarvis-echo-cancel.conf" << 'EOF'
context.modules = [
  {
    name = libpipewire-module-echo-cancel
    args = {
      library.name = aec/libspa-aec-webrtc
      monitor.mode = true
      aec.args = "extended_filter=true noise_suppression=true high_pass_filter=true gain_control=false"
      capture.props = {
        node.name = "jarvis_aec.capture"
        node.description = "Jarvis AEC Raw Capture"
      }
      source.props = {
        node.name = "jarvis_aec.source"
        node.description = "Jarvis Clean Mic (Echo Cancelled)"
      }
    }
  }
]
EOF
chown -R "${TARGET_USER}:${TARGET_USER}" "${TARGET_HOME}/.config/pipewire"

mkdir -p /opt/jarvis/infra
chown -R "${TARGET_USER}:${TARGET_USER}" /opt/jarvis

echo "==> Phase 0 bootstrap completed cleanly."
