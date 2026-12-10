#!/usr/bin/env bash
set -euo pipefail

MEM_KB=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
if (( MEM_KB < 30000000 )); then
  MEM_GIB=$(( MEM_KB / 1024 / 1024 ))
  echo "BLOCKED: 32 GB RAM bekleniyor (Mevcut MemTotal: ${MEM_KB} kB / ~${MEM_GIB} GiB). Lutfen RAM modulunu kontrol edin." >&2
  exit 1
fi

echo "OK: MemTotal = ${MEM_KB} kB (~32 GB dogrulandi)."

TARGET_CMDLINE='GRUB_CMDLINE_LINUX_DEFAULT="quiet fsck.mode=auto fsck.repair=yes amdgpu.gttsize=24576 ttm.pages_limit=6291456 ttm.page_pool_size=6291456"'

if ! grep -qxF "$TARGET_CMDLINE" /etc/default/grub; then
  echo "Updating /etc/default/grub with 24 GiB Vulkan GTT + TTM parameters (without splash/video=HDMI)..."
  sed -i 's|^GRUB_CMDLINE_LINUX_DEFAULT=.*|GRUB_CMDLINE_LINUX_DEFAULT="quiet fsck.mode=auto fsck.repair=yes amdgpu.gttsize=24576 ttm.pages_limit=6291456 ttm.page_pool_size=6291456"|' /etc/default/grub
  update-grub
else
  echo "OK: /etc/default/grub already contains the 24 GiB Vulkan GTT + TTM parameters."
fi
