#!/usr/bin/env python3
"""Generate the dark gray stone-slab paving texture for Plaza Constitución.

Uses system Python with PIL + numpy:
    /opt/anaconda3/bin/python3 scripts/blender/build_plaza_constitucion_textures.py

Outputs refs/plaza_constitucion/tex_256/paving_dark.jpg (gitignored, packed
into the GLB). cantera_rosa.jpg / hedge.jpg in the same folder are copies of
the plazas texture set (scripts/blender/build_plazas_textures.py).
Palette per PLAZA_CONSTITUCION_FUENTES.md: gray cantera slabs #6f6a66.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "refs" / "plaza_constitucion" / "tex_256"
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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base = np.array([0x6f, 0x6a, 0x66], dtype=np.float32) / 255.0
    noise = fbm(SIZE, SIZE, 61)
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(63)
    joint = (52, 49, 46)
    cell = 64
    for row, y in enumerate(range(0, SIZE, cell)):
        off = 32 if row % 2 else 0
        for x in range(-cell + off, SIZE + cell, cell):
            tone = 0.88 + rng.random() * 0.22
            col = tuple(int(min(255, c * tone)) for c in (base * 255))
            d.rectangle([x + 3, y + 3, x + cell - 4, y + cell - 4], fill=col)
        d.line([(0, y), (SIZE, y)], fill=joint, width=4)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.84 + 0.30 * noise)[..., None]
    u8 = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    path = OUT / "paving_dark.jpg"
    Image.fromarray(u8, mode="RGB").save(path, format="JPEG", quality=80, optimize=True)
    print(f"[CONSTEX] paving_dark.jpg ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
