# Panoramic Wall-Mounted Showcase Chassis (`hardware/`)

Custom parametric **368 × 186 × 32 mm** (`~242 g` PETG) wall-mounted showcase enclosure designed in Python using [`build123d`](cad/generate_showcase_case.py) for bare laptop motherboards (`HP 89FC / AMD Ryzen 7 5825U`, battery-free AC/UPS operation).

> [!NOTE]
> The AI Brain & DevCompany stack runs on any Linux desktop, mini-PC, or server (`16–32+ GB RAM`). Building this physical wall chassis is **completely optional**.

---

## 1. Directory Layout

- [`cad/generate_showcase_case.py`](cad/generate_showcase_case.py) — Single-file parametric CAD generator outputting all STL, STEP, DXF, and [`manifest.json`](cad/manifest.json) files.
- [`stl/`](stl/) — Ready-to-slice, support-free STL meshes (fits standard `220 × 220 mm` beds such as Ender 3 / Bambu Lab A1 Mini–P1S).
- [`step/`](step/) — Parametric STEP solids for Fusion 360 / FreeCAD / Onshape modifications.
- [`laser_cut/acrylic_window_363x181_3mm.dxf`](laser_cut/acrylic_window_363x181_3mm.dxf) — `363 × 181 × 3 mm` (`R11.5 mm` corner radius) clear cast acrylic front window profile.

---

## 2. 3D Print Inventory & Slicer Settings

| STL Part | Material | Dimensions (`mm`) | Est. Weight | Purpose |
|---|---|---|---|---|
| [`frame_left.stl`](stl/frame_left.stl) | Matte Black PETG | `188.0 × 199.0 × 32.0` | `~55.8 g` | Left frame (`HDMI`, `USB-C`, left half of dust-shielded exhaust chimney) |
| [`frame_right.stl`](stl/frame_right.stl) | Matte Black PETG | `188.0 × 199.0 × 32.0` | `~58.3 g` | Right frame (`DC In`, `2× USB-A`, side power slot, right chimney half) |
| [`base_left_honeycomb.stl`](stl/base_left_honeycomb.stl) | Matte White PETG | `178.6 × 177.0 × 11.6` | `~63.7 g` | Left intake honeycomb + left wall-mount keyhole (`-100 mm`) + `8 mm` standoffs |
| [`base_right_honeycomb.stl`](stl/base_right_honeycomb.stl) | Matte White PETG | `180.2 × 177.0 × 11.6` | `~63.5 g` | Right intake honeycomb + right keyhole (`+100 mm`) + blower cutout + power cam rail |
| [`power_side_slider.stl`](stl/power_side_slider.stl) | Matte Black PETG | `34.7 × 11.4 × 4.4` | `~0.7 g` | Side-edge push slider with integrated `40°` cam ramp |
| [`power_button_plunger.stl`](stl/power_button_plunger.stl) | Matte Black PETG | `9.0 × 8.6 × 7.0` | `~0.2 g` | Captive vertical plunger translating horizontal push into tactile switch click |
| `acrylic_window_3mm` *(laser-cut)* | `3 mm` Clear Cast Acrylic | `363.0 × 181.0 × 3.0` | — | Slide-in front showcase cover (`R11.5 mm` rounded corners) |

**Recommended Slicer Profile:**
- **Filament:** **PETG** (or ABS/ASA — avoid PLA near the `~60–65°C` copper radiator exhaust).
- **Supports:** **OFF (`0%` support material)** — every mesh is oriented flat on `Z = 0`.
- **Settings:** `0.20 mm` layer height, `3` wall perimeters, `20%` Gyroid infill.

---

## 3. Fasteners & Hardware BOM

| Qty | Item | Usage |
|---|---|---|
| `4` | `M3 × 20 mm` machine screws + `M3` nuts & washers | Joins `base_left_honeycomb` & `base_right_honeycomb` along the rear center spine |
| `6` | `M3 × 10 mm` screws (or `2.9 × 13 mm` plastic self-tappers) | Secures outer black frame to internal base via 6 hidden rear bosses (zero visible front screws) |
| `2` | `4 × 35 mm` wall screws + `6 mm` anchors | Wall keyhole mounting spaced exactly **`200.0 mm`** center-to-center |
| `1` | Double-sided VHB foam mounting tape (`~19 mm`) | Mounts the bare metal motherboard backing plate (`355 × 172 mm`) & DC jack |
| `1` | Quality thermal paste tube | Mandatory refresh under the copper heatpipe (`Tctl <= 64°C` under full dual-LLM stress) |
| `1` | `363 × 181 × 3 mm` clear cast acrylic sheet (`R11.5 mm` corners) | Laser-cut from [`acrylic_window_363x181_3mm.dxf`](laser_cut/acrylic_window_363x181_3mm.dxf) |

---

## 4. Mechanical Engineering Details

1. **Dust-Shielded Top Exhaust Chimney:**
   When mounted vertically on a wall, the top cap of the upper exhaust hood (`+13 mm` protrusion) is **100% solid**, preventing household dust from settling into copper heatsink fins. Hot air rises into the plenum, hits an internal **`42°` angled deflector ramp**, and exhausts forward/sideways through 8 louvered front vents and 2 side vents away from the wall.
2. **Side-Edge Cam Power Plunger (`40°` Ramp):**
   Sliding [`power_side_slider.stl`](stl/power_side_slider.stl) inward (`-X`) on the right side wall drives the `40°` ramp under [`power_button_plunger.stl`](stl/power_button_plunger.stl), lifting it cleanly (`+Z`) to click the rear tactile switch on the USB sub-board (`x_ref=337.0, y_ref=131.1`) without ever unhanging the frame.
3. **Recessed Motherboard Coordinates (`INNER_W = 358 mm`, `INNER_H = 176 mm`):**
   - Left wall (`X = 0`): `HDMI` center `Y = 161.2 mm`, `USB-C` center `Y = 141.7 mm`.
   - Top radiator bay: `X = 136.0 .. 235.0 mm` (`99 mm` exhaust throat).
   - Right wall (`X = 358`): `DC In` pocket `Y = 162.5 mm`, `USB-A #1` `Y = 144.5 mm`, `USB-A #2` `Y = 127.0 mm`.
   - Blower intake cutout: center `(203.0, 106.3 mm)`, diameter `Ø 56.0 mm`.

---

## 5. Adapting the CAD to Another Laptop Motherboard

```bash
pip install -e "./brain[cad]"
# Edit INNER_W, INNER_H, PORT_COORDS, FAN_ROTOR_REF, and PWR_BTN_REF in hardware/cad/generate_showcase_case.py
python3 hardware/cad/generate_showcase_case.py
```

**Teardown Safety Checklist (Before First Power-On Outside Laptop Chassis):**
1. Disconnect AC power, remove the bottom cover, and **unplug the battery first** before touching the `eDP` display cable (live 19V backlight rails can blow motherboard fuses). Hold the power button for 15 seconds to discharge capacitors.
2. Transfer internal M.2 Wi-Fi `MHF4` antennas cleanly onto inner side walls at least `50 mm` apart and clear of metal screws.
3. Run `infra/phase0_bootstrap.sh` before removing the internal `eDP` display so headless boot & HDMI hotplug remain reliable (`BIOS F.23` recommended on HP `89FC`).
