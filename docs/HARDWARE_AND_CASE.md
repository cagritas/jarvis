# Hardware Teardown, BIOS Unlock & 3D Wall-Showcase Chassis

<p align="center">
  <img src="images/case_01_panoramic.png" alt="Panoramic Wall Case" width="49%" />
  <img src="images/case_03_wall_mount.png" alt="Rear Wall Mount & Cooling Chimney" width="49%" />
</p>
<p align="center">
  <img src="images/case_04_ports.png" alt="Top I/O Ports & Chimney" width="49%" />
  <img src="images/case_05_wall_view.png" alt="Wall Frame Profile" width="49%" />
</p>

## 1. Platform Specs & Kernel Memory Unlock

- **Motherboard:** HP `89FC` (`AMD Ryzen 7 5825U`, 8 Cores / 16 Threads, integrated `Radeon Vega 8`)
- **BIOS / EC Update on Linux:** Flashed UEFI BIOS cleanly from Xubuntu 24.04 (`F.17` → **`F.23`**, **`EC 12.19`**) without Windows.
- **32 GB RAM & 24 GiB Vulkan GTT:** Installed `Crucial CT32G4SFD832A` (`32 GB DDR4-3200`, `Slot 1`) and configured Linux kernel parameters via [`infra/brain_stack/preflight_32gb_and_uma.sh`](../infra/brain_stack/preflight_32gb_and_uma.sh):
  ```text
  amdgpu.gttsize=24576 ttm.pages_limit=6291456 ttm.page_pool_size=6291456
  ```
  This opens **`24,576 MiB` (`24.00 GiB`)** of unified Vulkan shared memory for large 30B MoE models on Vega 8.
- **Headless Wall Operation:** Configured `udev` HDMI hotplug rules (`eDP` internal display removed) + LightDM autologin + sleep suppression in [`infra/phase0_bootstrap.sh`](../infra/phase0_bootstrap.sh).
- **Thermal & Acoustics:** Passive/low-RPM wall chimney layout keeps idle temperature at `44–48°C` (`0 RPM` silent) and dual-LLM stress at `~64°C` (`NVMe 25–32°C`).

---

## 2. Custom Parametric 3D Showcase Case (`cad/` & `3Dprint/`)

Designed parametrically in Python (`build123d`) so the motherboard, copper heatpipe, NVMe SSD, Wi-Fi antennas, and side mechanical power plunger are completely visible behind a `3 mm` clear acrylic front window:

- **Main 3D STL Files:** [`3Dprint/JARVIS_Duvar_Vitrin_Kasa_STL/`](../3Dprint/JARVIS_Duvar_Vitrin_Kasa_STL/) (split left/right black PETG frame + white honeycomb base + power button pin & side latch)
- **CAD STEP Assemblies:** [`3Dprint/step/`](../3Dprint/step/)
- **Laser-Cut Acrylic DXF (`363 × 181 × 3 mm`):** [`3Dprint/acrylic-363x181-3mm-lazer-kesim.dxf`](../3Dprint/acrylic-363x181-3mm-lazer-kesim.dxf)
- **Fabrication & Fitment Checklists:** [`3Dprint/BASKI_VE_KURULUM_REHBERI.md`](../3Dprint/BASKI_VE_KURULUM_REHBERI.md) & [`3Dprint/MILIMETRIK_OLCU_CHECKLIST.md`](../3Dprint/MILIMETRIK_OLCU_CHECKLIST.md)
- **Teardown Measurements & Photos Index:** [`hardware_teardown/SOKUM_VE_FOTOGRAFLAMA_REHBERI.md`](../hardware_teardown/SOKUM_VE_FOTOGRAFLAMA_REHBERI.md)
