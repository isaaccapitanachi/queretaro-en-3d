#!/usr/bin/env python3
"""Generate the coat-of-arms plaque texture for the Palacio Municipal hero.

Uses system Python with PIL + numpy:
    /opt/anaconda3/bin/python3 scripts/blender/build_palacio_textures.py

Outputs refs/palacio_municipal/tex_256/plaque_escudo.jpg (gitignored, packed
into the GLB): pink-cantera panel with a carved shield motif and the lettering
PALACIO MUNICIPAL. cantera_rosa.jpg in the same folder is a copy of the plazas
texture set (scripts/blender/build_plazas_textures.py) — the palace facade is
rusticated pink cantera, so the ashlar texture carries the elevation.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "refs" / "palacio_municipal" / "tex_256"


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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    w, h = 512, 320
    base = np.array([0xc3, 0x9a, 0x7d], dtype=np.float32) / 255.0
    noise = fbm(h, w, 131)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[..., c] = base[c] * (0.88 + 0.22 * noise)
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    # ashlar joints like rusticated cantera
    for x in range(0, w, 128):
        d.line([(x, 0), (x, h)], fill=(163, 127, 99), width=3)
    d.line([(0, h // 2), (w, h // 2)], fill=(163, 127, 99), width=3)
    # shield motif (carved look: dark outline, light inner)
    cx, cy = w // 2, 118
    shield = [(cx - 52, cy - 62), (cx + 52, cy - 62), (cx + 52, cy + 18),
              (cx + 30, cy + 58), (cx, cy + 74), (cx - 30, cy + 58), (cx - 52, cy + 18)]
    d.polygon(shield, outline=(122, 88, 66), width=5)
    inner = [(cx - 40, cy - 50), (cx + 40, cy - 50), (cx + 40, cy + 14),
             (cx + 22, cy + 46), (cx, cy + 60), (cx - 22, cy + 46), (cx - 40, cy + 14)]
    d.polygon(inner, outline=(122, 88, 66), width=3)
    d.line([(cx, cy - 50), (cx, cy + 58)], fill=(122, 88, 66), width=3)
    d.ellipse([cx - 13, cy - 34, cx + 13, cy - 2], outline=(122, 88, 66), width=3)
    for sgn in (-1, 1):  # flanking scroll curls
        d.arc([cx + sgn * 130 - 34, cy - 44, cx + sgn * 130 + 34, cy + 10], start=200, end=520,
              fill=(122, 88, 66), width=4)
    font_path = "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"
    try:
        font = ImageFont.truetype(font_path, 40)
    except OSError:
        font = ImageFont.load_default()
    text = "PALACIO MUNICIPAL"
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    x = (w - tw) // 2
    y = 228
    d.text((x + 2, y + 2), text, font=font, fill=(228, 214, 196))
    d.text((x, y), text, font=font, fill=(92, 66, 48))
    path = OUT / "plaque_escudo.jpg"
    img.save(path, format="JPEG", quality=85, optimize=True)
    print(f"[PALTEX] plaque_escudo.jpg ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
