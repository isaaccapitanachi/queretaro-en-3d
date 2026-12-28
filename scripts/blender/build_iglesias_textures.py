#!/usr/bin/env python3
"""Generate the packed 256px JPEG textures for the three church heroes
(Catedral HÉROE-14, Santa Clara HÉROE-15, San Agustín HÉROE-16).

Uses system Python with PIL + numpy:
    /opt/anaconda3/bin/python3 scripts/blender/build_iglesias_textures.py

New textures (this script):
  refs/catedral/tex_256/tezontle.jpg      dark red-brown volcanic stone, petate weave
  refs/*/tex_256/stucco_crema.jpg         warm cream plaster (shared by the three)
  refs/santa_clara/tex_256/talavera.jpg   blue/white floral tile (dome cladding)
  refs/san_agustin/tex_256/sillar.jpg     ashlar blocks, rose-grey cantera
  refs/san_agustin/tex_256/grecas.jpg     white/blue geometric greca tiles (dome)
Copies of the shared sets are placed per hero folder:
  cantera_rosa.jpg (from refs/plazas), cantera_gris.jpg (from refs/teatro_republica).
All outputs are gitignored refs; the GLB builders pack them into the exports.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
S = 256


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


def noise_speckle(base_rgb, seed, amp=0.13, grain=0.05):
    rng = np.random.default_rng(seed)
    base = np.array(base_rgb, dtype=np.float32) / 255.0
    n = fbm(S, S, seed)
    g = rng.random((S, S)).astype(np.float32)
    arr = np.zeros((S, S, 3), dtype=np.float32)
    for c in range(3):
        arr[..., c] = base[c] * (1.0 - amp + 2 * amp * n) * (1.0 - grain + 2 * grain * g)
    return Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))


def save(img, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="JPEG", quality=86, optimize=True)
    print(f"[IGLTEX] {path.relative_to(ROOT)} ({path.stat().st_size:,} bytes)")


def tezontle():
    # dark reddish-brown porous volcanic stone in a petate (woven strip) pattern
    img = noise_speckle((0x74, 0x3d, 0x2e), 201, amp=0.16, grain=0.09)
    d = ImageDraw.Draw(img)
    step = 32
    for y in range(0, S, step):
        shade = 1.0 if (y // step) % 2 else 0.86
        d.rectangle([0, y, S, y + step], outline=(52, 28, 20), width=2)
        for x in range(0, S, step):
            inset = 3 if (x // step) % 2 else 1
            d.rectangle([x + inset, y + 2, x + step - inset, y + step - 2],
                        fill=(int(116 * shade), int(61 * shade), int(46 * shade)))
    return img


def stucco_crema():
    return noise_speckle((0xe6, 0xd7, 0xb8), 211, amp=0.06, grain=0.035)


def talavera(seed=221, grecas=False):
    img = Image.new("RGB", (S, S), (238, 240, 244))
    d = ImageDraw.Draw(img)
    blue = (38, 78, 150)
    light = (120, 165, 205)
    step = 64
    rng = np.random.default_rng(seed)
    for ty in range(0, S, step):
        for tx in range(0, S, step):
            d.rectangle([tx, ty, tx + step, ty + step], outline=(150, 150, 155), width=2)
            cx, cy = tx + step // 2, ty + step // 2
            if grecas:
                # geometric stepped fret
                for k, r in enumerate((26, 18, 10)):
                    col = blue if k % 2 == 0 else light
                    d.rectangle([cx - r, cy - r, cx + r, cy + r], outline=col, width=4)
                for (ox, oy) in ((18, 18), (18, -18), (-18, 18), (-18, -18)):
                    d.ellipse([cx + ox - 5, cy + oy - 5, cx + ox + 5, cy + oy + 5], fill=blue)
            else:
                # floral star motif
                for a in range(8):
                    ang = a * 3.14159 / 4
                    ex, ey = cx + 20 * np.cos(ang), cy + 20 * np.sin(ang)
                    d.ellipse([ex - 7, ey - 7, ex + 7, ey + 7], outline=blue, width=3)
                d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=blue)
                for (ox, oy) in ((0, 0), (32, 0), (-32, 0), (0, 32), (0, -32)):
                    if 0 <= cx + ox < S and 0 <= cy + oy < S:
                        d.ellipse([cx + ox - 4, cy + oy - 4, cx + ox + 4, cy + oy + 4], fill=light)
            # corner quarter dots like hand-painted tiles
            for (ox, oy) in ((8, 8), (step - 8, 8), (8, step - 8), (step - 8, step - 8)):
                d.ellipse([tx + ox - 3, ty + oy - 3, tx + ox + 3, ty + oy + 3], fill=light)
    jitter = rng.random((S, S)).astype(np.float32) * 10 - 5
    arr = np.asarray(img, dtype=np.float32) + jitter[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def sillar():
    img = noise_speckle((0xb3, 0x96, 0x84), 231, amp=0.08, grain=0.05)
    d = ImageDraw.Draw(img)
    joint = (96, 78, 66)
    row_h = 42
    for y in range(0, S + row_h, row_h):
        d.line([(0, y), (S, y)], fill=joint, width=3)
        off = 42 if (y // row_h) % 2 else 0
        for x in range(-off, S + 84, 84):
            d.line([(x, y), (x, y + row_h)], fill=joint, width=3)
    return img


def main():
    dirs = {
        "cat": ROOT / "refs" / "catedral" / "tex_256",
        "sc": ROOT / "refs" / "santa_clara" / "tex_256",
        "sa": ROOT / "refs" / "san_agustin" / "tex_256",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    save(tezontle(), dirs["cat"] / "tezontle.jpg")
    crema = stucco_crema()
    for k in ("cat", "sc", "sa"):
        save(crema, dirs[k] / "stucco_crema.jpg")
    save(talavera(), dirs["sc"] / "talavera.jpg")
    save(sillar(), dirs["sa"] / "sillar.jpg")
    save(talavera(seed=241, grecas=True), dirs["sa"] / "grecas.jpg")
    # shared copies
    src_rosa = ROOT / "refs" / "plazas" / "tex_256" / "cantera_rosa.jpg"
    src_gris = ROOT / "refs" / "teatro_republica" / "tex_256" / "cantera_gris.jpg"
    for k in ("sc", "sa"):
        shutil.copyfile(src_rosa, dirs[k] / "cantera_rosa.jpg")
        print(f"[IGLTEX] copied cantera_rosa -> {dirs[k].name}")
    shutil.copyfile(src_gris, dirs["cat"] / "cantera_gris.jpg")
    print("[IGLTEX] copied cantera_gris -> catedral")


if __name__ == "__main__":
    main()
