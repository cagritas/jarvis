#!/usr/bin/env bash
set -u
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${HOME}/.local/bin"

PASS=0
FAIL=0

check() {
  local name="$1"
  shift
  if "$@"; then
    printf "[PASS] %s\n" "${name}"
    PASS=$((PASS + 1))
  else
    printf "[FAIL] %s\n" "${name}"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== JARVIS PHASE 0 PRE-TEARDOWN VERIFICATION ==="
echo "Host: $(hostname) | User: $(whoami) | Kernel: $(uname -r)"
echo

# 1. Core services (ssh, zerotier-one, avahi-daemon, docker)
check "1. Core services active (ssh, zerotier-one, avahi-daemon, docker)" bash -c '
  systemctl is-active --quiet ssh &&
  systemctl is-active --quiet zerotier-one &&
  systemctl is-active --quiet avahi-daemon &&
  systemctl is-active --quiet docker
'

# 2. XFCE session auto-logged in as cagri on X11
check "2. XFCE auto-login session active on X11" bash -c '
  pgrep -u cagri -x xfce4-session >/dev/null || exit 1
  for sid in $(loginctl list-sessions --no-legend | awk "{print \$1}"); do
    info="$(loginctl show-session "$sid" -p Name -p Type -p State)"
    if grep -q "Name=cagri" <<<"$info" && grep -q "Type=x11" <<<"$info" && grep -q "State=active" <<<"$info"; then
      exit 0
    fi
  done
  exit 1
'

# 3. Xrandr HDMI-A-0 headless 1920x1080+0+0 (and eDP status printed)
check "3. Xorg HDMI-A-0 connected 1920x1080+0+0 (headless KMS EDID)" bash -c '
  OUT="$(DISPLAY=:0 xrandr --query)"
  echo "$OUT" | grep -E "^(eDP|HDMI-A-0)"
  echo "$OUT" | grep -qE "^HDMI-A-0 connected.*1920x1080\+0\+0"
'

# 4. DPMS Disabled and Screen Saver timeout 0
check "4. X11 DPMS disabled and screensaver timeout 0" bash -c '
  XSET="$(DISPLAY=:0 xset q)"
  echo "$XSET" | grep -q "DPMS is Disabled" &&
  echo "$XSET" | grep -qE "timeout:[[:space:]]+0"
'

# 5. Sleep targets masked and HandleLidSwitch=ignore
check "5. Sleep targets masked and HandleLidSwitch=ignore" bash -c '
  [[ "$(systemctl is-enabled sleep.target 2>/dev/null)" == "masked" ]] &&
  [[ "$(systemctl is-enabled suspend.target 2>/dev/null)" == "masked" ]] &&
  grep -q "^HandleLidSwitch=ignore" /etc/systemd/logind.conf.d/99-jarvis-nosleep.conf
'

# 6. Wi-Fi powersave off and jarvis-net-watchdog.timer active
check "6. Wi-Fi power_save off and jarvis-net-watchdog.timer active" bash -c '
  iw dev wlo1 get power_save | grep -q "Power save: off" &&
  systemctl is-active --quiet jarvis-net-watchdog.timer
'

# 7. ZRAM priority 100 and 2G tmpfs /tmp/jarvis-runtime
check "7. /dev/zram0 priority 100 and 2G tmpfs at /tmp/jarvis-runtime" bash -c '
  swapon --show | grep -q "/dev/zram0.*100$" &&
  df -h /tmp/jarvis-runtime | grep -qE "^tmpfs[[:space:]]+2\.0G"
'

# 8. Bubblewrap kernel sandbox working under AppArmor
check "8. Bubblewrap (bwrap --ro-bind / /) exits 0" bwrap --ro-bind / / /bin/true

# 9. AMD Radeon Vega 8 VA-API and Vulkan acceleration
check "9. Vega 8 VA-API and Vulkan hardware acceleration" bash -c '
  LIBVA_DRIVER_NAME=radeonsi vainfo --display drm --device /dev/dri/renderD128 2>&1 | grep -qiE "radeonsi|VAProfile" &&
  vulkaninfo --summary 2>&1 | grep -qiE "Radeon|AMD|Vega|RENOIR|BARCELO"
'

# 10. PipeWire WebRTC Echo Cancellation source present
check "10. PipeWire Jarvis Clean Mic (Echo Cancelled) active" bash -c '
  XDG_RUNTIME_DIR="/run/user/$(id -u)" wpctl status | grep -q "Jarvis Clean Mic (Echo Cancelled)"
'

# 11. Chrome, Docker, uv, and remote desktop (RustDesk or x11vnc)
check "11. Chrome, Docker, uv, and RustDesk/x11vnc available" bash -c '
  google-chrome --version &&
  docker --version &&
  ~/.local/bin/uv --version &&
  (rustdesk --version 2>/dev/null || which x11vnc)
'

# 12. Sensors & NVMe device accessible
check "12. CPU/NVMe temperature sensors healthy" bash -c '
  sensors | grep -E "Tctl:|Composite:"
'

echo
printf "Summary: %d passed, %d failed\n" "${PASS}" "${FAIL}"
exit "${FAIL}"
