#!/usr/bin/env python3
"""Build Monumento a Ignacio Pérez ("El jinete del destino") GLB for Glorieta Corregidora x Universidad.

Verified open-source reference:
  - public/data/monumentos_centro.json: OSM node 10777195069 ("Monumento Ignacio Pérez", x=-917.3, z=-636.7)
  - Real sculpture by Juan Francisco Velasco y Perdomo: dynamic bronze equestrian statue of Ignacio Pérez
    galloping north toward San Miguel de Allende / Dolores Hidalgo (Sept 13, 1810), mounted on a stepped
    octagonal cantera stone pedestal with commemorative bronze plaques, centered inside a circular stone
    fountain basin with water and bronze spout nozzles.

Exports (glTF 2.0 Y-up, front = -Z, doubleSided = false on ALL materials):
  - public/models/monumento_ignacio_perez.glb (<= 250 KB, target ~110-180 KB)

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
    --python scripts/blender/build_monumento_ignacio_perez.py
"""
from __future__ import annotations

import math
import os
import struct
import tempfile
import zlib
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
OUT_GLB = ROOT / "public" / "models" / "monumento_ignacio_perez.glb"
PREVIEW_DIR = Path("/Users/user/.gemini/antigravity/brain/7cc97333-3921-47f1-b044-4fa59dd78d35/scratch")

# Note: Blender uses Z-up, front = -Y (maps to glTF Y-up, front = -Z via export_yup=True).


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _write_png_rgb(path: str, rgb_uint8: np.ndarray) -> None:
    h, w, _ = rgb_uint8.shape
    raw = b"".join(b"\x00" + rgb_uint8[y].tobytes() for y in range(h))
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as fp:
        fp.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def make_packed_jpeg_image(name: str, rgb_uint8: np.ndarray, colorspace: str = "sRGB", quality: int = 80) -> bpy.types.Image:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf_png:
        png_path = tf_png.name
    try:
        _write_png_rgb(png_path, np.ascontiguousarray(rgb_uint8))
        loaded = bpy.data.images.load(png_path, check_existing=False)
        loaded.name = name
        loaded.colorspace_settings.name = colorspace
        loaded.pack()
        return loaded
    finally:
        try:
            os.unlink(png_path)
        except OSError:
            pass


def value_noise_2d(h: int, w: int, freq: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.random((freq, freq), dtype=np.float32)
    y = np.linspace(0, freq, h, endpoint=False)
    x = np.linspace(0, freq, w, endpoint=False)
    iy = np.floor(y).astype(np.int32)
    ix = np.floor(x).astype(np.int32)
    fy = (y - iy)[:, None]
    fx = (x - ix)[None, :]
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    iy1 = (iy + 1) % freq
    ix1 = (ix + 1) % freq
    v00 = grid[iy[:, None], ix[None, :]]
    v10 = grid[iy[:, None], ix1[None, :]]
    v01 = grid[iy1[:, None], ix[None, :]]
    v11 = grid[iy1[:, None], ix1[None, :]]
    return (v00 * (1 - fx) + v10 * fx) * (1 - fy) + (v01 * (1 - fx) + v11 * fx) * fy


def gen_cantera_tex(size: int = 256) -> bpy.types.Image:
    n1 = value_noise_2d(size, size, 6, 101)
    n2 = value_noise_2d(size, size, 16, 202)
    n3 = value_noise_2d(size, size, 40, 303)
    f = n1 * 0.50 + n2 * 0.32 + n3 * 0.18
    # Warm Querétaro pink-beige cantera stone
    base = np.zeros((size, size, 3), dtype=np.float32)
    base[:, :, 0] = 196.0 + (f - 0.5) * 34.0
    base[:, :, 1] = 166.0 + (f - 0.5) * 30.0
    base[:, :, 2] = 142.0 + (f - 0.5) * 26.0
    # Subtle ashlar masonry courses
    yy, xx = np.mgrid[0:size, 0:size]
    row = yy // 32
    offset = (row % 2) * 32
    mortar_h = (yy % 32) < 2
    mortar_v = ((xx + offset) % 64) < 2
    mortar = mortar_h | mortar_v
    base[mortar] *= 0.80
    # Light mineral flecks
    rng = np.random.default_rng(77)
    speck = (rng.random((size, size, 1)) - 0.5) * 14.0
    return make_packed_jpeg_image("CanteraRosadaTex", np.clip(base + speck, 0, 255).astype(np.uint8), "sRGB", quality=80)


def gen_bronze_tex(size: int = 128) -> bpy.types.Image:
    n1 = value_noise_2d(size, size, 5, 404)
    n2 = value_noise_2d(size, size, 14, 505)
    f = n1 * 0.62 + n2 * 0.38
    # Rich patinated antique monument bronze (warm sunlit gold-brown + subtle verdigris crevices)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 104.0 + f * 62.0
    rgb[:, :, 1] = 84.0 + f * 48.0
    rgb[:, :, 2] = 58.0 + f * 30.0
    verdigris = np.clip((0.36 - f) * 1.9, 0.0, 0.42)
    rgb[:, :, 0] = rgb[:, :, 0] * (1 - verdigris) + 74.0 * verdigris
    rgb[:, :, 1] = rgb[:, :, 1] * (1 - verdigris) + 124.0 * verdigris
    rgb[:, :, 2] = rgb[:, :, 2] * (1 - verdigris) + 102.0 * verdigris
    return make_packed_jpeg_image("BronzePatinaTex", np.clip(rgb, 0, 255).astype(np.uint8), "sRGB", quality=82)


def gen_water_tex(size: int = 128) -> bpy.types.Image:
    yy, xx = np.mgrid[0:size, 0:size]
    dx = (xx - size * 0.5) / (size * 0.5)
    dy = (yy - size * 0.5) / (size * 0.5)
    r = np.sqrt(dx * dx + dy * dy)
    rip = 0.5 + 0.5 * np.sin(r * 28.0) * np.exp(-r * 0.9)
    n = value_noise_2d(size, size, 8, 606)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 36.0 + rip * 26.0 + n * 12.0
    rgb[:, :, 1] = 84.0 + rip * 38.0 + n * 16.0
    rgb[:, :, 2] = 104.0 + rip * 44.0 + n * 18.0
    return make_packed_jpeg_image("FountainWaterTex", np.clip(rgb, 0, 255).astype(np.uint8), "sRGB", quality=78)


def make_tex_mat(name: str, img: bpy.types.Image, metallic: float, roughness: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "REPEAT"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_solid_mat(name: str, color: tuple[float, float, float], metallic: float, roughness: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def box_uv_face(f: bmesh.types.BMFace, uv_layer, scale: float = 0.45) -> None:
    n = f.normal
    ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
    for lp in f.loops:
        co = lp.vert.co
        if az >= ax and az >= ay:
            lp[uv_layer].uv = (co.x * scale, co.y * scale)
        elif ax >= ay:
            lp[uv_layer].uv = (co.y * scale, co.z * scale)
        else:
            lp[uv_layer].uv = (co.x * scale, co.z * scale)


def add_lathe(
    bm: bmesh.types.BMesh,
    uv_layer,
    profile_rz: list[tuple[float, float]],
    segs: int,
    rot_offset: float = 0.0,
    cap_bottom: bool = False,
    cap_top: bool = False,
    smooth: bool = False,
    uv_scale: float = 0.42,
) -> None:
    rings: list[list[bmesh.types.BMVert]] = []
    for r, z in profile_rz:
        ring = []
        for i in range(segs):
            a = rot_offset + (i / segs) * math.tau
            ring.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, z)))
        rings.append(ring)

    # Outward winding check: profile usually ascends or wraps outside CCW
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            v0, v1, v2, v3 = r0[i], r0[ni], r1[ni], r1[i]
            if (v0.co - v1.co).length < 1e-5 and (v2.co - v3.co).length < 1e-5:
                continue
            try:
                f = bm.faces.new((v0, v1, v2, v3))
                f.smooth = smooth
                f.normal_update()
                u0, u1 = (i / segs) * 4.0 * uv_scale * max(1.0, r0[0].co.length), ((i + 1) / segs) * 4.0 * uv_scale * max(1.0, r0[0].co.length)
                v_0, v_1 = profile_rz[k][1] * uv_scale, profile_rz[k + 1][1] * uv_scale
                for lp, uv in zip(f.loops, ((u0, v_0), (u1, v_0), (u1, v_1), (u0, v_1))):
                    lp[uv_layer].uv = uv
            except ValueError:
                pass

    if cap_bottom and profile_rz[0][0] > 1e-4:
        f = bm.faces.new(list(reversed(rings[0])))
        f.smooth = False
        box_uv_face(f, uv_layer, uv_scale)
    if cap_top and profile_rz[-1][0] > 1e-4:
        f = bm.faces.new(rings[-1])
        f.smooth = False
        box_uv_face(f, uv_layer, uv_scale)


def add_box(
    bm: bmesh.types.BMesh,
    uv_layer,
    center: Vector,
    size: Vector,
    rot: Matrix | None = None,
    uv_scale: float = 0.5,
    smooth: bool = False,
) -> None:
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size.x, size.y, size.z, 1.0)))
    xf = Matrix.Translation(center) @ (rot if rot is not None else Matrix.Identity(4))
    vmap = {v: bm.verts.new(xf @ v.co) for v in tmp.verts}
    for f in tmp.faces:
        nf = bm.faces.new([vmap[v] for v in f.verts])
        nf.smooth = smooth
        nf.normal_update()
        box_uv_face(nf, uv_layer, uv_scale)
    tmp.free()


def catmull_rom(pts: list[tuple[Vector, float, float]], samples_per_seg: int = 3) -> list[tuple[Vector, float, float]]:
    if len(pts) < 3:
        return pts
    out: list[tuple[Vector, float, float]] = []
    n = len(pts)
    for i in range(n - 1):
        p0, rx0, rz0 = pts[max(0, i - 1)]
        p1, rx1, rz1 = pts[i]
        p2, rx2, rz2 = pts[i + 1]
        p3, rx3, rz3 = pts[min(n - 1, i + 2)]
        steps = samples_per_seg if i < n - 2 else samples_per_seg + 1
        for s in range(steps):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            def cr(a, b, c, d):
                return 0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3)
            pos = Vector((cr(p0.x, p1.x, p2.x, p3.x), cr(p0.y, p1.y, p2.y, p3.y), cr(p0.z, p1.z, p2.z, p3.z)))
            rx = max(0.012, cr(rx0, rx1, rx2, rx3))
            rz = max(0.012, cr(rz0, rz1, rz2, rz3))
            out.append((pos, rx, rz))
    return out


def add_loft(
    bm: bmesh.types.BMesh,
    uv_layer,
    sections: list[tuple[Vector, float, float]],
    segs: int = 10,
    cap_start: bool = True,
    cap_end: bool = True,
    smooth: bool = True,
    subdiv: int = 1,
    up_hint: Vector | None = None,
) -> None:
    """Build a closed smooth elliptical tube along `sections` = [(center, rx, ry_depth), ...]."""
    pts = catmull_rom(sections, subdiv) if subdiv > 1 and len(sections) >= 3 else sections
    hint = up_hint if up_hint is not None else Vector((0.0, 0.0, 1.0))

    rings: list[list[bmesh.types.BMVert]] = []
    prev_n = None
    for i, (p, rx, ry) in enumerate(pts):
        if i == 0:
            tan = pts[1][0] - pts[0][0]
        elif i == len(pts) - 1:
            tan = pts[-1][0] - pts[-2][0]
        else:
            tan = pts[i + 1][0] - pts[i - 1][0]
        tan = tan.normalized() if tan.length > 1e-6 else Vector((0.0, -1.0, 0.0))

        # Keep consistent lateral (X-ish) & dorsal/up frame to avoid twist!
        ref_x = Vector((1.0, 0.0, 0.0))
        if abs(tan.dot(ref_x)) > 0.90:
            side = hint.cross(tan).normalized()
        else:
            side = (ref_x - tan * ref_x.dot(tan)).normalized()
        up = tan.cross(side).normalized()
        if prev_n is not None and up.dot(prev_n) < 0:
            up = -up
            side = -side
        prev_n = up

        ring = []
        for s in range(segs):
            a = (s / segs) * math.tau
            offset = side * (math.cos(a) * rx) + up * (math.sin(a) * ry)
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    # Check radial winding orientation on first ring so normals face strictly outward!
    v_test_c = pts[0][0]
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
            f.smooth = smooth
            f.normal_update()
            # Ensure normal points outward from tube axis
            mid_axis = 0.5 * (pts[i][0] + pts[i + 1][0])
            if f.normal.dot(f.calc_center_median() - mid_axis) < 0:
                f.normal_flip()
            u0, u1 = s / segs, (s + 1) / segs
            vv0, vv1 = i * 0.25, (i + 1) * 0.25
            for lp, uv in zip(f.loops, ((u0, vv0), (u1, vv0), (u1, vv1), (u0, vv1))):
                lp[uv_layer].uv = uv

    if cap_start:
        f = bm.faces.new(list(reversed(rings[0])))
        f.smooth = smooth
        f.normal_update()
        out_dir = (pts[0][0] - pts[1][0]).normalized()
        if f.normal.dot(out_dir) < 0:
            f.normal_flip()
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.5)
    if cap_end:
        f = bm.faces.new(rings[-1])
        f.smooth = smooth
        f.normal_update()
        out_dir = (pts[-1][0] - pts[-2][0]).normalized()
        if f.normal.dot(out_dir) < 0:
            f.normal_flip()
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.5)


def add_mirror_loft(bm, uv_layer, sections, segs=8, subdiv=1):
    add_loft(bm, uv_layer, sections, segs=segs, subdiv=subdiv)
    mir = [(Vector((-p.x, p.y, p.z)), rx, ry) for p, rx, ry in sections]
    add_loft(bm, uv_layer, mir, segs=segs, subdiv=subdiv)


def make_obj(name: str, bm: bmesh.types.BMesh, mat: bpy.types.Material) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def build_monument() -> list[bpy.types.Object]:
    reset_scene()

    cantera_img = gen_cantera_tex(256)
    bronze_img = gen_bronze_tex(128)
    water_img = gen_water_tex(128)

    cantera_mat = make_tex_mat("MonCanteraMat", cantera_img, metallic=0.02, roughness=0.84)
    cantera_dark_mat = make_solid_mat("MonCanteraTrimMat", (0.58, 0.46, 0.37), metallic=0.02, roughness=0.88)
    bronze_mat = make_tex_mat("MonBronzeMat", bronze_img, metallic=0.76, roughness=0.36)
    plaque_mat = make_solid_mat("MonPlaqueMat", (0.28, 0.21, 0.14), metallic=0.72, roughness=0.40)
    water_mat = make_tex_mat("MonFountainWaterMat", water_img, metallic=0.10, roughness=0.12)

    bm_stone = bmesh.new(); uv_s = bm_stone.loops.layers.uv.new("UVMap")
    bm_trim = bmesh.new(); uv_t = bm_trim.loops.layers.uv.new("UVMap")
    bm_bronze = bmesh.new(); uv_b = bm_bronze.loops.layers.uv.new("UVMap")
    bm_plaque = bmesh.new(); uv_p = bm_plaque.loops.layers.uv.new("UVMap")
    bm_water = bmesh.new(); uv_w = bm_water.loops.layers.uv.new("UVMap")

    # ------------------------------------------------------------------
    # 1. Circular Fountain Basin (outer R = 3.85 m, base slightly buried)
    # ------------------------------------------------------------------
    basin_segs = 28
    # Note: minY exported = 0.000 (keep outer basin floor at z=0.00 with subtle rim)
    basin_profile = [
        (3.86, 0.00),
        (3.86, 0.56),
        (3.96, 0.60),
        (3.96, 0.69),
        (3.40, 0.69),
        (3.38, 0.56),
        (3.36, 0.14),
        (2.08, 0.14),
    ]
    add_lathe(bm_stone, uv_s, basin_profile, segs=basin_segs, cap_bottom=True, smooth=True, uv_scale=0.36)

    # Outer dark stone lower water-ring molding
    add_lathe(bm_trim, uv_t, [(3.91, 0.00), (3.91, 0.16), (3.87, 0.22)], segs=basin_segs, smooth=True)

    # Water disc inside basin (y = 0.48 m)
    water_verts = []
    for i in range(basin_segs):
        a = (i / basin_segs) * math.tau
        water_verts.append(bm_water.verts.new((math.cos(a) * 3.40, math.sin(a) * 3.40, 0.48)))
    wf = bm_water.faces.new(water_verts)
    wf.smooth = True
    for lp in wf.loops:
        lp[uv_w].uv = (lp.vert.co.x / 6.8 + 0.5, lp.vert.co.y / 6.8 + 0.5)

    # 4 bronze fountain spout jets seated on inner basin wall
    for k in range(4):
        ang = k * math.pi * 0.5 + math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(bm_bronze, uv_b, Vector((ca * 3.28, sa * 3.28, 0.54)), Vector((0.20, 0.10, 0.12)),
                rot=Matrix.Rotation(ang, 4, "Z"), uv_scale=1.0)
        add_loft(bm_bronze, uv_b, [
            (Vector((ca * 3.20, sa * 3.20, 0.56)), 0.036, 0.036),
            (Vector((ca * 2.95, sa * 2.95, 0.66)), 0.024, 0.024),
        ], segs=6, subdiv=1)

    # ------------------------------------------------------------------
    # 2. Stepped Octagonal Cantera Pedestal (y = 0.00 -> 4.38 m)
    # ------------------------------------------------------------------
    oct_rot = math.pi / 8.0
    pedestal_profile = [
        (2.18, 0.00),
        (2.18, 0.52),
        (1.98, 0.58),
        (1.98, 0.96),
        (1.72, 1.06),
        (1.66, 1.24),
        (1.42, 1.32),
        (1.24, 3.68),
        (1.34, 3.74),
        (1.66, 3.92),
        (1.72, 4.18),
        (1.46, 4.24),
        (1.46, 4.38),
    ]
    add_lathe(bm_stone, uv_s, pedestal_profile, segs=8, rot_offset=oct_rot, cap_top=True, smooth=False, uv_scale=0.45)

    # Dark stone base collar & upper frieze band
    add_lathe(bm_trim, uv_t, [(1.99, 0.94), (1.74, 1.05), (1.74, 1.15), (1.44, 1.28)], segs=8, rot_offset=oct_rot)
    add_lathe(bm_trim, uv_t, [(1.30, 3.62), (1.48, 3.72), (1.69, 3.88), (1.69, 3.96)], segs=8, rot_offset=oct_rot)

    # 4 corner pilasters framing the tapered shaft
    for k in range(4):
        ang = k * math.pi * 0.5 + math.pi * 0.25
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(bm_trim, uv_t, Vector((ca * 1.28, sa * 1.28, 2.50)), Vector((0.36, 0.24, 2.34)),
                rot=Matrix.Rotation(ang, 4, "Z"), uv_scale=0.55)

    # 4 inset bronze commemorative plaques on cardinal faces (-Y front = North)
    for k in range(4):
        ang = k * math.pi * 0.5
        ca, sa = math.cos(ang), math.sin(ang)
        rm = Matrix.Rotation(ang, 4, "Z")
        w_pl = 1.05 if k == 3 else 0.90  # front face slightly wider
        add_box(bm_plaque, uv_p, Vector((ca * 1.25, sa * 1.25, 2.48)), Vector((0.08, w_pl, 1.22)), rot=rm)
        add_box(bm_bronze, uv_b, Vector((ca * 1.29, sa * 1.29, 2.48)), Vector((0.04, w_pl - 0.14, 1.02)), rot=rm)
        # Sculptural horizontal relief lines simulating inscription
        for lz in (2.78, 2.60, 2.42, 2.24):
            lw = (w_pl - 0.30) * (1.0 if lz == 2.78 else 0.78)
            add_box(bm_plaque, uv_p, Vector((ca * 1.315, sa * 1.315, lz)), Vector((0.025, lw, 0.06)), rot=rm)

    # ------------------------------------------------------------------
    # 3. Sculpted Bronze Crag Base (sits cleanly on pedestal top z = 4.38 m)
    # ------------------------------------------------------------------
    base_z = 4.38
    add_box(bm_bronze, uv_b, Vector((0.0, 0.0, base_z + 0.10)), Vector((1.75, 2.85, 0.22)), uv_scale=0.7)
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, 1.25, base_z + 0.20)), 0.70, 0.18),
        (Vector((0.0, 0.35, base_z + 0.42)), 0.74, 0.28),
        (Vector((0.0, -0.75, base_z + 0.24)), 0.66, 0.18),
        (Vector((0.0, -1.30, base_z + 0.14)), 0.56, 0.12),
    ], segs=10, subdiv=2)

    # ------------------------------------------------------------------
    # 4. Dynamic Bronze Equestrian Statue ("El jinete del destino", facing -Y / North!)
    # ------------------------------------------------------------------
    H = base_z + 0.42  # = 4.80 m datum for horse plinth top

    # 4a. Horse muscular torso (surging forward -Y, pitched upward ~18 deg)
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, 1.15, H + 1.08)), 0.24, 0.26),   # rump tail root
        (Vector((0.0, 0.78, H + 1.26)), 0.44, 0.46),   # hindquarters
        (Vector((0.0, 0.25, H + 1.24)), 0.42, 0.44),   # barrel / saddle waist
        (Vector((0.0, -0.35, H + 1.38)), 0.46, 0.50),  # deep ribcage
        (Vector((0.0, -0.82, H + 1.56)), 0.40, 0.48),  # powerful chest
        (Vector((0.0, -1.06, H + 1.72)), 0.28, 0.36),  # neck root
    ], segs=10, subdiv=2)

    # 4b. Arched surging neck & mane crest
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, -0.88, H + 1.62)), 0.30, 0.36),
        (Vector((0.0, -1.16, H + 1.98)), 0.25, 0.32),
        (Vector((0.0, -1.34, H + 2.34)), 0.20, 0.26),
        (Vector((0.0, -1.42, H + 2.52)), 0.16, 0.20),
    ], segs=9, subdiv=2)
    # Sweeping mane ridge along dorsal neck
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, -0.78, H + 1.98)), 0.08, 0.14),
        (Vector((0.0, -1.02, H + 2.28)), 0.09, 0.16),
        (Vector((0.0, -1.24, H + 2.56)), 0.08, 0.12),
        (Vector((0.0, -1.38, H + 2.66)), 0.06, 0.08),
    ], segs=6, subdiv=2)

    # 4c. Sculpted equine head (nose angled downward-forward into wind) + ears
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, -1.32, H + 2.50)), 0.17, 0.20),  # cranium
        (Vector((0.0, -1.52, H + 2.40)), 0.15, 0.18),  # jaw / eyes
        (Vector((0.0, -1.78, H + 2.24)), 0.11, 0.13),  # nasal bridge
        (Vector((0.0, -1.98, H + 2.12)), 0.09, 0.11),  # flared muzzle
    ], segs=8, subdiv=2)
    for sx in (-1.0, 1.0):
        add_loft(bm_bronze, uv_b, [
            (Vector((sx * 0.11, -1.36, H + 2.60)), 0.045, 0.045),
            (Vector((sx * 0.14, -1.24, H + 2.78)), 0.022, 0.024),
        ], segs=5, subdiv=1)

    # 4d. Hind legs — BOTH strongly braced against the bronze crag base!
    # Left hind leg planted slightly forward, right hind leg pushing behind
    add_loft(bm_bronze, uv_b, [
        (Vector((-0.29, 0.72, H + 1.18)), 0.20, 0.26),  # thigh
        (Vector((-0.31, 0.90, H + 0.72)), 0.13, 0.16),  # stifle/hock
        (Vector((-0.30, 0.74, H + 0.30)), 0.08, 0.09),  # cannon
        (Vector((-0.29, 0.62, H + 0.00)), 0.09, 0.09),  # hoof anchored on crag!
    ], segs=7, subdiv=2)
    add_loft(bm_bronze, uv_b, [
        (Vector((0.29, 0.80, H + 1.16)), 0.20, 0.26),
        (Vector((0.31, 1.10, H + 0.72)), 0.13, 0.15),
        (Vector((0.30, 1.16, H + 0.22)), 0.08, 0.09),
        (Vector((0.29, 1.06, H - 0.14)), 0.09, 0.09),   # planted on rear crag!
    ], segs=7, subdiv=2)

    # 4e. Front legs — dynamically rearing/galloping mid-stride!
    # Left front leg tucked high
    add_loft(bm_bronze, uv_b, [
        (Vector((-0.30, -0.78, H + 1.48)), 0.18, 0.22),  # shoulder
        (Vector((-0.33, -1.24, H + 1.32)), 0.10, 0.11),  # raised knee
        (Vector((-0.32, -1.10, H + 0.92)), 0.075, 0.08), # folded cannon
        (Vector((-0.31, -0.94, H + 0.74)), 0.085, 0.085),# hoof
    ], segs=7, subdiv=2)
    # Right front leg lunging forward into empty air!
    add_loft(bm_bronze, uv_b, [
        (Vector((0.30, -0.74, H + 1.48)), 0.18, 0.22),
        (Vector((0.32, -1.26, H + 1.24)), 0.10, 0.11),
        (Vector((0.31, -1.62, H + 1.00)), 0.075, 0.08),
        (Vector((0.30, -1.78, H + 0.80)), 0.085, 0.085),
    ], segs=7, subdiv=2)

    # 4f. Billowing windswept horse tail (dramatic soaring curve!)
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, 1.12, H + 1.20)), 0.11, 0.12),
        (Vector((0.03, 1.56, H + 1.28)), 0.15, 0.18),
        (Vector((-0.02, 2.02, H + 1.10)), 0.17, 0.22),
        (Vector((0.0, 2.34, H + 0.78)), 0.12, 0.16),
        (Vector((0.0, 2.48, H + 0.50)), 0.05, 0.06),
    ], segs=7, subdiv=2)

    # 4g. Rider: Ignacio Pérez Álvarez leaning aggressively into the gallop!
    # Saddle pad
    add_box(bm_bronze, uv_b, Vector((0.0, 0.08, H + 1.56)), Vector((0.80, 0.72, 0.18)), uv_scale=1.0, smooth=True)
    # Rider legs/boots gripping flanks
    add_mirror_loft(bm_bronze, uv_b, [
        (Vector((0.28, 0.14, H + 1.66)), 0.14, 0.15),   # hip/thigh
        (Vector((0.46, -0.10, H + 1.36)), 0.11, 0.12),  # knee
        (Vector((0.48, 0.08, H + 0.96)), 0.09, 0.095),  # boot calf
        (Vector((0.48, -0.10, H + 0.88)), 0.085, 0.07), # boot toe in stirrup
    ], segs=6, subdiv=2)
    # Rider torso pitched ~25 deg forward (seated deeper into saddle)
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, 0.16, H + 1.58)), 0.26, 0.22),   # pelvis seated cleanly
        (Vector((0.0, -0.02, H + 2.02)), 0.24, 0.20),  # waist
        (Vector((0.0, -0.22, H + 2.40)), 0.30, 0.24),  # broad coat shoulders
        (Vector((0.0, -0.32, H + 2.58)), 0.12, 0.12),  # neck
    ], segs=8, subdiv=2)
    # Head
    add_loft(bm_bronze, uv_b, [
        (Vector((0.0, -0.34, H + 2.60)), 0.12, 0.12),
        (Vector((0.0, -0.36, H + 2.76)), 0.13, 0.14),
        (Vector((0.0, -0.34, H + 2.92)), 0.11, 0.11),
    ], segs=7, subdiv=1)
    # Iconic wide-brimmed insurgent hat (tilted forward into the gallop!)
    hat_m = Matrix.Translation(Vector((0.0, -0.36, H + 2.90))) @ Matrix.Rotation(math.radians(-16), 4, "X")
    tmp_hat = bmesh.new()
    bmesh.ops.create_cone(tmp_hat, cap_ends=True, cap_tris=False, segments=12, radius1=0.35, radius2=0.33, depth=0.05)
    bmesh.ops.create_cone(tmp_hat, cap_ends=True, cap_tris=False, segments=10, radius1=0.14, radius2=0.12, depth=0.16,
                          matrix=Matrix.Translation(Vector((0, 0, 0.08))))
    vmap = {v: bm_bronze.verts.new(hat_m @ v.co) for v in tmp_hat.verts}
    for f in tmp_hat.faces:
        nf = bm_bronze.faces.new([vmap[v] for v in f.verts])
        nf.smooth = True
        for lp in nf.loops:
            lp[uv_b].uv = (0.5, 0.5)
    tmp_hat.free()

    # Left arm pulling reins
    add_loft(bm_bronze, uv_b, [
        (Vector((-0.27, -0.20, H + 2.38)), 0.105, 0.105),
        (Vector((-0.34, -0.58, H + 2.24)), 0.085, 0.085),
        (Vector((-0.18, -0.98, H + 2.22)), 0.070, 0.070),
    ], segs=6, subdiv=2)
    # Right arm surging forward/upward clutching the independence warning scroll!
    add_loft(bm_bronze, uv_b, [
        (Vector((0.27, -0.20, H + 2.38)), 0.105, 0.105),
        (Vector((0.42, -0.44, H + 2.64)), 0.085, 0.085),
        (Vector((0.36, -0.76, H + 2.94)), 0.070, 0.070),
    ], segs=6, subdiv=2)
    # Folded dispatch scroll in right hand
    add_box(bm_bronze, uv_b, Vector((0.36, -0.82, H + 2.98)), Vector((0.08, 0.24, 0.08)),
            rot=Matrix.Rotation(math.radians(32), 4, "X"), uv_scale=1.0, smooth=True)
    # Bronze reins connecting bit -> left hand
    for sx in (-1.0, 1.0):
        add_loft(bm_bronze, uv_b, [
            (Vector((sx * 0.11, -1.86, H + 2.16)), 0.018, 0.018),
            (Vector((-0.18 + sx * 0.03, -0.98, H + 2.22)), 0.018, 0.018),
        ], segs=4, subdiv=1)

    # Dramatic billowing cloak / cape draped across shoulders & streaming gracefully backward!
    cape_spine = [
        (Vector((0.0, -0.18, H + 2.40)), 0.34, 0.065),
        (Vector((0.03, 0.28, H + 2.34)), 0.48, 0.060),
        (Vector((-0.03, 0.78, H + 2.12)), 0.60, 0.055),
        (Vector((0.02, 1.28, H + 1.80)), 0.64, 0.048),
        (Vector((0.0, 1.68, H + 1.50)), 0.50, 0.036),
    ]
    add_loft(bm_bronze, uv_b, cape_spine, segs=8, subdiv=2)

    objs = [
        make_obj("MonBasinPedestal", bm_stone, cantera_mat),
        make_obj("MonPedestalTrim", bm_trim, cantera_dark_mat),
        make_obj("MonIgnacioPerezBronze", bm_bronze, bronze_mat),
        make_obj("MonPlaques", bm_plaque, plaque_mat),
        make_obj("MonFountainWater", bm_water, water_mat),
    ]
    return objs


def export_glb(objs: list[bpy.types.Object]) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    tris = 0
    for o in objs:
        o.select_set(True)
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
    bpy.context.view_layer.objects.active = objs[0]

    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_image_format="JPEG",
        export_image_quality=82,
    )

    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    sz = OUT_GLB.stat().st_size
    print(
        f"[EXPORT] {OUT_GLB.name}: {sz:,d} B ({sz/1024:.1f} KB), {tris:,d} tris | "
        f"Blender X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys):.2f},{max(ys):.2f}] Z[{min(zs):.2f},{max(zs):.2f}]"
    )
    assert sz <= 250 * 1024, f"GLB exceeds 250 KB budget: {sz:,d} B"


def render_previews() -> None:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 600
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("PrevWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.68, 0.78, 0.90, 1.0)
    bg.inputs["Strength"].default_value = 0.9

    for name, rot, col, energy in (
        ("Key", (math.radians(52), 0.0, math.radians(130)), (1.0, 0.88, 0.70), 3.4),
        ("Fill", (math.radians(60), 0.0, math.radians(-50)), (0.62, 0.72, 0.96), 1.4),
        ("Rim", (math.radians(70), 0.0, math.radians(20)), (1.0, 0.84, 0.65), 1.2),
    ):
        ld = bpy.data.lights.new(name, type="SUN")
        ld.color = col
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    bpy.ops.mesh.primitive_plane_add(size=22.0, location=(0, 0, -0.01))
    grd = bpy.context.active_object
    gm = make_solid_mat("PrevGround", (0.28, 0.34, 0.24), 0.0, 0.95)
    grd.data.materials.append(gm)

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 35.0
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    scene.camera = co

    for fname, pos, tgt in (
        ("mon_ignacio_34.png", (7.8, -8.5, 4.4), (0.0, 0.0, 4.2)),
        ("mon_ignacio_side.png", (8.8, 0.0, 5.4), (0.0, 0.0, 5.6)),
    ):
        co.location = Vector(pos)
        co.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(PREVIEW_DIR / fname)
        bpy.ops.render.render(write_still=True)
        print(f"[PREVIEW] Saved {fname}")


def main() -> None:
    objs = build_monument()
    export_glb(objs)
    if os.environ.get("SKIP_RENDERS") != "1":
        render_previews()


if __name__ == "__main__":
    main()
