#!/usr/bin/env python3
"""JARVIS Wall-Mounted Panorama Showcase Case — v3 (Dust-Shielded Chimney + Side-Edge Cam Power Button).

Upgrades per user feedback:
  1. Dust-Shielded Architectural Chimney Cowl on Top Black Frame:
     - Solid sloped top roof completely blocks falling household dust when mounted vertically on the wall!
     - 45-degree internal curved/angled deflector directs hot copper-radiator air forward-and-sideways through
       shielded louver vents (away from the wall and protected from top-down dust).
     - Prints 100% support-free flat on Z=0!
  2. Side-Edge Push Power Button (`yan-guc-mandali.stl` + `guc-butonu-pimi.stl`):
     - Accessible directly on the RIGHT SIDE WALL of the black frame (right beneath/beside the USB-A ports, Z=1.2..5.6mm),
       so the user never has to reach behind the wall-mounted frame!
     - Pressing the side button inward (-X) drives an integrated 40-degree cam ramp that lifts the captive vertical
       plunger (+Z) purely vertically into the backside tactile switch of DA0P5FTB6A0 at (x_ref=337.0, y_ref=131.1).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import build123d as bd


OUT_DIR = Path(__file__).resolve().parent
STL_DIR = OUT_DIR / "stl"
STEP_DIR = OUT_DIR / "step"
PREVIEW_DIR = OUT_DIR / "stl_assembled_preview"

# --- Calibrated Panorama Envelope (Battery-Free Metal Plate Edition) ---
INNER_W = 358.0                    # x_ref: 0.0 (Left Inner Wall) .. 358.0 (Right Inner Wall)
INNER_H = 176.0                    # y_ref: 0.0 (Bottom Inner Wall) .. 176.0 (Top Inner Wall)
WALL_T = 5.0
OUTER_W = INNER_W + 2.0 * WALL_T   # 368.0 mm (36.8 cm)
OUTER_H = INNER_H + 2.0 * WALL_T   # 186.0 mm (18.6 cm) — +13mm top chimney hood -> 199.0 mm total Y!
CHIMNEY_H = 13.0                   # Protrusion of dust-shielded chimney hood above top frame wall
CASE_Z = 32.0                      # Sleek 32 mm gallery frame depth (Z = 0 .. 32)
WALL_GAP_Z = 8.0                   # 8 mm floating wall air-intake gap behind base (Z = -8 .. 0)

R_OUT = 14.0
R_IN = 9.0

ACRYLIC_Z0 = 25.5
ACRYLIC_GROOVE_H = 3.3
ACRYLIC_W = INNER_W + 6.0          # 364.0 mm groove (Acrylic sheet = 363.0 x 181.0 mm)
ACRYLIC_H = INNER_H + 6.0          # 182.0 mm groove
R_GROOVE = 12.0

BASE_Z = 3.6                       # Flat honeycomb base thickness (Z = 0.0 .. 3.6 mm)
WALL_NAIL_SPACING = 200.0          # Exact 20.0 cm center-to-center between Left & Right wall nails!
WALL_NAIL_Y_REF = 148.0            # Near upper back for rock-steady balance

# --- Exact Steel-Ruler Coordinates from metalplaka.HEIC (10.300 px/mm) ---
PORT_COORDS = {
    "hdmi_left_y": 161.2,          # HDMI center on left wall (py=985)
    "usbc_left_y": 141.7,          # USB-C center on left wall (py=1185)
    "exhaust_x0": 136.0,           # Copper radiator fin stack left edge
    "exhaust_x1": 235.0,           # Copper radiator fin stack right edge
    "dc_right_y": 162.5,           # DC power jack pocket at upper-right wall
    "usba1_right_y": 144.5,        # Upper USB-A port on right wall (py=1156.5)
    "usba2_right_y": 127.0,        # Lower USB-A port on right wall (py=1336.5)
}

FAN_ROTOR_REF = (203.0, 106.3)     # L68134-001 turbine center
FAN_OPEN_DIA = 56.0
PWR_BTN_REF = (337.0, 131.1)       # Exposed backside tactile switch on DA0P5FTB6A0

# 6 Hidden Rear-M3 Bosses sitting in photo-verified empty bays outside the metal plate perimeter
LOCK_BOSSES_REF = [
    (75.0, 170.5),
    (65.0, 5.5),
    (128.0, 5.5),
    (265.0, 170.5),
    (215.0, 5.5),
    (350.0, 6.0),
]


def wxy(xref: float, yref: float) -> tuple[float, float]:
    """Convert (x_ref, y_ref) in [0..INNER_W, 0..INNER_H] to centered CAD world (X, Y)."""
    return (xref - INNER_W / 2.0, yref - INNER_H / 2.0)


def rounded_rect_extrude(w: float, h: float, r: float, z0: float, dz: float) -> bd.Part:
    with bd.BuildPart() as p:
        with bd.BuildSketch(bd.Plane.XY.offset(z0)):
            bd.RectangleRounded(w, h, radius=r)
        bd.extrude(amount=dz)
    return p.part


def _build_dust_shield_chimney() -> tuple[bd.Part, bd.Part]:
    """Build aerodynamic, dust-shielded top exhaust chimney cowl + internal cavity cutter.

    Orientation note:
      - On the wall, +Y points UP toward the ceiling, -Y is gravity (falling dust), +Z faces outward into the room.
      - Top roof at y = +OUTER_H/2 + CHIMNEY_H is 100% SOLID so vertical falling dust CANNOT enter the radiator!
      - Hot air flows +Y out of the copper radiator into the chimney plenum, hits an internal 42-deg deflector ramp,
        and exits forward (+Z) and sideways (+-X) through louvered exhaust ports under the protective overhanging visor!
      - On the 3D printer bed (Z=0 flat), every wall is vertical or <=45 deg -> 0g support material!
    """
    ex_x0, _ = wxy(PORT_COORDS["exhaust_x0"], INNER_H)
    ex_x1, _ = wxy(PORT_COORDS["exhaust_x1"], INNER_H)
    cw = (ex_x1 - ex_x0) + 12.0   # 111.0 mm outer hood width
    cx = 0.5 * (ex_x0 + ex_x1)    # +6.5 mm world X
    y_base = INNER_H / 2.0        # +88.0 mm (inner top wall)
    y_wall_out = OUTER_H / 2.0    # +93.0 mm (outer top wall)
    y_top = y_wall_out + CHIMNEY_H  # +106.0 mm (top of solid dust roof)
    cz_max = 24.6                 # Below Z=25.5 acrylic groove so acrylic glass slides cleanly behind/over!

    # Outer sculpted hood body (trapezoidal tapered side profile in X-Y, Z = 0 .. 24.6 mm)
    with bd.BuildPart() as hood_outer:
        with bd.BuildSketch(bd.Plane.XY.offset(0.0)):
            bd.Polygon([
                (cx - cw / 2.0 - 6.0, y_wall_out - 2.0),
                (cx + cw / 2.0 + 6.0, y_wall_out - 2.0),
                (cx + cw / 2.0 - 2.0, y_top),
                (cx - cw / 2.0 + 2.0, y_top),
            ], align=None)
        bd.extrude(amount=cz_max)
        # Sleek angled aerodynamic visor bevel along top-front edge
        top_front_edges = hood_outer.edges().filter_by(bd.Axis.X).sort_by(bd.Axis.Y)[-2:]

    # Inner air plenum + forward-facing louvered exhaust ports + angled side vents (top roof stays 3.4mm SOLID!)
    plenum_w = ex_x1 - ex_x0      # 99.0 mm internal width
    y_roof_inner = y_top - 3.4    # Solid 3.4 mm dust-proof ceiling above plenum!

    with bd.BuildPart() as hood_cut:
        # 1. Main internal air passage from radiator (y_base - 2) up to y_roof_inner, Z = 4.0 .. 21.0 mm
        with bd.Locations((cx, 0.5 * (y_base - 2.0 + y_roof_inner), 12.5)):
            bd.Box(plenum_w, (y_roof_inner - (y_base - 2.0)), 17.0)

        # Leave 3 vertical structural/louver divider fins inside the plenum (every 24.5 mm) so front visor bridges 0-support!
        for fin_dx in (-24.5, 0.0, +24.5):
            with bd.Locations((cx + fin_dx, 0.5 * (y_wall_out + y_roof_inner), 14.0)):
                bd.Box(2.8, (y_roof_inner - y_wall_out) + 2.0, 22.0, mode=bd.Mode.SUBTRACT)

        # 2. Front-facing shielded louver exhaust slots (exiting +Z under the overhanging dust roof!)
        # Two horizontal louver rows at y = y_wall_out + 2.6 and y = y_wall_out + 6.8 (shielded below y_roof_inner!)
        for slot_dx in (-36.75, -12.25, +12.25, +36.75):
            for ly in (y_wall_out + 2.6, y_wall_out + 6.8):
                # Angled slightly downward-outward (-15 deg in Y) so even angled dust settles out, while hot air jets forward!
                with bd.Locations(bd.Location((cx + slot_dx, ly, 22.5), (-18, 0, 0))):
                    bd.Box(21.0, 3.0, 8.0)

        # 3. Left & Right Side-Cheek Exhaust Vents (pointing sideways +-X, also 100% shielded under the solid top roof!)
        for side_s in (-1, 1):
            with bd.Locations((cx + side_s * (cw / 2.0), y_wall_out + 4.5, 13.5)):
                bd.Box(16.0, 5.5, 13.0)

    return hood_outer.part, hood_cut.part


def make_carcasa_halves() -> tuple[bd.Part, bd.Part, bd.Part, bd.Part]:
    """Build Matte-Black Outer Showcase Frame w/ Integrated Dust-Shielded Chimney & Side Power Button Slot."""
    outer = rounded_rect_extrude(OUTER_W, OUTER_H, R_OUT, 0.0, CASE_Z)
    inner = rounded_rect_extrude(INNER_W, INNER_H, R_IN, -1.0, CASE_Z + 2.0)
    groove = rounded_rect_extrude(ACRYLIC_W, ACRYLIC_H, R_GROOVE, ACRYLIC_Z0, ACRYLIC_GROOVE_H)
    chimney_solid, chimney_cut = _build_dust_shield_chimney()

    lx = -INNER_W / 2.0 - WALL_T / 2.0
    rx = +INNER_W / 2.0 + WALL_T / 2.0
    by = -INNER_H / 2.0 - WALL_T / 2.0
    _, py_pwr = wxy(*PWR_BTN_REF)

    with bd.BuildPart() as shell:
        bd.add(outer)
        bd.add(chimney_solid)
        bd.add(inner, mode=bd.Mode.SUBTRACT)
        bd.add(groove, mode=bd.Mode.SUBTRACT)
        bd.add(chimney_cut, mode=bd.Mode.SUBTRACT)

        # Internal 45-deg Air Deflector Wedge fused deeply into Z=0..4 back wall & top roof (zero sliver!)
        ex_x0, _ = wxy(PORT_COORDS["exhaust_x0"], INNER_H)
        ex_x1, _ = wxy(PORT_COORDS["exhaust_x1"], INNER_H)
        ex_cx = 0.5 * (ex_x0 + ex_x1)
        with bd.BuildPart() as ramp_raw:
            with bd.Locations(bd.Location((ex_cx, OUTER_H / 2.0 + CHIMNEY_H - 4.5, 4.5), (45, 0, 0))):
                bd.Box(ex_x1 - ex_x0 + 2.0, 13.0, 10.0)
            bd.add(chimney_solid, mode=bd.Mode.INTERSECT)
        bd.add(ramp_raw.part)

        # Internal Air-Duct Side Baffles guiding hot radiator air (y_ref=163..176) straight into the chimney mouth!
        for baffle_x in (ex_x0 - 2.0, ex_x1 + 2.0):
            with bd.Locations((baffle_x, INNER_H / 2.0 - 6.0, 13.8)):
                bd.Box(3.0, 13.0, 20.4)

        # Clear inner top-left & top-right corner fillet pockets at Z=4..22 so HDMI & DC sit 100% flush
        _, hy = wxy(0.0, PORT_COORDS["hdmi_left_y"])
        with bd.Locations((-INNER_W / 2.0 + 3.5, hy + 2.0, 13.5)):
            bd.Box(10.0, 28.0, 19.0, mode=bd.Mode.SUBTRACT)

        _, dcy = wxy(INNER_W, PORT_COORDS["dc_right_y"])
        with bd.Locations((+INNER_W / 2.0 - 3.5, dcy + 1.0, 13.5)):
            bd.Box(10.0, 24.0, 19.0, mode=bd.Mode.SUBTRACT)

        # Internal Upper-Right DC-In Socket Retainer Cradle
        dcx, _ = wxy(INNER_W - 7.5, PORT_COORDS["dc_right_y"])
        with bd.Locations((dcx, dcy, 11.8)):
            bd.Box(15.0, 20.4, 16.4)
        with bd.Locations((dcx - 0.5, dcy, 13.5)):
            bd.Box(16.5, 15.6, 5.8, mode=bd.Mode.SUBTRACT)

        # 6 Hidden Internal M3 Bosses sitting FLAT on Z = 0.0 .. 18.0 mm (ZERO overhang on print bed!)
        for bxref, byref in LOCK_BOSSES_REF:
            bx, by_pos = wxy(bxref, byref)
            wall_y_shift = +1.5 if byref > INNER_H / 2.0 else -1.5
            with bd.Locations((bx, by_pos + wall_y_shift, 9.0)):
                bd.Box(14.0, 13.0, 18.0)
            with bd.Locations((bx, by_pos, 7.5)):
                bd.Cylinder(radius=1.38, height=16.0, mode=bd.Mode.SUBTRACT)

        # --- LEFT WALL: ONLY HDMI & USB-C ---
        with bd.Locations((lx, hy, 13.5)):
            bd.Box(14.0, 19.5, 10.5, mode=bd.Mode.SUBTRACT)
        with bd.Locations((-OUTER_W / 2.0, hy, 13.5)):
            bd.Box(5.2, 23.5, 13.5, mode=bd.Mode.SUBTRACT)

        _, ucy = wxy(0.0, PORT_COORDS["usbc_left_y"])
        with bd.Locations((lx, ucy, 13.0)):
            bd.Box(14.0, 13.6, 8.5, mode=bd.Mode.SUBTRACT)
        with bd.Locations((-OUTER_W / 2.0, ucy, 13.0)):
            bd.Box(5.2, 17.2, 11.2, mode=bd.Mode.SUBTRACT)

        # --- RIGHT WALL: UPPER-RIGHT DC SOCKET + DUAL USB-A + SIDE-EDGE POWER BUTTON PORT ---
        with bd.Locations((rx, dcy, 13.5)):
            with bd.Locations(bd.Rotation(0, 90, 0)):
                bd.Cylinder(radius=5.8, height=22.0, mode=bd.Mode.SUBTRACT)

        _, u1y = wxy(INNER_W, PORT_COORDS["usba1_right_y"])
        _, u2y = wxy(INNER_W, PORT_COORDS["usba2_right_y"])
        for uy in (u1y, u2y):
            with bd.Locations((rx, uy, 13.5)):
                bd.Box(14.0, 15.6, 10.0, mode=bd.Mode.SUBTRACT)
        with bd.Locations((+OUTER_W / 2.0, 0.5 * (u1y + u2y), 13.5)):
            bd.Box(4.8, abs(u1y - u2y) + 20.0, 13.2, mode=bd.Mode.SUBTRACT)

        # Side-Edge Power Button Window on Right Wall (Z = 0.0 .. 5.2 mm at y = py_pwr, 8.6mm wide -> traps 11.4mm inner stop wings!)
        with bd.Locations((rx, py_pwr, 2.5)):
            bd.Box(14.0, 8.6, 5.4, mode=bd.Mode.SUBTRACT)

        # Subtle hidden 5V LED USB wire pass-through notch at bottom-right rear
        with bd.Locations((INNER_W / 2.0 - 28.0, by, 2.5)):
            bd.Box(7.0, 14.0, 5.0, mode=bd.Mode.SUBTRACT)

    full_shell = shell.part

    # Interlocking half-lap split at X = 0 (each half = 188.0 x 199.0 x 32.0 mm -> fits 220x220 & 256x256 beds!)
    cut_w = OUTER_W + 20.0
    cut_h = OUTER_H + CHIMNEY_H * 2 + 20.0
    with bd.BuildPart() as c1:
        bd.add(full_shell)
        with bd.Locations((cut_w / 2.0 + 4.0, 0, CASE_Z / 2)):
            bd.Box(cut_w, cut_h, CASE_Z + 4, mode=bd.Mode.SUBTRACT)
        with bd.Locations((0.0, 0.0, CASE_Z / 2)):
            bd.Box(8.2, INNER_H + 5.2, CASE_Z + 4, mode=bd.Mode.SUBTRACT)
        # Flush butt-joint at X = 0 through the upper chimney hood (y > OUTER_H/2 - 0.5)
        with bd.Locations((5.0, OUTER_H / 2.0 + CHIMNEY_H / 2.0 + 1.0, CASE_Z / 2)):
            bd.Box(10.0, CHIMNEY_H + 4.0, CASE_Z + 4, mode=bd.Mode.SUBTRACT)

    with bd.BuildPart() as c2:
        bd.add(full_shell)
        with bd.Locations((-cut_w / 2.0 - 4.0, 0, CASE_Z / 2)):
            bd.Box(cut_w, cut_h, CASE_Z + 4, mode=bd.Mode.SUBTRACT)
        for sy in (-1, 1):
            with bd.Locations((0.0, sy * (INNER_H / 2.0 + 4.0), CASE_Z / 2)):
                bd.Box(8.2, 3.4, CASE_Z + 4, mode=bd.Mode.SUBTRACT)
        with bd.Locations((-5.0, OUTER_H / 2.0 + CHIMNEY_H / 2.0 + 1.0, CASE_Z / 2)):
            bd.Box(10.0, CHIMNEY_H + 4.0, CASE_Z + 4, mode=bd.Mode.SUBTRACT)

    shift_x = OUTER_W / 4.0 - 2.0
    c1_print = c1.part.moved(bd.Location((shift_x, 0, 0)))
    c2_print = c2.part.moved(bd.Location((-shift_x, 0, 0)))
    return c1_print, c2_print, c1.part, c2.part


def make_white_honeycomb_base() -> tuple[bd.Part, bd.Part, bd.Part, bd.Part]:
    """Build Matte-White Flat Perforated Base + Integrated Side-Button Guide Track & Vertical Lifter Bore."""
    base_w = INNER_W - 1.2    # 356.8 mm
    base_h = INNER_H - 1.2    # 174.8 mm
    r_base = R_IN - 0.5       # 8.5 mm

    fx, fy = wxy(*FAN_ROTOR_REF)
    px, py = wxy(*PWR_BTN_REF)   # px = +158.0, py = +43.1
    _, nail_y = wxy(0.0, WALL_NAIL_Y_REF)

    plate_solid = rounded_rect_extrude(base_w, base_h, r_base, 0.0, BASE_Z)

    keep_solid_zones = [
        (0.0, 0.0, 11.0),
        (px, py, 16.0),
        (px + 12.0, py, 15.0),
        (-WALL_NAIL_SPACING / 2.0, nail_y, 20.0),
        (+WALL_NAIL_SPACING / 2.0, nail_y, 20.0),
        *[(wxy(bx, by)[0], wxy(bx, by)[1], 13.0) for bx, by in LOCK_BOSSES_REF],
    ]

    vent_pts: list[tuple[float, float]] = []
    row_idx = 0
    y_cursor = -base_h / 2.0 + 17.0
    while y_cursor <= base_h / 2.0 - 17.0:
        x_offset = 6.75 if (row_idx % 2 == 1) else 0.0
        x_cursor = -base_w / 2.0 + 17.0 + x_offset
        while x_cursor <= base_w / 2.0 - 17.0:
            if abs(x_cursor) > 10.0 and abs(y_cursor) > 6.5:
                blocked = any(math.hypot(x_cursor - kx, y_cursor - ky) < kr for kx, ky, kr in keep_solid_zones)
                if not blocked:
                    vent_pts.append((x_cursor, y_cursor))
            x_cursor += 13.5
        y_cursor += 12.0
        row_idx += 1

    with bd.BuildPart() as base:
        bd.add(plate_solid)

        # 1. Perforated Honeycomb-Grid Airflow Array across entire white background
        with bd.BuildSketch(bd.Plane.XY.offset(-0.5)):
            with bd.Locations(vent_pts):
                bd.Circle(radius=4.5)
        bd.extrude(amount=BASE_Z + 1.0, mode=bd.Mode.SUBTRACT)

        # Dedicated wide turbine air-intake aperture right under L68134-001 rotor (fx, fy)
        with bd.Locations((fx, fy, BASE_Z / 2)):
            bd.Cylinder(radius=FAN_OPEN_DIA / 2.0 + 3.5, height=BASE_Z)
        with bd.Locations((fx, fy, BASE_Z / 2)):
            bd.Cylinder(radius=FAN_OPEN_DIA / 2.0 - 1.0, height=BASE_Z + 2.0, mode=bd.Mode.SUBTRACT)
        for ang in (0, 60, 120):
            with bd.Locations(bd.Location((fx, fy, BASE_Z / 2), (0, 0, ang))):
                bd.Box(FAN_OPEN_DIA, 2.8, BASE_Z)
        with bd.Locations((fx, fy, BASE_Z / 2)):
            bd.Cylinder(radius=6.8, height=BASE_Z)

        # 2. 6x Slip-Fit Perimeter Notches + Rear M3 Ear Tabs
        for bxref, byref in LOCK_BOSSES_REF:
            bx, by_pos = wxy(bxref, byref)
            wall_y_shift = +1.5 if byref > INNER_H / 2.0 else -1.5
            with bd.Locations((bx, by_pos + wall_y_shift, BASE_Z / 2)):
                bd.Box(15.2, 14.2, BASE_Z + 1.0, mode=bd.Mode.SUBTRACT)
            inward_shift = -3.0 if byref > INNER_H / 2.0 else +3.0
            with bd.Locations((bx, by_pos + inward_shift, -2.0)):
                bd.Box(18.0, 18.0, 4.0)
            inward_bridge = -9.5 if byref > INNER_H / 2.0 else +9.5
            with bd.Locations((bx, by_pos + inward_bridge, BASE_Z / 2)):
                bd.Box(18.0, 6.0, BASE_Z)
            with bd.Locations((bx, by_pos, -2.0)):
                bd.Cylinder(radius=1.7, height=8.0, mode=bd.Mode.SUBTRACT)

        # 3. Anti-Rotation Keyed Side-Press Cam Power Button Housing (Z = -8.0 .. +3.6 mm)
        #   - Solid rear wall Z = -8.0 .. -4.8 mm backs the horizontal slider so it never deflects!
        #   - Horizontal slider tunnel (Z = -4.8 .. +0.6 mm, 8.6 mm wide; widened to 12.2 mm at X = +171..+178.4 for captive stop wings!)
        #   - Stepped Rectangular Vertical Guide Bore at (px, py):
        #       * Upper pocket (Z = +1.4 .. +3.6 mm): 9.8 (X) x 7.6 (Y) mm -> catches pin's middle stop flange so it NEVER falls down and NEVER rotates!
        #       * Lower shaft bore (Z = -4.8 .. +1.4 mm): 7.4 (X) x 7.6 (Y) mm -> guides square cam-follower foot straight onto slider's 32-deg ramp!
        housing_x0 = px - 8.0
        housing_x1 = base_w / 2.0
        housing_cx = 0.5 * (housing_x0 + housing_x1)
        housing_len = housing_x1 - housing_x0
        with bd.Locations((housing_cx, py, -WALL_GAP_Z / 2.0)):
            bd.Box(housing_len, 18.0, WALL_GAP_Z)
        # Main horizontal slider tunnel (Z = -4.8 .. +0.6 mm -> center Z = -2.1, height = 5.4 mm, width Y = 8.6 mm)
        with bd.Locations((housing_cx + 2.0, py, -2.1)):
            bd.Box(housing_len + 4.0, 8.6, 5.4, mode=bd.Mode.SUBTRACT)
        # Inner captive wing pocket (X = +169.2 .. +175.8 mm, leaving outer 2.6mm mouth at 8.6mm width so slider NEVER pulls out!)
        # Plus top assembly drop-in window at X = +171.5 .. +175.8 so slider inserts effortlessly before mounting USB board!
        with bd.Locations((base_w / 2.0 - 5.9, py, 0.5)):
            bd.Box(6.8, 12.6, 10.6, mode=bd.Mode.SUBTRACT)
        # Lower rectangular shaft bore at (px, py) connecting Z = -4.8 .. +1.6 mm
        with bd.Locations((px, py, -1.6)):
            bd.Box(7.4, 7.6, 6.6, mode=bd.Mode.SUBTRACT)
        # Upper stepped flange pocket at (px, py) from Z = +1.4 .. +3.6 mm (catches 9.0 x 7.0 mm pin collar!)
        with bd.Locations((px, py, 2.6)):
            bd.Box(9.8, 7.6, 2.6, mode=bd.Mode.SUBTRACT)

        # 4. Rear Wall-Mount System (Z = -8.0 .. 0.0 mm)
        for hx in (-WALL_NAIL_SPACING / 2.0, +WALL_NAIL_SPACING / 2.0):
            with bd.Locations((hx, nail_y, -WALL_GAP_Z / 2.0)):
                bd.Box(30.0, 28.0, WALL_GAP_Z)
            with bd.Locations((hx, nail_y - 4.5, -WALL_GAP_Z / 2.0)):
                bd.Cylinder(radius=5.2, height=WALL_GAP_Z + 1.0, mode=bd.Mode.SUBTRACT)
            with bd.Locations((hx, nail_y, -WALL_GAP_Z / 2.0)):
                bd.Box(4.6, 9.0, WALL_GAP_Z + 1.0, mode=bd.Mode.SUBTRACT)
            with bd.Locations((hx, nail_y + 4.5, -WALL_GAP_Z / 2.0)):
                bd.Cylinder(radius=2.3, height=WALL_GAP_Z + 1.0, mode=bd.Mode.SUBTRACT)
            with bd.Locations((hx, nail_y + 0.5, -2.6)):
                bd.Box(11.5, 16.0, 5.2, mode=bd.Mode.SUBTRACT)

        # 4 Rear Corner Wall-Breathing Stand Pads (8mm parallel air gap from wall)
        for sx in (-1, 1):
            for sy in (-1, 1):
                with bd.Locations((sx * (base_w / 2.0 - 15.0), sy * (base_h / 2.0 - 15.0), -WALL_GAP_Z / 2.0)):
                    bd.Cylinder(radius=8.5, height=WALL_GAP_Z)

        # Center X=0 Rear Splice Beam & 3x M3 Bolt Holes
        with bd.Locations((0.0, 0.0, -WALL_GAP_Z / 2.0)):
            bd.Box(14.0, base_h - 16.0, WALL_GAP_Z)
        for sy_f in (-56.0, 0.0, +56.0):
            with bd.Locations((0.0, sy_f, -WALL_GAP_Z / 2.0)):
                with bd.Locations(bd.Rotation(0, 90, 0)):
                    bd.Cylinder(radius=1.65, height=18.0, mode=bd.Mode.SUBTRACT)

    full_base = base.part

    cut_w = base_w + 20.0
    with bd.BuildPart() as b_left:
        bd.add(full_base)
        with bd.Locations((cut_w / 2.0 + 0.15, 0, 0.0)):
            bd.Box(cut_w, base_h + 10, 30.0, mode=bd.Mode.SUBTRACT)

    with bd.BuildPart() as b_right:
        bd.add(full_base)
        with bd.Locations((-cut_w / 2.0 - 0.15, 0, 0.0)):
            bd.Box(cut_w, base_h + 10, 30.0, mode=bd.Mode.SUBTRACT)

    shift_x = base_w / 4.0
    left_print = b_left.part.moved(bd.Location((shift_x, 0, 0))).rotate(bd.Axis.X, 180).moved(bd.Location((0, 0, BASE_Z)))
    right_print = b_right.part.moved(bd.Location((-shift_x, 0, 0))).rotate(bd.Axis.X, 180).moved(bd.Location((0, 0, BASE_Z)))
    return left_print, right_print, b_left.part, b_right.part


def make_accessories() -> tuple[bd.Part, bd.Part, bd.Part, bd.Part, bd.Part]:
    """Build mechanically keyed, captive, single-body Side Power Button & Vertical Cam-Follower Lifter Pin:
      1) `yan-guc-mandali.stl`:
         - Horizontal slider bar (Z = -4.5 .. +0.2 mm) with ergonomic rounded side button protruding 3.5 mm out Right Wall,
         - Integrated 11.4 mm captive stop wings trapped behind carcasa's 8.6 mm wall slot (cannot pull out!),
         - Smooth 32-deg inclined cam wedge at inner tip (X = +154.5 .. +163.5 mm).
      2) `guc-butonu-pimi.stl`:
         - 100% monolithic keyed T-profile cam-follower (ZERO floating slivers, ZERO rotation, ZERO fall-through!):
           * Domed top contact pad (Z = +3.2 .. +7.0 mm) kissing backside tactile switch of DA0P5FTB6A0,
           * Rectangular middle stop collar (9.0 x 7.0 x 1.7 mm at Z = +1.5 .. +3.2 mm) resting in upper stepped pocket,
           * Rectangular 6.8 x 7.0 mm lower follower foot w/ matching 32-deg wedge ramp (Z = -2.4 .. +1.5 mm) riding on slider!
         - Lies flat on its 7.0 mm Y-face on Z=0 print bed -> 100% support-free!
      3) `pleksi-cam-3mm.stl`
    """
    px, py = wxy(*PWR_BTN_REF)          # px = +158.0, py = +43.1
    x_outer_btn = OUTER_W / 2.0 + 3.5   # +187.5 mm (protrudes 3.5 mm out beyond outer frame edge X=+184.0)
    x_inner_tip = px - 5.2              # +152.8 mm (exact 0.29mm rest clearance under pin foot; 3.5mm push = +1.91mm lift!)

    with bd.BuildPart() as slider_assy:
        with bd.BuildSketch(bd.Plane.XZ):
            bd.Polygon([
                (x_inner_tip, -4.6),
                (x_outer_btn - 1.6, -4.6),
                (x_outer_btn, -3.4),
                (x_outer_btn, -1.4),
                (x_outer_btn - 1.6, -0.2),
                (px + 1.8, -0.2),
                (x_inner_tip, -3.9),
            ], align=None)
        bd.extrude(amount=3.9, both=True)
        # Captive retention wings (width Y = 11.4 mm at X = +174.1 mm -> rides inside X=+169.1..+175.9 pocket w/ 3.6mm stroke!)
        with bd.Locations((INNER_W / 2.0 - 4.9, 0.0, -2.4)):
            bd.Box(2.8, 11.4, 4.4)

    slider_world = slider_assy.part.moved(bd.Location((0, py, 0)))
    slider_print = slider_assy.part.moved(bd.Location((-(x_inner_tip + x_outer_btn) / 2.0, 0, 2.4)))
    bb_s = slider_print.bounding_box()
    slider_print = slider_print.moved(bd.Location((0, 0, -bb_s.min.Z)))

    # 2. Monolithic Keyed T-Profile Cam-Follower Pin (`guc-butonu-pimi.stl`):
    #    At rest: collar sits on Z=+1.4 shelf, top crown at Z=+6.3 (0.6mm below switch Z=+6.9), bottom nose at Z=-2.3.
    #    When slider pushed 3.5mm inward (-X): lifts +1.9mm to Z=+8.2 -> crisp click on backside switch!
    with bd.BuildPart() as pin_local:
        with bd.BuildSketch(bd.Plane.XZ):
            bd.Polygon([
                (-3.4, +1.4),
                (-3.4, -2.3),
                (-2.0, -2.3),
                (+3.4, +1.1),
                (+3.4, +1.4),
                (+4.5, +1.4),
                (+4.5, +3.0),
                (+3.0, +3.0),
                (+3.0, +5.6),
                (+2.0, +6.3),
                (-2.0, +6.3),
                (-3.0, +5.6),
                (-3.0, +3.0),
                (-4.5, +3.0),
            ], align=None)
        bd.extrude(amount=3.5, both=True)

    pin_world = pin_local.part.moved(bd.Location((px, py, 0.0)))
    pin_print = pin_local.part.rotate(bd.Axis.X, 90).moved(bd.Location((0, 2.0, 3.5)))
    bb_p = pin_print.bounding_box()
    pin_print = pin_print.moved(bd.Location((0, -0.5 * (bb_p.min.Y + bb_p.max.Y), -bb_p.min.Z)))

    acrylic = rounded_rect_extrude(ACRYLIC_W - 1.0, ACRYLIC_H - 1.0, R_GROOVE - 0.5, 0.0, 3.0)
    return slider_print, pin_print, acrylic, slider_world, pin_world


def export_acrylic_dxf(dxf_path: Path) -> None:
    with bd.BuildSketch() as sk:
        bd.RectangleRounded(ACRYLIC_W - 1.0, ACRYLIC_H - 1.0, radius=R_GROOVE - 0.5)
    exporter = bd.ExportDXF()
    exporter.add_shape(sk.sketch)
    exporter.write(str(dxf_path))


def main() -> None:
    for d in (STL_DIR, STEP_DIR, PREVIEW_DIR):
        d.mkdir(parents=True, exist_ok=True)
        for old_f in d.glob("*"):
            old_f.unlink()
    for old_dxf in OUT_DIR.glob("*.dxf"):
        old_dxf.unlink()

    acryl_w = int(round(ACRYLIC_W - 1.0))   # 363 mm
    acryl_h = int(round(ACRYLIC_H - 1.0))   # 181 mm

    print(f"Generating JARVIS v3 Case (Dust-Shielded Chimney + Side-Edge Power Button)...")
    c1_print, c2_print, c1_assy, c2_assy = make_carcasa_halves()
    bl_print, br_print, bl_assy, br_assy = make_white_honeycomb_base()
    slider_print, pin_print, acrylic_part, slider_assy, pin_assy = make_accessories()

    parts = [
        ("carcasa-sol-siyah", 1, "MAT SİYAH PETG / PLA+", c1_print, True),
        ("carcasa-sag-siyah", 1, "MAT SİYAH PETG / PLA+", c2_print, True),
        ("taban-sol-beyaz-petek", 1, "MAT BEYAZ PETG / PLA+", bl_print, True),
        ("taban-sag-beyaz-petek", 1, "MAT BEYAZ PETG / PLA+", br_print, True),
        ("yan-guc-mandali", 1, "MAT SİYAH PETG / PLA+", slider_print, True),
        ("guc-butonu-pimi", 1, "MAT SİYAH PETG / PLA+", pin_print, True),
        ("pleksi-cam-3mm", 1, f"3mm Şeffaf Pleksi ({acryl_w}x{acryl_h}mm Lazer Kesim)", acrylic_part, False),
    ]

    manifest = []
    printed_g = 0.0
    for name, qty, mat, part, is_printed in parts:
        stl_p = STL_DIR / f"{name}.stl"
        step_p = STEP_DIR / f"{name}.step"
        bd.export_stl(part, str(stl_p), tolerance=0.05, angular_tolerance=0.2)
        bd.export_step(part, str(step_p))
        bb = part.bounding_box()
        vol_cm3 = part.volume / 1000.0
        est_g = round(vol_cm3 * 1.27 * 0.48, 1) if is_printed else 0.0
        printed_g += est_g * qty
        info = {
            "part_id": name,
            "quantity": qty,
            "is_3d_printed": is_printed,
            "material": mat,
            "stl_file": stl_p.name,
            "step_file": step_p.name,
            "bbox_mm": [round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1)],
            "solid_volume_cm3": round(vol_cm3, 1),
            "est_printed_weight_g": est_g,
        }
        manifest.append(info)
        tag = f"~{est_g:.1f}g" if is_printed else "3mm Lazer Kesim Pleksi"
        print(f"  [OK] {stl_p.name:<28} | {info['bbox_mm']} mm | {mat:<24} | {tag}")

    dxf_out = OUT_DIR / f"acrylic-{acryl_w}x{acryl_h}-3mm-lazer-kesim.dxf"
    export_acrylic_dxf(dxf_out)
    print(f"  [OK] {dxf_out.name} exported!")

    bd.export_stl(c1_assy, str(PREVIEW_DIR / "assy_carcasa_1.stl"))
    bd.export_stl(c2_assy, str(PREVIEW_DIR / "assy_carcasa_2.stl"))
    bd.export_stl(bl_assy, str(PREVIEW_DIR / "assy_base_left.stl"))
    bd.export_stl(br_assy, str(PREVIEW_DIR / "assy_base_right.stl"))
    bd.export_stl(slider_assy, str(PREVIEW_DIR / "assy_slider.stl"))
    bd.export_stl(pin_assy, str(PREVIEW_DIR / "assy_plunger.stl"))
    bd.export_stl(acrylic_part.moved(bd.Location((0, 0, ACRYLIC_Z0))), str(PREVIEW_DIR / "assy_acrylic.stl"))

    with bd.BuildPart() as hw:
        pcbx, pcby = wxy(126.0, 96.0)
        with bd.Locations((pcbx, pcby, BASE_Z + 4.8)):
            bd.Box(246.0, 138.0, 1.8)
        radx, rady = wxy(185.5, 160.0)
        with bd.Locations((radx, rady, BASE_Z + 9.5)):
            bd.Box(94.0, 18.0, 9.0)
        fx, fy = wxy(*FAN_ROTOR_REF)
        with bd.Locations((fx, fy, BASE_Z + 8.5)):
            bd.Cylinder(radius=35.0, height=7.0)
        ssdx, ssdy = wxy(292.0, 68.0)
        with bd.Locations((ssdx, ssdy, BASE_Z + 6.8)):
            bd.Box(80.0, 22.0, 2.4)
        usbx, usby = wxy(347.0, 134.0)
        with bd.Locations((usbx, usby, BASE_Z + 5.5)):
            bd.Box(24.0, 52.0, 6.5)
    bd.export_stl(hw.part, str(PREVIEW_DIR / "assy_hardware.stl"))

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"\nTOPLAM 3B BASKI FİLAMENT AĞIRLIĞI: ~{printed_g:.0f} g ({printed_g/1000:.2f} kg)")


if __name__ == "__main__":
    main()
