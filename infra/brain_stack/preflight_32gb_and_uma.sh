#!/usr/bin/env bash
set -euo pipefail

MIN_RAM_KB="${MIN_RAM_KB:-30000000}"
GTT_MIB="${GTT_MIB:-24576}"
TTM_PAGES="$(( GTT_MIB * 256 ))"

MEM_KB=$(awk '/MemTotal/ {print $2}' /proc/meminfo)
if (( MEM_KB < MIN_RAM_KB )); then
  MEM_GIB=$(( MEM_KB / 1024 / 1024 ))
  echo "BLOCKED: >=32 GB RAM expected for the default 30B tier (Current MemTotal: ${MEM_KB} kB / ~${MEM_GIB} GiB)." >&2
  echo "Set MIN_RAM_KB=14000000 GTT_MIB=12288 if running the 16 GB tier." >&2
  exit 1
fi

echo "OK: MemTotal = ${MEM_KB} kB (~$(( MEM_KB / 1024 / 1024 )) GiB verified)."

TARGET_CMDLINE="GRUB_CMDLINE_LINUX_DEFAULT=\"quiet fsck.mode=auto fsck.repair=yes amdgpu.gttsize=${GTT_MIB} ttm.pages_limit=${TTM_PAGES} ttm.page_pool_size=${TTM_PAGES}\""

if ! grep -qxF "$TARGET_CMDLINE" /etc/default/grub; then
  echo "Updating /etc/default/grub with ${GTT_MIB} MiB Vulkan GTT + TTM parameters..."
  sed -i "s|^GRUB_CMDLINE_LINUX_DEFAULT=.*|${TARGET_CMDLINE}|" /etc/default/grub
  update-grub
else
  echo "OK: /etc/default/grub already contains ${GTT_MIB} MiB Vulkan GTT + TTM parameters."
fi
