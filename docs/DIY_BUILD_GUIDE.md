# Step-by-Step DIY Build Guide

This guide walks you through reproducing **JARVIS** modularly—whether you only want the **Local AI Brain & Autonomous DevCompany** on an existing Linux PC, or the complete **Wall-Mounted APU Workstation + 61 FPS Android Kiosk HUD + Voice Biometrics**.

---

## 0. Choose Your Hardware Tier

| Tier | Target Hardware | Primary Coding Model | Fast Sidecar + Embeddings | Expected Speed |
|---|---|---|---|---|
| **Starter (`16 GB`)** | Any Linux PC / mini-PC / laptop (`16 GB RAM`) | `Qwen2.5-Coder-14B-Instruct (Q4_K_M)` (`~9 GB`) | `Qwen3-1.7B (Q4_K_M)` + `bge-m3-Q8_0` | `8–14 tok/s` |
| **Reference (`32 GB` Wall-PC)** | `Ryzen 7 5825U` + `1 × 32 GB DDR4-3200` (`24 GiB` GTT) | **`Qwen3-Coder-30B-A3B (IQ4_XS)`** (`17.4 GiB` GTT) | `Qwen3-1.7B (Q4_K_M)` + `bge-m3-Q8_0` | `10.4–11.3 tok/s` (`30B`) · `18.4 tok/s` (`1.7B`) |
| **Workstation (`64 GB+` / dGPU)** | Desktop Ryzen/EPYC or `RTX 3090/4090` (`24 GB VRAM`) | `Qwen3-Coder-30B-A3B (Q6_K/Q8_0)` or dense `32B` | `Qwen3-4B` / `Qwen3-1.7B` + `bge-m3` | `35–90+ tok/s` |

---

## Track 1: Core Software Stack (Ubuntu 24.04+ / Debian 12+)

### 1.1 System Packages & Bubblewrap AppArmor Profile
Install PostgreSQL client/Docker, `bubblewrap` (`bwrap`), and Python 3.12+:

```bash
sudo apt-get update && sudo apt-get install -y \
  git curl build-essential cmake ninja-build bubblewrap \
  python3-venv python3-pip ripgrep docker.io docker-compose-v2
sudo usermod -aG docker "$USER"
```

On Ubuntu 24.04+, allow unprivileged `bwrap` user namespaces:
```bash
sudo tee /etc/apparmor.d/bwrap >/dev/null <<'EOF'
abi <abi/4.0>,
include <tunables/global>
profile bwrap /usr/bin/bwrap flags=(unconfined) {
  userns,
  include if exists <local/bwrap>
}
EOF
sudo apparmor_parser -r /etc/apparmor.d/bwrap
```

### 1.2 Clone Repository & Configure Environment
```bash
sudo mkdir -p /opt/jarvis/workspaces/{projects,worktrees} /opt/jarvis/data/{postgres,kv_slots}
sudo chown -R "$USER:$USER" /opt/jarvis
git clone https://github.com/cagritas/jarvis.git /opt/jarvis/repo
cd /opt/jarvis/repo

cp .env.example /opt/jarvis/.env
chmod 0600 /opt/jarvis/.env
# Edit /opt/jarvis/.env and replace changeme_local_pg with a strong local password!
```

### 1.3 Start `pgvector` + `SearXNG` Containers
```bash
set -a; source /opt/jarvis/.env; set +a
docker compose -f infra/brain_stack/docker-compose.brain.yml up -d
```

### 1.4 Build `llama.cpp` with Vulkan (or CUDA / CPU)
```bash
./infra/brain_stack/install_llama_vulkan.sh
# Outputs /opt/jarvis/bin/{llama-server,llama-cli,llama-bench}
```
> **Note for NVIDIA GPUs:** Replace `-DGGML_VULKAN=ON` with `-DGGML_CUDA=ON` in `install_llama_vulkan.sh`.

### 1.5 Download Quantized GGUF Models
```bash
# Reference 32 GB tier (~17 GB total download):
./infra/brain_stack/download_gguf_models.sh --tier 32gb --dest /opt/jarvis/models

# Or 16 GB starter tier (~10.5 GB total download):
# ./infra/brain_stack/download_gguf_models.sh --tier 16gb --dest /opt/jarvis/models
```

### 1.6 Install Python Environment & Static Analysis Toolchain
```bash
python3 -m venv /opt/jarvis/venv
/opt/jarvis/venv/bin/pip install --upgrade pip
/opt/jarvis/venv/bin/pip install -e "./brain[dev]"
./infra/brain_stack/install_dev_toolchain.sh
```

### 1.7 Verify Tests & Deploy Systemd Services
```bash
/opt/jarvis/venv/bin/ruff check brain/
/opt/jarvis/venv/bin/pytest brain/tests -v

# Sync & start all systemd units (llama-server :8081, fast-llm :8084, embed :8083, brain :8000)
./infra/brain_stack/deploy_brain.sh
curl -fsS http://127.0.0.1:8000/health | python3 -m json.tool
```

---

## Track 2: AMD Ryzen APU Kernel & Power Tuning (Optional, Wall-PC Spec)

If deploying on an **AMD Ryzen APU (`5000`/`6000`/`7000` series)** with shared system RAM:

1. **Unlock `24 GiB` Vulkan Shared Memory (`amdgpu.gttsize`):**
   ```bash
   sudo ./infra/brain_stack/preflight_32gb_and_uma.sh
   sudo reboot
   # Verify after reboot:
   /opt/jarvis/bin/llama-server --list-devices
   ```
2. **Optimize APU Shared Power Budget (Critical):**
   Leave CPU energy preference at `balance_performance` and GPU DPM at `auto`—forcing CPU `performance` starves the Vega iGPU under the shared `15–25W` TDP envelope and reduces Vulkan token throughput by `~11%`.
3. **Swap & VM Hygiene (`/etc/sysctl.d/99-jarvis-ai.conf`):**
   Set `vm.swappiness=15` and `vm.vfs_cache_pressure=50` alongside `zstd` `zram0` (`25%` of RAM) via [`infra/phase0_bootstrap.sh`](../infra/phase0_bootstrap.sh).

---

## Track 3: Pair the 61 FPS Native OpenGL ES 2.0 Android HUD (Optional)

Any Android `5.0+` (`API 21+`) phone or low-end tablet can act as JARVIS's real-time ambient face and touch Gatekeeper console:

1. Enable **Developer Options -> USB Debugging** on the Android device.
2. Build & install the `40 KB` OpenGL ES 2.0 APK from your workstation (requires Android SDK `build-tools` & `platform-tools`):
   ```bash
   ./android_hud/build_and_install.sh
   ```
3. Copy `android_hud/build/jarvis-hud.apk` to `/opt/jarvis/android_hud/jarvis-hud.apk` on your server so `jarvis-hud-usb.service` automatically tunnels `adb reverse tcp:8000 tcp:8000`, injects `/opt/jarvis/.hud_token`, and launches the kiosk HUD whenever the tablet is plugged in over USB.

---

## Track 4: Enable Offline Voice & ECAPA-TDNN Speaker Biometrics (Optional)

By default (`JARVIS_ENABLE_VOICE=false`), all RAM is reserved for the 30B coding engine. To enable full-duplex wake-word voice + speaker-authenticated Gatekeeper approvals:

```bash
sudo ./infra/brain_stack/install_voice_models.sh
# Installs CPU PyTorch, faster-whisper-small, Piper tr_TR-dfki-medium, Silero VAD, openWakeWord, ECAPA-TDNN
```
Then set `JARVIS_ENABLE_VOICE=true` in `/opt/jarvis/.env`, restart `jarvis-brain.service`, and enroll your voiceprint via `POST /v1/voice/enroll` or `brain/cli/jarvis_voice_cli.py`.

---

## Track 5: 3D-Print the Panoramic Wall-Showcase Chassis (Optional)

See [`hardware/README.md`](../hardware/README.md) for slicer profiles (`~242 g` PETG, `0%` supports), BOM fasteners, laser-cut `3 mm` acrylic DXF specs, and parametric adaptation for custom laptop motherboards.

---

## Verification & Troubleshooting Quick Reference

- **`/health` check:** `curl -fsS http://127.0.0.1:8000/health` should show `"status": "ok"` and all 5 dependencies (`postgres`, `llm`, `fast_llm`, `embed`, `searxng`) as `"ok"`.
- **Interactive CLI:** `jarvis-cli` (or from MacBook over SSH: `./infra/brain_stack/mac_jarvis_cli.sh`).
- **PostgreSQL auth errors running `pytest` from home directory:** Ensure `/opt/jarvis/.env` is `0600` owned by your user and matches `docker-compose.brain.yml` credentials.
- **Worktree `bwrap` permission errors:** Re-run `sudo apparmor_parser -r /etc/apparmor.d/bwrap` on Ubuntu 24.04+ kernels where unprivileged `userns` is AppArmor-restricted.
