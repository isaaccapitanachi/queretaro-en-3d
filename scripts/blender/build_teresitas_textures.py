#!/usr/bin/env python3
"""Generate compact HD-first diffuse textures for the Teresitas hero.

Uses system Python with PIL + numpy:
    /opt/anaconda3/bin/python3 scripts/blender/build_teresitas_textures.py

Outputs 256px JPEGs into refs/teresitas/tex_256/ (gitignored, packed into GLB).
Palette per TERESITAS_CONSERVATORIO_FUENTES.md:
  - Gray-blue cantera ashlar #8d857c for the neoclassical temple facade/portico
  - Gold-letter plaques "CURIA DIOCESANA" / "CONSERVATORIO DE MUSICA"
cantera_rosa.jpg in the same folder is a copy of the plazas texture set
(scripts/blender/build_plazas_textures.py).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "refs" / "teresitas" / "tex_256"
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
        ox, oy = int(round(w / gw)), int(round(h / gw))
        acc += np.asarray(up.crop((ox, oy, ox + w, oy + h)), dtype=np.float32) / 255.0 * weight
        weight *= 0.52
        wsum += weight
    return acc / max(wsum, 1e-6)


def save_jpg(arr, name, quality=82):
    OUT.mkdir(parents=True, exist_ok=True)
    u8 = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    path = OUT / name
    Image.fromarray(u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)
    print(f"[TERETEX] {name} ({path.stat().st_size:,} bytes)")


def cantera_gris():
    """Gray-blue ashlar blocks (large courses) with darker mortar joints."""
    base = np.array([0x8d, 0x85, 0x7c], dtype=np.float32) / 255.0
    noise = fbm(SIZE, SIZE, 71)
    img = Image.new("RGB", (SIZE, SIZE), tuple((base * 255).astype(int)))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(73)
    block_h, block_w = 42, 85
    for row, y in enumerate(range(0, SIZE, block_h)):
        off = (block_w // 2) if row % 2 else 0
        for x in range(-block_w + off, SIZE + block_w, block_w):
            tone = 0.86 + rng.random() * 0.24
            col = tuple(int(min(255, c * tone)) for c in (base * 255))
            d.rectangle([x + 2, y + 2, x + block_w - 3, y + block_h - 3], fill=col)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr *= (0.82 + 0.36 * noise)[..., None]
    save_jpg(arr, "cantera_gris.jpg")


def plaque(name, lines, w=512, h=160, bg=(0x9a, 0x76, 0x5f)):
    """Stone plaque with gold serif lettering."""
    noise = fbm(h, w, 79)
    base = np.array(bg, dtype=np.float32) / 255.0
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[..., c] = base[c] * (0.86 + 0.26 * noise)
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    # stone course joints
    for x in range(0, w, 128):
        d.line([(x, 0), (x, h)], fill=tuple(int(v * 0.82) for v in bg), width=3)
    d.line([(0, h // 2), (w, h // 2)], fill=tuple(int(v * 0.82) for v in bg), width=3)
    font_path = "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"
    try:
        font = ImageFont.truetype(font_path, 44)
    except OSError:
        font = ImageFont.load_default()
    gold = (227, 200, 120)
    shadow = (70, 52, 36)
    total_h = len(lines) * 52
    y = (h - total_h) // 2
    for line in lines:
        bbox = d.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        x = (w - tw) // 2
        d.text((x + 2, y + 2), line, font=font, fill=shadow)
        d.text((x, y), line, font=font, fill=gold)
        y += 52
    save_jpg(np.asarray(img, dtype=np.float32) / 255.0, name)


def main():
    cantera_gris()
    plaque("plaque_curia.jpg", ["CURIA", "DIOCESANA"])
    plaque("plaque_conservatorio.jpg", ["CONSERVATORIO", "DE MUSICA"])
    print(f"[TERETEX] done -> {OUT}")


if __name__ == "__main__":
    main()
