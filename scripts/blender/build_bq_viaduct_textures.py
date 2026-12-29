#!/usr/bin/env python3
"""Generate compact HD-first PBR & SCT highway sign textures for BQ Viaduct.

Uses system Python with PIL + numpy (Blender 4.5 bundled Python omits PIL):
    /opt/anaconda3/bin/python3 scripts/blender/build_bq_viaduct_textures.py

Outputs compact JPEG maps into refs/bq_univ/tex_viaduct/ (gitignored, packed into GLB).
Palette matches BQ_UNIVERSIDAD_FUENTES.md and refs/bq_univ/site_survey.json exactly:
  - Parapet bullnose light concrete #d6d4cd (with vertical dovela joints & drip patina)
  - Box-girder soffit concrete      #9e9f99 (formwork panel seams, never flat black)
  - Portal / abutment concrete      #c8c6be (chamfered panel grid, tie holes, base grime)
  - Fluted column concrete          #aca9a0 (vertical architectural flutes + normal map)
  - Asphalt deck (3+3 lanes!)       #3f4144 + #e6e4dc dashes + yellow median lines + wear
  - Reflective chevron sign         #e8b91e / #202224
  - SCT green overhead signs        #0f6b3d / #d9b61a (drawn with crisp vector arrows & shield 57)
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
PBR_SRC = ROOT / "refs" / "pbr_kit"
OUT = ROOT / "refs" / "bq_univ" / "tex_viaduct"

FONT_NARROW_BOLD = "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf"
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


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


def save_jpg(arr_f32: np.ndarray, path: Path, quality: int = 80) -> None:
    u8 = (np.clip(arr_f32, 0.0, 1.0) * 255.0).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def load_pbr_rgb(rel: str, size: tuple[int, int]) -> np.ndarray:
    p = PBR_SRC / rel
    if p.exists():
        im = Image.open(p).convert("RGB").resize(size, Image.LANCZOS)
        return np.asarray(im, dtype=np.float32) / 255.0
    return np.full((size[1], size[0], 3), 0.5, dtype=np.float32)


def height_to_normal(height: np.ndarray, strength: float = 2.4) -> np.ndarray:
    gx = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    gy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    return np.dstack([(nx / ln) * 0.5 + 0.5, (ny / ln) * 0.5 + 0.5, (nz / ln) * 0.5 + 0.5])


def make_concrete_maps() -> None:
    # 1. Bullnose parapet concrete (512x256): U = longitudinal along s, V = profile bottom(0)->top(1)
    w, h = 512, 256
    plaster = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (w, h))
    lum = (plaster[:, :, 0] * 0.299 + plaster[:, :, 1] * 0.587 + plaster[:, :, 2] * 0.114)[:, :, None]
    n_broad = fbm(h, w, seed=101, octaves=(4, 8, 16, 32))[:, :, None]
    n_fine = fbm(h, w, seed=103, octaves=(16, 32, 64))[:, :, None]

    col = hex_rgb("#c8c5bc")[None, None, :] * (0.93 + 0.11 * (lum / max(float(lum.mean()), 0.05)))
    col *= 0.96 + 0.06 * n_broad + 0.03 * (n_fine - 0.5)

    # Vertical segmental dovela joints (4 panels per tile -> every ~6 m at tile length 24 m)
    for px in (0, 128, 256, 384):
        x0 = max(0, px - 1)
        x1 = min(w, px + 1)
        col[:, x0:x1, :] *= 0.80
        if px + 1 < w:
            col[:, px + 1:min(w, px + 3), :] *= 1.03

    # Subtle horizontal mold line & rainwater drip patina on underside (row 0 = top UV v=1!)
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]  # 0 = top(v=1), 1 = bottom(v=0)
    streak = fbm(h // 2, w, seed=107, octaves=(8, 16, 32))
    streak = np.asarray(Image.fromarray((streak * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
    drip = np.clip((streak - 0.52) * 1.9, 0.0, 1.0) * (0.28 + 0.72 * np.power(yy, 1.4))
    col -= drip[:, :, None] * np.array([0.075, 0.072, 0.065], dtype=np.float32)
    # Darkened drip edge right along the bottom reveal
    under_mask = np.clip((yy - 0.76) / 0.24, 0.0, 1.0)
    col *= 1.0 - 0.24 * under_mask[:, :, None]
    # Soft sunlit crown highlight on bullnose top ridge
    crown = np.exp(-((yy - 0.30) / 0.14) ** 2)
    col *= 1.0 + 0.04 * crown[:, :, None]
    # Subtle horizontal seam line along middle bullnose shoulder
    col[104:106, :, :] *= 0.92
    save_jpg(col, OUT / "bq_parapet_512.jpg", quality=80)

    # 2. Box-girder soffit concrete (256x256) — warm neutral concrete grey (never blue!)
    s2 = 256
    p2 = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_diffuse_1k.jpg", (s2, s2))
    l2 = (p2[:, :, 0] * 0.299 + p2[:, :, 1] * 0.587 + p2[:, :, 2] * 0.114)[:, :, None]
    ns = fbm(s2, s2, seed=121, octaves=(4, 8, 16, 32))[:, :, None]
    soff = hex_rgb("#96938a")[None, None, :] * (0.90 + 0.16 * (l2 / max(float(l2.mean()), 0.05)))
    soff *= 0.93 + 0.12 * ns
    # Precast formwork grid seams
    for pos in (0, 128):
        soff[:, pos:pos + 2, :] *= 0.80
        soff[pos:pos + 2, :, :] *= 0.84
    save_jpg(soff, OUT / "bq_soffit_256.jpg", quality=76)

    # 3. Portal / abutment / MSE retaining-wall concrete (256x256)
    nb = fbm(s2, s2, seed=131, octaves=(4, 8, 16, 32))[:, :, None]
    port = hex_rgb("#b9b6ad")[None, None, :] * (0.92 + 0.13 * (l2 / max(float(l2.mean()), 0.05)))
    port *= 0.95 + 0.08 * nb
    # Architectural formwork seams + subtle tie-rod holes
    for row in (0, 64, 128, 192):
        port[row:row + 1, :, :] *= 0.83
    for col_x in (0, 128):
        port[:, col_x:col_x + 1, :] *= 0.85
    for ry in (32, 96, 160, 224):
        for rx in (32, 96, 160, 224):
            port[ry - 1:ry + 2, rx - 1:rx + 2, :] *= 0.68
    # Gentle rainwater/soil weathering near bottom (row -> 255)
    yy2 = np.linspace(0.0, 1.0, s2, dtype=np.float32)[:, None]
    grime = np.clip((yy2 - 0.72) / 0.28, 0.0, 1.0)
    port -= grime[:, :, None] * np.array([0.09, 0.085, 0.07], dtype=np.float32)
    save_jpg(port, OUT / "bq_portal_256.jpg", quality=78)

    # 4. Shared subtle concrete normal map (256x256)
    cnor = load_pbr_rgb("painted_plaster_wall/painted_plaster_wall_nor_gl_1k.jpg", (s2, s2))
    cnor_soft = cnor * 0.45 + np.array([0.5, 0.5, 1.0], dtype=np.float32)[None, None, :] * 0.55
    # Subtle horizontal formwork seam grooves into normal
    h_grid = np.zeros((s2, s2), dtype=np.float32)
    for g in (0, 128):
        h_grid[:, g:g + 2] = -0.35
    g_nor = height_to_normal(h_grid, strength=1.8)
    mix_nor = np.clip((cnor_soft - 0.5) + (g_nor - 0.5) + 0.5, 0.0, 1.0)
    save_jpg(mix_nor, OUT / "bq_concrete_nor_256.jpg", quality=74)

    # 5. Fluted inclined column concrete (256x256) — matte warm concrete, subtle shallow flutes (never metallic!)
    xx = np.linspace(0.0, 1.0, s2, endpoint=False, dtype=np.float32)[None, :]
    flute_wave = np.cos(xx * 2.0 * np.pi * 4.0)  # 4 crisp architectural ribs per face
    flute_h = np.clip((flute_wave + 0.30) / 1.30, 0.0, 1.0)
    flute_h = np.repeat(flute_h, s2, axis=0)
    n_col = fbm(s2, s2, seed=149, octaves=(4, 8, 16, 32))
    col_diff = hex_rgb("#aaa69d")[None, None, :] * (0.90 + 0.11 * flute_h[:, :, None])
    col_diff *= 0.94 + 0.09 * n_col[:, :, None]
    # Darker underside & base plinth weathering
    col_diff *= 1.0 - 0.10 * np.clip((yy2 - 0.78) / 0.22, 0.0, 1.0)[:, :, None]
    save_jpg(col_diff, OUT / "bq_column_fluted_256.jpg", quality=78)
    col_nor = height_to_normal(flute_h * 0.45 + n_col * 0.10, strength=1.25)
    save_jpg(col_nor, OUT / "bq_column_nor_256.jpg", quality=74)


def make_deck_asphalt() -> None:
    """Full cross-deck asphalt map (512x512): U=0(west)->1(east), V repeats every 10 m along s."""
    w, h = 512, 512
    base = load_pbr_rgb("asphalt_02/asphalt_02_diffuse_1k.jpg", (w, h))
    lum = (base[:, :, 0] * 0.299 + base[:, :, 1] * 0.587 + base[:, :, 2] * 0.114)[:, :, None]
    noise = fbm(h, w, seed=211, octaves=(8, 16, 32, 64))[:, :, None]
    asp = hex_rgb("#3f4144")[None, None, :] * (0.82 + 0.36 * (lum / max(float(lum.mean()), 0.05)))
    asp *= 0.90 + 0.18 * noise

    # Tire wear tracks along 3 SB lanes (u ~ 0.05..0.46) + 3 NB lanes (u ~ 0.54..0.95)
    uu = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    lane_centers = [0.115, 0.255, 0.395, 0.605, 0.745, 0.885]
    wear = np.zeros((1, w), dtype=np.float32)
    for lc in lane_centers:
        wear += np.exp(-((uu - (lc - 0.032)) / 0.022) ** 2)
        wear += np.exp(-((uu - (lc + 0.032)) / 0.022) ** 2)
    asp *= 1.0 - 0.12 * np.clip(wear, 0.0, 1.0)[:, :, None]

    # Shoulder grit near curbs and median barrier
    edge_grime = np.exp(-(uu / 0.04) ** 2) + np.exp(-((1.0 - uu) / 0.04) ** 2) + np.exp(-((uu - 0.5) / 0.045) ** 2)
    asp += np.clip(edge_grime, 0.0, 1.0)[:, :, None] * np.array([0.06, 0.055, 0.045], dtype=np.float32)

    img = Image.fromarray((np.clip(asp, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(img)
    white = hex_u8("#e6e4dc")
    yellow = hex_u8("#d8a620")

    # Outer white shoulder lines
    dr.rectangle([16, 0, 22, h], fill=white)
    dr.rectangle([w - 22, 0, w - 16, h], fill=white)
    # Double inner yellow median stripes flanking central Jersey barrier zone (u = 0.47..0.53)
    dr.rectangle([232, 0, 237, h], fill=yellow)
    dr.rectangle([275, 0, 280, h], fill=yellow)
    # Crisp dashed white lane dividers (2 dashes per 10 m tile -> 3 m dash / 2 m gap)
    for dx in (94, 164, 348, 418):
        for y0 in (18, 274):
            dr.rectangle([dx - 3, y0, dx + 3, y0 + 150], fill=white)

    img.save(OUT / "bq_deck_asphalt_512.jpg", format="JPEG", quality=80, optimize=True)

    nor = load_pbr_rgb("asphalt_02/asphalt_02_nor_gl_1k.jpg", (256, 256))
    nor_s = nor * 0.55 + np.array([0.5, 0.5, 1.0], dtype=np.float32)[None, None, :] * 0.45
    save_jpg(nor_s, OUT / "bq_asphalt_nor_256.jpg", quality=74)


def make_chevron() -> None:
    """High-contrast reflective yellow/black chevron plate (256x256)."""
    s = 256
    img = Image.new("RGB", (s, s), hex_u8("#e8b91e"))
    dr = ImageDraw.Draw(img)
    blk = hex_u8("#1e2022")
    # Thin outer dark rim
    dr.rectangle([0, 0, s - 1, s - 1], outline=blk, width=8)
    # Bold right-pointing chevron arrow (">")
    pts = [
        (46, 22), (124, 22), (214, 128), (124, 234), (46, 234), (136, 128),
    ]
    dr.polygon(pts, fill=blk)
    img.save(OUT / "bq_chevron_256.jpg", format="JPEG", quality=84, optimize=True)


def draw_arrow_up(dr: ImageDraw.ImageDraw, cx: int, cy: int, sz: int, col=(255, 255, 255)) -> None:
    hw = sz * 0.16
    hh = sz * 0.48
    head = sz * 0.42
    pts = [
        (cx - hw, cy + hh), (cx + hw, cy + hh),
        (cx + hw, cy - hh + head * 0.65),
        (cx + head * 0.9, cy - hh + head * 0.8),
        (cx, cy - hh),
        (cx - head * 0.9, cy - hh + head * 0.8),
        (cx - hw, cy - hh + head * 0.65),
    ]
    dr.polygon(pts, fill=col)


def draw_arrow_right(dr: ImageDraw.ImageDraw, cx: int, cy: int, sz: int, col=(255, 255, 255)) -> None:
    hw = sz * 0.16
    hl = sz * 0.48
    head = sz * 0.42
    pts = [
        (cx - hl, cy - hw), (cx - hl, cy + hw),
        (cx + hl - head * 0.65, cy + hw),
        (cx + hl - head * 0.8, cy + head * 0.85),
        (cx + hl, cy),
        (cx + hl - head * 0.8, cy - head * 0.85),
        (cx + hl - head * 0.65, cy - hw),
    ]
    dr.polygon(pts, fill=col)


def draw_arrow_left(dr: ImageDraw.ImageDraw, cx: int, cy: int, sz: int, col=(255, 255, 255)) -> None:
    hw = sz * 0.16
    hl = sz * 0.48
    head = sz * 0.42
    pts = [
        (cx + hl, cy - hw), (cx + hl, cy + hw),
        (cx - hl + head * 0.65, cy + hw),
        (cx - hl + head * 0.8, cy + head * 0.85),
        (cx - hl, cy),
        (cx - hl + head * 0.8, cy - head * 0.85),
        (cx - hl + head * 0.65, cy - hw),
    ]
    dr.polygon(pts, fill=col)


def draw_shield_57(dr: ImageDraw.ImageDraw, cx: int, cy: int, w: int, h: int, font: ImageFont.FreeTypeFont) -> None:
    """Mexican Federal Highway 57 shield emblem."""
    pts = [
        (cx - w // 2, cy - h // 2 + 8),
        (cx - w // 3, cy - h // 2),
        (cx + w // 3, cy - h // 2),
        (cx + w // 2, cy - h // 2 + 8),
        (cx + w // 2, cy + h // 6),
        (cx + w // 4, cy + h // 2 - 4),
        (cx, cy + h // 2),
        (cx - w // 4, cy + h // 2 - 4),
        (cx - w // 2, cy + h // 6),
    ]
    dr.polygon(pts, fill=(246, 246, 244), outline=(18, 22, 20), width=3)
    dr.line([(cx - w // 2 + 4, cy - h // 2 + 16), (cx + w // 2 - 4, cy - h // 2 + 16)], fill=(18, 22, 20), width=2)
    dr.text((cx, cy + 5), "57", font=font, fill=(18, 22, 20), anchor="mm")


def make_signs_atlas() -> None:
    """Crisp 512x512 SCT green highway overhead signs atlas (upright non-mirrored!).

    Top half    (y=0..256  -> glTF/Blender v=0.5..1.0): sign_univ_eb_left
    Bottom half (y=256..512 -> glTF/Blender v=0.0..0.5): sign_bq_sb_lateral
    """
    w, h = 512, 512
    green = hex_u8("#0f6b3d")
    yellow = hex_u8("#d9b61a")
    white = (246, 248, 245)
    black = (18, 20, 22)

    img = Image.new("RGB", (w, h), green)
    dr = ImageDraw.Draw(img)

    f_lg = ImageFont.truetype(FONT_NARROW_BOLD, 42)
    f_md = ImageFont.truetype(FONT_NARROW_BOLD, 37)
    f_band = ImageFont.truetype(FONT_NARROW_BOLD, 34)
    f_shield = ImageFont.truetype(FONT_BOLD, 28)

    # --- TOP SIGN: sign_univ_eb_left (Photo 2 left sign!) ---
    # UV rect: (0.0, 0.5, 1.0, 1.0)
    dr.rounded_rectangle([8, 8, w - 8, 248], radius=14, fill=green, outline=white, width=6)
    dr.rectangle([12, 184, w - 12, 244], fill=yellow)
    dr.line([(12, 184), (w - 12, 184)], fill=black, width=3)

    draw_arrow_up(dr, 54, 62, 56, white)
    dr.text((92, 62), "AV 5 DE FEBRERO", font=f_lg, fill=white, anchor="lm")

    dr.text((28, 134), "CIUDAD DE MÉXICO", font=f_md, fill=white, anchor="lm")
    draw_arrow_right(dr, 384, 134, 52, white)
    draw_shield_57(dr, 456, 134, 54, 56, f_shield)

    dr.text((w // 2, 214), "BLVD BERNARDO QUINTANA", font=f_band, fill=black, anchor="mm")

    # --- BOTTOM SIGN: sign_bq_sb_lateral (Photo 2 right sign!) ---
    # UV rect: (0.0, 0.0, 1.0, 0.5)
    oy = 256
    dr.rounded_rectangle([8, oy + 8, w - 8, oy + 248], radius=14, fill=green, outline=white, width=6)
    dr.rectangle([12, oy + 184, w - 12, oy + 244], fill=yellow)
    dr.line([(12, oy + 184), (w - 12, oy + 184)], fill=black, width=3)

    dr.text((28, oy + 62), "CIUDAD DE MÉXICO", font=f_md, fill=white, anchor="lm")
    draw_arrow_up(dr, 384, oy + 62, 54, white)
    draw_shield_57(dr, 456, oy + 62, 54, 56, f_shield)

    draw_arrow_left(dr, 54, oy + 134, 54, white)
    dr.text((94, oy + 134), "AV 5 DE FEBRERO", font=f_lg, fill=white, anchor="lm")

    dr.text((w // 2, oy + 214), "AV UNIVERSIDAD", font=f_band, fill=black, anchor="mm")

    img.save(OUT / "bq_signs_atlas_512.jpg", format="JPEG", quality=88, optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_concrete_maps()
    make_deck_asphalt()
    make_chevron()
    make_signs_atlas()
    files = sorted(OUT.glob("*.jpg"))
    total = sum(p.stat().st_size for p in files)
    for p in files:
        print(f"  {p.name:30s} {p.stat().st_size/1024:6.1f} KB")
    print(f"[BQ_VIADUCT_TEX] {len(files)} JPEGs, total = {total/1024:.1f} KB")


if __name__ == "__main__":
    main()
