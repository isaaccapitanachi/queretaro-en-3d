#!/usr/bin/env python3
"""Generate compact, HD-first PBR & foliage RGBA textures for Calle José María Pino Suárez.

Uses system Python with PIL + numpy (Blender 4.5 bundled Python omits PIL):
    /opt/anaconda3/bin/python3 scripts/blender/build_pino_suarez_textures.py

Outputs into refs/pino_suarez/tex_512/ (gitignored, packed into pino_suarez_corridor.glb).
Palette follows PINO_SUAREZ_FUENTES.md (OSM + INAH + Wikimedia Commons + visual reference).
Zero Google data/textures.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PBR_SRC = ROOT / "refs" / "pbr_kit"
OUT = ROOT / "refs" / "pino_suarez" / "tex_512"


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


def save_jpg(arr_f32: np.ndarray, path: Path, quality: int = 76) -> None:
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


def dilate_rgb_into_transparent(rgba: np.ndarray, iterations: int = 12) -> np.ndarray:
    out = rgba.copy().astype(np.float32)
    alpha = out[:, :, 3]
    mask = alpha > 16
    rgb = out[:, :, :3]
    rgb[~mask] = 0.0
    for _ in range(iterations):
        if mask.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sm = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            sr = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
            if dy == -1:
                sm[-1, :] = False
            elif dy == 1:
                sm[0, :] = False
            if dx == -1:
                sm[:, -1] = False
            elif dx == 1:
                sm[:, 0] = False
            acc[sm] += sr[sm]
            cnt[sm] += 1.0
        fill = (~mask) & (cnt > 0)
        if not fill.any():
            break
        rgb[fill] = acc[fill] / cnt[fill, None]
        mask[fill] = True
    out[:, :, :3] = np.clip(rgb, 0, 255)
    return out.astype(np.uint8)


def save_compact_rgba_png(rgba: np.ndarray, path: Path, size: int | tuple[int, int] | None = None) -> None:
    im = Image.fromarray(rgba, mode="RGBA")
    if size is not None:
        tw, th = (size, size) if isinstance(size, int) else size
        # Premultiplied-safe alpha resize
        arr = np.asarray(im, dtype=np.float32)
        a = arr[:, :, 3:4] / 255.0
        pm = np.dstack([arr[:, :, :3] * a, arr[:, :, 3:4]])
        # Resize each channel smoothly with Lanczos, un-premultiply where alpha > 0
        ch = []
        for k in range(4):
            ci = Image.fromarray(np.clip(pm[:, :, k], 0, 255).astype(np.uint8), mode="L").resize((tw, th), Image.LANCZOS)
            ch.append(np.asarray(ci, dtype=np.float32))
        an = np.maximum(ch[3] / 255.0, 1e-4)
        rgb = np.dstack([np.where(ch[3] > 6, ch[k] / an, 0.0) for k in range(3)])
        out = np.dstack([np.clip(rgb, 0, 255), np.clip(ch[3], 0, 255)]).astype(np.uint8)
        out = dilate_rgb_into_transparent(out, iterations=12)
        im = Image.fromarray(out, mode="RGBA")
    im = Image.fromarray(out, mode="RGBA") if size is not None else im
    # Keep alpha clean & quantize to compact RGBA palette (cuts PNG size ~4x while staying razor sharp!)
    q = im.quantize(colors=96, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    q.save(path, format="PNG", optimize=True)


def make_stucco_neutral() -> None:
    """Neutral weathered lime plaster diffuse (multiplied by per-building sRGB vertex color)."""
    sz = 256
    base = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)
    lum_n = np.clip((lum - float(lum.mean())) / max(float(lum.std()), 0.04), -2.5, 2.5)
    n1 = fbm(sz, sz, seed=41, octaves=(4, 8, 16, 32))
    n2 = fbm(sz, sz, seed=43, octaves=(16, 32, 64))
    n3 = fbm(sz, sz, seed=53, octaves=(32, 64))

    # Rainwater subtle vertical wash streaks
    st = fbm(sz, sz // 4, seed=47, octaves=(4, 8, 16))
    st = np.asarray(Image.fromarray((st * 255).astype(np.uint8)).resize((sz, sz), Image.BILINEAR), dtype=np.float32) / 255.0

    # Keep average ~0.95 so colonial vertex colors stay bright & sunny with visible plaster grain!
    v = 0.94 + 0.028 * lum_n + 0.06 * (n1 - 0.5) + 0.04 * (n2 - 0.5) + 0.025 * (n3 - 0.5)
    v -= 0.06 * np.clip(st - 0.52, 0.0, 1.0)
    col = np.dstack([v * 1.00, v * 0.995, v * 0.98])
    save_jpg(col, OUT / "ps_stucco_256.jpg", quality=76)

    # Combine CC0 plaster normal with fine lime trowel relief so normal map stays lively
    nor = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_nor_gl_1k.jpg", (sz, sz))
    trowel_n = height_to_normal(n1 * 0.45 + n2 * 0.35 + n3 * 0.20, strength=1.25)
    nor_s = np.clip((nor - 0.5) * 0.50 + (trowel_n - 0.5) * 0.65 + 0.5, 0.0, 1.0)
    save_jpg(nor_s, OUT / "ps_stucco_nor_256.jpg", quality=72)


def make_cantera_rose() -> None:
    """Querétaro rose-pink coursed ashlar cantera (#c79a83) for Fuente de Santo Domingo & stone frames."""
    sz = 512
    base = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_diffuse_1k.jpg", (sz, sz))
    nor = load_pbr_rgb("medieval_blocks_03/medieval_blocks_03_nor_gl_1k.jpg", (256, 256))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)
    lum_n = lum / max(float(lum.mean()), 0.05)

    yy, xx = np.mgrid[0:sz, 0:sz]
    rows, cols = 8, 4
    rh, cw = sz / rows, sz / cols
    r_idx = (yy // rh).astype(np.int32)
    x_shift = ((r_idx % 2) * (cw * 0.5)).astype(np.float32)
    c_idx = (((xx + x_shift) % sz) // cw).astype(np.int32)

    rng = np.random.default_rng(79)
    bt = rng.uniform(0.80, 1.06, size=(rows, cols)).astype(np.float32)[r_idx % rows, c_idx % cols]
    bw = rng.uniform(-0.04, 0.04, size=(rows, cols)).astype(np.float32)[r_idx % rows, c_idx % cols]

    ry = yy % rh
    cx = (xx + x_shift) % cw
    mortar = ((ry < 2.6) | (ry > rh - 1.8) | (cx < 2.6) | (cx > cw - 1.8)).astype(np.float32)
    mortar = np.asarray(Image.fromarray((mortar * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.85)), dtype=np.float32) / 255.0

    # Neutralized warm rose-stone base without underlying double-grid seams
    rose = hex_rgb("#d6b2a2")
    dark = hex_rgb("#7e5e52")
    n_pat = fbm(sz, sz, seed=83, octaves=(6, 12, 24))
    n_grain = fbm(sz, sz, seed=89, octaves=(24, 48, 96))
    col = rose[None, None, :] * (0.86 + 0.14 * np.clip(lum_n, 0.65, 1.25))[:, :, None] * bt[:, :, None]
    col *= 0.88 + 0.24 * n_grain[:, :, None]
    col[:, :, 0] += bw * 0.85
    col[:, :, 1] += bw * 0.35
    col[:, :, 2] -= bw * 0.35
    col = col * (1.0 - mortar[:, :, None] * 0.45) + dark[None, None, :] * (mortar[:, :, None] * 0.45)
    col *= 0.90 + 0.20 * n_pat[:, :, None]
    save_jpg(col, OUT / "ps_cantera_512.jpg", quality=76)

    h_s = np.asarray(Image.fromarray(((1.0 - mortar) * 255).astype(np.uint8)).resize((256, 256), Image.BILINEAR), dtype=np.float32) / 255.0
    nor_m = height_to_normal(h_s, strength=1.55)
    nor_out = np.clip((nor - 0.5) * 0.70 + (nor_m - 0.5) * 0.58 + 0.5, 0.0, 1.0)
    save_jpg(nor_out, OUT / "ps_cantera_nor_256.jpg", quality=72)


def make_bark() -> None:
    """Raw gnarled grey-brown woody bark for twisted bougainvillea trunks & pruned street trees."""
    sz = 256
    base = load_pbr_rgb("bark_willow/bark_willow_diffuse_1k.jpg", (sz, sz))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)[:, :, None]
    col = (lum * 0.65 + base * 0.35) * np.array([1.18, 1.08, 0.96], dtype=np.float32) * 1.15
    save_jpg(col, OUT / "ps_bark_256.jpg", quality=76)
    nor = load_pbr_rgb("bark_willow/bark_willow_nor_gl_1k.jpg", (sz, sz))
    save_jpg(nor, OUT / "ps_bark_nor_256.jpg", quality=72)


def make_wood_doors() -> None:
    """256x256 colonial doors atlas: left = dark wood double door, right = slate-blue paneled door."""
    im = Image.new("RGB", (256, 256), hex_u8("#4e3322"))
    d = ImageDraw.Draw(im)

    def paint_door(x0: int, bg_h: str, dk_h: str, hi_h: str, stud_h: str, transom_glass: bool = True) -> None:
        bg, dk, hi, st = hex_u8(bg_h), hex_u8(dk_h), hex_u8(hi_h), hex_u8(stud_h)
        d.rectangle((x0, 0, x0 + 127, 255), fill=bg)
        # Upper wrought-iron transom window
        if transom_glass:
            d.rectangle((x0 + 10, 10, x0 + 117, 68), fill=hex_u8("#1c2430"), outline=dk, width=3)
            for bx in range(x0 + 26, x0 + 116, 18):
                d.line((bx, 10, bx, 68), fill=hex_u8("#2a2d30"), width=3)
            d.line((x0 + 10, 39, x0 + 117, 39), fill=hex_u8("#2a2d30"), width=3)
            y_top = 76
        else:
            y_top = 12

        # Twin wood leaves with raised colonial coffers & studs
        for lx in (x0 + 6, x0 + 66):
            lw = 56
            d.rectangle((lx, y_top, lx + lw, 248), fill=bg, outline=dk, width=3)
            for ry in range(3):
                py0 = y_top + 10 + ry * ((248 - y_top - 16) // 3)
                py1 = py0 + ((248 - y_top - 16) // 3) - 10
                d.rectangle((lx + 8, py0, lx + lw - 8, py1), fill=dk, outline=hi, width=2)
                d.rectangle((lx + 13, py0 + 5, lx + lw - 13, py1 - 5), fill=bg, outline=hi, width=1)
                for sx in (lx + 11, lx + lw - 11):
                    for sy in (py0 + 3, py1 - 3):
                        d.ellipse((sx - 1, sy - 1, sx + 1, sy + 1), fill=st)
        d.line((x0 + 64, y_top, x0 + 64, 255), fill=dk, width=3)

    paint_door(0, "#4e3322", "#2b1a11", "#6d4a34", "#9a7a52", transom_glass=True)
    paint_door(128, "#5c7f9e", "#354c62", "#82a6c4", "#2a2e33", transom_glass=True)

    arr = np.asarray(im, dtype=np.float32) / 255.0
    n = fbm(256, 256, seed=137, octaves=(8, 16, 32))
    arr *= 0.88 + 0.22 * n[:, :, None]
    save_jpg(arr, OUT / "ps_wood_doors_256.jpg", quality=78)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for cand in (
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
    ):
        if Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size)
            except OSError:
                pass
    return ImageFont.load_default()


def make_signs_atlas() -> None:
    """512x256 colonial plaques atlas: street ceramic tile, orange corner plaque, UNESCO totem."""
    im = Image.new("RGB", (512, 256), hex_u8("#e8e2d8"))
    d = ImageDraw.Draw(im)

    # Top-left (0..256, 0..128): Blue-white ceramic colonial street plaque
    d.rectangle((0, 0, 255, 127), fill=hex_u8("#efeae0"))
    d.rectangle((10, 10, 245, 117), fill=hex_u8("#1e3d5c"), outline=hex_u8("#efeae0"), width=4)
    d.rectangle((18, 18, 237, 109), outline=hex_u8("#c5d4e2"), width=2)
    f_sm = _load_font(15)
    f_md = _load_font(20)
    f_lg = _load_font(24)
    d.text((128, 34), "CALLE", fill=hex_u8("#dce6ee"), font=f_sm, anchor="mm")
    d.text((128, 61), "JOSÉ MARÍA", fill=hex_u8("#ffffff"), font=f_md, anchor="mm")
    d.text((128, 88), "PINO SUÁREZ", fill=hex_u8("#ffffff"), font=f_lg, anchor="mm")

    # Bottom-left (0..256, 128..255): Small metal/slate colonial address plaque & interior poster
    d.rectangle((0, 128, 127, 255), fill=hex_u8("#b8bcc0"))
    d.rectangle((6, 134, 121, 249), fill=hex_u8("#3d4650"), outline=hex_u8("#dce0e4"), width=3)
    d.text((64, 166), "PINO SUÁREZ", fill=hex_u8("#f2eee8"), font=_load_font(13), anchor="mm")
    d.text((64, 198), "No. 59", fill=hex_u8("#ffd9a0"), font=_load_font(24), anchor="mm")
    d.text((64, 228), "CENTRO", fill=hex_u8("#c8cdd2"), font=_load_font(12), anchor="mm")

    d.rectangle((128, 128, 255, 255), fill=hex_u8("#d8cfc4"))
    d.rectangle((138, 138, 245, 245), fill=hex_u8("#efe5d6"), outline=hex_u8("#8c4434"), width=4)
    d.text((192, 178), "FONDA", fill=hex_u8("#8c3324"), font=_load_font(20), anchor="mm")
    d.text((192, 206), "CENTRO", fill=hex_u8("#3b302a"), font=_load_font(14), anchor="mm")

    # Right half (256..512, 0..255): Maroon UNESCO Patrimonio Mundial totem plaque
    d.rectangle((256, 0, 511, 255), fill=hex_u8("#6e3338"))
    d.rectangle((264, 8, 503, 247), outline=hex_u8("#8a4b50"), width=2)
    # UNESCO emblem circle
    d.ellipse((302, 24, 366, 88), outline=hex_u8("#f5ece8"), width=4)
    d.polygon([(334, 34), (356, 56), (334, 78), (312, 56)], outline=hex_u8("#f5ece8"), width=3)
    d.rectangle((326, 48, 342, 64), outline=hex_u8("#f5ece8"), width=2)
    d.text((384, 106), "ZONA DE MONUMENTOS HISTÓRICOS", fill=hex_u8("#f0dfd8"), font=_load_font(11), anchor="mm")
    d.text((384, 136), "Fuente de", fill=hex_u8("#ffffff"), font=_load_font(26), anchor="mm")
    d.text((384, 166), "Santo Domingo", fill=hex_u8("#ffffff"), font=_load_font(26), anchor="mm")
    d.line((290, 190, 478, 190), fill=hex_u8("#d8a8a2"), width=2)
    d.text((384, 210), "SIGLO XVIII · CAJA DE AGUA", fill=hex_u8("#f0dfd8"), font=_load_font(13), anchor="mm")
    d.text((384, 229), "CANTERA ROSA", fill=hex_u8("#e4c4be"), font=_load_font(12), anchor="mm")

    arr = np.asarray(im, dtype=np.float32) / 255.0
    n = fbm(256, 512, seed=173, octaves=(6, 12, 24))
    arr *= 0.94 + 0.10 * n[:, :, None]
    save_jpg(arr, OUT / "ps_signs_512x256.jpg", quality=82)


def draw_leaf(draw: ImageDraw.ImageDraw, cx: float, cy: float, length: float, width: float, ang: float, col: tuple[int, int, int, int], vein: tuple[int, int, int, int]) -> None:
    ca, sa = math.cos(ang), math.sin(ang)
    px, py = -sa, ca
    pts = [
        (cx - ca * length * 0.45, cy - sa * length * 0.45),
        (cx - ca * length * 0.10 + px * width * 0.52, cy - sa * length * 0.10 + py * width * 0.52),
        (cx + ca * length * 0.25 + px * width * 0.36, cy + sa * length * 0.25 + py * width * 0.36),
        (cx + ca * length * 0.56, cy + sa * length * 0.56),
        (cx + ca * length * 0.25 - px * width * 0.36, cy + sa * length * 0.25 - py * width * 0.36),
        (cx - ca * length * 0.10 - px * width * 0.52, cy - sa * length * 0.10 - py * width * 0.52),
    ]
    draw.polygon(pts, fill=col)
    draw.line(
        (cx - ca * length * 0.40, cy - sa * length * 0.40, cx + ca * length * 0.46, cy + sa * length * 0.46),
        fill=vein, width=2,
    )


def draw_bougainvillea_bract(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    rot: float,
    palette: list[tuple[int, int, int]],
    rng: np.random.Generator,
) -> None:
    """3-bract papery bougainvillea blossom starburst + tiny cream center floret."""
    base_col = palette[int(rng.integers(0, len(palette)))]
    dark_col = tuple(max(0, int(c * 0.72)) for c in base_col)
    for k in range(3):
        ang = rot + k * (2.0 * math.pi / 3.0) + float(rng.uniform(-0.18, 0.18))
        br = r * float(rng.uniform(0.84, 1.15))
        bw = br * float(rng.uniform(0.68, 0.88))
        ca, sa = math.cos(ang), math.sin(ang)
        px, py = -sa, ca
        bx, by = cx + ca * br * 0.52, cy + sa * br * 0.52
        pts = [
            (cx, cy),
            (bx - ca * br * 0.18 + px * bw * 0.58, by - sa * br * 0.18 + py * bw * 0.58),
            (bx + ca * br * 0.22 + px * bw * 0.44, by + sa * br * 0.22 + py * bw * 0.44),
            (bx + ca * br * 0.56, by + sa * br * 0.56),
            (bx + ca * br * 0.22 - px * bw * 0.44, by + sa * br * 0.22 - py * bw * 0.44),
            (bx - ca * br * 0.18 - px * bw * 0.58, by - sa * br * 0.18 - py * bw * 0.58),
        ]
        # Subtle per-bract shading so clusters read richly dimensional
        shade = 0.86 + 0.28 * float(rng.random())
        col = tuple(min(255, int(c * shade)) for c in base_col) + (255,)
        draw.polygon(pts, fill=col)
        draw.line((cx, cy, bx + ca * br * 0.40, by + sa * br * 0.40), fill=dark_col + (220,), width=1)
    # Tiny cream-white central trumpet floret
    fr = max(2.0, r * 0.13)
    draw.ellipse((cx - fr, cy - fr, cx + fr, cy + fr), fill=(252, 238, 214, 255))


def make_bougainvillea_card(
    out_path: Path,
    seed: int,
    blossom_hexes: list[str],
    flower_ratio: float = 0.52,
    out_size: int = 384,
) -> None:
    """Lush cascading bougainvillea RGBA alpha card rendered at 2x (768x768) -> clean cutout."""
    S = 768
    rng = np.random.default_rng(seed)
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)

    # Delicate branching woody twigs radiating outward inside card margin (leaves breathing room at edges!)
    stem_col = (84, 62, 46, 255)
    twig_tips: list[tuple[float, float]] = []
    for k in range(11):
        ang = -math.pi * 0.5 + (k - 5.0) * 0.26 + float(rng.uniform(-0.12, 0.12))
        x0, y0 = S * 0.5 + float(rng.uniform(-70, 70)), S * 0.18 + float(rng.uniform(-25, 35))
        length = float(rng.uniform(220, 440))
        x1 = np.clip(x0 + math.cos(ang + math.pi) * (-length * 0.42) + float(rng.uniform(-75, 75)), 110, S - 110)
        y1 = np.clip(y0 + length, 160, S - 95)
        draw.line((x0, y0, x1, y1), fill=stem_col, width=int(rng.integers(5, 9)))
        twig_tips.append((x0, y0))
        twig_tips.append((0.5 * (x0 + x1), 0.5 * (y0 + y1)))
        twig_tips.append((x1, y1))

    # Rich deep-to-olive green ovate leaf canopy bed (organic irregular silhouette!)
    leaf_cols = [
        (28, 52, 22, 255),
        (38, 68, 28, 255),
        (50, 86, 35, 255),
        (68, 106, 42, 255),
    ]
    n_leaves = 410
    for i in range(n_leaves):
        # Mix cluster density around organic oval/cascading mass + twig tips
        if i < 235:
            ax = float(rng.normal(S * 0.5, S * 0.20))
            ay = float(rng.normal(S * 0.49, S * 0.21))
        else:
            tx, ty = twig_tips[int(rng.integers(0, len(twig_tips)))]
            ax = tx + float(rng.normal(0, 52))
            ay = ty + float(rng.normal(0, 52))
        if math.hypot((ax - S * 0.5) / (S * 0.42), (ay - S * 0.5) / (S * 0.44)) > 0.94:
            continue
        ang = float(rng.uniform(0, math.tau))
        ln = float(rng.uniform(36, 64))
        wd = ln * float(rng.uniform(0.46, 0.64))
        col = leaf_cols[int(rng.integers(0, len(leaf_cols)))]
        # Slight vertical sunlit brightening toward upper-front half
        bright = 0.80 + 0.34 * max(0.0, 1.0 - ay / S)
        c_adj = tuple(min(255, int(c * bright)) for c in col[:3]) + (255,)
        vein = tuple(min(255, int(c * 1.18)) for c in c_adj[:3]) + (210,)
        draw_leaf(draw, ax, ay, ln, wd, ang, c_adj, vein)

    # Bursting papery 3-bract bougainvillea flower clusters!
    palette = [hex_u8(h) for h in blossom_hexes]
    n_flowers = int(280 * flower_ratio)
    for i in range(n_flowers):
        if i % 3 == 0:
            tx, ty = twig_tips[int(rng.integers(0, len(twig_tips)))]
            fx = tx + float(rng.normal(0, 58))
            fy = ty + float(rng.normal(0, 56))
        else:
            # Slightly richer blossoms around outer sunny spray edges!
            r_ang = float(rng.uniform(0, math.tau))
            r_rad = float(rng.uniform(0.08, 0.42)) * S
            fx = S * 0.5 + math.cos(r_ang) * r_rad * 0.96
            fy = S * 0.49 + math.sin(r_ang) * r_rad * 0.98
        if math.hypot((fx - S * 0.5) / (S * 0.41), (fy - S * 0.5) / (S * 0.43)) > 0.93:
            continue
        # Sub-spray of 2-3 overlapping blossoms for realistic bougainvillea panicle
        for _ in range(int(rng.integers(1, 3))):
            ox = fx + float(rng.uniform(-22, 22))
            oy = fy + float(rng.uniform(-20, 20))
            br = float(rng.uniform(16, 30))
            draw_bougainvillea_bract(draw, ox, oy, br, float(rng.uniform(0, math.tau)), palette, rng)

    arr = np.asarray(im, dtype=np.uint8)
    save_compact_rgba_png(arr, out_path, size=out_size)


def make_tree_leaf_card(out_path: Path, out_size: int = 384) -> None:
    """Rich green colonial laurel / cypress cluster card reusing leaf_cluster_laurel_512.png."""
    rgba = np.asarray(Image.open(PBR_SRC / "generated" / "leaf_cluster_laurel_512.png").convert("RGBA"), dtype=np.float32)
    h, w, _ = rgba.shape
    a = rgba[:, :, 3] / 255.0
    rgb = rgba[:, :, :3] / 255.0
    yy, xx = np.mgrid[0:h, 0:w]
    v_up = 1.0 - (yy / float(h - 1))
    n = fbm(h, w, seed=193, octaves=(6, 12, 24))
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    is_twig = np.clip((rgb[:, :, 0] - rgb[:, :, 1] + 0.03) / 0.09, 0.0, 1.0)

    # Neutral bright-ish Querétaro foliage so vertex color cleanly shifts cypress darker & laurel warmer!
    sunlit = np.clip(v_up * 0.68 + 0.34 * (n - 0.45), 0.0, 1.0)
    deep_g = np.array([0.20, 0.36, 0.16], dtype=np.float32)
    mid_g = np.array([0.36, 0.58, 0.24], dtype=np.float32)
    top_g = np.array([0.56, 0.78, 0.32], dtype=np.float32)
    lc = np.where(
        (sunlit < 0.5)[:, :, None],
        deep_g * (1.0 - (sunlit * 2.0)[:, :, None]) + mid_g * (sunlit * 2.0)[:, :, None],
        mid_g * (1.0 - ((sunlit - 0.5) * 2.0)[:, :, None]) + top_g * ((sunlit - 0.5) * 2.0)[:, :, None],
    )
    lc *= 0.78 + 0.52 * np.clip(lum, 0.12, 0.72)[:, :, None]
    twig_col = np.array([0.30, 0.22, 0.15], dtype=np.float32)
    out_rgb = lc * (1.0 - is_twig[:, :, None]) + twig_col * is_twig[:, :, None]
    out_a = np.clip((a - 0.18) / 0.50, 0.0, 1.0)
    out = np.dstack([np.clip(out_rgb, 0, 1) * 255.0, out_a * 255.0]).astype(np.uint8)
    save_compact_rgba_png(out, out_path, size=out_size)


def make_ivy_curtain(out_path: Path) -> None:
    """256x384 weeping dark-green hanging ivy vine tendrils for the pink house roofline."""
    W, H = 512, 768
    rng = np.random.default_rng(251)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)

    cols = [(32, 54, 24, 255), (46, 72, 30, 255), (62, 92, 38, 255), (80, 108, 46, 255)]
    n_strands = 24
    for i in range(n_strands):
        x = (i + 0.5) * (W / n_strands) + float(rng.uniform(-9, 9))
        x = float(np.clip(x, 20, W - 20))
        drop = H * float(rng.uniform(0.48, 0.96))
        pts = []
        steps = 20
        phase = float(rng.uniform(0, math.tau))
        amp = float(rng.uniform(5, 13))
        for st in range(steps + 1):
            t = st / steps
            px = x + math.sin(t * 5.0 + phase) * amp
            py = 6 + t * drop
            pts.append((px, py))
        draw.line(pts, fill=(58, 52, 34, 255), width=4)
        for st in range(1, steps + 1):
            px, py = pts[st]
            for side in (-1, 1):
                if rng.random() < (0.94 if st < 11 else 0.78):
                    col = cols[int(rng.integers(0, len(cols)))]
                    vein = tuple(min(255, int(c * 1.15)) for c in col[:3]) + (210,)
                    ln = float(rng.uniform(26, 48)) * (1.0 - 0.25 * (st / steps))
                    wd = ln * 0.62
                    ang = math.pi * 0.5 + side * float(rng.uniform(0.32, 1.05))
                    draw_leaf(draw, px + side * 8, py, ln, wd, ang, col, vein)

    arr = np.asarray(im, dtype=np.uint8)
    save_compact_rgba_png(arr, out_path, size=(256, 384))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_stucco_neutral()
    make_cantera_rose()
    make_bark()
    make_wood_doors()
    make_signs_atlas()
    make_bougainvillea_card(
        OUT / "ps_boug_fuchsia_384.png",
        seed=311,
        blossom_hexes=["#d41a6c", "#e83a88", "#c2155e", "#f0589c", "#b81d69"],
        flower_ratio=0.76,
        out_size=384,
    )
    make_bougainvillea_card(
        OUT / "ps_boug_purple_384.png",
        seed=419,
        blossom_hexes=["#862b99", "#a339b8", "#6f2185", "#bd52cf", "#942892"],
        flower_ratio=0.72,
        out_size=384,
    )
    make_tree_leaf_card(OUT / "ps_tree_leaf_384.png", out_size=384)
    make_ivy_curtain(OUT / "ps_ivy_curtain_256x384.png")

    total = 0
    for p in sorted(OUT.iterdir()):
        sz = p.stat().st_size
        total += sz
        print(f"  {p.name:30s} {sz:8,d} bytes")
    print(f"TOTAL Pino Suárez tex_512: {total:,d} bytes ({total/1024:.1f} KB)")


if __name__ == "__main__":
    main()
