#!/usr/bin/env python3
"""Generate compact HD-first diffuse textures for the Puerta La Victoria hero.

Uses system Python with PIL + numpy:
    /opt/anaconda3/bin/python3 scripts/blender/build_puerta_textures.py

Outputs 256px JPEGs into refs/puerta_victoria/tex_256/ (gitignored, packed
into the GLB). Palette per PUERTA_VICTORIA_FUENTES.md: light gray facade
panels, dark blue photovoltaic cells, mid-gray track paving.
hedge.jpg in the same folder is a copy of the plazas texture set.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "refs" / "puerta_victoria" / "tex_256"
SIZE = 256


def fbm(h, w, seed):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    weight, wsum = 1.0, 0.0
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


def save_jpg(arr, name, quality=82):
    OUT.mkdir(parents=True, exist_ok=True)
    u8 = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    path = OUT / name
    Image.fromarray(u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)
    print(f"[PUETEX] {name} ({path.stat().st_size:,} bytes)")


def panel_light():
    """Light gray aluminum composite facade panels with fine dark joints."""
    base = np.array([0xe8, 0xe6, 0xe1], dtype=np.float32) / 255.0
    noise = fbm(SIZE, SIZE, 81)
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(83)
    joint = (168, 164, 156)
    cw, ch = 64, 85
    for row, y in enumerate(range(0, SIZE, ch)):
        off = 32 if row % 2 else 0
        for x in range(-cw + off, SIZE + cw, cw):
            tone = 0.94 + rng.random() * 0.10
            col = tuple(int(min(255, c * tone)) for c in (base * 255))
            d.rectangle([x + 2, y + 2, x + cw - 3, y + ch - 3], fill=col)
        d.line([(0, y), (SIZE, y)], fill=joint, width=2)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.93 + 0.12 * noise)[..., None]
    save_jpg(arr, "panel_light.jpg")


def solar_dark():
    """Photovoltaic array: dark blue-black cells with thin silver busbars."""
    base = np.array([0x23, 0x2c, 0x3d], dtype=np.float32) / 255.0
    noise = fbm(SIZE, SIZE, 91)
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(93)
    cw, ch = 42, 42
    for y in range(0, SIZE, ch):
        for x in range(0, SIZE, cw):
            tone = 0.85 + rng.random() * 0.35
            col = tuple(int(min(255, c * tone)) for c in ((0x2c, 0x3a, 0x52)))
            d.rectangle([x + 2, y + 2, x + cw - 3, y + ch - 3], fill=col)
            d.line([(x + cw // 2, y + 3), (x + cw // 2, y + ch - 4)], fill=(150, 160, 175), width=1)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.88 + 0.22 * noise)[..., None]
    save_jpg(arr, "solar_dark.jpg")


def paving_mid():
    """Mid-gray stone slabs for the pedestrian track floor."""
    base = np.array([0x8a, 0x85, 0x7e], dtype=np.float32) / 255.0
    noise = fbm(SIZE, SIZE, 101)
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(103)
    joint = (104, 99, 94)
    cell = 64
    for row, y in enumerate(range(0, SIZE, cell)):
        off = 32 if row % 2 else 0
        for x in range(-cell + off, SIZE + cell, cell):
            tone = 0.90 + rng.random() * 0.18
            col = tuple(int(min(255, c * tone)) for c in (base * 255))
            d.rectangle([x + 3, y + 3, x + cell - 4, y + cell - 4], fill=col)
        d.line([(0, y), (SIZE, y)], fill=joint, width=3)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.86 + 0.26 * noise)[..., None]
    save_jpg(arr, "paving_mid.jpg")


def main():
    panel_light()
    solar_dark()
    paving_mid()
    print(f"[PUETEX] done -> {OUT}")


if __name__ == "__main__":
    main()
