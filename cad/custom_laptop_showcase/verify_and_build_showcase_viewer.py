#!/usr/bin/env python3
"""Verify manifold geometry, render 4 angles + 1:1 metalplaka.HEIC overlay proof,
build standalone Three.js 3D viewer, and package printable STL ZIP."""

from __future__ import annotations

import base64
import json
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
from PIL import Image
import trimesh

import generate_showcase_case as gen


ROOT = Path(__file__).resolve().parent
STL_DIR = ROOT / "stl"
STEP_DIR = ROOT / "step"
PREV_DIR = ROOT / "stl_assembled_preview"
ART_DIR = ROOT / "out"


def verify_all() -> list[dict]:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    print("=== JARVIS WALL-MOUNTED PANORAMA SHOWCASE GEOMETRY AUDIT ===")
    for item in manifest:
        sp = STL_DIR / item["stl_file"]
        stp = STEP_DIR / item["step_file"]
        assert sp.exists() and stp.exists(), f"Missing export for {item['part_id']}"
        m = trimesh.load(sp, force="mesh")
        assert m.is_watertight, f"NOT WATERTIGHT: {sp.name}"
        bodies = m.split(only_watertight=False)
        assert len(bodies) == 1, f"FLOATING/DISCONNECTED BODIES ({len(bodies)}) IN {sp.name}!"
        e = m.extents
        if item["is_3d_printed"]:
            assert min(e[0], e[1]) <= 205.0 and max(e[0], e[1]) <= 215.0, f"Bed fit exceeded (even 220x220!): {sp.name} {e}"
        print(
            f"  [PASS] {sp.name:<30} | watertight={m.is_watertight} | "
            f"{e[0]:5.1f} x {e[1]:5.1f} x {e[2]:4.1f} mm | {item['material']} | ~{item['est_printed_weight_g']}g"
        )
    assert (ROOT / "acrylic-363x181-3mm-lazer-kesim.dxf").exists(), "Missing 363x181 DXF file!"
    return manifest


def _draw(ax, mesh: trimesh.Trimesh, rgb: tuple[float, float, float], alpha: float = 1.0, offset=(0.0, 0.0, 0.0)):
    verts = mesh.vertices + np.asarray(offset, dtype=float)
    tris = verts[mesh.faces]
    normals = mesh.face_normals
    ld = np.array([0.40, -0.55, 0.73])
    ld /= np.linalg.norm(ld)
    dot = np.clip(normals @ ld, -1.0, 1.0)
    sh = np.clip(0.42 + 0.58 * np.maximum(dot, -0.25 * dot), 0.28, 1.0)
    cols = np.column_stack([
        np.clip(rgb[0] * sh, 0, 1),
        np.clip(rgb[1] * sh, 0, 1),
        np.clip(rgb[2] * sh, 0, 1),
        np.full(len(mesh.faces), alpha),
    ])
    ax.add_collection3d(Poly3DCollection(tris, facecolors=cols, edgecolors=(0.06, 0.08, 0.12, 0.08), linewidths=0.08))


def render_4_angles(out_png: Path) -> None:
    c1 = trimesh.load(PREV_DIR / "assy_carcasa_1.stl", force="mesh")
    c2 = trimesh.load(PREV_DIR / "assy_carcasa_2.stl", force="mesh")
    bl = trimesh.load(PREV_DIR / "assy_base_left.stl", force="mesh")
    br = trimesh.load(PREV_DIR / "assy_base_right.stl", force="mesh")
    ac = trimesh.load(PREV_DIR / "assy_acrylic.stl", force="mesh")
    hw = trimesh.load(PREV_DIR / "assy_hardware.stl", force="mesh")

    fig = plt.figure(figsize=(16, 11), dpi=145, facecolor="#0B0F17")
    fig.suptitle(
        "JARVIS — Duvara Asılabilir Panoramik Vitrin Kasa (36,8 × 18,6 × 3,2 cm • Mat Siyah Çerçeve + Beyaz Petek Taban)",
        color="#38BDF8",
        fontsize=13.5,
        fontweight="bold",
        y=0.97,
    )

    c_shell = (0.14, 0.16, 0.20)   # Matte Black outer frame
    c_base  = (0.94, 0.96, 0.98)   # Matte White honeycomb base
    c_hw    = (0.15, 0.54, 0.36)   # PCB & Metal Plate assembly
    c_glass = (0.78, 0.90, 0.99)   # 3mm Clear Acrylic

    configs = [
        (1, "1. Ön Duvar Tablosu Görünümü (Mat Siyah Çerçeve + Beyaz Petek Zemin + 3mm Şeffaf Pleksi)", 36, -58, False, True),
        (2, "2. Arka Duvar Askı Yüzü (Tam 20,0 cm Çift Çivi Yuvası + 8mm Nefes Boşluğu + Petek Hava Girişi)", -42, -55, False, False),
        (3, "3. Üst Bakır Radyatör Egzoz Izgarası & Sol Portlar (Sadece HDMI + USB-C)", 25, -132, False, False),
        (4, "4. Patlatılmış Üretim Görünümü (Siyah Çerçeve + Beyaz Petek Taban + Metal Plaka + Pleksi)", 30, -52, True, True),
    ]

    for idx, title, elev, azim, exploded, show_glass in configs:
        ax = fig.add_subplot(2, 2, idx, projection="3d", facecolor="#111827")
        ax.set_title(title, color="#E5E7EB", fontsize=10.2, pad=8)
        dx = 44.0 if exploded else 0.0
        dz = 34.0 if exploded else 0.0
        if elev < 0:
            # Viewing from back: draw front/interior layers first so White Honeycomb Back & Keyholes sit cleanly on top
            _draw(ax, c1, c_shell, 1.0, (-dx, 0, 0))
            _draw(ax, c2, c_shell, 1.0, (+dx, 0, 0))
            _draw(ax, hw, c_hw, 0.95, (0, 0, 0))
            _draw(ax, bl, c_base, 1.0, (-dx * 0.35, 0, -dz))
            _draw(ax, br, c_base, 1.0, (+dx * 0.35, 0, -dz))
        else:
            _draw(ax, bl, c_base, 1.0, (-dx * 0.35, 0, -dz))
            _draw(ax, br, c_base, 1.0, (+dx * 0.35, 0, -dz))
            _draw(ax, hw, c_hw, 0.95, (0, 0, 0))
            _draw(ax, c1, c_shell, 1.0, (-dx, 0, 0))
            _draw(ax, c2, c_shell, 1.0, (+dx, 0, 0))
            if show_glass:
                _draw(ax, ac, c_glass, 0.20, (0, 0, dz * 1.15))
        lim = 230 if exploded else 192
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim * 0.58, lim * 0.58)
        ax.set_zlim(-50, 80)
        ax.set_box_aspect((1.0, 0.58, 0.36))
        ax.view_init(elev=elev, azim=azim)
        ax.set_axis_off()

    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"  [PASS] 4-angle verification render saved: {out_png}")


def render_metalplaka_fit_proof(out_png: Path) -> None:
    """Overlay exact CAD walls, port cutouts, exhaust grille, and hidden bosses onto metalplaka.jpg (10.30 px/mm)."""
    photo_p = ART_DIR / "scratch" / "photos_jpg" / "metalplaka.jpg"
    im = Image.open(photo_p)
    px_per_mm = 10.300
    x0_px = 154.0   # xref = 0.0 (Left Inner Wall)
    y0_py = 2645.0  # yref = 0.0 (Bottom Inner Wall)

    def to_px(xref: float, yref: float) -> tuple[float, float]:
        return (x0_px + xref * px_per_mm, y0_py - yref * px_per_mm)

    fig, ax = plt.subplots(figsize=(16, 11.5), dpi=145, facecolor="#0B0F17")
    ax.imshow(im)

    # Outer & Inner Black Frame Rectangles
    ox0, oy_top = to_px(-gen.WALL_T, gen.INNER_H + gen.WALL_T)
    ow_px = gen.OUTER_W * px_per_mm
    oh_px = gen.OUTER_H * px_per_mm
    ix0, iy_top = to_px(0.0, gen.INNER_H)
    iw_px = gen.INNER_W * px_per_mm
    ih_px = gen.INNER_H * px_per_mm

    ax.add_patch(FancyBboxPatch((ox0, oy_top), ow_px, oh_px, boxstyle=f"round,pad=0,rounding_size={14*px_per_mm}",
                                fill=False, edgecolor="#38BDF8", lw=2.8, label="Dış Mat Siyah Çerçeve (368×186 mm)"))
    ax.add_patch(FancyBboxPatch((ix0, iy_top), iw_px, ih_px, boxstyle=f"round,pad=0,rounding_size={9*px_per_mm}",
                                fill=False, edgecolor="#FDE047", lw=2.0, linestyle="--", label="İç Boşluk Sınırı (358×176 mm)"))

    # Port Cutouts Highlighted in Bright Neon Green / Cyan
    port_boxes = [
        (-gen.WALL_T, gen.PORT_COORDS["hdmi_left_y"] - 9.75, gen.WALL_T, 19.5, "HDMI Penceresi"),
        (-gen.WALL_T, gen.PORT_COORDS["usbc_left_y"] - 6.8, gen.WALL_T, 13.6, "USB-C Penceresi"),
        (gen.PORT_COORDS["exhaust_x0"], gen.INNER_H, gen.PORT_COORDS["exhaust_x1"] - gen.PORT_COORDS["exhaust_x0"], gen.WALL_T, "Üst Sıcak Hava Egzoz Izgarası (95 mm)"),
        (gen.INNER_W, gen.PORT_COORDS["dc_right_y"] - 5.8, gen.WALL_T, 11.6, "DC Şarj Girişi"),
        (gen.INNER_W, gen.PORT_COORDS["usba1_right_y"] - 7.8, gen.WALL_T, 15.6, "USB-A 1"),
        (gen.INNER_W, gen.PORT_COORDS["usba2_right_y"] - 7.8, gen.WALL_T, 15.6, "USB-A 2"),
    ]
    for rx, ry, rw, rh, lbl in port_boxes:
        px_l, py_t = to_px(rx, ry + rh)
        ax.add_patch(Rectangle((px_l, py_t), rw * px_per_mm, rh * px_per_mm, facecolor="#10B981", alpha=0.65, edgecolor="#ECFDF5", lw=1.6))
        cx_p, cy_p = to_px(rx + rw / 2, ry + rh / 2)
        ax.text(cx_p, cy_p - 45, lbl, color="#6EE7B7", fontsize=8.5, fontweight="bold", ha="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="#064E3B", ec="#10B981", alpha=0.9))

    # Fan Turbine Open Intake Circle & Power Button Plunger
    fcx, fcy = to_px(*gen.FAN_ROTOR_REF)
    ax.add_patch(Circle((fcx, fcy), (gen.FAN_OPEN_DIA / 2) * px_per_mm, fill=False, edgecolor="#34D399", lw=2.0, linestyle=":"))

    pwx, pwy = to_px(*gen.PWR_BTN_REF)
    ax.add_patch(Circle((pwx, pwy), 5.8 * px_per_mm, facecolor="#EC4899", alpha=0.45, edgecolor="#FBCFE8", lw=1.8))
    ax.text(pwx - 30, pwy, "Arka Güç Tuşu Pimi", color="#FBCFE8", fontsize=8, fontweight="bold", ha="right", va="center",
            bbox=dict(boxstyle="round,pad=0.2", fc="#831843", ec="#EC4899", alpha=0.9))

    # 6 Hidden Rear Bosses (Verify 0% overlap with metal plate!)
    for i, (bx, by) in enumerate(gen.LOCK_BOSSES_REF, 1):
        bpx, bpy = to_px(bx, by)
        ax.add_patch(Rectangle((bpx - 7 * px_per_mm, bpy - 5.5 * px_per_mm), 14 * px_per_mm, 11 * px_per_mm,
                               facecolor="#F59E0B", alpha=0.55, edgecolor="#FEF3C7", lw=1.4))
        ax.text(bpx, bpy, f"M3-{i}", color="#FFFBEB", fontsize=7, fontweight="bold", ha="center", va="center")

    # 2x Wall Keyhole Hangers (20.0 cm exact center-to-center)
    for tag, wxref in [("Sol Çivi Askısı (-10cm)", gen.INNER_W / 2 - 100.0), ("Sağ Çivi Askısı (+10cm)", gen.INNER_W / 2 + 100.0)]:
        kpx, kpy = to_px(wxref, gen.WALL_NAIL_Y_REF)
        ax.add_patch(Circle((kpx, kpy), 7.5 * px_per_mm, fill=False, edgecolor="#F43F5E", lw=2.2))
        ax.text(kpx, kpy + 105, tag, color="#FDA4AF", fontsize=8, fontweight="bold", ha="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="#881337", ec="#F43F5E", alpha=0.88))

    ax.set_xlim(30, 4010)
    ax.set_ylim(2820, 520)
    ax.axis("off")
    ax.set_title(
        "1:1 ÇELİK CETVEL HİZA KANITI (metalplaka.HEIC Üzerinde Birebir CAD Çerçeve, Portlar, Üst Egzoz ve Gizli Vida Yuvaları)",
        color="#F8FAFC", fontsize=12.5, fontweight="bold", pad=10
    )
    fig.tight_layout()
    fig.savefig(out_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"  [PASS] 1:1 Steel-Ruler Overlay Fit Proof saved: {out_png}")


def build_html_viewer(manifest: list[dict]) -> None:
    def b64(name: str) -> str:
        m = trimesh.load(PREV_DIR / name, force="mesh")
        return base64.b64encode(m.export(file_type="stl")).decode("ascii")

    bundles = {
        "c1": b64("assy_carcasa_1.stl"),
        "c2": b64("assy_carcasa_2.stl"),
        "bl": b64("assy_base_left.stl"),
        "br": b64("assy_base_right.stl"),
        "ac": b64("assy_acrylic.stl"),
        "hw": b64("assy_hardware.stl"),
    }
    total_g = sum(m["est_printed_weight_g"] * m["quantity"] for m in manifest if m["is_3d_printed"])
    rows = "".join(
        f"<tr><td><code>{m['stl_file']}</code></td>"
        f"<td>{m['material'].split(' ')[0]} {m['material'].split(' ')[1]}</td>"
        f"<td>{m['bbox_mm'][0]}×{m['bbox_mm'][1]}×{m['bbox_mm'][2]}</td>"
        f"<td>{'~' + str(int(round(m['est_printed_weight_g']))) + 'g' if m['is_3d_printed'] else 'Pleksi'}</td></tr>"
        for m in manifest
    )

    html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<title>JARVIS — Duvar Tablosu Vitrin Kasa (36,8×18,6×3,2 cm) 3B İnceleyici</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #090d14; color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; overflow: hidden; }}
  #wrap {{ position: fixed; inset: 0; }}
  .panel {{
    position: fixed; top: 18px; left: 18px; width: 385px; max-height: calc(100vh - 36px); overflow-y: auto;
    background: rgba(15, 23, 42, 0.92); border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 12px;
    padding: 16px; backdrop-filter: blur(10px);
  }}
  h1 {{ font-size: 15px; color: #38bdf8; margin-bottom: 4px; }}
  .sub {{ font-size: 12px; color: #cbd5e1; margin-bottom: 14px; line-height: 1.4; }}
  .ctrl {{ margin-bottom: 12px; }}
  .ctrl label {{ display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 5px; }}
  input[type=range] {{ width: 100%; accent-color: #38bdf8; cursor: pointer; }}
  .btns {{ display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-bottom: 10px; }}
  button {{
    background: #1e293b; color: #e2e8f0; border: 1px solid rgba(56, 189, 248, 0.35);
    padding: 7px 9px; border-radius: 7px; font-size: 11.5px; cursor: pointer; font-weight: 600;
  }}
  button:hover, button.active {{ background: #0369a1; border-color: #38bdf8; color: #fff; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 10.8px; }}
  th, td {{ text-align: left; padding: 4px 3px; border-bottom: 1px solid rgba(148,163,184,0.15); }}
  th {{ color: #38bdf8; }}
</style>
<script type="importmap">
{{
  "imports": {{
    "three": "https://unpkg.com/three@0.165.0/build/three.module.js",
    "three/addons/": "https://unpkg.com/three@0.165.0/examples/jsm/"
  }}
}}
</script>
</head>
<body>
<div id="wrap"></div>
<div class="panel">
  <h1>JARVIS DUVAR VİTRİN KASA (36,8 × 18,6 cm)</h1>
  <div class="sub">Mat Siyah Çerçeve + Mat Beyaz Petekli Taban + 20cm Çift Çivi Askısı • Toplam Baskı: <b>~{total_g:.0f}g PETG</b> (Sıfır Destek!)</div>
  <div class="ctrl">
    <label><span>Patlatılmış Görünüm (Katmanları Ayır)</span><span id="ev">0 mm</span></label>
    <input id="exp" type="range" min="0" max="90" value="0" />
  </div>
  <div class="btns">
    <button id="b-glass" class="active">3mm Pleksi Cam: Açık</button>
    <button id="b-hw" class="active">Metal Plaka &amp; Anakart</button>
    <button id="b-led">LED: Buz Mavisi</button>
    <button id="b-wall">Duvarda Asılı Görünüm</button>
  </div>
  <table>
    <thead><tr><th>Dosya</th><th>Renk</th><th>Boyut (mm)</th><th>Gram</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</div>
<script type="module">
import * as THREE from 'three';
import {{ OrbitControls }} from 'three/addons/controls/OrbitControls.js';
import {{ STLLoader }} from 'three/addons/loaders/STLLoader.js';

const B = {json.dumps(bundles)};
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x090d14);
const camera = new THREE.PerspectiveCamera(42, innerWidth/innerHeight, 1, 3000);
camera.position.set(0, -310, 310);
camera.up.set(0, 0, 1);

const renderer = new THREE.WebGLRenderer({{ antialias: true }});
renderer.setSize(innerWidth, innerHeight);
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
document.getElementById('wrap').appendChild(renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight(0xe2e8f0, 0.95));
const dl = new THREE.DirectionalLight(0xffffff, 1.35);
dl.position.set(200, -300, 420);
scene.add(dl);

const ledColors = [
  ['Buz Mavisi', 0x38bdf8],
  ['Borg Yeşili', 0x10b981],
  ['Sıcak Günışığı', 0xfbbf24],
  ['Kapalı', 0x000000],
];
let ledIdx = 0;
const pLight1 = new THREE.PointLight(0x38bdf8, 2.8, 340); pLight1.position.set(-110, 30, 22);
const pLight2 = new THREE.PointLight(0x38bdf8, 2.8, 340); pLight2.position.set(110, -30, 22);
scene.add(pLight1, pLight2);

const loader = new STLLoader();
function load(b64, mat) {{
  const bin = atob(b64), u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const g = loader.parse(u8.buffer); g.computeVertexNormals();
  return new THREE.Mesh(g, mat);
}}

const grp = new THREE.Group();
scene.add(grp);
const mShell = new THREE.MeshStandardMaterial({{ color: 0x141820, roughness: 0.55, metalness: 0.18 }});
const mBase  = new THREE.MeshStandardMaterial({{ color: 0xf8fafc, roughness: 0.45, metalness: 0.05 }});
const mHw    = new THREE.MeshStandardMaterial({{ color: 0x0f766e, roughness: 0.38, metalness: 0.40 }});
const mGlass = new THREE.MeshPhysicalMaterial({{ color: 0xe0f2fe, transparent: true, opacity: 0.22, roughness: 0.06, transmission: 0.65 }});

const c1 = load(B.c1, mShell), c2 = load(B.c2, mShell);
const bl = load(B.bl, mBase),  br = load(B.br, mBase);
const hw = load(B.hw, mHw),    ac = load(B.ac, mGlass);
grp.add(c1, c2, bl, br, hw, ac, pLight1, pLight2);

const exp = document.getElementById('exp'), ev = document.getElementById('ev');
exp.oninput = () => {{
  const d = parseFloat(exp.value);
  ev.textContent = d + ' mm';
  c1.position.set(-d, 0, 0);
  c2.position.set(d, 0, 0);
  bl.position.set(-d*0.35, 0, -d*0.65);
  br.position.set(d*0.35, 0, -d*0.65);
  ac.position.set(0, 0, d*0.85);
}};

document.getElementById('b-glass').onclick = (e) => {{
  ac.visible = !ac.visible;
  e.target.classList.toggle('active', ac.visible);
  e.target.textContent = ac.visible ? '3mm Pleksi Cam: Açık' : '3mm Pleksi Cam: Gizli';
}};
document.getElementById('b-hw').onclick = (e) => {{
  hw.visible = !hw.visible;
  e.target.classList.toggle('active', hw.visible);
}};
document.getElementById('b-led').onclick = (e) => {{
  ledIdx = (ledIdx + 1) % ledColors.length;
  const [name, hex] = ledColors[ledIdx];
  e.target.textContent = 'LED: ' + name;
  pLight1.color.setHex(hex); pLight2.color.setHex(hex);
  const inten = hex === 0 ? 0 : 2.8;
  pLight1.intensity = inten; pLight2.intensity = inten;
}};
let wallMode = false;
document.getElementById('b-wall').onclick = (e) => {{
  wallMode = !wallMode;
  e.target.classList.toggle('active', wallMode);
  grp.rotation.x = wallMode ? Math.PI / 2 : 0;
  camera.position.set(wallMode ? 180 : 0, -370, wallMode ? 60 : 310);
}};

addEventListener('resize', () => {{
  camera.aspect = innerWidth/innerHeight; camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
}});
(function loop() {{ requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); }})();
</script>
</body>
</html>
"""
    out = ROOT / "preview_showcase_case.html"
    out.write_text(html, encoding="utf-8")
    print(f"  [PASS] Interactive 3D Showcase viewer saved: {out} ({out.stat().st_size / 1024:.0f} KB)")


def package_zip(manifest: list[dict]) -> Path:
    for old_z in ROOT.glob("*.zip"):
        old_z.unlink()
    zip_path = ROOT / "JARVIS_Duvar_Vitrin_Kasa_STL.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in manifest:
            if item["is_3d_printed"]:
                sp = STL_DIR / item["stl_file"]
                zf.write(sp, arcname=sp.name)
    print(f"  [PASS] Printable STL ZIP archive created: {zip_path.name} ({zip_path.stat().st_size / 1024:.0f} KB)")
    return zip_path


if __name__ == "__main__":
    mf = verify_all()
    render_4_angles(ART_DIR / "showcase_case_4_angles.png")
    render_metalplaka_fit_proof(ART_DIR / "cad_fit_proof_overlay.png")
    build_html_viewer(mf)
    package_zip(mf)
