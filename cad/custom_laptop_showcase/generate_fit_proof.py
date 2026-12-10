#!/usr/bin/env python3
"""Generate:
1) Visual X-Ray CAD-over-Photo Fit Proof (cad_fit_proof_overlay.png) overlaying ACTUAL STL geometry onto orthorectified PC_ARKA.HEIC!
2) True 1:1 Scale Printable 2-Page A4 Paper Fit-Check Template PDF (1_1_Birebir_Kagit_Prova_Sablonu.pdf) so user can test physical parts on paper for 0 TL!
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, Rectangle, FancyBboxPatch
import trimesh

import generate_showcase_case as gen


ROOT = Path(__file__).resolve().parent
PREV_DIR = ROOT / "stl_assembled_preview"
SCRATCH = ROOT / "scratch"
BRAIN = ROOT / "out"


def get_ortho_image() -> np.ndarray:
    im = Image.open(SCRATCH / "photos_jpg/new_PC_ARKA.jpg").convert("RGB")
    arr = np.array(im)
    W_mm, H_mm = gen.INNER_W, gen.INNER_H
    src = [(96, 102), (2072, 130), (2156, 1538), (38, 1502)]
    dst = [(0, 0), (W_mm, 0), (W_mm, H_mm), (0, H_mm)]
    A = []
    for (u, v), (x, y) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    _, _, Vt = np.linalg.svd(np.asarray(A, dtype=float))
    H = Vt[-1].reshape(3, 3) / Vt[-1, -1]

    res = 4.0
    out_w, out_h = int(W_mm * res), int(H_mm * res)
    yy, xx = np.mgrid[0:out_h, 0:out_w]
    xm, ym = xx / res, yy / res
    den = H[2, 0] * xm + H[2, 1] * ym + H[2, 2]
    up = (H[0, 0] * xm + H[0, 1] * ym + H[0, 2]) / den
    vp = (H[1, 0] * xm + H[1, 1] * ym + H[1, 2]) / den
    rect = np.zeros((out_h, out_w, 3), dtype=np.uint8)
    for c in range(3):
        rect[:, :, c] = ndimage.map_coordinates(arr[:, :, c], [vp, up], order=1, mode="constant", cval=0)
    return rect


def build_photo_overlay_proof(out_png: Path) -> None:
    rect = get_ortho_image()
    sl = trimesh.load(PREV_DIR / "assy_stand_left.stl", force="mesh")
    sr = trimesh.load(PREV_DIR / "assy_stand_right.stl", force="mesh")
    c1 = trimesh.load(PREV_DIR / "assy_carcasa_1.stl", force="mesh")
    c2 = trimesh.load(PREV_DIR / "assy_carcasa_2.stl", force="mesh")

    fig, ax = plt.subplots(figsize=(18, 12.2), dpi=160, facecolor="#090D16")
    # Map image extent directly into Centered CAD World Coordinates [-177..+177] x [-116..+116]!
    ax.imshow(
        rect,
        extent=[-gen.INNER_W / 2, gen.INNER_W / 2, -gen.INNER_H / 2, gen.INNER_H / 2],
        origin="upper",
        alpha=0.88,
    )

    # Slice actual generated STL shell at Z = 14.0 mm (port level!) to prove real port cutouts line up!
    for shell_mesh, col in ((c1, "#38BDF8"), (c2, "#38BDF8")):
        sec = shell_mesh.section(plane_origin=[0, 0, 14.0], plane_normal=[0, 0, 1])
        if sec is not None:
            for ent in sec.entities:
                pts = sec.vertices[ent.points]
                ax.plot(pts[:, 0], pts[:, 1], color=col, lw=2.2, alpha=0.95)

    # Slice actual generated Stand STL at Z = 6.0 mm (standoff & exhaust duct level!)
    for st_mesh in (sl, sr):
        sec = st_mesh.section(plane_origin=[0, 0, 6.0], plane_normal=[0, 0, 1])
        if sec is not None:
            for ent in sec.entities:
                pts = sec.vertices[ent.points]
                ax.plot(pts[:, 0], pts[:, 1], color="#FACC15", lw=1.6, alpha=0.95)

    # Annotate all 7 Motherboard + SSD Holes & Port Names
    for idx, (xo, yo) in enumerate(gen.MB_HOLES_ORTHO, 1):
        wx, wy = gen.wxy(xo, yo)
        ax.add_patch(Circle((wx, wy), 5.2, fill=False, edgecolor="#EF4444", lw=2.0))
        ax.plot(wx, wy, "+", color="#EF4444", ms=9, mew=2.0)
        label = f"M{idx}" if idx < 7 else "M7 (SSD)"
        ax.text(wx + 6, wy + 3, label, color="#FEF08A", fontsize=8.5, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", fc="#111827", ec="#EF4444", alpha=0.85))

    port_labels = [
        (-182, gen.wxy(0, gen.PORT_SPECS["hdmi_left_y"])[1], "HDMI Penceresi", "right"),
        (-182, gen.wxy(0, gen.PORT_SPECS["usbc_left_y"])[1], "USB-C Penceresi", "right"),
        (-182, gen.wxy(0, gen.PORT_SPECS["audio_left_y"])[1], "3.5mm Jak", "right"),
        (-182, gen.wxy(0, gen.PORT_SPECS["sd_left_y"])[1], "SD Kart Yuvası", "right"),
        (+182, gen.wxy(354, gen.PORT_SPECS["dc_right_y"])[1], "DC Şarj Girişi", "left"),
        (+182, gen.wxy(354, gen.PORT_SPECS["usba1_right_y"])[1], "USB-A #1", "left"),
        (+182, gen.wxy(354, gen.PORT_SPECS["usba2_right_y"])[1], "USB-A #2 + Güç Butonu", "left"),
        (12, 123, "Bakır Radyatör Sıcak Hava Egzoz Kanalları", "center"),
    ]
    for lx, ly, txt, ha in port_labels:
        ax.text(lx, ly, txt, color="#38BDF8", fontsize=9, fontweight="bold", ha=ha, va="center",
                bbox=dict(boxstyle="round,pad=0.25", fc="#0F172A", ec="#38BDF8", alpha=0.9))

    ax.set_xlim(-225, 225)
    ax.set_ylim(-132, 134)
    ax.set_aspect("equal")
    ax.set_title(
        "1:1 GÖRSEL ÇAKIŞTIRMA KANITI — Gerçek PC_ARKA Fotoğrafı Üzerinde Üretilen STL Port Kesitleri (Mavi) ve Vida Kuleleri (Sarı/Kırmızı)",
        color="#FDE047",
        fontsize=12,
        fontweight="bold",
        pad=12,
    )
    ax.tick_params(colors="#94A3B8")
    ax.set_xlabel("X (mm — Merkezden)", color="#CBD5E1")
    ax.set_ylabel("Y (mm — Merkezden)", color="#CBD5E1")
    fig.tight_layout()
    fig.savefig(out_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"  [PASS] Photo overlay proof saved: {out_png}")


def build_1to1_printable_a4_pdf(out_pdf: Path) -> None:
    """Create a 2-page Landscape A4 PDF (exact 297.0 x 210.0 mm -> wait: case height is 242mm > 210mm!
    Use 2 PORTRAIT A4 pages side-by-side: 2 x [210.0 mm wide x 297.0 mm tall] = 420.0 x 297.0 mm canvas!!
    364.0 x 242.0 mm case fits with 28mm margins on 2 Portrait A4 sheets taped at X = 0 seam!!)."""
    a4_w_in = 210.0 / 25.4   # 8.2677 inches exact
    a4_h_in = 297.0 / 25.4   # 11.6929 inches exact

    sl = trimesh.load(PREV_DIR / "assy_stand_left.stl", force="mesh")
    sr = trimesh.load(PREV_DIR / "assy_stand_right.stl", force="mesh")
    c1 = trimesh.load(PREV_DIR / "assy_carcasa_1.stl", force="mesh")
    c2 = trimesh.load(PREV_DIR / "assy_carcasa_2.stl", force="mesh")

    pages = [
        ("SAYFA 1 / 2 — SOL YARI (X: -195 .. +5 mm)", -195.0, +15.0),
        ("SAYFA 2 / 2 — SAĞ YARI (X: -5 .. +195 mm)", -15.0, +195.0),
    ]

    with PdfPages(out_pdf) as pdf:
        for page_title, x_min, x_max in pages:
            # Exact 1:1 physical scale: axes span 210.0 mm x 297.0 mm filling 100% of the A4 page ([0, 0, 1, 1])!
            fig = plt.figure(figsize=(a4_w_in, a4_h_in))
            ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
            ax.set_xlim(x_min, x_max)          # exact 210.0 mm span!
            ax.set_ylim(-148.5, +148.5)        # exact 297.0 mm span!
            ax.set_aspect("equal")
            ax.axis("off")

            # Subtle 10mm engineering grid
            for gx in range(int(x_min // 10) * 10, int(x_max) + 10, 10):
                ax.axvline(gx, color="#E2E8F0", lw=0.4)
            for gy in range(-140, 150, 10):
                ax.axhline(gy, color="#E2E8F0", lw=0.4)

            # Center X = 0 Taping Seam Line!
            ax.axvline(0.0, color="#DC2626", lw=1.3, ls="--")
            ax.text(0.0, 134.0, "✂ BİRLEŞTİRME ÇİZGİSİ (X = 0 mm) — İKİ A4 KAĞIDINI BU KIRMIZI ÇİZGİLER ÜST ÜSTE GELECEK ŞEKİLDE BANTLAYIN",
                    color="#DC2626", fontsize=7.5, fontweight="bold", ha="center", rotation=0,
                    bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#DC2626"))

            # Draw actual STL cross-sections at 1:1 real-world millimeter scale!
            for mesh_obj, z_cut, col, lw in (
                (c1, 14.0, "#0F172A", 1.5),
                (c2, 14.0, "#0F172A", 1.5),
                (sl, 1.5, "#64748B", 0.8),
                (sr, 1.5, "#64748B", 0.8),
                (sl, 6.0, "#2563EB", 1.4),
                (sr, 6.0, "#2563EB", 1.4),
            ):
                sec = mesh_obj.section(plane_origin=[0, 0, z_cut], plane_normal=[0, 0, 1])
                if sec is not None:
                    for ent in sec.entities:
                        pts = sec.vertices[ent.points]
                        ax.plot(pts[:, 0], pts[:, 1], color=col, lw=lw)

            # Crosshairs on every screw center
            all_groups = [
                (gen.MB_HOLES_ORTHO, "ANAKART/SSD", "#DC2626"),
                (gen.FAN_HOLES_ORTHO, "FAN", "#059669"),
                (gen.USB_HOLES_ORTHO, "USB+GUC", "#7C3AED"),
                (gen.JAKSD_HOLES_ORTHO, "JAK+SD", "#D97706"),
                (gen.BAT_HOLES_ORTHO, "BATARYA", "#0284C7"),
            ]
            for pts_list, tag, col in all_groups:
                for idx, (xo, yo) in enumerate(pts_list, 1):
                    wx, wy = gen.wxy(xo, yo)
                    if x_min + 5 <= wx <= x_max - 5:
                        ax.plot(wx, wy, "+", color=col, ms=8, mew=1.3)
                        ax.text(wx + 3.5, wy + 2.0, f"{tag}-{idx}", color=col, fontsize=6.5, fontweight="bold")

            # Exact 100.0 mm Ruler Bar at bottom so user verifies printer didn't scale to 96%!
            rx0 = x_min + 25.0 if x_min < -50 else 25.0
            ry0 = -136.0
            ax.plot([rx0, rx0 + 100.0], [ry0, ry0], color="black", lw=2.0)
            for tick in range(0, 101, 10):
                th = 3.5 if tick in (0, 50, 100) else 2.0
                ax.plot([rx0 + tick, rx0 + tick], [ry0 - th, ry0 + th], color="black", lw=1.2)
            ax.text(rx0 + 50.0, ry0 + 5.0,
                    "ÖLÇEK KONTROL CETVELİ: Şerit metrenizle ölçtüğünüzde bu çizgi TAM 10,0 cm (100 mm) gelmelidir! (Yazdırırken '%100 / Gerçek Boyut' seçin)",
                    fontsize=6.8, fontweight="bold", ha="center", color="black")

            ax.text((x_min + x_max) / 2, 141.5, f"JARVIS 1:1 BİREBİR KAĞIT PROVA ŞABLONU — {page_title}",
                    fontsize=9, fontweight="bold", ha="center", color="#0F172A")

            pdf.savefig(fig)
            plt.close(fig)
    print(f"  [PASS] 1:1 Printable A4 Fit-Check Template saved: {out_pdf}")


if __name__ == "__main__":
    build_photo_overlay_proof(BRAIN / "cad_fit_proof_overlay.png")
    build_1to1_printable_a4_pdf(ROOT / "1_1_Birebir_Kagit_Prova_Sablonu.pdf")
