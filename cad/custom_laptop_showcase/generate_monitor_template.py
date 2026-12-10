#!/usr/bin/env python3
"""Generate:
1) Monitor_Ustu_Tek_Parca_Sablon.pdf — Single landscape sheet (400 x 275 mm) for Samsung monitor fit check.
2) Monitor_Ustu_Hassas_Kalibrasyon.html — Interactive browser lightbox w/ 0.1mm fine-zoom slider & screen lock.
"""

from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
import trimesh

import generate_showcase_case as gen


ROOT = Path(__file__).resolve().parent
PREV_DIR = ROOT / "stl_assembled_preview"


def extract_2d_polylines() -> dict:
    sl = trimesh.load(PREV_DIR / "assy_stand_left.stl", force="mesh")
    sr = trimesh.load(PREV_DIR / "assy_stand_right.stl", force="mesh")
    c1 = trimesh.load(PREV_DIR / "assy_carcasa_1.stl", force="mesh")
    c2 = trimesh.load(PREV_DIR / "assy_carcasa_2.stl", force="mesh")

    def slice_polys(meshes, z_val):
        polys = []
        for m in meshes:
            sec = m.section(plane_origin=[0, 0, z_val], plane_normal=[0, 0, 1])
            if sec is not None:
                for ent in sec.entities:
                    pts = sec.vertices[ent.points]
                    polys.append([[round(float(p[0]), 2), round(float(p[1]), 2)] for p in pts])
        return polys

    holes = []
    groups = [
        (gen.MB_HOLES_ORTHO, "M", "#DC2626", "Anakart/SSD"),
        (gen.FAN_HOLES_ORTHO, "FAN", "#059669", "Fan"),
        (gen.USB_HOLES_ORTHO, "USB", "#7C3AED", "USB+Güç"),
        (gen.JAKSD_HOLES_ORTHO, "JAK", "#D97706", "Jak+SD"),
        (gen.BAT_HOLES_ORTHO, "BAT", "#0284C7", "Batarya"),
    ]
    for pts_list, prefix, col, grp_name in groups:
        for idx, (xo, yo) in enumerate(pts_list, 1):
            wx, wy = gen.wxy(xo, yo)
            holes.append({
                "x": round(wx, 2),
                "y": round(wy, 2),
                "label": f"{prefix}{idx}" if not (prefix == "M" and idx == 7) else "M7-SSD",
                "color": col,
                "group": grp_name,
            })

    return {
        "shell_ports": slice_polys([c1, c2], 14.0),
        "stand_web": slice_polys([sl, sr], 1.5),
        "stand_pads": slice_polys([sl, sr], 6.0),
        "holes": holes,
    }


def make_single_landscape_pdf(data: dict, out_pdf: Path) -> None:
    # Single Landscape Page: 410.0 mm wide x 285.0 mm tall (fits 364x242mm case + 20cm X & 10cm Y rulers cleanly!)
    w_mm, h_mm = 410.0, 285.0
    fig = plt.figure(figsize=(w_mm / 25.4, h_mm / 25.4), facecolor="white")
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0], facecolor="white")
    ax.set_xlim(-205.0, +205.0)
    ax.set_ylim(-147.0, +138.0)
    ax.set_aspect("equal")
    ax.axis("off")

    # 10mm light grid
    for gx in range(-200, 210, 10):
        ax.axvline(gx, color="#F1F5F9", lw=0.5)
    for gy in range(-140, 140, 10):
        ax.axhline(gy, color="#F1F5F9", lw=0.5)

    # Draw Stand Web (subtle gray), Stand Standoff Pads (blue), and Outer Shell + Port Cutouts (bold black)
    for poly in data["stand_web"]:
        xs, ys = zip(*poly)
        ax.plot(xs, ys, color="#94A3B8", lw=0.7)
    for poly in data["stand_pads"]:
        xs, ys = zip(*poly)
        ax.plot(xs, ys, color="#2563EB", lw=1.3)
    for poly in data["shell_ports"]:
        xs, ys = zip(*poly)
        ax.plot(xs, ys, color="#0F172A", lw=2.0)

    # Draw bright target rings & crosshairs on every screw hole (glows brightly through PCB holes on monitor!)
    for h in data["holes"]:
        ax.add_patch(Circle((h["x"], h["y"]), 4.5, facecolor="#FEF08A", edgecolor=h["color"], lw=1.6, zorder=5))
        ax.add_patch(Circle((h["x"], h["y"]), 1.2, facecolor=h["color"], edgecolor="none", zorder=6))
        ax.plot([h["x"] - 6, h["x"] + 6], [h["y"], h["y"]], color=h["color"], lw=1.1, zorder=6)
        ax.plot([h["x"], h["x"]], [h["y"] - 6, h["y"] + 6], color=h["color"], lw=1.1, zorder=6)
        ax.text(h["x"] + 5.2, h["y"] + 2.5, h["label"], color=h["color"], fontsize=8.5, fontweight="bold", zorder=7)

    # Port callouts around edges
    ports = [
        (-184, gen.wxy(0, gen.PORT_SPECS["hdmi_left_y"])[1], "HDMI", "right"),
        (-184, gen.wxy(0, gen.PORT_SPECS["usbc_left_y"])[1], "USB-C", "right"),
        (-184, gen.wxy(0, gen.PORT_SPECS["audio_left_y"])[1], "3.5mm JAK", "right"),
        (-184, gen.wxy(0, gen.PORT_SPECS["sd_left_y"])[1], "SD KART", "right"),
        (+184, gen.wxy(354, gen.PORT_SPECS["dc_right_y"])[1], "DC ŞARJ", "left"),
        (+184, gen.wxy(354, gen.PORT_SPECS["usba1_right_y"])[1], "USB-A 1", "left"),
        (+184, gen.wxy(354, gen.PORT_SPECS["usba2_right_y"])[1], "USB-A 2 + GÜÇ", "left"),
        (13, +124.5, "BAKIR SOĞUTUCU EGZOZ IZGARASI", "center"),
    ]
    for px, py, ptxt, pha in ports:
        ax.text(px, py, ptxt, color="#0F172A", fontsize=8.5, fontweight="bold", ha=pha, va="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="#E0F2FE", ec="#0284C7", lw=1.0))

    # --- HORIZONTAL 20.0 cm (200 mm) CALIBRATION RULER AT BOTTOM ---
    rx0, ry0 = -100.0, -133.0
    ax.plot([rx0, rx0 + 200.0], [ry0, ry0], color="#DC2626", lw=2.6)
    for cm in range(0, 21):
        x_tick = rx0 + cm * 10.0
        th = 4.5 if cm % 5 == 0 else 2.5
        ax.plot([x_tick, x_tick], [ry0 - th, ry0 + th], color="#DC2626", lw=1.6 if cm % 5 == 0 else 1.0)
        ax.text(x_tick, ry0 - 7.5, f"{10 + cm}cm\n({cm}cm)", fontsize=6.5, ha="center", va="top", color="#991B1B", fontweight="bold")
    ax.text(
        0.0,
        ry0 + 6.5,
        "YATAY KALİBRASYON CETVELİ: Şerit metrenizin 10 cm çizgisini sol uca koyduğunuzda sağ uç TAM 30,0 cm (net 20,0 cm = 200 mm) olana kadar Zoom yapın!",
        fontsize=8.5,
        fontweight="bold",
        ha="center",
        color="#DC2626",
    )

    # --- VERTICAL 10.0 cm (100 mm) CHECK RULER ON LEFT ---
    vx0, vy0 = -197.0, -50.0
    ax.plot([vx0, vx0], [vy0, vy0 + 100.0], color="#059669", lw=2.2)
    for cm in range(0, 11):
        y_tick = vy0 + cm * 10.0
        th = 3.5 if cm % 5 == 0 else 2.0
        ax.plot([vx0 - th, vx0 + th], [y_tick, y_tick], color="#059669", lw=1.4)
    ax.text(vx0 - 5.5, vy0 + 50.0, "DİKEY KONTROL: TAM 10,0 cm", rotation=90, va="center", ha="center",
            fontsize=7.5, fontweight="bold", color="#059669")

    ax.text(
        0.0,
        +131.5,
        "JARVIS MONİTÖR ÜSTÜ 1:1 PROVA ŞABLONU (36,4 × 24,2 cm) — DİKKAT: Parçaları koymadan önce monitör camına ince şeffaf poşet / yağlı kağıt serin!",
        fontsize=9.2,
        fontweight="bold",
        ha="center",
        color="#0F172A",
    )

    fig.savefig(out_pdf)
    plt.close(fig)
    print(f"  [PASS] Single-page landscape PDF created: {out_pdf}")


def make_interactive_html_calibrator(data: dict, out_html: Path) -> None:
    def paths_svg(polys, stroke, sw, op=1.0):
        out = []
        for pts in polys:
            d = "M " + " L ".join(f"{x:.2f} {-y:.2f}" for x, y in pts)
            out.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{sw}" opacity="{op}"/>')
        return "\n".join(out)

    holes_svg = []
    for h in data["holes"]:
        x, y = h["x"], -h["y"]
        c = h["color"]
        holes_svg.append(
            f'<g>'
            f'<circle cx="{x}" cy="{y}" r="4.8" fill="#FEF08A" stroke="{c}" stroke-width="1.2"/>'
            f'<circle cx="{x}" cy="{y}" r="1.3" fill="{c}"/>'
            f'<line x1="{x-6.5}" y1="{y}" x2="{x+6.5}" y2="{y}" stroke="{c}" stroke-width="0.9"/>'
            f'<line x1="{x}" y1="{y-6.5}" x2="{x}" y2="{y+6.5}" stroke="{c}" stroke-width="0.9"/>'
            f'<text x="{x+5.5}" y="{y-2.5}" fill="{c}" font-size="5.2" font-weight="bold" font-family="sans-serif">{h["label"]}</text>'
            f'</g>'
        )

    ruler_ticks = []
    for cm in range(0, 21):
        xt = -100 + cm * 10
        th = 4.5 if cm % 5 == 0 else 2.5
        ruler_ticks.append(f'<line x1="{xt}" y1="{131 - th}" x2="{xt}" y2="{131 + th}" stroke="#DC2626" stroke-width="{1.4 if cm%5==0 else 0.8}"/>')
        ruler_ticks.append(f'<text x="{xt}" y="139.5" text-anchor="middle" fill="#991B1B" font-size="3.6" font-weight="bold" font-family="sans-serif">{10+cm}</text>')

    svg_inner = "\n".join([
        paths_svg(data["stand_web"], "#94A3B8", 0.55),
        paths_svg(data["stand_pads"], "#2563EB", 1.1),
        paths_svg(data["shell_ports"], "#0F172A", 1.8),
        "\n".join(holes_svg),
        '<line x1="-100" y1="131" x2="100" y2="131" stroke="#DC2626" stroke-width="2.0"/>',
        "\n".join(ruler_ticks),
        '<text x="0" y="125.5" text-anchor="middle" fill="#DC2626" font-size="4.4" font-weight="bold" font-family="sans-serif">ŞERİT METRENİZİN 10 cm ÇİZGİSİNİ SOLA KOYUN — SAĞ UÇ TAM 30,0 cm (NET 20,0 cm) OLANA KADAR ÜSTTEKİ SÜRGÜYÜ AYARLAYIN!</text>',
    ])

    html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8"/>
<title>JARVIS — Samsung Monitör Üstü 0.1mm Hassas Kalibrasyon Masası</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; user-select: none; }}
  body {{ background: #ffffff; color: #0f172a; font-family: -apple-system, BlinkMacSystemFont, sans-serif; overflow: hidden; display: flex; align-items: center; justify-content: center; width: 100vw; height: 100vh; }}
  #bar {{
    position: fixed; top: 10px; left: 50%; transform: translateX(-50%); z-index: 20;
    background: rgba(15, 23, 42, 0.94); color: #f8fafc; padding: 8px 16px; border-radius: 10px;
    display: flex; align-items: center; gap: 10px; font-size: 13px; box-shadow: 0 4px 20px rgba(0,0,0,0.25);
  }}
  #bar input[type=range] {{ width: 220px; accent-color: #ef4444; cursor: pointer; }}
  button {{
    background: #1e293b; color: #fff; border: 1px solid #475569; border-radius: 6px;
    padding: 5px 10px; cursor: pointer; font-size: 12.5px; font-weight: 600;
  }}
  button:hover {{ background: #334155; }}
  button.locked {{ background: #dc2626; border-color: #f87171; }}
  #warn {{
    position: fixed; bottom: 8px; left: 50%; transform: translateX(-50%); z-index: 20;
    background: #fef2f2; color: #991b1b; border: 1px solid #fca5a5; border-radius: 8px;
    padding: 5px 14px; font-size: 12px; font-weight: 600;
  }}
  svg {{ transform-origin: center center; display: block; }}
</style>
</head>
<body>
<div id="bar">
  <span>Kalibrasyon Ölçeği:</span>
  <button id="minus">-0.5%</button>
  <input id="scale" type="range" min="50" max="160" step="0.1" value="100.0"/>
  <button id="plus">+0.5%</button>
  <strong id="val" style="min-width:54px;text-align:center;color:#fde047;">100.0%</strong>
  <button id="fs">Tam Ekran (F11)</button>
  <button id="lock">Ekranı Kilitle: Açık Değil</button>
</div>
<div id="warn">⚠ Monitör ekranını çizmemek için parçaları koymadan önce ekranın üstüne şeffaf dosya poşeti, streç film veya yağlı kağıt serin!</div>

<svg id="board" style="width:400mm; height:286mm;" viewBox="-200 -138 400 286" xmlns="http://www.w3.org/2000/svg">
  {svg_inner}
</svg>

<script>
const svg = document.getElementById('board');
const slider = document.getElementById('scale');
const valEl = document.getElementById('val');
const lockBtn = document.getElementById('lock');
let locked = false;

function apply(v) {{
  const s = Math.max(40, Math.min(200, parseFloat(v)));
  slider.value = s.toFixed(1);
  valEl.textContent = s.toFixed(1) + '%';
  svg.style.transform = `scale(${{s / 100}})`;
}}
slider.oninput = () => {{ if (!locked) apply(slider.value); }};
document.getElementById('minus').onclick = () => {{ if (!locked) apply(parseFloat(slider.value) - 0.5); }};
document.getElementById('plus').onclick  = () => {{ if (!locked) apply(parseFloat(slider.value) + 0.5); }};
document.getElementById('fs').onclick = () => {{
  if (!document.fullscreenElement) document.documentElement.requestFullscreen();
  else document.exitFullscreen();
}};
lockBtn.onclick = () => {{
  locked = !locked;
  slider.disabled = locked;
  lockBtn.classList.toggle('locked', locked);
  lockBtn.textContent = locked ? '🔒 KİLİTLENDİ (Parçaları Koyabilirsin)' : 'Ekranı Kilitle: Açık Değil';
}};
window.addEventListener('wheel', (e) => {{ if (e.ctrlKey) e.preventDefault(); }}, {{ passive: false }});
</script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")
    print(f"  [PASS] Interactive HTML monitor calibrator created: {out_html}")


if __name__ == "__main__":
    data = extract_2d_polylines()
    make_single_landscape_pdf(data, ROOT / "Monitor_Ustu_Tek_Parca_Sablon.pdf")
    make_interactive_html_calibrator(data, ROOT / "Monitor_Ustu_Hassas_Kalibrasyon.html")
