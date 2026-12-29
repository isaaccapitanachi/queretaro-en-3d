#!/usr/bin/env python3
"""Generate compact HD-first PBR & baroque relief textures for Templo de Santo Domingo.

Uses system Python with PIL + numpy (Blender 4.5 bundled Python omits PIL):
    /opt/anaconda3/bin/python3 scripts/blender/build_santo_domingo_textures.py

Outputs compact JPEG maps into refs/pino_suarez/tex_sd/ (gitignored, packed into GLB).
Palette strictly follows PINO_SUAREZ_FUENTES.md and Wikimedia Commons CC BY-SA refs:
  - Warm peach-cream lime stucco #ebd2b3 / convent peach #dfc1ab
  - Tower crimson-terracotta red #a6403e / dome terracotta red #be574d
  - Carved rose-brown cantera #b5968a / grey-rose stone & cross #96857f / #8c726c
  - Dark wine-red lower dado #6f3339
  - Warm rose-tan atrium flagstones #bfa18e
  - Single 512x512 art atlas: Cruz Atrial Arma Christi, Tercera Orden cartouche,
    dove stained-glass oculus, Virgin of the Rosary niche, convent fresco panels
  - Sun/star carved wooden double doors #5a3d28
"""
from __future__ import annotations

import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
PBR_SRC = ROOT / "refs" / "pbr_kit"
OUT = ROOT / "refs" / "pino_suarez" / "tex_sd"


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


def load_pbr_rgb(rel: str, size: tuple[int, int]) -> np.ndarray:
    im = Image.open(PBR_SRC / rel).convert("RGB").resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    gx = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    gy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    return np.dstack([(nx / ln) * 0.5 + 0.5, (ny / ln) * 0.5 + 0.5, (nz / ln) * 0.5 + 0.5])


def make_stucco() -> None:
    """Warm peach-cream stucco (#ebd2b3) + convent rosy-peach variant (#dfc1ab)."""
    sz = 512
    base = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)[:, :, None]
    n1 = fbm(sz, sz, seed=41, octaves=(4, 8, 16, 32))[:, :, None]
    n2 = fbm(sz, sz, seed=43, octaves=(16, 32, 64))[:, :, None]
    col = hex_rgb("#ebd2b3")[None, None, :] * (0.90 + 0.18 * (lum / max(float(lum.mean()), 0.05)))
    col *= 0.93 + 0.14 * n1 + 0.05 * (n2 - 0.5)
    # Soft vertical rainwater weathering streaks (subtle patina seen on main facade!)
    streak = fbm(sz, sz // 4, seed=47, octaves=(4, 8, 16))
    streak = np.asarray(
        Image.fromarray((streak * 255).astype(np.uint8)).resize((sz, sz), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    col -= 0.06 * np.clip(streak - 0.50, 0, 1)[:, :, None] * np.array([0.55, 0.85, 1.0], dtype=np.float32)
    save_jpg(col, OUT / "sd_stucco_512.jpg", quality=76)

    nor = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_nor_gl_1k.jpg", (256, 256))
    nor_soft = nor * 0.42 + np.array([0.5, 0.5, 1.0], dtype=np.float32)[None, None, :] * 0.58
    save_jpg(nor_soft, OUT / "sd_stucco_nor_256.jpg", quality=72)

    # Convent rosy-peach stucco (#dfc1ab)
    sz2 = 256
    b2 = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (sz2, sz2))
    l2 = (b2[:, :, 0] * 0.299 + b2[:, :, 1] * 0.587 + b2[:, :, 2] * 0.114)[:, :, None]
    n3 = fbm(sz2, sz2, seed=53, octaves=(4, 8, 16))[:, :, None]
    conv = hex_rgb("#dfc1ab")[None, None, :] * (0.90 + 0.18 * (l2 / max(float(l2.mean()), 0.05)))
    conv *= 0.93 + 0.14 * n3
    save_jpg(conv, OUT / "sd_convent_256.jpg", quality=76)


def make_crimson_and_dado() -> None:
    """Weathered colonial crimson-red tower/trim plaster (#a6403e) + deep wine dado (#6f3339)."""
    sz = 256
    base = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)[:, :, None]
    n1 = fbm(sz, sz, seed=71, octaves=(4, 8, 16, 32))[:, :, None]
    n2 = fbm(sz, sz, seed=73, octaves=(8, 16, 32))[:, :, None]
    crimson = hex_rgb("#a6403e")[None, None, :] * (0.86 + 0.24 * (lum / max(float(lum.mean()), 0.05)))
    crimson *= 0.88 + 0.22 * n1
    # Subtle chalky lime fade patches visible on weathered colonial red towers!
    chalk = np.clip(n2 - 0.62, 0.0, 1.0)
    crimson = crimson * (1.0 - chalk * 0.35) + hex_rgb("#d6b2a2")[None, None, :] * (chalk * 0.35)
    save_jpg(crimson, OUT / "sd_crimson_256.jpg", quality=78)

    dado = hex_rgb("#6f3339")[None, None, :] * (0.88 + 0.22 * (lum / max(float(lum.mean()), 0.05)))
    n3 = fbm(sz, sz, seed=79, octaves=(6, 12, 24))[:, :, None]
    dado *= 0.88 + 0.22 * n3
    yy = np.linspace(0.0, 1.0, sz)[:, None, None]
    # Faint damp splash near base (v=0 bottom in UV -> row=sz-1)
    dado *= 0.84 + 0.16 * (1.0 - yy * yy)
    save_jpg(dado, OUT / "sd_dado_256.jpg", quality=76)


def make_dome_terracotta() -> None:
    """Terracotta-red dome masonry/plaster (#be574d) with subtle meridian streaks & relief."""
    sz = 256
    base = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)[:, :, None]
    n1 = fbm(sz, sz, seed=97, octaves=(4, 8, 16, 32))[:, :, None]
    streak = fbm(sz, sz // 4, seed=101, octaves=(4, 8, 16))
    streak = np.asarray(
        Image.fromarray((streak * 255).astype(np.uint8)).resize((sz, sz), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    col = hex_rgb("#be574d")[None, None, :] * (0.86 + 0.24 * (lum / max(float(lum.mean()), 0.05)))
    col *= 0.88 + 0.20 * n1
    # Rain dark streaks & weathered darker terracotta mottling
    sm = np.clip(streak - 0.53, 0.0, 1.0)[:, :, None]
    col = col * (1.0 - sm * 0.36) + hex_rgb("#7e342e")[None, None, :] * (sm * 0.36)
    yy = np.linspace(0.0, 1.0, sz)[:, None, None]
    # Gentle crown & cornice weathering
    pat = 1.0 - 0.16 * np.exp(-((yy - 0.06) / 0.12) ** 2) - 0.14 * np.exp(-((yy - 0.96) / 0.10) ** 2)
    col *= pat
    save_jpg(col, OUT / "sd_dome_256.jpg", quality=78)

    # Subtle coursed tile/plaster normal map
    yy_i, xx_i = np.mgrid[0:sz, 0:sz]
    h = n1[:, :, 0] * 0.45 + 0.15 * np.sin(xx_i * 2.0 * math.pi / 32.0)
    save_jpg(height_to_normal(h, strength=1.5), OUT / "sd_dome_nor_256.jpg", quality=72)


def make_cantera() -> None:
    """Rose-brown Querétaro cantera (#b5968a) ashlar + grey-rose carved variant (#96857f)."""
    sz = 512
    base = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_diffuse_1k.jpg", (sz, sz))
    nor = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_nor_gl_1k.jpg", (256, 256))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)
    lum_n = lum / max(float(lum.mean()), 0.05)

    yy, xx = np.mgrid[0:sz, 0:sz]
    rows, cols = 8, 4
    rh, cw = sz / rows, sz / cols
    row_idx = (yy // rh).astype(np.int32)
    x_shift = ((row_idx % 2) * (cw * 0.5)).astype(np.float32)
    col_idx = (((xx + x_shift) % sz) // cw).astype(np.int32)
    rng = np.random.default_rng(131)
    bt = rng.uniform(0.87, 1.13, size=(rows, cols)).astype(np.float32)[row_idx % rows, col_idx % cols]
    bw = rng.uniform(-0.03, 0.03, size=(rows, cols)).astype(np.float32)[row_idx % rows, col_idx % cols]

    ry = yy % rh
    cx = (xx + x_shift) % cw
    mortar = ((ry < 2.2) | (ry > rh - 1.4) | (cx < 2.2) | (cx > cw - 1.4)).astype(np.float32)
    mortar = np.asarray(
        Image.fromarray((mortar * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)),
        dtype=np.float32,
    ) / 255.0

    rose = hex_rgb("#b5968a")
    dark = hex_rgb("#7e6158")
    n_pat = fbm(sz, sz, seed=137, octaves=(6, 12, 24))
    col = rose[None, None, :] * (0.76 + 0.26 * np.clip(lum_n, 0.5, 1.4))[:, :, None] * bt[:, :, None]
    col[:, :, 0] += bw * 0.8
    col[:, :, 2] -= bw * 0.5
    col = col * (1.0 - mortar[:, :, None] * 0.36) + dark[None, None, :] * (mortar[:, :, None] * 0.36)
    col *= 0.90 + 0.18 * n_pat[:, :, None]
    save_jpg(col, OUT / "sd_cantera_512.jpg", quality=78)

    h_small = np.asarray(
        Image.fromarray((1.0 - mortar).astype(np.float32) * 255).resize((256, 256), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    nor_m = height_to_normal(h_small, strength=1.4)
    nor_out = np.clip((nor - 0.5) * 0.72 + (nor_m - 0.5) * 0.55 + 0.5, 0.0, 1.0)
    save_jpg(nor_out, OUT / "sd_cantera_nor_256.jpg", quality=74)

    # Weathered grey-rose stone (#96857f) for sculptures, Tercera Orden trim & Cruz Atrial
    sz2 = 256
    b2 = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_diffuse_1k.jpg", (sz2, sz2))
    l2 = (b2[:, :, 0] * 0.299 + b2[:, :, 1] * 0.587 + b2[:, :, 2] * 0.114)
    l2n = l2 / max(float(l2.mean()), 0.05)
    n2 = fbm(sz2, sz2, seed=149, octaves=(6, 12, 24))
    grey = hex_rgb("#96857f")[None, None, :] * (0.78 + 0.28 * np.clip(l2n, 0.5, 1.38))[:, :, None]
    grey *= 0.88 + 0.22 * n2[:, :, None]
    save_jpg(grey, OUT / "sd_cantera_grey_256.jpg", quality=76)


def make_atrium() -> None:
    """Authentic Querétaro rectangular rose-tan cantera flagstones (lajas, NOT dogbone pavers!)."""
    sz = 512
    base = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)
    lum_n = lum / max(float(lum.mean()), 0.05)

    # Irregular running-bond rectangular lajas (10 courses x varied widths)
    h_map = np.ones((sz, sz), dtype=np.float32)
    col_mul = np.ones((sz, sz), dtype=np.float32)
    warm_shift = np.zeros((sz, sz), dtype=np.float32)
    rng = np.random.default_rng(167)
    rows = 10
    rh = sz / rows
    for r in range(rows):
        y0 = int(round(r * rh))
        y1 = int(round((r + 1) * rh))
        # Vary slab counts per row (5..8) for authentic hand-laid colonial flagstones
        n_c = int(rng.integers(5, 8))
        widths = rng.uniform(0.75, 1.35, size=n_c)
        widths = widths / widths.sum() * sz
        offset = int(rng.integers(0, sz))
        x_cur = 0.0
        for w_s in widths:
            xa = int(round(x_cur))
            xb = int(round(x_cur + w_s))
            x_cur += w_s
            tone = float(rng.uniform(0.84, 1.16))
            warm = float(rng.uniform(-0.045, 0.045))
            for x in range(xa, xb):
                xm = (x + offset) % sz
                col_mul[y0:y1, xm] = tone
                warm_shift[y0:y1, xm] = warm
                edge_x = (x - xa < 2) or (xb - 1 - x < 2)
                if edge_x:
                    h_map[y0:y1, xm] = 0.28
        h_map[max(0, y0):min(sz, y0 + 2), :] = 0.24
        h_map[max(0, y1 - 2):min(sz, y1), :] = 0.24

    mortar = np.clip((0.6 - h_map) * 2.2, 0.0, 1.0)
    mortar = np.asarray(
        Image.fromarray((mortar * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)),
        dtype=np.float32,
    ) / 255.0

    n = fbm(sz, sz, seed=163, octaves=(6, 12, 24))
    laja = hex_rgb("#bfa18e")[None, None, :] * (0.78 + 0.26 * np.clip(lum_n, 0.5, 1.35))[:, :, None] * col_mul[:, :, None]
    laja[:, :, 0] += warm_shift * 0.9
    laja[:, :, 2] -= warm_shift * 0.7
    joint = hex_rgb("#735b50")[None, None, :]
    laja = laja * (1.0 - mortar[:, :, None] * 0.55) + joint * (mortar[:, :, None] * 0.55)
    laja *= 0.88 + 0.22 * n[:, :, None]
    save_jpg(laja, OUT / "sd_atrium_512.jpg", quality=78)

    h_s = np.asarray(
        Image.fromarray((1.0 - mortar * 0.85).astype(np.float32) * 255).resize((256, 256), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    n_s = np.asarray(
        Image.fromarray((n * 255).astype(np.uint8)).resize((256, 256), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    save_jpg(height_to_normal(h_s * 0.75 + n_s * 0.25, strength=2.2), OUT / "sd_atrium_nor_256.jpg", quality=74)


def make_wood_door() -> None:
    """Carved arched wooden double doors w/ radiating star/sun coffers (Tercera Orden photo!)."""
    sz = 256
    im = Image.new("RGB", (sz, sz), hex_u8("#6e4a2f"))
    draw = ImageDraw.Draw(im)
    dk = hex_u8("#352214")
    mid = hex_u8("#5a3d28")
    hi = hex_u8("#8c6240")
    bronze = hex_u8("#9b7c54")

    # Arched upper leaf panels with 6-pointed carved sun/star medallion in each leaf!
    draw.rectangle((0, 0, sz - 1, sz - 1), fill=mid)
    for sx in (0, 128):
        draw.rectangle((sx + 5, 4, sx + 123, sz - 4), fill=hex_u8("#6e4a2f"), outline=dk, width=5)
        # Upper star/rosette panel
        cx, cy = sx + 64, 58
        draw.rectangle((sx + 14, 14, sx + 114, 108), fill=mid, outline=dk, width=4)
        for k in range(6):
            a0 = math.radians(k * 60)
            a1 = math.radians(k * 60 + 30)
            p_out = (cx + math.cos(a0) * 34, cy + math.sin(a0) * 34)
            p_in1 = (cx + math.cos(a1) * 14, cy + math.sin(a1) * 14)
            p_in2 = (cx + math.cos(a1 - math.radians(60)) * 14, cy + math.sin(a1 - math.radians(60)) * 14)
            draw.polygon([(cx, cy), p_in2, p_out, p_in1], fill=hi, outline=dk)
        draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=hi, outline=dk, width=2)
        # Mid diamond coffer
        draw.rectangle((sx + 14, 118, sx + 114, 168), fill=mid, outline=dk, width=4)
        draw.polygon([(sx + 64, 124), (sx + 106, 143), (sx + 64, 162), (sx + 22, 143)], fill=hi, outline=dk)
        # Lower slightly darker shadow/coffer (ajar doorway look!)
        draw.rectangle((sx + 14, 178, sx + 114, 244), fill=hex_u8("#2a1a10"), outline=dk, width=4)
        draw.rectangle((sx + 24, 188, sx + 104, 234), fill=hex_u8("#3c2617"), outline=mid, width=2)
        # Studs
        for px in (sx + 18, sx + 110):
            for py in (20, 102, 124, 162):
                draw.ellipse((px - 2, py - 2, px + 2, py + 2), fill=bronze)
    # Center weathered astragal seam
    draw.rectangle((124, 0, 132, sz - 1), fill=hi, outline=dk, width=2)

    arr = np.asarray(im, dtype=np.float32) / 255.0
    n = fbm(sz, sz, seed=191, octaves=(6, 16, 32))
    # Subtle wood grain streaks vertically
    yy, xx = np.mgrid[0:sz, 0:sz]
    grain = 0.5 + 0.5 * np.sin(xx * 0.45 + n * 5.0)
    arr *= 0.84 + 0.22 * n[:, :, None] + 0.06 * grain[:, :, None]
    save_jpg(arr, OUT / "sd_door_256.jpg", quality=78)


def _shade_relief(h_im: Image.Image, base_col: np.ndarray, light_gain: float = 4.6, seed: int = 211) -> np.ndarray:
    """Convert grayscale heightfield (0..255) into directional carved-stone chiaroscuro."""
    h_sm = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    gx = np.roll(h_sm, -1, axis=1) - np.roll(h_sm, 1, axis=1)
    gy = np.roll(h_sm, -1, axis=0) - np.roll(h_sm, 1, axis=0)
    shade = np.clip(0.76 - gx * light_gain - gy * (light_gain * 1.15) + (h_sm - 0.45) * 0.42, 0.34, 1.32)
    n = fbm(h_sm.shape[0], h_sm.shape[1], seed=seed, octaves=(6, 12, 24, 48))
    return np.clip(base_col * shade[:, :, None] * (0.86 + 0.26 * n[:, :, None]), 0.0, 1.0)


def make_art_atlas() -> None:
    """Single 512x512 packed art atlas for bespoke Santo Domingo focal details!

    PIL origin = top-left; Blender UV origin = bottom-left (v=0 bottom, v=1 top):
      - Q1 top-left  (x=0..256,   y=0..256   -> u=0.0..0.5, v=0.5..1.0): Cruz Atrial Arma Christi bas-relief
      - Q2 top-right (x=256..512, y=0..256   -> u=0.5..1.0, v=0.5..1.0): Tercera Orden floral cartouche + shield
      - Q3 bot-leftA (x=0..128,   y=256..384 -> u=0.0..0.25, v=0.25..0.5): Holy Spirit dove stained-glass oculus
      - Q3 bot-leftB (x=128..256, y=256..384 -> u=0.25..0.5, v=0.25..0.5): Virgin of the Rosary polychrome painting
      - Q3 bot-band  (x=0..256,   y=384..512 -> u=0.0..0.5, v=0.0..0.25): Carved stone cornice frieze
      - Q4 bot-right (x=256..512, y=256..512 -> u=0.5..1.0, v=0.0..0.5): Convent wing colonial fresco mural panel
    """
    im = Image.new("RGB", (512, 512), hex_u8("#96857f"))

    # --- Q1: Cruz Atrial Arma Christi sculpted bas-relief heightfield (256x256) ---
    h1 = Image.new("L", (256, 256), 115)
    dh1 = ImageDraw.Draw(h1)
    # Recessed border & carved inner molding
    dh1.rectangle((10, 6, 246, 250), fill=165)
    dh1.rectangle((22, 16, 234, 240), fill=88)
    dh1.rectangle((28, 22, 228, 234), outline=148, width=3)
    # Crisp carved SPQR letters (polylines, zero typos!)
    dh1.rectangle((40, 26, 216, 66), fill=138, outline=72, width=3)
    # S
    dh1.arc((54, 32, 82, 48), 110, 350, fill=235, width=5)
    dh1.arc((54, 44, 82, 60), 290, 170, fill=235, width=5)
    # P
    dh1.line((98, 32, 98, 60), fill=235, width=5)
    dh1.arc((92, 32, 122, 48), 260, 100, fill=235, width=5)
    dh1.line((98, 32, 110, 32), fill=235, width=4)
    dh1.line((98, 46, 110, 46), fill=235, width=4)
    # Q
    dh1.ellipse((132, 32, 160, 58), outline=235, width=5)
    dh1.line((148, 50, 164, 62), fill=235, width=5)
    # R
    dh1.line((176, 32, 176, 60), fill=235, width=5)
    dh1.arc((170, 32, 200, 48), 260, 100, fill=235, width=5)
    dh1.line((176, 46, 188, 46), fill=235, width=4)
    dh1.line((184, 46, 198, 60), fill=235, width=5)
    # Diagonal ladder
    dh1.line((58, 126, 188, 70), fill=225, width=7)
    dh1.line((72, 146, 202, 90), fill=225, width=7)
    for r in range(6):
        t = (r + 0.5) / 6.0
        dh1.line((58 + 130 * t, 126 - 56 * t, 72 + 130 * t, 146 - 56 * t), fill=215, width=5)
    # Crossed lance & pliers
    dh1.line((52, 176, 196, 130), fill=218, width=6)
    dh1.polygon([(192, 122), (214, 124), (196, 138)], fill=235)
    dh1.line((194, 176, 62, 138), fill=190, width=5)
    # Carved rooster (gallo)
    dh1.ellipse((94, 166, 154, 198), fill=228)
    dh1.polygon([(142, 174), (168, 156), (160, 184)], fill=228)
    dh1.polygon([(98, 172), (76, 158), (88, 184)], fill=208)
    dh1.line((116, 196, 114, 206), fill=210, width=4)
    dh1.line((132, 196, 134, 206), fill=210, width=4)
    # Ewer / chalice at base
    dh1.ellipse((92, 204, 164, 236), fill=232)
    dh1.rectangle((116, 196, 140, 210), fill=216)
    q1_arr = _shade_relief(h1, hex_rgb("#8c726c")[None, None, :], light_gain=4.8, seed=211)
    im.paste(Image.fromarray((q1_arr * 255).astype(np.uint8)), (0, 0))

    # --- Q2: Tercera Orden baroque sculpted floral cartouche & oval shield (256x256) ---
    h2 = Image.new("L", (256, 256), 95)
    dh2 = ImageDraw.Draw(h2)
    # Soft scalloped stone plaque background
    dh2.rounded_rectangle((12, 16, 244, 240), radius=34, fill=125)
    # Lush overlapping carved acanthus scrolls (360° radiating baroque foliage!)
    rng2 = np.random.default_rng(227)
    for layer_r, rad, val in ((92, 28, 175), (82, 20, 215), (72, 12, 140)):
        for k in range(16):
            ang = math.radians(k * 22.5 + float(rng2.uniform(-5, 5)))
            cx = 128 + math.cos(ang) * layer_r * 1.06
            cy = 128 + math.sin(ang) * layer_r * 0.94
            dh2.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=val)
    # Carved C-scroll volute ribs framing top & bottom corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx = 128 + sx * 86
            by = 128 + sy * 82
            dh2.ellipse((bx - 22, by - 22, bx + 22, by + 22), fill=210, outline=80, width=4)
            dh2.ellipse((bx - 10, by - 10, bx + 10, by + 10), fill=115)
    # Central smooth raised oval Dominican shield
    dh2.ellipse((78, 62, 178, 194), fill=175, outline=80, width=6)
    dh2.ellipse((94, 80, 162, 176), fill=218, outline=95, width=4)
    dh2.ellipse((108, 98, 148, 158), fill=142)
    # Dominican flory cross carved inside shield
    dh2.line((128, 102, 128, 154), fill=242, width=5)
    dh2.line((110, 128, 146, 128), fill=242, width=5)
    dh2.line((116, 114, 140, 142), fill=235, width=3)
    dh2.line((140, 114, 116, 142), fill=235, width=3)
    # Top scalloped shell crown
    dh2.pieslice((96, 6, 160, 66), 180, 360, fill=232)
    for k in range(7):
        ang = math.radians(192 + k * 26)
        dh2.line((128, 36, 128 + math.cos(ang) * 28, 36 + math.sin(ang) * 28), fill=100, width=2)
    # Blend outer corners softly toward warm stucco peach
    q2_arr = _shade_relief(h2, hex_rgb("#9e8b82")[None, None, :], light_gain=5.2, seed=223)
    yy2, xx2 = np.mgrid[0:256, 0:256].astype(np.float32)
    outer_mask = np.clip((np.abs(xx2 - 128) / 118.0) ** 4 + (np.abs(yy2 - 128) / 116.0) ** 4 - 0.85, 0.0, 1.0)
    stucco_c = hex_rgb("#ebd2b3")[None, None, :]
    q2_arr = q2_arr * (1.0 - outer_mask[:, :, None]) + stucco_c * outer_mask[:, :, None]
    im.paste(Image.fromarray((np.clip(q2_arr, 0, 1) * 255).astype(np.uint8)), (256, 0))

    # --- Q3A: Stained-glass Holy Spirit Dove oculus (128x128 @ x=0..128, y=256..384) ---
    q3a = Image.new("RGB", (256, 256), hex_u8("#1e3152"))
    d3a = ImageDraw.Draw(q3a)
    d3a.ellipse((8, 8, 248, 248), fill=hex_u8("#2a4a7a"), outline=hex_u8("#9b8880"), width=14)
    d3a.ellipse((32, 32, 224, 224), fill=hex_u8("#345588"), outline=hex_u8("#16233b"), width=5)
    for k in range(16):
        ang = math.radians(k * 22.5)
        d3a.line((128, 128, 128 + math.cos(ang) * 94, 128 + math.sin(ang) * 94), fill=hex_u8("#7698c4"), width=3)
    d3a.ellipse((82, 82, 174, 174), fill=hex_u8("#4e77ab"))
    d3a.polygon([(128, 120), (58, 92), (78, 128), (118, 134)], fill=hex_u8("#f2f4f8"), outline=hex_u8("#1f2e47"))
    d3a.polygon([(128, 120), (198, 92), (178, 128), (138, 134)], fill=hex_u8("#f2f4f8"), outline=hex_u8("#1f2e47"))
    d3a.ellipse((114, 114, 142, 150), fill=hex_u8("#f6f8fc"))
    d3a.polygon([(118, 146), (104, 176), (152, 176), (138, 146)], fill=hex_u8("#e8edf5"))
    d3a.ellipse((120, 96, 136, 114), fill=hex_u8("#ffffff"))
    im.paste(q3a.resize((128, 128), Image.LANCZOS), (0, 256))

    # --- Q3B: Virgin of the Rosary polychrome painting niche (x=128..256, y=256..384) ---
    q3b = Image.new("RGB", (256, 256), hex_u8("#8c6730"))
    d3b = ImageDraw.Draw(q3b)
    # Ornate carved dark-gold frame
    d3b.rectangle((4, 4, 252, 252), fill=hex_u8("#6e4e24"), outline=hex_u8("#382612"), width=10)
    # Deep radiant sky-blue & golden baroque arch behind Virgin
    d3b.ellipse((24, 20, 232, 236), fill=hex_u8("#2a4978"), outline=hex_u8("#c99d45"), width=10)
    d3b.ellipse((46, 36, 210, 178), fill=hex_u8("#dfbb68"))
    for k in range(16):
        ang = math.radians(k * 22.5)
        d3b.line((128, 92, 128 + math.cos(ang) * 74, 92 + math.sin(ang) * 74), fill=hex_u8("#fae7a8"), width=4)
    # Flowing cobalt-blue Marian mantle + soft ivory robe (NO smiley red arc!)
    d3b.polygon([(128, 86), (56, 224), (200, 224)], fill=hex_u8("#1e3f78"), outline=hex_u8("#0f2242"))
    d3b.polygon([(128, 108), (94, 224), (162, 224)], fill=hex_u8("#e8d4bc"))
    # Vertical draped fold shadows & delicate hanging rosary loop
    d3b.line((114, 126, 106, 222), fill=hex_u8("#c9b095"), width=4)
    d3b.line((142, 126, 150, 222), fill=hex_u8("#c9b095"), width=4)
    d3b.arc((114, 148, 142, 198), 0, 180, fill=hex_u8("#8c2d26"), width=4)
    d3b.line((128, 198, 128, 212), fill=hex_u8("#8c2d26"), width=4)
    # Warm shaded face + ivory veil + golden crown
    d3b.ellipse((106, 70, 150, 118), fill=hex_u8("#f0e4d2"))
    d3b.ellipse((114, 78, 142, 114), fill=hex_u8("#e5ba96"))
    d3b.polygon([(112, 74), (120, 56), (128, 66), (136, 56), (144, 74)], fill=hex_u8("#e8bd4c"), outline=hex_u8("#8c6724"))
    q3b = q3b.filter(ImageFilter.GaussianBlur(0.6))
    im.paste(q3b.resize((128, 128), Image.LANCZOS), (128, 256))

    # --- Q3C: Carved terracotta cornice accent (x=0..256, y=384..512) ---
    q3c = Image.new("RGB", (256, 128), hex_u8("#dfc1ab"))
    d3c = ImageDraw.Draw(q3c)
    d3c.rectangle((6, 6, 250, 122), fill=hex_u8("#9c584c"), outline=hex_u8("#5d2c28"), width=6)
    d3c.rectangle((22, 18, 234, 110), fill=hex_u8("#c4967e"), outline=hex_u8("#7a3f38"), width=4)
    for k in range(3):
        cx = 64 + k * 64
        d3c.ellipse((cx - 18, 34, cx + 18, 94), fill=hex_u8("#e5ccb0"), outline=hex_u8("#6e3630"), width=3)
    im.paste(q3c, (0, 384))

    # --- Q4: Convent wing weathered colonial fresco mural panel (256x256) ---
    q4 = Image.new("RGB", (256, 256), hex_u8("#d2a88f"))
    d4 = ImageDraw.Draw(q4)
    d4.rectangle((6, 6, 250, 250), fill=hex_u8("#b88269"), outline=hex_u8("#703a34"), width=8)
    # Soft arched colonial niche with faded ochre saintly silhouette & floral pilaster bands
    d4.pieslice((34, 24, 222, 198), 180, 360, fill=hex_u8("#8c5c4e"), outline=hex_u8("#5c322c"), width=4)
    d4.rectangle((34, 110, 222, 236), fill=hex_u8("#8c5c4e"), outline=hex_u8("#5c322c"), width=4)
    d4.pieslice((48, 38, 208, 188), 180, 360, fill=hex_u8("#b98e6b"))
    d4.polygon([(128, 72), (82, 232), (174, 232)], fill=hex_u8("#6e443d"))
    d4.ellipse((110, 56, 146, 98), fill=hex_u8("#cfa07d"))
    d4.ellipse((102, 48, 154, 102), outline=hex_u8("#e0c088"), width=3)
    for sx in (52, 204):
        for py in range(122, 226, 26):
            d4.polygon([(sx, py - 9), (sx + 9, py), (sx, py + 9), (sx - 9, py)], fill=hex_u8("#c49674"))
    q4_arr = np.asarray(q4.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    n4 = fbm(256, 256, seed=251, octaves=(6, 12, 24, 48))
    q4_arr *= 0.78 + 0.30 * n4[:, :, None]
    # Aged lime wash fading so it reads organically like the worn frescoes in Photo 1!
    peel = np.clip(n4 - 0.54, 0.0, 1.0) * 1.4
    q4_arr = q4_arr * (1.0 - peel[:, :, None] * 0.65) + hex_rgb("#dfc1ab")[None, None, :] * (peel[:, :, None] * 0.65)
    im.paste(Image.fromarray((np.clip(q4_arr, 0, 1) * 255).astype(np.uint8)), (256, 256))

    save_jpg(np.asarray(im, dtype=np.float32) / 255.0, OUT / "sd_art_atlas_512.jpg", quality=82)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_stucco()
    make_crimson_and_dado()
    make_dome_terracotta()
    make_cantera()
    make_atrium()
    make_wood_door()
    make_art_atlas()

    total = 0
    for p in sorted(OUT.iterdir()):
        sz = p.stat().st_size
        total += sz
        print(f"  {p.name:28s} {sz:8,d} bytes")
    print(f"TOTAL Santo Domingo tex_sd: {total:,d} bytes ({total/1024:.1f} KB)")


if __name__ == "__main__":
    main()
