# Hardware Teardown, BIOS Unlock & 3D Wall-Showcase Chassis

<p align="center">
  <img src="images/chassis_01_panoramic.png" alt="Panoramic Wall Case" width="49%" />
  <img src="images/chassis_03_wall_mount.png" alt="Rear Wall Mount & Cooling Chimney" width="49%" />
</p>
<p align="center">
  <img src="images/chassis_04_exhaust_ports.png" alt="Top I/O Ports & Chimney" width="49%" />
  <img src="images/chassis_05_wall_profile.png" alt="Wall Frame Profile" width="49%" />
</p>

## 1. Platform Specs & Kernel Memory Unlock

- **Motherboard:** HP `89FC` (`AMD Ryzen 7 5825U`, 8 Cores / 16 Threads, integrated `Radeon Vega 8`)
- **BIOS / EC Update on Linux:** Flashed UEFI BIOS cleanly from Xubuntu 24.04 (`F.17` -> **`F.23`**, **`EC 12.19`**) without Windows.
- **32 GB RAM & 24 GiB Vulkan GTT:** Installed `Crucial CT32G4SFD832A` (`32 GB DDR4-3200`, `Slot 1`) and configured Linux kernel parameters via [`infra/brain_stack/preflight_32gb_and_uma.sh`](../infra/brain_stack/preflight_32gb_and_uma.sh):
  ```text
  amdgpu.gttsize=24576 ttm.pages_limit=6291456 ttm.page_pool_size=6291456
  ```
  This unlocks **`24,576 MiB` (`24.00 GiB`)** of unified Vulkan shared memory for large 30B MoE models on Vega 8.
- **Headless Wall Operation:** Configured `udev` HDMI hotplug rules (`eDP` internal display removed) + LightDM autologin + sleep suppression in [`infra/phase0_bootstrap.sh`](../infra/phase0_bootstrap.sh).
- **Thermal & Acoustics:** Passive/low-RPM wall chimney layout keeps idle temperature at `44–48°C` (`0 RPM` silent) and sustained dual-LLM + embedding stress at `~64°C` (`NVMe 25–32°C`).

---

## 2. Custom Parametric 3D Showcase Case (`hardware/`)

Designed parametrically in Python ([`generate_showcase_case.py`](../hardware/cad/generate_showcase_case.py)) so the motherboard, copper heatpipe, NVMe SSD, Wi-Fi antennas, and side mechanical power plunger remain completely visible behind a `3 mm` clear cast acrylic front window:

- **Complete Fabrication Guide, BOM & Tolerances:** [`hardware/README.md`](../hardware/README.md)
- **Ready-to-Slice 3D STL Files (`~242 g` support-free PETG):** [`hardware/stl/`](../hardware/stl/)
- **Editable Parametric STEP Solids:** [`hardware/step/`](../hardware/step/)
- **Laser-Cut Acrylic DXF (`363 × 181 × 3 mm`, `R11.5` corners):** [`hardware/laser_cut/acrylic_window_363x181_3mm.dxf`](../hardware/laser_cut/acrylic_window_363x181_3mm.dxf)
