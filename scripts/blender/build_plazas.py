#!/usr/bin/env python3
"""Build the Jardín Guerrero and Plaza de Armas hero landmark GLBs.

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG maps. Documentation, palette,
layout and footprint audits: JARDIN_GUERRERO_FUENTES.md +
PLAZA_ARMAS_FUENTES.md (read before tweaking).

Exports:
  - public/models/jardin_guerrero.glb   origin lm.jardin_guerrero (-1057.1, 96.9)
  - public/models/plaza_armas.glb       origin lm.plaza_armas (-483.5, -2.4)
Local frame (Blender, export_yup): X = game +x, Y = game -z, Z = up.

Run headless: Blender --background --python scripts/blender/build_plazas.py
Or via Blender MCP exec(compile(open(...).read(), ...)).
"""
from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

try:
    ROOT = Path(__file__).resolve().parents[2]
except NameError:
    ROOT = Path("/Users/user/Documents/Queretaro en 3D")
OUT_DIR = ROOT / "public" / "models"
TEX_DIR = ROOT / "refs" / "plazas" / "tex_256"

SKIRT_Z = -0.8


# ---------------------------------------------------------------- materials

def principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def load_packed_image(path: Path):
    if not path.exists():
        return None
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    try:
        img.pack()
    except RuntimeError:
        pass
    return img


def textured_mat(name, tex_file, color, roughness=0.9):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    img = load_packed_image(TEX_DIR / tex_file)
    if img:
        td = mat.node_tree.nodes.new("ShaderNodeTexImage")
        td.image = img
        td.extension = "REPEAT"
        mat.node_tree.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
    mat.diffuse_color = (*color, 1.0)
    return mat


def flat_mat(name, color, roughness=0.9, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    mat.diffuse_color = (*color, 1.0)
    return mat


def make_mats():
    return {
        "CanteraRosa": textured_mat("PlCanteraRosaMat", "cantera_rosa.jpg", (0.76, 0.60, 0.49), 0.95),
        "Hedge": textured_mat("PlHedgeMat", "hedge.jpg", (0.20, 0.31, 0.17), 0.95),
        "Flowers": textured_mat("PlFlowersMat", "flowers.jpg", (0.48, 0.42, 0.30), 0.95),
        "CanteraLight": flat_mat("PlCanteraLightMat", (0.85, 0.76, 0.67), 0.95),
        "CanteraDark": flat_mat("PlCanteraDarkMat", (0.64, 0.47, 0.39), 0.95),
        "DogStone": flat_mat("PlDogStoneMat", (0.69, 0.50, 0.41), 0.92),
        "Bronze": flat_mat("PlBronzeMat", (0.29, 0.23, 0.16), 0.5, metallic=0.6),
        "BronzeLight": flat_mat("PlBronzeLightMat", (0.35, 0.27, 0.19), 0.55, metallic=0.5),
        "WhiteStone": flat_mat("PlWhiteStoneMat", (0.90, 0.88, 0.83), 0.8),
        "IronDark": flat_mat("PlIronMat", (0.09, 0.11, 0.12), 0.55, metallic=0.55),
        "Water": flat_mat("PlWaterMat", (0.30, 0.50, 0.46), 0.25),
        "GoldTrim": flat_mat("PlGoldMat", (0.54, 0.43, 0.23), 0.45, metallic=0.7),
    }


# ---------------------------------------------------------------- collectors

class Collector:
    """One merged BMesh per material (few draw calls in-game)."""

    def __init__(self):
        self.meshes = {}

    def _get(self, mat_name):
        if mat_name not in self.meshes:
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            self.meshes[mat_name] = (bm, uv)
        return self.meshes[mat_name]

    def _xform(self, center, rot_x=0.0, rot_y=0.0, rot_z=0.0):
        xform = Matrix.Translation(Vector(center))
        if rot_z:
            xform = xform @ Matrix.Rotation(rot_z, 4, "Z")
        if rot_y:
            xform = xform @ Matrix.Rotation(rot_y, 4, "Y")
        if rot_x:
            xform = xform @ Matrix.Rotation(rot_x, 4, "X")
        return xform

    @staticmethod
    def _planar_uv(face, uv_layer, scale=0.22):
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)

    def box(self, mat_name, center, size, rot_x=0.0, rot_y=0.0, rot_z=0.0):
        bm, uv_layer = self._get(mat_name)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        xform = self._xform(center, rot_x=rot_x, rot_y=rot_y, rot_z=rot_z)
        vmap = {v: bm.verts.new(xform @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = False
            nf.normal_update()
            self._planar_uv(nf, uv_layer)
        tmp.free()

    def cyl(self, mat_name, center, radius, height, segments=10, radius_top=None, rot_x=0.0, rot_y=0.0, rot_z=0.0):
        bm, uv_layer = self._get(mat_name)
        xform = self._xform(center, rot_x=rot_x, rot_y=rot_y, rot_z=rot_z)
        before = set(bm.faces)
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=segments,
            radius1=radius, radius2=radius if radius_top is None else radius_top,
            depth=height, matrix=xform,
        )
        for f in [f for f in bm.faces if f not in before]:
            f.smooth = True
            for loop in f.loops:
                co = loop.vert.co
                loop[uv_layer].uv = ((co.x + co.y) * 0.22, co.z * 0.22)

    def sphere(self, mat_name, center, radii, rot_z=0.0, subdiv=2):
        bm, uv_layer = self._get(mat_name)
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=subdiv, radius=1.0)
        xform = self._xform(center, rot_z=rot_z) @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0))
        vmap = {v: bm.verts.new(xform @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = True
            for loop in nf.loops:
                co = loop.vert.co
                loop[uv_layer].uv = ((co.x + co.y) * 0.22, co.z * 0.22)
        tmp.free()

    def build(self, mats, prefix):
        objs = []
        for mat_name, (bm, _uv) in self.meshes.items():
            mesh = bpy.data.meshes.new(f"{prefix}_{mat_name}")
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(f"{prefix}_{mat_name}", mesh)
            obj.data.materials.append(mats[mat_name])
            bpy.context.collection.objects.link(obj)
            objs.append(obj)
        return objs


def clear_objects():
    # NOTE: never read_factory_settings here — via MCP it kills the addon socket.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)


def export_glb(objs, filename, tag):
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    path = OUT_DIR / filename
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True,
        export_yup=True, export_apply=True, export_materials="EXPORT",
        export_texcoords=True, export_normals=True, export_image_format="AUTO",
    )
    size = path.stat().st_size
    mesh_objs = [o for o in objs if o.type == "MESH"]
    faces = sum(len(o.data.polygons) for o in mesh_objs)
    print(f"[{tag}] exported {path} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


def hedge_frame(c, ring_bl, width, height, gap_fn=None):
    """Segment boxes following a polygon ring (clipped hedge walls)."""
    n = len(ring_bl)
    for i in range(n):
        x1, y1 = ring_bl[i]
        x2, y2 = ring_bl[(i + 1) % n]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if gap_fn and gap_fn(mx, my, x1, y1, x2, y2):
            continue
        length = math.hypot(x2 - x1, y2 - y1)
        yaw = math.atan2(y2 - y1, x2 - x1)
        c.box("Hedge", (mx, my, height / 2 - 0.3), (length + width * 0.7, width, height + 0.3), rot_z=yaw)


def inset(pts, factor):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    return [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in pts]


# ---------------------------------------------------------------- Jardín Guerrero

GUERRERO_PARK = [[-1013.0, 151.1], [-1056.2, 166.5], [-1057.3, 162.7], [-1081.0, 83.5],
                 [-1080.2, 77.4], [-1078.2, 73.6], [-1073.8, 70.3], [-1071.3, 69.4],
                 [-1067.7, 68.1], [-1042.8, 59.3], [-1041.4, 58.8], [-1021.8, 122.6]]


def build_guerrero(mats):
    OX, OZ = -1057.1, 96.9

    def B(gx, gz, z=0.0):
        return (gx - OX, -(gz - OZ), z)

    c = Collector()
    # Clipped hedge walls framing the garden (inset park polygon), south entry gap
    ring = inset([B(gx, gz)[:2] for gx, gz in GUERRERO_PARK], 0.90)

    def south_gap(mx, my, x1, y1, x2, y2):
        gz_mid = OZ - my  # back to game z
        return gz_mid > 148 and abs((OX + mx) + 1052) < 9

    hedge_frame(c, ring, 3.2, 4.0, south_gap)

    # Fountain: elongated cantera basin (stadium) along N-S at game (-1050, 100)
    fx, fy, _ = B(-1050, 100)
    c.box("CanteraDark", (fx, fy, 0.2), (9.4, 26.5, 0.55))
    for sgn in (-1, 1):
        c.box("CanteraRosa", (fx + sgn * 4.25, fy, 0.55), (0.95, 26.5, 1.0))
        c.box("CanteraLight", (fx + sgn * 4.25, fy, 1.05), (1.3, 26.9, 0.22))
        c.cyl("CanteraRosa", (fx, fy + sgn * 13.25, 0.55), 4.7, 1.0, segments=12)
        c.cyl("CanteraLight", (fx, fy + sgn * 13.25, 1.05), 4.9, 0.22, segments=12)
    c.box("Water", (fx, fy, 0.82), (7.6, 25.0, 0.12))
    for sgn in (-1, 1):
        c.cyl("Water", (fx, fy + sgn * 13.25, 0.82), 3.9, 0.12, segments=12)
    # central tiered fountain (white cantera)
    c.cyl("WhiteStone", (fx, fy, 1.35), 1.15, 1.9, segments=12, radius_top=0.85)
    c.sphere("WhiteStone", (fx, fy, 2.5), (2.35, 2.35, 0.68))
    c.cyl("WhiteStone", (fx, fy, 3.35), 0.34, 1.5, segments=10)
    c.sphere("WhiteStone", (fx, fy, 4.25), (1.4, 1.4, 0.5))
    c.cyl("WhiteStone", (fx, fy, 4.85), 0.26, 0.9, segments=8, radius_top=0.18)
    c.sphere("WhiteStone", (fx, fy, 5.45), (0.30, 0.30, 0.34))
    for sgn in (-1, 1):  # end fountains
        ey = fy + sgn * 9.5
        c.cyl("WhiteStone", (fx, ey, 1.1), 0.85, 1.4, segments=10, radius_top=0.62)
        c.sphere("WhiteStone", (fx, ey, 1.95), (1.5, 1.5, 0.5))
        c.sphere("WhiteStone", (fx, ey, 2.55), (0.24, 0.24, 0.28))

    # Monument to Vicente Guerrero: bronze statue on cantera pedestal + iron fence
    sx, sy, _ = B(-1052, 142)
    c.box("CanteraDark", (sx, sy, 0.25), (2.7, 2.7, 0.5))
    c.box("CanteraRosa", (sx, sy, 1.45), (1.95, 1.95, 1.9))
    c.box("CanteraLight", (sx, sy, 2.54), (2.45, 2.45, 0.28))
    c.box("IronDark", (sx, sy - 1.02, 1.5), (1.35, 0.12, 0.9))  # plaque (south face)
    # figure (faces south = Blender -Y)
    for sgn in (-1, 1):
        c.cyl("Bronze", (sx + sgn * 0.17, sy, 3.16), 0.115, 0.98, segments=8)
        c.box("Bronze", (sx + sgn * 0.17, sy - 0.10, 2.72), (0.16, 0.34, 0.09))
    c.cyl("Bronze", (sx, sy, 3.92), 0.35, 0.58, segments=10, radius_top=0.27)   # coat skirt
    c.cyl("Bronze", (sx, sy, 4.58), 0.25, 0.78, segments=10, radius_top=0.28)   # torso
    c.sphere("Bronze", (sx, sy, 4.95), (0.54, 0.32, 0.24))                      # shoulders
    for sgn in (-1, 1):
        c.box("Bronze", (sx + sgn * 0.40, sy, 4.35), (0.14, 0.15, 0.85), rot_y=-sgn * 0.22)
        c.box("GoldTrim", (sx + sgn * 0.33, sy, 4.98), (0.26, 0.20, 0.09))      # epaulettes
    c.sphere("Bronze", (sx, sy, 5.28), (0.175, 0.175, 0.20))                    # head
    c.cyl("Bronze", (sx, sy, 5.46), 0.185, 0.13, segments=10)                   # cap
    c.box("Bronze", (sx, sy - 0.16, 5.42), (0.24, 0.18, 0.04))                  # cap brim
    c.box("Bronze", (sx - 0.34, sy, 3.55), (0.05, 0.05, 0.9), rot_y=0.12)       # sword
    c.cyl("GoldTrim", (sx - 0.32, sy, 3.98), 0.045, 0.14, segments=6)
    # fence square 5.4 m
    for dx in (-2.7, 2.7):
        for dy in (-2.7, 2.7):
            c.cyl("IronDark", (sx + dx, sy + dy, 0.58), 0.05, 1.16, segments=6)
    for sgn in (-1, 1):
        c.box("IronDark", (sx, sy + sgn * 2.7, 1.08), (5.5, 0.07, 0.09))
        c.box("IronDark", (sx, sy + sgn * 2.7, 0.52), (5.5, 0.06, 0.07))
        c.box("IronDark", (sx + sgn * 2.7, sy, 1.08), (0.07, 5.5, 0.09))
        c.box("IronDark", (sx + sgn * 2.7, sy, 0.52), (0.06, 5.5, 0.07))
        for t in (-1.8, -0.9, 0.9, 1.8):  # balusters (gap at south gate centre)
            c.cyl("IronDark", (sx + t, sy + sgn * 2.7, 0.8), 0.022, 0.56, segments=5)
            c.cyl("IronDark", (sx + sgn * 2.7, sy + t, 0.8), 0.022, 0.56, segments=5)
    return c.build(mats, "JzGuerrero")


# ---------------------------------------------------------------- Plaza de Armas

ARMAS_PARK = [[-485.3, 41.2], [-447.7, 21.7], [-476.5, -39.5], [-488.0, -36.8],
              [-496.8, -40.4], [-506.0, -36.3], [-520.6, -26.6]]


def build_armas(mats):
    OX, OZ = -483.5, -2.4

    def B(gx, gz, z=0.0):
        return (gx - OX, -(gz - OZ), z)

    c = Collector()
    # Clipped laurel hedge frame inside the park polygon, gaps at side middles
    ring = inset([B(gx, gz)[:2] for gx, gz in ARMAS_PARK], 0.90)

    def side_gap(mx, my, x1, y1, x2, y2):
        return abs(mx) < 5.0 or abs(my) < 5.0

    hedge_frame(c, ring, 2.4, 3.6, side_gap)

    # Fuente del Marqués: circular basin + square cantera pedestal + 4 dogs + statue
    c.cyl("CanteraRosa", (0, 0, 0.4), 7.2, 0.8, segments=20)
    c.cyl("CanteraLight", (0, 0, 0.92), 7.45, 0.28, segments=20)
    c.cyl("Water", (0, 0, 0.72), 6.7, 0.12, segments=20)
    c.box("CanteraDark", (0, 0, 0.5), (5.15, 5.15, 0.5))
    c.box("CanteraRosa", (0, 0, 1.55), (4.6, 4.6, 2.5))
    for k in range(4):  # relief panels on lower block faces
        a = math.radians(k * 90)
        c.box("CanteraLight", (math.cos(a) * 2.34, math.sin(a) * 2.34, 1.55), (0.12, 2.5, 1.5), rot_z=a)
        c.box("CanteraDark", (math.cos(a) * 2.40, math.sin(a) * 2.40, 1.55), (0.08, 2.1, 1.15), rot_z=a)
    c.box("CanteraLight", (0, 0, 2.99), (5.3, 5.3, 0.38))  # cornice where dogs sit
    # Four dogs at the corners, facing outward diagonally, heads down spouting water
    for k in range(4):
        a = math.radians(45 + k * 90)
        ca, sa = math.cos(a), math.sin(a)
        px, py = ca * 2.42, sa * 2.42
        def L(fwd, side, z, yaw_off=0.0):
            aa = a + yaw_off
            return (px + math.cos(a) * fwd - math.sin(a) * side,
                    py + math.sin(a) * fwd + math.cos(a) * side, z)
        c.sphere("DogStone", L(0, 0, 3.52), (0.80, 0.35, 0.37), rot_z=a)          # body
        c.sphere("DogStone", L(0.52, 0, 3.44), (0.42, 0.33, 0.34), rot_z=a)       # chest
        c.sphere("DogStone", L(0.88, 0, 3.28), (0.27, 0.25, 0.27), rot_z=a)       # head
        c.cyl("DogStone", L(1.12, 0, 3.16), 0.105, 0.42, segments=8, rot_y=math.radians(108), rot_z=a)  # snout down
        for sgn in (-1, 1):
            c.box("DogStone", L(0.80, sgn * 0.24, 3.30), (0.30, 0.07, 0.36), rot_z=a + sgn * 0.4)  # ears
            c.cyl("DogStone", L(0.55, sgn * 0.19, 3.28), 0.07, 0.5, segments=6)   # front legs
        c.cyl("DogStone", L(-0.62, 0, 3.78), 0.065, 0.62, segments=6, rot_y=math.radians(38), rot_z=a)  # tail up
        c.cyl("DogStone", L(0.72, 0, 3.20), 0.17, 0.55, segments=8, rot_x=math.radians(90), rot_z=a)   # scroll
    # upper pedestal with plaques + statue plinth
    c.box("CanteraRosa", (0, 0, 4.28), (3.1, 3.1, 2.2))
    c.box("CanteraLight", (0, 0, 5.42), (3.45, 3.45, 0.3))
    c.box("CanteraRosa", (0, 0, 5.75), (2.55, 2.55, 0.42))
    for k in range(4):
        a = math.radians(k * 90)
        c.box("CanteraDark", (math.cos(a) * 1.58, math.sin(a) * 1.58, 4.35), (0.1, 1.9, 1.25), rot_z=a)
    c.box("CanteraLight", (0, 0, 6.13), (1.55, 1.55, 0.35))
    # Statue of the Marqués (tricorn, 18th-c. coat), bronze-toned stone
    for sgn in (-1, 1):
        c.cyl("BronzeLight", (sgn * 0.19, 0, 6.82), 0.13, 1.05, segments=8)       # breeched legs
        c.box("BronzeLight", (sgn * 0.19, -0.08, 6.34), (0.17, 0.36, 0.10))       # shoes
    c.cyl("BronzeLight", (0, 0, 7.62), 0.44, 0.95, segments=10, radius_top=0.32)  # coat skirt
    c.cyl("BronzeLight", (0, 0, 8.42), 0.29, 0.85, segments=10, radius_top=0.31)  # torso
    c.sphere("BronzeLight", (0, 0, 8.82), (0.60, 0.35, 0.27))                     # shoulders
    for sgn in (-1, 1):
        c.box("BronzeLight", (sgn * 0.44, 0, 8.22), (0.14, 0.15, 0.9), rot_y=-sgn * 0.18)
    c.sphere("BronzeLight", (0, 0, 9.16), (0.19, 0.19, 0.22))                     # head
    c.cyl("BronzeLight", (0, 0, 9.36), 0.31, 0.07, segments=12)                   # tricorn brim
    c.sphere("BronzeLight", (0, 0, 9.40), (0.22, 0.22, 0.14))                     # tricorn crown

    # Four raised flower planters in the quadrants (plaza grid rotation 0.478 rad)
    prot = 0.478
    for cxo, cyo in ((15, 11), (-15, 11), (15, -11), (-15, -11)):
        rx = cxo * math.cos(prot) - cyo * math.sin(prot)
        ry = cxo * math.sin(prot) + cyo * math.cos(prot)
        c.box("CanteraDark", (rx, ry, 0.3), (13.2, 4.8, 0.6), rot_z=prot)
        c.box("CanteraRosa", (rx, ry, 0.66), (13.4, 5.0, 0.22), rot_z=prot)
        c.box("Flowers", (rx, ry, 0.80), (12.5, 4.1, 0.16), rot_z=prot)
    return c.build(mats, "JzArmas")


def main():
    # reset to an empty scene without killing the MCP addon (no factory reset)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)
    mats = make_mats()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    objs_g = build_guerrero(mats)
    export_glb(objs_g, "jardin_guerrero.glb", "JZG")
    clear_objects()
    objs_a = build_armas(mats)
    export_glb(objs_a, "plaza_armas.glb", "JZA")


main()
