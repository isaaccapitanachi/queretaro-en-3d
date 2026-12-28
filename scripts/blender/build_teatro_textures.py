#!/usr/bin/env python3
"""Generate compact HD-first diffuse textures for the Teatro de la República hero.

Uses system Python with PIL + numpy:
    /opt/anaconda3/bin/python3 scripts/blender/build_teatro_textures.py

Outputs 256px JPEGs into refs/teatro_republica/tex_256/ (gitignored, packed
into the GLB). Palette per TEATRO_REPUBLICA_FUENTES.md: white stucco with
subtle mottling, and the stone frieze lettering "TEATRO DE LA REPUBLICA".
cantera_gris.jpg in the same folder is a copy of the Teresitas texture set
(scripts/blender/build_teresitas_textures.py).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "refs" / "teatro_republica" / "tex_256"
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
    print(f"[TEATEX] {name} ({path.stat().st_size:,} bytes)")


def stucco_blanco():
    """White lime stucco, softly mottled with faint warm gray variation."""
    base = np.array([0xf2, 0xef, 0xe9], dtype=np.float32) / 255.0
    n1 = fbm(SIZE, SIZE, 111)
    n2 = fbm(SIZE, SIZE, 112)
    arr = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    tone = 0.92 + 0.12 * n1 + 0.05 * (n2 - 0.5)
    warm = np.array([0.96, 0.93, 0.87], dtype=np.float32)
    for c in range(3):
        arr[..., c] = base[c] * (tone * 0.8 + 0.2) + (warm[c] - base[c]) * (1 - tone) * 0.4
    save_jpg(np.clip(arr, 0, 1), "stucco_blanco.jpg")


def plaque_rotulo():
    """Stone frieze band with dark serif lettering TEATRO DE LA REPUBLICA."""
    w, h = 1024, 128
    base = np.array([0x8d, 0x85, 0x7c], dtype=np.float32) / 255.0
    noise = fbm(h, w, 121)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[..., c] = base[c] * (0.88 + 0.22 * noise)
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for x in range(0, w, 170):
        d.line([(x, 0), (x, h)], fill=(111, 106, 102), width=3)
    font_path = "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"
    try:
        font = ImageFont.truetype(font_path, 62)
    except OSError:
        font = ImageFont.load_default()
    text = "TEATRO DE LA REPUBLICA"
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    x = (w - tw) // 2
    y = (h - (bbox[3] - bbox[1])) // 2 - bbox[1]
    d.text((x + 2, y + 2), text, font=font, fill=(210, 204, 190))
    d.text((x, y), text, font=font, fill=(38, 34, 30))
    save_jpg(np.asarray(img, dtype=np.float32) / 255.0, "plaque_teatro.jpg", quality=85)


def main():
    stucco_blanco()
    plaque_rotulo()
    print(f"[TEATEX] done -> {OUT}")


if __name__ == "__main__":
    main()
