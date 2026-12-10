#!/usr/bin/env bash
set -euo pipefail

export HOME="${HOME:-/home/cagri}"
TOKEN_FILE="/opt/jarvis/.hud_token"
APK_FILE="/opt/jarvis/android_hud/jarvis-hud.apk"
TARGET_VERSION_CODE="3"
SEEN_SERIALS=""

ensure_reverse_for_serial() {
  local serial="$1"
  if ! adb -s "$serial" reverse --list 2>/dev/null | grep -q "tcp:8000 tcp:8000"; then
    adb -s "$serial" reverse tcp:8000 tcp:8000 >/dev/null 2>&1 || true
  fi
}

wake_hud_for_serial() {
  local serial="$1"
  local tok=""
  if [ -r "$TOKEN_FILE" ]; then
    tok="$(tr -d ' \n\r' < "$TOKEN_FILE")"
  fi
  if [ -r "$APK_FILE" ]; then
    local installed_vc
    installed_vc="$(adb -s "$serial" shell dumpsys package com.jarvis.hud 2>/dev/null | awk -F= '/versionCode=/{print $2; exit}' | awk '{print $1}')"
    if [ "$installed_vc" != "$TARGET_VERSION_CODE" ]; then
      adb -s "$serial" install -r "$APK_FILE" >/dev/null 2>&1 || true
    fi
  fi
  if adb -s "$serial" shell pm path com.jarvis.hud >/dev/null 2>&1; then
    if [ -n "$tok" ]; then
      adb -s "$serial" shell am start -n com.jarvis.hud/.MainActivity \
        --es jarvis_token "$tok" \
        --es jarvis_lan_host "192.168.1.12" >/dev/null 2>&1 || true
    else
      adb -s "$serial" shell am start -n com.jarvis.hud/.MainActivity \
        --es jarvis_lan_host "192.168.1.12" >/dev/null 2>&1 || true
    fi
  fi
}

adb start-server >/dev/null 2>&1 || true

while true; do
  CURRENT_SERIALS="$(adb devices 2>/dev/null | awk 'NR>1 && $2=="device" {print $1}' | tr '\n' ' ')"
  for s in $CURRENT_SERIALS; do
    ensure_reverse_for_serial "$s"
    case " $SEEN_SERIALS " in
      *" $s "*) ;;
      *)
        wake_hud_for_serial "$s"
        ;;
    esac
  done
  SEEN_SERIALS="$CURRENT_SERIALS"
  sleep 3
done
