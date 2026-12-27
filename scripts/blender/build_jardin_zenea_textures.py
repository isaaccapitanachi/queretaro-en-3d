#!/usr/bin/env python3
"""Generate compact HD-first diffuse textures for the Jardín Zenea hero.

Uses system Python with PIL + numpy (Blender 4.5 bundled Python omits PIL):
    /opt/anaconda3/bin/python3 scripts/blender/build_jardin_zenea_textures.py

Outputs 256px JPEGs into refs/jardin_zenea/tex_256/ (gitignored, packed into GLB).
Palette follows JARDIN_ZENEA_FUENTES.md (verified in Wikimedia photos 2026-12-27):
  - Temple walls: vivid terracotta red stucco #b04a36 (NOT cream)
  - Tower/portals/kiosk: pink cantera ashlar #c39a7d with #a37f63 mortar
  - Nave roof: sandy cream #d9c9a8
  - Jardineras: dark green hedge #33502c + flower band (red/pink/gold dots)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "refs" / "jardin_zenea" / "tex_256"
SIZE = 256


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32) / 255.0


def fbm(h: int, w: int, seed: int) -> np.ndarray:
    """Tileable-ish fractal noise via wrapped grids."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    weight = 1.0
    wsum = 0.0
    for freq in (4, 8, 16, 32):
        gh, gw = freq, max(2, int(round(freq * w / h)))
        g = rng.random((gh, gw)).astype(np.float32)
        gp = np.pad(g, ((1, 1), (1, 1)), mode="wrap")
        im = Image.fromarray((gp * 255).astype(np.uint8), mode="L")
        up = im.resize((w + int(round(2 * w / gw)), h + int(round(2 * h / gh))), Image.BICUBIC)
        ox, oy = int(round(w / gw)), int(round(h / gh))
        acc += np.asarray(up.crop((ox, oy, ox + w, oy + h)), dtype=np.float32) / 255.0 * weight
        weight *= 0.52
        wsum += weight
    return acc / max(wsum, 1e-6)


def save_jpg(arr: np.ndarray, name: str, quality: int = 80) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    u8 = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(OUT / name, format="JPEG", quality=quality, optimize=True)
    print(f"[ZENEATEX] {name} ({(OUT / name).stat().st_size:,} bytes)")


def cantera_rosa() -> None:
    """Pink quarry-stone ashlar: staggered blocks with darker mortar joints."""
    base = hex_rgb("#c39a7d")
    noise = fbm(SIZE, SIZE, 11)
    block_h, block_w = 32, 64
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(7)
    mortar = tuple((hex_rgb("#a37f63") * 255).astype(int))
    for row, y in enumerate(range(0, SIZE, block_h)):
        off = (block_w // 2) if row % 2 else 0
        for x in range(-block_w + off, SIZE + block_w, block_w):
            tone = 0.90 + rng.random() * 0.18
            col = tuple(int(min(255, c * tone)) for c in (base * 255))
            d.rectangle([x + 2, y + 2, x + block_w - 3, y + block_h - 3], fill=col)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.82 + 0.36 * noise)[..., None]
    arr -= np.array(mortar, dtype=np.float32) / 255.0 * 0.0  # mortar already drawn
    save_jpg(arr, "cantera_rosa.jpg")


def stucco_rojo() -> None:
    """Terracotta-red painted stucco with soft mottling and faint streaks."""
    base = hex_rgb("#b04a36")
    n1 = fbm(SIZE, SIZE, 21)
    n2 = fbm(SIZE, SIZE, 22)
    arr = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    tone = 0.78 + 0.38 * n1 + 0.10 * (n2 - 0.5)
    dark = hex_rgb("#8f3a2b")
    for c in range(3):
        arr[..., c] = base[c] * (tone * 0.85 + 0.15) + dark[c] * (1 - tone) * 0.35
    # faint vertical weathering streaks
    streak = fbm(SIZE, SIZE, 23)
    arr *= (0.94 + 0.10 * streak)[..., None]
    save_jpg(arr, "stucco_rojo.jpg")


def roof_cream() -> None:
    """Sandy cream roof tiles: soft horizontal rows over mottled base."""
    base = hex_rgb("#d9c9a8")
    noise = fbm(SIZE, SIZE, 31)
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    shade = tuple((hex_rgb("#bda87f") * 255).astype(int))
    for y in range(0, SIZE, 21):
        d.line([(0, y), (SIZE, y)], fill=shade, width=3)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.86 + 0.24 * noise)[..., None]
    save_jpg(arr, "roof_cream.jpg")


def hedge() -> None:
    """Clipped dark-green hedge: dense leaf blobs."""
    base = hex_rgb("#33502c")
    noise = fbm(SIZE, SIZE, 41)
    rng = np.random.default_rng(43)
    arr = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    lite = hex_rgb("#4c7038")
    for c in range(3):
        arr[..., c] = base[c] * (0.75 + 0.55 * noise) + lite[c] * np.clip(noise - 0.55, 0, None) * 0.8
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = rng.integers(0, SIZE, 2)
        r = int(rng.integers(2, 6))
        tone = 0.8 + rng.random() * 0.5
        col = tuple(int(min(255, c * tone)) for c in (hex_rgb("#44682f") * 255))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    save_jpg(np.asarray(img, dtype=np.float32) / 255.0, "hedge.jpg")


def flowers() -> None:
    """Flower band: green ground with bougainvillea red/pink and marigold dots."""
    base = hex_rgb("#3a5c2e")
    noise = fbm(SIZE, SIZE, 51)
    arr = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    for c in range(3):
        arr[..., c] = base[c] * (0.8 + 0.4 * noise)
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(53)
    palette = ["#c23b5e", "#d94f70", "#e8863a", "#e8b13c", "#a83a50", "#7ba23f"]
    for _ in range(1500):
        x, y = rng.integers(0, SIZE, 2)
        r = int(rng.integers(1, 4))
        col = Image.new("RGB", (1, 1))
        hexcol = palette[int(rng.integers(0, len(palette)))]
        rgb = tuple(int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
        d.ellipse([x - r, y - r, x + r, y + r], fill=rgb)
    save_jpg(np.asarray(img, dtype=np.float32) / 255.0, "flowers.jpg")


def main() -> None:
    cantera_rosa()
    stucco_rojo()
    roof_cream()
    hedge()
    flowers()
    print(f"[ZENEATEX] done -> {OUT}")


if __name__ == "__main__":
    main()
