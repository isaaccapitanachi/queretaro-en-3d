#!/usr/bin/env python3
"""Generate compact, HD-first PBR and baroque mural textures for Templo de Santa Rosa de Viterbo.

Uses system Python with PIL + numpy (Blender 4.5 bundled Python omits PIL):
    /opt/anaconda3/bin/python3 scripts/blender/build_santa_rosa_textures.py

Outputs compact JPEG maps into refs/santa_rosa/tex_512/ (gitignored, packed into GLB).
Palette strictly follows SANTA_ROSA_FUENTES.md (2020-2025 verified exterior colors):
  - Ivory-cream stucco #e6dccb (NOT yellow ochre — that is interior CEART!)
  - Faux-ashlar slate grey #7b8189 / light grey #c4c4c0
  - Terracotta diamond band #b57c73
  - Rose-brown cantera #8f6158 / dark #6b4741 / pale pinnacle #c7c0b5
  - Crossing dome salmon-terracotta #a66c62 w/ selective blue-white talavera #3f6082/#e2dccb
  - Tower bulbous cupola dark slate #484d57
  - Crimson waterproofed roof #8a322d
  - Carved dark wood doors #2d211b, polychrome mascaron #b25f36, clock #eae3d2
"""
from __future__ import annotations

import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
PBR_SRC = ROOT / "refs" / "pbr_kit"
OUT = ROOT / "refs" / "santa_rosa" / "tex_512"


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32) / 255.0


def hex_u8(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def fbm(h: int, w: int, seed: int, octaves: tuple[int, ...] = (4, 8, 16, 32)) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    weight = 1.0
    wsum = 0.0
    for freq in octaves:
        gh = max(2, freq)
        gw = max(2, int(round(freq * (w / h))))
        g = rng.random((gh, gw), dtype=np.float32)
        # Tile-wrap 1px border before bilinear/bicubic resize for seamless maps
        gp = np.pad(g, ((1, 1), (1, 1)), mode="wrap")
        im = Image.fromarray((gp * 255.0).astype(np.uint8), mode="L")
        up = im.resize((w + int(round(2 * w / gw)), h + int(round(2 * h / gh))), Image.BICUBIC)
        ox = int(round(w / gw))
        oy = int(round(h / gh))
        crop = np.asarray(up.crop((ox, oy, ox + w, oy + h)), dtype=np.float32) / 255.0
        acc += crop * weight
        wsum += weight
        weight *= 0.52
    return acc / max(wsum, 1e-6)


def save_jpg(arr_f32: np.ndarray, path: Path, quality: int = 78) -> None:
    u8 = (np.clip(arr_f32, 0.0, 1.0) * 255.0).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def save_gray_jpg(arr_f32: np.ndarray, path: Path, quality: int = 74) -> None:
    u8 = (np.clip(arr_f32, 0.0, 1.0) * 255.0).astype(np.uint8)
    Image.fromarray(u8, mode="L").save(path, format="JPEG", quality=quality, optimize=True)


def load_pbr_rgb(rel: str, size: tuple[int, int]) -> np.ndarray:
    im = Image.open(PBR_SRC / rel).convert("RGB").resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def load_pbr_gray(rel: str, size: tuple[int, int]) -> np.ndarray:
    im = Image.open(PBR_SRC / rel).convert("L").resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    gx = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    gy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    # OpenGL tangent normal (+Y up -> negate gy because row increases downward)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    return np.dstack([(nx / ln) * 0.5 + 0.5, (ny / ln) * 0.5 + 0.5, (nz / ln) * 0.5 + 0.5])


def make_stucco() -> None:
    """Ivory-cream lime stucco (#e6dccb) derived from CC0 painted_plaster_wall."""
    sz = 512
    base = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)[:, :, None]
    n1 = fbm(sz, sz, seed=101, octaves=(4, 8, 16, 32))[:, :, None]
    n2 = fbm(sz, sz, seed=103, octaves=(16, 32, 64))[:, :, None]
    col = hex_rgb("#e6dccb")[None, None, :] * (0.90 + 0.18 * (lum / max(float(lum.mean()), 0.05)))
    col *= 0.94 + 0.12 * n1 + 0.04 * (n2 - 0.5)
    # Subtle warm lime variation & faint rainwater micro-streaks
    yy, xx = np.mgrid[0:sz, 0:sz]
    streak = fbm(sz, sz // 4, seed=109, octaves=(4, 8, 16))
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((sz, sz), Image.BILINEAR), dtype=np.float32) / 255.0
    col -= 0.045 * np.clip(streak - 0.52, 0, 1)[:, :, None] * np.array([0.8, 0.9, 1.0], dtype=np.float32)
    save_jpg(col, OUT / "sr_stucco_512.jpg", quality=76)

    nor = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_nor_gl_1k.jpg", (256, 256))
    # Soften normal amplitude so walls look finely lime-plastered, not rough concrete
    nor_soft = nor * 0.45 + np.array([0.5, 0.5, 1.0], dtype=np.float32)[None, None, :] * 0.55
    save_jpg(nor_soft, OUT / "sr_stucco_nor_256.jpg", quality=72)


def make_cantera() -> None:
    """Rose-brown Querétaro cantera (#8f6158) ashlar blocks + pale buff variant."""
    sz = 512
    base = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_diffuse_1k.jpg", (sz, sz))
    rough = load_pbr_gray("medieval_blocks_03/medieval_blocks_03_rough_1k.jpg", (256, 256))
    nor = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_nor_gl_1k.jpg", (256, 256))

    # Build clean coursed rose-cantera variation tinted over real stone grain
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)
    lum_n = lum / max(float(lum.mean()), 0.05)

    # Procedural crisp stone block grid modulation (8 courses x 4 blocks)
    yy, xx = np.mgrid[0:sz, 0:sz]
    rows = 8
    cols = 4
    rh = sz / rows
    cw = sz / cols
    row_idx = (yy // rh).astype(np.int32)
    x_shift = ((row_idx % 2) * (cw * 0.5)).astype(np.float32)
    col_idx = (((xx + x_shift) % sz) // cw).astype(np.int32)

    rng = np.random.default_rng(207)
    block_tint = rng.uniform(0.84, 1.16, size=(rows, cols)).astype(np.float32)
    block_warm = rng.uniform(-0.04, 0.04, size=(rows, cols)).astype(np.float32)
    bt = block_tint[row_idx % rows, col_idx % cols]
    bw = block_warm[row_idx % rows, col_idx % cols]

    # Subtle ashlar mortar joint darkening
    ry = (yy % rh)
    cx = ((xx + x_shift) % cw)
    mortar = ((ry < 2.2) | (ry > rh - 1.4) | (cx < 2.2) | (cx > cw - 1.4)).astype(np.float32)
    mortar = np.asarray(Image.fromarray((mortar * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    rose = hex_rgb("#8f6158")
    dark = hex_rgb("#6b4741")
    n_pat = fbm(sz, sz, seed=211, octaves=(6, 12, 24))
    col = (rose[None, None, :] * (0.72 + 0.30 * np.clip(lum_n, 0.45, 1.45))[:, :, None] * bt[:, :, None])
    col[:, :, 0] += bw * 0.8
    col[:, :, 2] -= bw * 0.5
    col = col * (1.0 - mortar[:, :, None] * 0.42) + dark[None, None, :] * (mortar[:, :, None] * 0.42)
    col *= 0.90 + 0.20 * n_pat[:, :, None]
    save_jpg(col, OUT / "sr_cantera_512.jpg", quality=78)

    # Blend subtle ashlar joint normal onto real stone normal
    h_small = np.asarray(Image.fromarray((1.0 - mortar).astype(np.float32) * 255).resize((256, 256), Image.BILINEAR), dtype=np.float32) / 255.0
    nor_m = height_to_normal(h_small, strength=1.4)
    nor_out = np.clip((nor - 0.5) * 0.72 + (nor_m - 0.5) * 0.55 + 0.5, 0.0, 1.0)
    save_jpg(nor_out, OUT / "sr_cantera_nor_256.jpg", quality=74)

    # Remove bloated PNG roughness for matte cantera (keeps GLB compact!)
    old_r = OUT / "sr_cantera_rough_256.jpg"
    if old_r.exists():
        old_r.unlink()

    # Pale buff-grey carved stone (#c7c0b5) for pinnacles, balustrade, urns, spire, saints
    sz2 = 256
    b2 = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_diffuse_1k.jpg", (sz2, sz2))
    l2 = (b2[:, :, 0] * 0.299 + b2[:, :, 1] * 0.587 + b2[:, :, 2] * 0.114)
    l2n = l2 / max(float(l2.mean()), 0.05)
    n2 = fbm(sz2, sz2, seed=229, octaves=(6, 12, 24))
    pale = hex_rgb("#c7c0b5")[None, None, :] * (0.80 + 0.26 * np.clip(l2n, 0.5, 1.35))[:, :, None]
    pale *= 0.90 + 0.18 * n2[:, :, None]
    save_jpg(pale, OUT / "sr_cantera_light_256.jpg", quality=76)


def make_facade_atlas() -> None:
    """512x512 bespoke baroque trompe-l'oeil mural atlas (non-bleeding padded regions).

    PIL coordinates (origin top-left); in Blender UV v=0 is bottom, v=1 is top:
      - Q1 (top-left,  x=0..256,   y=0..256   -> u=0.0..0.5, v=0.5..1.0): Slate-grey faux ashlar rustication
      - Q2 (top-mid,   x=256..384, y=0..256   -> u=0.5..0.75, v=0.5..1.0): Terracotta diamond vertical frieze
      - Q3 (top-right, x=384..512, y=0..256   -> u=0.75..1.0, v=0.5..1.0): Radial botarel fan voussoirs
      - Q4 (bottom,    x=0..512,   y=256..512 -> u=0.0..1.0, v=0.0..0.5): Twin portal window scrollwork header
    """
    im = Image.new("RGB", (512, 512), hex_u8("#e6dccb"))
    draw = ImageDraw.Draw(im)

    # --- Q1: Slate-grey faux-ashlar rustication (#7b8189 / #c4c4c0 alternating) ---
    rng = np.random.default_rng(307)
    slate = hex_rgb("#7b8189")
    light_g = hex_rgb("#c4c4c0")
    mid_g = hex_rgb("#9a9fa5")
    cream = hex_rgb("#e2dbd0")
    q1 = np.zeros((256, 256, 3), dtype=np.float32)
    q1[:, :] = cream
    courses = 8
    cols = 4
    rh = 256 // courses
    cw = 256 // cols
    for r in range(courses):
        shift = (r % 2) * (cw // 2)
        for c in range(-1, cols + 1):
            x0 = c * cw + shift + 2
            x1 = (c + 1) * cw + shift - 2
            y0 = r * rh + 2
            y1 = (r + 1) * rh - 2
            cx0, cx1 = max(0, x0), min(256, x1)
            if cx1 <= cx0:
                continue
            tone = (r + c) % 3
            base_c = slate if tone == 0 else (light_g if tone == 1 else mid_g)
            jit = rng.uniform(0.90, 1.12)
            # Subtle inner highlight border simulating painted bevel
            q1[y0:y1, cx0:cx1] = np.clip(base_c * jit, 0, 1)
            if y1 - y0 > 6 and cx1 - cx0 > 6:
                q1[y0:y0+2, cx0:cx1] = np.clip(base_c * jit * 1.10, 0, 1)
                q1[y1-2:y1, cx0:cx1] = np.clip(base_c * jit * 0.84, 0, 1)
    n1 = fbm(256, 256, seed=311, octaves=(6, 12, 24, 48))
    q1 *= 0.88 + 0.22 * n1[:, :, None]
    im.paste(Image.fromarray((np.clip(q1, 0, 1) * 255).astype(np.uint8)), (0, 0))

    # --- Q2: Terracotta diamond vertical band (#b57c73 on #e6dccb) ---
    bg = hex_u8("#e6dccb")
    tc = hex_u8("#b57c73")
    tc_dk = hex_u8("#8c554d")
    sl = hex_u8("#6c727a")
    draw.rectangle((256, 0, 383, 255), fill=bg)
    # Outer vertical double borders
    for bx in (260, 266, 373, 379):
        draw.line((bx, 0, bx, 255), fill=tc_dk, width=2)
    draw.rectangle((272, 0, 367, 255), fill=tc)
    # Two columns of crisp ivory-cream repeating baroque diamonds + inner dots
    dh = 32
    for row in range(8):
        cy = row * dh + dh // 2
        for cx in (296, 344):
            draw.polygon([(cx, cy - 13), (cx + 15, cy), (cx, cy + 13), (cx - 15, cy)], fill=bg, outline=tc_dk)
            draw.polygon([(cx, cy - 6), (cx + 7, cy), (cx, cy + 6), (cx - 7, cy)], fill=tc_dk)
            draw.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), fill=bg)
        # Center seam diamond accent
        draw.polygon([(320, cy - 16), (328, cy - 8), (320, cy), (312, cy - 8)], fill=bg)
        draw.polygon([(320, cy), (328, cy + 8), (320, cy + 16), (312, cy + 8)], fill=bg)
        draw.line((272, row * dh, 367, row * dh), fill=sl, width=1)

    # --- Q3: Radial botarel fan voussoirs (soft weathered slate-grey & cream) ---
    q3 = np.zeros((256, 128, 3), dtype=np.float32)
    fan_dk = hex_rgb("#8e939a")
    fan_md = hex_rgb("#b0b2ae")
    fan_lt = hex_rgb("#d4cfc4")
    bands = 14
    bh = 256 // bands
    for b in range(bands):
        y0, y1 = b * bh, min(256, (b + 1) * bh)
        bc = fan_dk if b % 2 == 0 else (fan_lt if b % 4 == 1 else fan_md)
        q3[y0+1:y1-1, 6:122] = bc * rng.uniform(0.93, 1.05)
        # Soft weathered mortar joint (no harsh black stripes!)
        q3[y0:y0+2, :] = hex_rgb("#73767a")
        # Outer & inner carved stone scroll rims
        q3[y0:y1, :10] = hex_rgb("#c2bdb2")
        q3[y0:y1, 118:] = hex_rgb("#c2bdb2")
    n3 = fbm(256, 128, seed=331, octaves=(6, 12, 24))
    q3 *= 0.88 + 0.22 * n3[:, :, None]
    yy = np.linspace(0, 1, 256)[:, None, None]
    q3 *= 0.90 + 0.12 * (1.0 - yy)
    im.paste(Image.fromarray((np.clip(q3, 0, 1) * 255).astype(np.uint8)), (384, 0))

    # --- Q4: Ornate symmetrical baroque window scrollwork header & border (512x256 @ 2x SS) ---
    q4_im = Image.new("RGB", (1024, 512), bg)
    qd = ImageDraw.Draw(q4_im)
    qd.rectangle((16, 16, 1007, 495), outline=sl, width=8)
    qd.rectangle((36, 36, 987, 475), outline=tc, width=28)
    for px in range(52, 976, 44):
        for py in (36, 475):
            qd.polygon([(px, py - 12), (px + 14, py), (px, py + 12), (px - 14, py)], fill=bg)
    for py in range(76, 460, 44):
        for px in (36, 987):
            qd.polygon([(px, py - 12), (px + 14, py), (px, py + 12), (px - 14, py)], fill=bg)

    # Delicate symmetrical baroque arabesque filigree across upper lintel
    scroll_col = hex_u8("#5d483e")
    ochre_col = hex_u8("#a87b54")
    cream_in = hex_u8("#e6dccb")
    qd.rectangle((66, 62, 958, 178), outline=scroll_col, width=4)
    # Center rosette medallion
    qd.ellipse((468, 72, 556, 160), fill=ochre_col, outline=scroll_col, width=6)
    qd.ellipse((488, 92, 536, 140), fill=cream_in, outline=tc_dk, width=5)
    qd.ellipse((504, 108, 520, 124), fill=tc)
    # Perfectly mirrored C-scrolls left and right
    for side in (-1, 1):
        for k in range(4):
            cx = 512 + side * (86 + k * 84)
            cy = 116 + (-6 if k % 2 == 0 else 8)
            if side == 1:
                qd.arc((cx - 42, cy - 38, cx + 42, cy + 38), 180, 360, fill=scroll_col, width=8)
                qd.arc((cx - 32, cy - 22, cx + 32, cy + 40), 0, 170, fill=tc_dk, width=6)
            else:
                qd.arc((cx - 42, cy - 38, cx + 42, cy + 38), 180, 360, fill=scroll_col, width=8)
                qd.arc((cx - 32, cy - 22, cx + 32, cy + 40), 10, 180, fill=tc_dk, width=6)
            qd.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=ochre_col, outline=scroll_col, width=2)
            # Corner floral leaf sprigs
            qd.line((cx, cy - 26, cx + side * 14, cy - 42), fill=scroll_col, width=4)
    # Fill lower area cleanly with slightly shaded cream behind 3D window frame
    qd.rectangle((180, 188, 844, 456), fill=hex_u8("#dfd4c1"), outline=tc, width=5)
    q4_small = q4_im.resize((512, 256), Image.LANCZOS)
    im.paste(q4_small, (0, 256))

    # Soft plaster noise blend across full atlas so painted lines integrate naturally
    arr = np.asarray(im, dtype=np.float32) / 255.0
    n_all = fbm(512, 512, seed=347, octaves=(8, 16, 32))
    arr *= 0.93 + 0.13 * n_all[:, :, None]
    save_jpg(arr, OUT / "sr_facade_atlas_512.jpg", quality=82)


def make_arch_field() -> None:
    """256x384 atlas (2x SS): top 256x256 = Bay 5 grand arch tympanum; bottom 256x128 = crimson roof!

    Note UV mapping in Blender (v=0 bottom, v=1 top):
      - Arch region:  u=[0.0..1.0], v=[0.345..1.0] (256x256 true aspect! match quad 9.85 x 9.85 m)
      - Roof region:  u=[0.0..1.0], v=[0.015..0.315] (crimson waterproofed azotea #8a322d)
    """
    im_all = Image.new("RGB", (256, 384), hex_u8("#8a322d"))

    # --- Top 256x256: Grand Arch Tympanum (true semicircular ratio!) ---
    sz = 512
    bg = hex_u8("#d8ccb7")
    im = Image.new("RGB", (sz, sz), bg)
    draw = ImageDraw.Draw(im)

    sl = hex_u8("#7b8189")
    lg = hex_u8("#c4c4c0")
    tc = hex_u8("#b57c73")
    tc_dk = hex_u8("#875249")
    gold = hex_u8("#bfa06c")
    ink = hex_u8("#5d4b3f")

    draw.rectangle((10, 10, 501, 501), outline=tc, width=10)
    # Semicircular arch centered at (256, 256) in top square! Outer r=226, inner r=182
    cx, cy = 256, 256
    for i in range(19):
        a0 = 180.0 + i * (180.0 / 19.0)
        a1 = 180.0 + (i + 1) * (180.0 / 19.0)
        fill = sl if i % 2 == 0 else lg
        draw.pieslice((cx - 226, cy - 226, cx + 226, cy + 226), a0, a1, fill=fill, outline=hex_u8("#4e5359"), width=2)
    for side_x in (30, 438):
        for r in range(6):
            yy0 = cy + r * 44
            fill = sl if r % 2 == 0 else lg
            draw.rectangle((side_x, yy0, side_x + 44, yy0 + 42), fill=fill, outline=hex_u8("#4e5359"), width=2)
    draw.ellipse((cx - 180, cy - 180, cx + 180, cy + 180), fill=bg)
    draw.rectangle((cx - 180, cy, cx + 180, 501), fill=bg)

    draw.arc((cx - 170, cy - 170, cx + 170, cy + 170), 180, 360, fill=ink, width=8)
    draw.arc((cx - 154, cy - 154, cx + 154, cy + 154), 180, 360, fill=tc, width=8)
    for k in range(15):
        ang = math.radians(186 + k * (168.0 / 14.0))
        px = cx + math.cos(ang) * 162
        py = cy + math.sin(ang) * 162
        draw.ellipse((px - 8, py - 8, px + 8, py + 8), fill=gold if k % 2 == 0 else tc_dk)
    for px in (94, 418):
        draw.line((px, cy, px, 496), fill=ink, width=6)
        draw.line((px + (12 if px < 256 else -12), cy, px + (12 if px < 256 else -12), 496), fill=tc, width=8)
        for py in range(cy + 16, 488, 32):
            draw.ellipse((px - 6, py - 6, px + 6, py + 6), fill=gold)

    # Smooth wavy terracotta ribbon / phylactery (Exterior_01.jpg)
    pts = []
    for t in range(64):
        u = t / 63.0
        x = 112 + u * 288
        y = 312 + math.sin(u * math.pi * 4.0) * 16 - math.sin(u * math.pi) * 26
        pts.append((x, y))
    draw.line(pts, fill=tc_dk, width=20, joint="curve")
    draw.line(pts, fill=tc, width=14, joint="curve")
    draw.rectangle((246, 264, 266, 306), fill=tc, outline=tc_dk, width=3)

    # Blank oval medallion framed in ochre/gold below ribbon
    draw.ellipse((196, 342, 316, 472), fill=hex_u8("#e4dac7"), outline=gold, width=12)
    draw.ellipse((208, 354, 304, 460), outline=tc_dk, width=3)

    im_top = im.resize((256, 256), Image.LANCZOS)
    arr_t = np.asarray(im_top, dtype=np.float32) / 255.0
    n_t = fbm(256, 256, seed=401, octaves=(6, 12, 24))
    arr_t *= 0.91 + 0.17 * n_t[:, :, None]
    im_all.paste(Image.fromarray((np.clip(arr_t, 0, 1) * 255).astype(np.uint8)), (0, 0))

    # --- Bottom 256x128: Crimson waterproofed roof (#8a322d, drone 2023!) ---
    roof = hex_rgb("#8a322d")
    roof_dk = hex_rgb("#5e221e")
    n1 = fbm(128, 256, seed=613, octaves=(4, 8, 16))
    n2 = fbm(128, 256, seed=617, octaves=(8, 16, 32))
    rarr = roof[None, None, :] * (0.85 + 0.28 * n1[:, :, None])
    stain = np.clip(n2 - 0.56, 0, 1)
    rarr = rarr * (1.0 - stain[:, :, None] * 0.40) + roof_dk * (stain[:, :, None] * 0.40)
    im_all.paste(Image.fromarray((np.clip(rarr, 0, 1) * 255).astype(np.uint8)), (0, 256))

    im_all.save(OUT / "sr_arch_field_256.jpg", format="JPEG", quality=80, optimize=True)


def make_dome_gore() -> None:
    """256x512 crossing dome gore texture: salmon-terracotta (#a66c62) + blue/white talavera inlays!

    Roughness map: matte ~0.82 over terracotta plaster, glossy ~0.22 over ceramic talavera tiles!
    """
    w, h = 256, 512
    salmon = hex_rgb("#a66c62")
    dark_r = hex_rgb("#784942")
    n1 = fbm(h, w, seed=503, octaves=(6, 12, 24, 48))
    n2 = fbm(h, w // 3, seed=509, octaves=(4, 8, 16))
    streak = np.asarray(Image.fromarray((n2 * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0

    # Vertical patina gradient: slightly darker near lantern crown & base drum drip
    yy = np.linspace(0.0, 1.0, h)[:, None]
    patina = 1.0 - 0.18 * np.exp(-((yy - 0.05) / 0.12) ** 2) - 0.14 * np.exp(-((yy - 0.96) / 0.10) ** 2)
    arr = salmon[None, None, :] * (0.86 + 0.24 * n1[:, :, None]) * patina[:, :, None]
    # Rain streak mottling (very visible in Exterior_01.jpg!)
    st_mask = np.clip(streak - 0.56, 0.0, 1.0)
    arr = arr * (1.0 - st_mask[:, :, None] * 0.30) + dark_r[None, None, :] * (st_mask[:, :, None] * 0.30)

    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(im)
    rough = np.full((h, w), 0.82, dtype=np.float32)

    blue = hex_u8("#3f6082")
    blue_dk = hex_u8("#2b4360")
    white = hex_u8("#e2dccb")

    def draw_talavera_panel(cx: int, cy: int, rad: int, diamond: bool) -> None:
        if diamond:
            poly = [(cx, cy - rad), (cx + rad, cy), (cx, cy + rad), (cx - rad, cy)]
            draw.polygon(poly, fill=white, outline=blue_dk)
            # Inner blue cross / floral tile grid
            for dr in (rad * 0.78, rad * 0.50, rad * 0.24):
                p2 = [(cx, cy - dr), (cx + dr, cy), (cx, cy + dr), (cx - dr, cy)]
                draw.polygon(p2, fill=blue if dr == rad * 0.50 else white, outline=blue_dk)
            # Fill glossy roughness mask
            rm = Image.new("L", (w, h), 0)
            ImageDraw.Draw(rm).polygon(poly, fill=255)
            mask = np.asarray(rm, dtype=np.float32) / 255.0
            rough[:] = rough * (1.0 - mask) + 0.20 * mask
        else:
            x0, y0, x1, y1 = cx - rad, cy - rad, cx + rad, cy + rad
            draw.rectangle((x0, y0, x1, y1), fill=white, outline=blue_dk, width=3)
            # 3x3 talavera tile grid
            step = (rad * 2) / 3.0
            for gx in range(3):
                for gy in range(3):
                    tx0 = int(x0 + gx * step + 2)
                    ty0 = int(y0 + gy * step + 2)
                    tx1 = int(x0 + (gx + 1) * step - 2)
                    ty1 = int(y0 + (gy + 1) * step - 2)
                    mcx, mcy = (tx0 + tx1) // 2, (ty0 + ty1) // 2
                    draw.rectangle((tx0, ty0, tx1, ty1), fill=blue if (gx + gy) % 2 == 0 else white, outline=blue_dk)
                    draw.ellipse((mcx - 5, mcy - 5, mcx + 5, mcy + 5), fill=white if (gx + gy) % 2 == 0 else blue)
            rough[max(0, y0):min(h, y1), max(0, x0):min(w, x1)] = 0.20

    # Match real Santa Rosa dome gores (Queretaro_2023_Santa_Rosa.jpg & Exterior_01.jpg):
    # 1 square blue-white panel in mid-lower gore + 1 diamond blue-white panel higher up!
    draw_talavera_panel(w // 2, int(h * 0.68), rad=42, diamond=False)
    draw_talavera_panel(w // 2, int(h * 0.36), rad=38, diamond=True)

    # Save diffuse & super-compact 64x128 roughness map (sharp ceramic tile sheen mask!)
    im.save(OUT / "sr_dome_gore_512.jpg", format="JPEG", quality=80, optimize=True)
    r_im = Image.fromarray((np.clip(rough, 0, 1) * 255).astype(np.uint8), mode="L").resize((64, 128), Image.BILINEAR)
    r_im.save(OUT / "sr_dome_rough_64x128.jpg", format="JPEG", quality=72, optimize=True)
    old_dr = OUT / "sr_dome_rough_128x256.jpg"
    if old_dr.exists():
        old_dr.unlink()


def make_slate_and_roof() -> None:
    """Dark slate-grey (#484d57) bulbous tower cupola + crimson red (#8a322d) roof."""
    sz = 256
    # Tower slate courses / subtle scale seams
    slate = hex_rgb("#484d57")
    slate_hi = hex_rgb("#656c78")
    n = fbm(sz, sz, seed=601, octaves=(6, 12, 24))
    arr = slate[None, None, :] * (0.82 + 0.34 * n[:, :, None])
    yy, xx = np.mgrid[0:sz, 0:sz]
    row = yy // 16
    off = (row % 2) * 16
    seam_h = (yy % 16) < 2
    seam_v = ((xx + off) % 32) < 2
    arr[seam_h | seam_v] *= 0.72
    hi = ((yy % 16) >= 13)
    arr[hi] = arr[hi] * 0.7 + slate_hi * 0.3
    save_jpg(arr, OUT / "sr_slate_256.jpg", quality=76)

    old_rf = OUT / "sr_roof_256.jpg"
    if old_rf.exists():
        old_rf.unlink()


def make_atrium() -> None:
    """Worn pink-grey (#b49e8d) cantera flagstones for atrium terrace & north steps."""
    sz = 512
    base = load_pbr_rgb("concrete_pavers/concrete_pavers_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)
    lum_n = lum / max(float(lum.mean()), 0.05)
    n = fbm(sz, sz, seed=701, octaves=(6, 12, 24))
    arr = hex_rgb("#b49e8d")[None, None, :] * (0.76 + 0.32 * np.clip(lum_n, 0.5, 1.35))[:, :, None]
    arr *= 0.90 + 0.18 * n[:, :, None]
    save_jpg(arr, OUT / "sr_atrium_512.jpg", quality=76)

    nor = load_pbr_rgb("concrete_pavers/concrete_pavers_nor_gl_1k.jpg", (256, 256))
    nor_s = nor * 0.65 + np.array([0.5, 0.5, 1.0], dtype=np.float32)[None, None, :] * 0.35
    save_jpg(nor_s, OUT / "sr_atrium_nor_256.jpg", quality=72)


def make_door() -> None:
    """Dark carved wooden baroque double door (#2d211b) inspired by Exterior_06.jpg."""
    sz = 256
    im = Image.new("RGB", (sz, sz), hex_u8("#2d211b"))
    draw = ImageDraw.Draw(im)
    dk = hex_u8("#1a120e")
    hi = hex_u8("#4f382b")
    bronze = hex_u8("#7a5c3c")

    # Arch fanlight shell at top (y=0..84)
    draw.pieslice((8, 4, 248, 180), 180, 360, fill=dk, outline=hi, width=3)
    for k in range(13):
        ang = math.radians(188 + k * (164.0 / 12.0))
        x2 = 128 + math.cos(ang) * 112
        y2 = 90 + math.sin(ang) * 82
        draw.line((128, 90, x2, y2), fill=hi, width=3)
    draw.ellipse((112, 74, 144, 106), fill=hi, outline=dk, width=2)

    # Double-door panels below (y=92..255)
    for sx in (0, 128):
        draw.rectangle((sx + 6, 92, sx + 122, 252), fill=hex_u8("#2d211b"), outline=dk, width=4)
        for ry in range(3):
            y0 = 104 + ry * 48
            y1 = y0 + 38
            draw.rectangle((sx + 16, y0, sx + 112, y1), fill=dk, outline=hi, width=3)
            # Geometric mudéjar star/diamond relief inside each coffer
            mx, my = sx + 64, (y0 + y1) // 2
            draw.polygon([(mx, y0 + 5), (sx + 104, my), (mx, y1 - 5), (sx + 24, my)], fill=hex_u8("#3a2a21"), outline=hi)
            draw.rectangle((mx - 12, my - 9, mx + 12, my + 9), fill=dk, outline=hi, width=2)
            # Corner bronze studs
            for px in (sx + 20, sx + 108):
                for py in (y0 + 4, y1 - 4):
                    draw.ellipse((px - 2, py - 2, px + 2, py + 2), fill=bronze)
    # Center astragal seam
    draw.line((128, 90, 128, 255), fill=hi, width=4)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    n = fbm(sz, sz, seed=809, octaves=(6, 16, 32))
    arr *= 0.88 + 0.22 * n[:, :, None]
    save_jpg(arr, OUT / "sr_door_256.jpg", quality=78)


def make_clock() -> None:
    """Baroque 3-dial clock face (#eae3d2) w/ proper serif Roman numerals & hands (2x SS)."""
    sz = 512
    im = Image.new("RGB", (sz, sz), hex_u8("#c7b9a4"))
    draw = ImageDraw.Draw(im)
    cx, cy = 256, 256
    ink = hex_u8("#1e1b1a")
    dial = hex_u8("#eae3d2")
    draw.ellipse((16, 16, 496, 496), fill=dial, outline=hex_u8("#5d4f44"), width=18)
    draw.ellipse((48, 48, 464, 464), outline=ink, width=6)
    draw.ellipse((128, 128, 384, 384), outline=hex_u8("#8c7c69"), width=4)
    for m in range(60):
        ang = math.radians(m * 6 - 90)
        r0 = 190 if m % 5 == 0 else 200
        r1 = 208
        draw.line((cx + math.cos(ang) * r0, cy + math.sin(ang) * r0, cx + math.cos(ang) * r1, cy + math.sin(ang) * r1),
                  fill=ink, width=6 if m % 5 == 0 else 2)
    # Draw crisp radial serif strokes for Roman numerals using small rotated bars
    romans = ["XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI"]
    for h, sym in enumerate(romans):
        ang = math.radians(h * 30 - 90)
        dx, dy = math.cos(ang), math.sin(ang)
        px, py = -dy, dx
        r_mid = 160
        total_w = len(sym) * 9.0
        for idx, ch in enumerate(sym):
            off = (idx - (len(sym) - 1) * 0.5) * 10.5
            bx, by = cx + dx * r_mid + px * off, cy + dy * r_mid + py * off
            if ch == "I":
                draw.line((bx - dx * 16, by - dy * 16, bx + dx * 16, by + dy * 16), fill=ink, width=5)
            elif ch == "V":
                draw.line((bx - dx * 16 + px * 5, by - dy * 16 + py * 5, bx + dx * 16, by + dy * 16), fill=ink, width=5)
                draw.line((bx - dx * 16 - px * 5, by - dy * 16 - py * 5, bx + dx * 16, by + dy * 16), fill=ink, width=5)
            elif ch == "X":
                draw.line((bx - dx * 16 - px * 5, by - dy * 16 - py * 5, bx + dx * 16 + px * 5, by + dy * 16 + py * 5), fill=ink, width=5)
                draw.line((bx - dx * 16 + px * 5, by - dy * 16 + py * 5, bx + dx * 16 - px * 5, by + dy * 16 - py * 5), fill=ink, width=5)
    # Ornate baroque clock hands (~10:10)
    for ang_deg, length, w in ((208, 114, 14), (328, 162, 10)):
        ang = math.radians(ang_deg - 90)
        draw.line((cx, cy, cx + math.cos(ang) * length, cy + math.sin(ang) * length), fill=ink, width=w)
        # Spear diamond tip
        tipx, tipy = cx + math.cos(ang) * (length - 20), cy + math.sin(ang) * (length - 20)
        draw.ellipse((tipx - w, tipy - w, tipx + w, tipy + w), fill=ink)
    draw.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=ink)

    im = im.resize((256, 256), Image.LANCZOS)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    n = fbm(256, 256, seed=853, octaves=(6, 12, 24))
    arr *= 0.90 + 0.16 * n[:, :, None]
    save_jpg(arr, OUT / "sr_clock_256.jpg", quality=78)


def make_mascaron() -> None:
    """Sculpted chiaroscuro polychromed grotesque mascaron (#b25f36) w/ weathered patina."""
    sz = 256
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32)
    nx = (xx - 128.0) / 128.0
    ny = (yy - 118.0) / 128.0
    r = np.sqrt(nx * nx + ny * ny)

    # Procedural bas-relief heightfield so the mascaron reads like real carved stone!
    h_field = np.zeros((sz, sz), dtype=np.float32)
    # Main domed face oval
    face_m = np.clip(1.0 - (nx / 0.56) ** 2 - (ny / 0.62) ** 2, 0.0, 1.0)
    h_field += np.sqrt(face_m) * 0.72
    # Heavy furrowed brows & high cheekbones
    for sx in (-1.0, 1.0):
        brow = np.exp(-(((nx - sx * 0.24) / 0.22) ** 2 + ((ny + 0.20 + 0.08 * np.cos(nx * 5)) / 0.09) ** 2))
        cheek = np.exp(-(((nx - sx * 0.28) / 0.18) ** 2 + ((ny - 0.09) / 0.16) ** 2))
        socket = np.exp(-(((nx - sx * 0.22) / 0.14) ** 2 + ((ny + 0.07) / 0.12) ** 2))
        eyeball = np.exp(-(((nx - sx * 0.22) / 0.08) ** 2 + ((ny + 0.07) / 0.08) ** 2))
        ear = np.exp(-(((nx - sx * 0.58) / 0.12) ** 2 + ((ny - 0.02) / 0.20) ** 2))
        h_field += 0.26 * brow + 0.24 * cheek - 0.30 * socket + 0.28 * eyeball + 0.28 * ear
    # Broad sculpted nose
    nose = np.exp(-(((nx) / 0.11) ** 2 + ((ny - 0.06) / 0.19) ** 2))
    nostrils = np.exp(-(((np.abs(nx) - 0.09) / 0.07) ** 2 + ((ny - 0.17) / 0.07) ** 2))
    h_field += 0.36 * nose + 0.14 * nostrils
    # Open grinning mouth recess & sculpted tongue
    mouth_pit = np.exp(-(((nx) / 0.27) ** 2 + ((ny - 0.34) / 0.11) ** 2))
    tongue = np.exp(-(((nx) / 0.15) ** 2 + ((ny - 0.40) / 0.08) ** 2))
    h_field -= 0.45 * mouth_pit
    h_field += 0.22 * tongue
    # Crown sculpted baroque scallops
    for k in range(7):
        ang = math.radians(196 + k * (148.0 / 6.0))
        cx, cy = math.cos(ang) * 0.54, math.sin(ang) * 0.54 - 0.04
        h_field += 0.26 * np.exp(-(((nx - cx) / 0.13) ** 2 + ((ny - cy) / 0.12) ** 2))
    # Lower painted bib/collar apron
    bib = np.clip((ny - 0.52) / 0.12, 0.0, 1.0) * np.clip(1.0 - (nx / 0.66) ** 2, 0.0, 1.0)
    h_field += 0.32 * bib

    # Directional stone carving shading (top-left warm sunlight!)
    h_sm = np.asarray(Image.fromarray((np.clip(h_field, 0, 1.5) / 1.5 * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0
    gx = np.roll(h_sm, -1, axis=1) - np.roll(h_sm, 1, axis=1)
    gy = np.roll(h_sm, -1, axis=0) - np.roll(h_sm, 1, axis=0)
    shade = np.clip(0.62 - gx * 4.2 - gy * 5.6 + (h_sm - 0.4) * 0.55, 0.20, 1.28)

    # Polychrome paint mask: terracotta-ochre face & rust-striped collar, weathered grey stone surround
    stone = hex_rgb("#7c7770")
    ochre = hex_rgb("#b25f36")
    sienna = hex_rgb("#7c331a")
    gold = hex_rgb("#c87c44")
    iris = hex_rgb("#1c1412")
    sclera = hex_rgb("#b8b2a6")

    col = np.broadcast_to(stone[None, None, :], (sz, sz, 3)).copy()
    paint_face = np.clip((face_m - 0.08) / 0.20, 0.0, 1.0) * np.clip(1.0 - (ny - 0.50) / 0.12, 0.0, 1.0)
    col = col * (1.0 - paint_face[:, :, None]) + ochre[None, None, :] * paint_face[:, :, None]

    # Cheek warmth & deeper brow/mouth sienna wash
    cheeks = np.clip(np.exp(-(((np.abs(nx) - 0.27) / 0.18) ** 2 + ((ny - 0.11) / 0.16) ** 2)) * paint_face, 0, 1)
    col = col * (1.0 - cheeks[:, :, None] * 0.45) + gold[None, None, :] * (cheeks[:, :, None] * 0.45)
    mouth_m = np.clip((mouth_pit - 0.28) / 0.25, 0, 1)
    col = col * (1.0 - mouth_m[:, :, None] * 0.85) + sienna[None, None, :] * (mouth_m[:, :, None] * 0.85)
    # Eyes (sclera + dark iris)
    for sx in (-1.0, 1.0):
        ed = np.sqrt(((nx - sx * 0.22) / 0.09) ** 2 + ((ny + 0.07) / 0.08) ** 2)
        em = np.clip((1.0 - ed) * 4.0, 0, 1)
        im_m = np.clip((0.46 - ed) * 6.0, 0, 1)
        col = col * (1.0 - em[:, :, None]) + sclera[None, None, :] * em[:, :, None]
        col = col * (1.0 - im_m[:, :, None]) + iris[None, None, :] * im_m[:, :, None]
    # Striped ochre/rust baroque collar below chin (matches photo!)
    stripe = 0.5 + 0.5 * np.sin((ny - 0.52) * 32.0 + (nx * nx) * 6.0)
    bib_m = np.clip((bib - 0.05) * 2.5, 0, 1)
    bib_col = sienna[None, None, :] * (1.0 - stripe[:, :, None] * 0.55) + gold[None, None, :] * (stripe[:, :, None] * 0.55)
    col = col * (1.0 - bib_m[:, :, None]) + bib_col * bib_m[:, :, None]

    # Soft sculpted stone-tinted teeth & warm weathered surround
    for k in range(5):
        tx = (k - 2) * 0.08
        tm = np.exp(-(((nx - tx) / 0.036) ** 2 + ((ny - 0.305) / 0.032) ** 2)) * np.clip(mouth_pit * 1.4, 0, 1)
        col = col * (1.0 - tm[:, :, None] * 0.72) + hex_rgb("#c4b6a0")[None, None, :] * (tm[:, :, None] * 0.72)
    # Apply sculpted chiaroscuro lighting + warm stone rainwater patina
    n = fbm(sz, sz, seed=907, octaves=(6, 12, 24, 48))
    grime = np.clip(1.0 - 0.22 * np.clip(r - 0.58, 0, 1), 0.70, 1.0)
    col *= shade[:, :, None] * (0.86 + 0.28 * n[:, :, None]) * grime[:, :, None]
    # Lift outer dark grey background to match weathered pier cap stone
    bg_lift = np.clip((r - 0.68) / 0.26, 0.0, 1.0) * (1.0 - bib_m)
    col = col * (1.0 - bg_lift[:, :, None] * 0.55) + (hex_rgb("#9e9990") * (0.85 + 0.26 * n[:, :, None])) * (bg_lift[:, :, None] * 0.55)
    save_jpg(col, OUT / "sr_mascaron_256.jpg", quality=80)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_stucco()
    make_cantera()
    make_facade_atlas()
    make_arch_field()
    make_dome_gore()
    make_slate_and_roof()
    make_atrium()
    make_door()
    make_clock()
    make_mascaron()

    total = 0
    for p in sorted(OUT.iterdir()):
        sz = p.stat().st_size
        total += sz
        print(f"  {p.name:28s} {sz:8,d} bytes")
    print(f"TOTAL Santa Rosa tex_512: {total:,d} bytes ({total/1024:.1f} KB)")


if __name__ == "__main__":
    main()
