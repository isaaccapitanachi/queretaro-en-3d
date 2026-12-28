#!/usr/bin/env python3
"""Build the Templo y Exconvento de San Agustin hero landmark GLB.

HD-first PBR -> PS1 derived (Etapa 8+), same pattern as the other heroes:
merged per-material collectors, packed 256px JPEG maps. Documentation,
palette, layout and footprint audit: SAN_AGUSTIN_FUENTES.md.

Footprint = Catastro cp[768] south band + OSM b[5006] facade block,
verified on the Esri z18 game grid (no OSM way exists for this temple;
only node 2376121472) — see SAN_AGUSTIN_FUENTES.md FIX note: ashlar nave E-W along Pino
Suarez, three-body salomonic facade retablo to the east, unfinished tower
(first body only), greca-tile dome with angel pinnacles over the crossing,
south side portal, atrio steps. Cloister/curate house stay rendered.

Local frame: origin = delineated polygon vertex centroid (see below);
Blender X = game +x, Y = game -z, Z = up; export_yup.

Run headless: Blender --background --python scripts/blender/build_san_agustin.py
Or via Blender MCP exec(compile(open(...).read(), ...)).
"""
from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

try:
    ROOT = Path(__file__).resolve().parents[2]
except NameError:
    ROOT = Path("/Users/user/Documents/Queretaro en 3D")
OUT_GLB = ROOT / "public" / "models" / "san_agustin.glb"
TEX_DIR = ROOT / "refs" / "san_agustin" / "tex_256"

ORIGIN_X, ORIGIN_Z = -911.9, 250.6
SKIRT_Z = -0.4
WALL_H = 12.5

# Corrected footprint (FIX-ALINEACION): Catastro cp[768] south band +
# b[5006] facade block, cloister excluded, west cut x>=-958.6, Pino Suarez
# apron subtracted (ribbons 0.00 m2). First delineation was axis-aligned
# and ~15 deg crooked vs the street grid — superseded (see FUENTES).
OUTER = [(-870.7, 245.9), (-873.5, 231.8), (-881.0, 233.3), (-881.9, 231.4), (-890.1, 231.4), (-890.6, 238.4), (-958.2, 238.4), (-958.6, 254.9), (-957.9, 255.4), (-954.3, 254.4), (-953.1, 256.2), (-937.4, 250.7), (-936.2, 255.6), (-932.9, 255.2), (-928.7, 269.2), (-916.8, 265.4), (-914.5, 270.6), (-900.6, 265.9), (-902.3, 260.2), (-873.3, 251.8), (-873.0, 250.9), (-876.1, 246.9)]


def B(gx, gz, z=0.0):
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


def ring_of(pts_game):
    return [B(gx, gz)[:2] for gx, gz in pts_game]


def centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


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


def textured_mat(name, tex_file, roughness=0.92):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = principled(mat)
    bsdf.inputs["Roughness"].default_value = roughness
    img = load_packed_image(TEX_DIR / tex_file)
    if img:
        td = mat.node_tree.nodes.new("ShaderNodeTexImage")
        td.image = img
        td.extension = "REPEAT"
        mat.node_tree.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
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


# ---------------------------------------------------------------- collector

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

    def prism(self, mat_name, tri_a, tri_b):
        bm, uv_layer = self._get(mat_name)
        va = [bm.verts.new(p) for p in tri_a]
        vb = [bm.verts.new(p) for p in tri_b]
        faces = [(va[2], va[1], va[0]), (vb[0], vb[1], vb[2]),
                 (va[0], vb[0], vb[1]), (va[1], vb[1], vb[2]), (va[2], vb[2], vb[0])]
        for fverts in faces:
            nf = bm.faces.new(list(fverts))
            nf.smooth = False
            nf.normal_update()
            self._planar_uv(nf, uv_layer)

    def ring_walls(self, mat_name, ring, z_bot, z_top, flip=False, uv_scale=0.18):
        bm, uv_layer = self._get(mat_name)
        pts = list(reversed(ring)) if flip else ring
        n = len(pts)
        bot = [bm.verts.new((x, y, z_bot)) for x, y in pts]
        top = [bm.verts.new((x, y, z_top)) for x, y in pts]
        cum = [0.0]
        for i in range(n):
            cum.append(cum[-1] + math.dist(pts[i], pts[(i + 1) % n]))
        for i in range(n):
            j = (i + 1) % n
            nf = bm.faces.new([bot[i], bot[j], top[j], top[i]])
            nf.smooth = False
            for loop in nf.loops:
                u = cum[i] * uv_scale if loop.vert in (bot[i], top[i]) else cum[j] * uv_scale
                loop[uv_layer].uv = (u, loop.vert.co.z * uv_scale)

    def triangulated(self, mat_name, rings_pts, z, flip=False):
        bm, uv_layer = self._get(mat_name)
        polys = [[Vector((x, y, z)) for x, y in ring] for ring in rings_pts]
        flat = [v for ring in polys for v in ring]
        tris = tessellate_polygon(polys)
        vmap = {i: bm.verts.new(v) for i, v in enumerate(flat)}
        for tri in tris:
            idx = list(tri)[::-1] if flip else list(tri)
            nf = bm.faces.new([vmap[i] for i in idx])
            nf.smooth = False
            for loop in nf.loops:
                co = loop.vert.co
                loop[uv_layer].uv = (co.x * 0.22, co.y * 0.22)

    def panel(self, mat_name, center, width, height, yaw):
        """Single quad, outward normal, texture reads correctly from outside."""
        bm, uv_layer = self._get(mat_name)
        ca, sa = math.cos(yaw), math.sin(yaw)
        cx, cy, cz = center
        corners = []
        for (lx, lz) in ((-width / 2, -height / 2), (-width / 2, height / 2),
                         (width / 2, height / 2), (width / 2, -height / 2)):
            corners.append((cx + lx * ca, cy + lx * sa, cz + lz))
        vs = [bm.verts.new(p) for p in corners]
        uvs = [(1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)]
        nf = bm.faces.new(vs)
        nf.smooth = False
        nf.normal_update()
        for loop, uv in zip(nf.loops, uvs):
            loop[uv_layer].uv = uv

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


# ---------------------------------------------------------------- build

def clear_scene():
    # NOTE: never read_factory_settings here — via MCP it kills the addon socket.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)
    for mat in list(bpy.data.materials):
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for img in list(bpy.data.images):
        if img.users == 0:
            bpy.data.images.remove(img)





def build():
    clear_scene()
    mats = {
        "Sillar": textured_mat("SaSillarMat", "sillar.jpg", 0.95),
        "CanteraLight": flat_mat("SaCanteraLightMat", (0.83, 0.76, 0.69), 0.95),
        "CanteraDark": flat_mat("SaCanteraDarkMat", (0.58, 0.50, 0.46), 0.95),
        "Grecas": textured_mat("SaGrecasMat", "grecas.jpg", 0.5),
        "RoofDark": flat_mat("SaRoofMat", (0.30, 0.20, 0.14), 0.95),
        "WoodDark": flat_mat("SaWoodMat", (0.15, 0.09, 0.05), 0.8),
        "IronDark": flat_mat("SaIronMat", (0.10, 0.11, 0.12), 0.5, metallic=0.5),
        "GlassDark": flat_mat("SaGlassMat", (0.08, 0.10, 0.13), 0.35, metallic=0.2),
    }
    c = Collector()
    outer = ring_of(OUTER)
    ocen = centroid(outer)
    n = len(outer)

    # Ashlar walls (sillares) + cantera string courses
    c.ring_walls("Sillar", outer, SKIRT_Z, WALL_H)
    c.triangulated("RoofDark", [outer], WALL_H - 0.15)

    def edge_frame(i):
        x1, y1 = outer[i]
        x2, y2 = outer[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        ex, ey = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -ey, ex
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if nx * (mx - ocen[0]) + ny * (my - ocen[1]) < 0:
            nx, ny = -nx, -ny
        return (x1, y1), (x2, y2), (nx, ny), math.atan2(ey, ex), length

    for i in range(n):
        (x1, y1), (x2, y2), (nx, ny), yaw, ln = edge_frame(i)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        c.box("CanteraLight", (mx + nx * 0.13, my + ny * 0.13, WALL_H - 0.4), (ln + 0.2, 0.28, 0.5), rot_z=yaw)
        c.box("CanteraLight", (mx + nx * 0.09, my + ny * 0.09, 6.2), (ln + 0.15, 0.20, 0.32), rot_z=yaw)

    # Corner buttresses (massive, per INAH description)
    def buttress(i, t):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        wx, wy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        c.box("Sillar", (wx + nx * 0.35, wy + ny * 0.35, 5.6), (1.8, 0.75, 11.2), rot_z=yaw)

    buttress(0, 0.04); buttress(0, 0.96)
    buttress(6, 0.5); buttress(11, 0.5); buttress(14, 0.5); buttress(19, 0.3)

    # Sillar-framed flank windows
    def flank_window(i, t):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        wx, wy = x1 + (x2 - x1) * t + nx * 0.12, y1 + (y2 - y1) * t + ny * 0.12
        c.box("CanteraLight", (wx, wy, 8.8), (1.7, 0.20, 3.0), rot_z=yaw)
        c.box("GlassDark", (wx + nx * 0.11, wy + ny * 0.11, 8.8), (1.2, 0.14, 2.4), rot_z=yaw)

    for t in (0.18, 0.45, 0.78):
        flank_window(19, t)
    flank_window(11, 0.5)
    flank_window(16, 0.5)

    # ---- Nave roof prism (facade -> west presbytery)
    def P(gx, gz, z):
        return Vector(B(gx, gz, z))
    a_e = P(-882.0, 244.0, WALL_H - 0.2)
    a_w = P(-948.0, 253.0, WALL_H - 0.2)
    axis = (a_w - a_e); axis.z = 0; axis.normalize()
    perp = Vector((-axis.y, axis.x, 0.0))
    hwN, rhN = 8.6, WALL_H + 2.6
    tri_e = [tuple(a_e - perp * hwN), tuple(a_e + perp * hwN), (a_e.x, a_e.y, rhN)]
    tri_w = [tuple(a_w - perp * hwN), tuple(a_w + perp * hwN), (a_w.x, a_w.y, rhN)]
    c.prism("RoofDark", tri_e, tri_w)

    # ---- Dome of grecas over the crossing (game -908, 248) with 8 angel pinnacles
    dx_, dy_, _ = B(-900, 252)
    c.cyl("CanteraLight", (dx_, dy_, WALL_H + 1.9), 5.8, 3.0, segments=8)
    for k in range(8):
        ang = k * math.pi / 4 + math.pi / 8
        px_, py_ = dx_ + 5.9 * math.cos(ang), dy_ + 5.9 * math.sin(ang)
        c.cyl("CanteraDark", (px_, py_, WALL_H + 3.8), 0.34, 1.5, segments=6)
        c.sphere("CanteraLight", (px_, py_, WALL_H + 4.8), (0.42, 0.42, 0.55))
    c.sphere("Grecas", (dx_, dy_, WALL_H + 4.3), (6.1, 6.1, 4.4))
    c.cyl("CanteraLight", (dx_, dy_, WALL_H + 9.3), 1.6, 2.0, segments=8)
    c.sphere("Grecas", (dx_, dy_, WALL_H + 10.6), (1.9, 1.9, 1.5))
    c.box("IronDark", (dx_, dy_, WALL_H + 12.0), (0.11, 0.11, 1.4))
    c.box("IronDark", (dx_, dy_, WALL_H + 12.0), (0.95, 0.11, 0.11))

    # ---- Unfinished tower, first body only (game centre -874, 234)
    tx_, ty_, _ = B(-881, 236)
    c.box("Sillar", (tx_, ty_, 9.5), (7.0, 7.0, 19.0))
    c.box("CanteraLight", (tx_, ty_, 12.4), (7.5, 7.5, 0.5))
    c.box("CanteraLight", (tx_, ty_, 19.2), (7.8, 7.8, 0.6))
    c.box("CanteraLight", (tx_, ty_, 19.9), (7.2, 7.2, 0.7))
    for (ox, oy) in [(3.53, 0), (-3.53, 0), (0, 3.53), (0, -3.53)]:
        sz = (0.16, 1.5, 3.6) if ox != 0 else (1.5, 0.16, 3.6)
        for sgn in (-1, 1):
            wx = tx_ + ox + (0 if ox != 0 else sgn * 1.5)
            wy = ty_ + oy + (sgn * 1.5 if ox != 0 else 0)
            c.box("GlassDark", (wx, wy, 15.8), sz)
    for (ox, oy) in [(3.6, 3.6), (3.6, -3.6), (-3.6, 3.6), (-3.6, -3.6)]:
        c.cyl("CanteraDark", (tx_ + ox, ty_ + oy, 20.4), 0.32, 1.4, segments=6)
        c.sphere("CanteraLight", (tx_ + ox, ty_ + oy, 21.3), (0.4, 0.4, 0.5))

    # ---- Facade retablo (edge 0, x=-870): three bodies, salomonic pairs, niches
    (x1, y1), (x2, y2), (nx, ny), yaw, ln = edge_frame(0)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    ex, ey = math.cos(yaw), math.sin(yaw)
    def at(t, out):
        return (x1 + (x2 - x1) * t + nx * out, y1 + (y2 - y1) * t + ny * out)
    # retablo slab + horizontal entablatures dividing the three bodies
    c.box("CanteraLight", (mx + nx * 0.22, my + ny * 0.22, 8.75), (13.5, 0.5, 17.5), rot_z=yaw)
    for zz, hh in ((6.1, 0.75), (12.2, 0.75), (17.6, 0.8)):
        c.box("CanteraDark", (mx + nx * 0.38, my + ny * 0.38, zz), (14.2, 0.75, hh), rot_z=yaw)
    # door with jambs + studded leaf + arch disc
    px, py = at(0.5, 0.50)
    for sgn in (-1, 1):
        c.box("CanteraDark", (px + ex * sgn * 1.85, py + ey * sgn * 1.85, 2.9), (0.75, 0.5, 5.8), rot_z=yaw)
    c.box("WoodDark", (px + nx * 0.12, py + ny * 0.12, 2.35), (3.3, 0.28, 4.7), rot_z=yaw)
    c.cyl("WoodDark", (px + nx * 0.14, py + ny * 0.14, 4.7), 1.65, 0.26, segments=12, rot_x=math.pi / 2, rot_z=yaw)
    c.cyl("CanteraDark", (px + nx * 0.30, py + ny * 0.30, 6.0), 0.55, 0.30, segments=10, rot_x=math.pi / 2, rot_z=yaw)
    # salomonic column pairs + niche statues, body by body
    def salomonic(t, z0, h, out=0.62):
        wx, wy = at(t, out)
        c.cyl("CanteraDark", (wx, wy, z0), 0.34, 0.9, segments=8)
        c.cyl("CanteraLight", (wx, wy, z0 + h / 2), 0.30, h - 1.4, segments=8)
        c.box("CanteraDark", (wx, wy, z0 + h - 0.55), (0.8, 0.55, 0.5), rot_z=yaw)
    def niche_statue(t, z0, out=0.55):
        wx, wy = at(t, out)
        c.box("CanteraDark", (wx - nx * 0.06, wy - ny * 0.06, z0 + 1.25), (1.15, 0.30, 2.9), rot_z=yaw)
        c.cyl("CanteraLight", (wx + nx * 0.16, wy + ny * 0.16, z0 + 1.05), 0.30, 1.9, segments=8, radius_top=0.20)
        c.sphere("CanteraLight", (wx + nx * 0.16, wy + ny * 0.16, z0 + 2.25), (0.24, 0.24, 0.30))
        c.cyl("CanteraDark", (wx + nx * 0.10, wy + ny * 0.10, z0 + 2.75), 0.42, 0.22, segments=8)
    for t in (0.16, 0.30, 0.70, 0.84):
        salomonic(t, 0.6, 5.5)
    for t in (0.16, 0.30, 0.70, 0.84):
        salomonic(t, 6.6, 5.6)
    for t in (0.18, 0.82):
        salomonic(t, 12.7, 4.9)
    niche_statue(0.23, 1.6); niche_statue(0.77, 1.6)
    niche_statue(0.23, 7.6); niche_statue(0.77, 7.6)
    niche_statue(0.30, 13.4); niche_statue(0.70, 13.4)
    # choir window (body 2 centre)
    wx, wy = at(0.5, 0.48)
    c.box("CanteraDark", (wx, wy, 9.2), (2.5, 0.42, 3.4), rot_z=yaw)
    c.box("GlassDark", (wx + nx * 0.14, wy + ny * 0.14, 9.2), (1.8, 0.28, 2.8), rot_z=yaw)
    # crucifix niche (body 3 centre): panel + cross
    wx, wy = at(0.5, 0.52)
    c.box("CanteraDark", (wx, wy, 14.9), (2.4, 0.4, 3.6), rot_z=yaw)
    c.box("CanteraLight", (wx + nx * 0.22, wy + ny * 0.22, 15.0), (0.34, 0.30, 2.7), rot_z=yaw)
    c.box("CanteraLight", (wx + nx * 0.22, wy + ny * 0.22, 15.6), (1.6, 0.30, 0.34), rot_z=yaw)
    # broken pediment + finials
    c.box("CanteraLight", (mx + nx * 0.30, my + ny * 0.30, 18.3), (6.8, 0.55, 1.0), rot_z=yaw)
    for sgn in (-1, 1):
        fx_, fy_ = at(0.5, 0.35)
        c.cyl("CanteraDark", (fx_ + ex * sgn * 3.2, fy_ + ey * sgn * 3.2, 18.9), 0.26, 1.2, segments=6)
        c.sphere("CanteraLight", (fx_ + ex * sgn * 3.2, fy_ + ey * sgn * 3.2, 19.6), (0.3, 0.3, 0.38))
    # atrio steps (1.8 m deep, L-corner wrap toward the south flank)
    c.box("CanteraLight", (mx + nx * 0.55, my + ny * 0.55, 0.28), (ln + 1.2, 1.1, 0.62), rot_z=yaw)
    c.box("CanteraLight", (mx + nx * 1.45, my + ny * 1.45, 0.08), (ln + 1.2, 0.9, 0.30), rot_z=yaw)

    # ---- South side portal (edge 12, t=0.55), soberer two-body front
    (x1, y1), (x2, y2), (nx, ny), yaw_s, _ln = edge_frame(19)
    wx, wy = x1 + (x2 - x1) * 0.55 + nx * 0.30, y1 + (y2 - y1) * 0.55 + ny * 0.30
    c.box("CanteraLight", (wx, wy, 2.5), (3.1, 0.45, 5.0), rot_z=yaw_s)
    c.box("WoodDark", (wx + nx * 0.20, wy + ny * 0.20, 1.9), (2.1, 0.26, 3.8), rot_z=yaw_s)
    c.cyl("WoodDark", (wx + nx * 0.20, wy + ny * 0.20, 3.8), 1.05, 0.24, segments=12, rot_x=math.pi / 2, rot_z=yaw_s)
    c.box("CanteraLight", (wx + nx * 0.22, wy + ny * 0.22, 5.4), (3.5, 0.5, 0.6), rot_z=yaw_s)
    c.cyl("CanteraLight", (wx + nx * 0.28, wy + ny * 0.28, 6.6), 0.75, 0.28, segments=12, rot_x=math.pi / 2, rot_z=yaw_s)

    objs = c.build(mats, "SanAgustin")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB), export_format="GLB", use_selection=True,
        export_yup=True, export_apply=True, export_materials="EXPORT",
        export_texcoords=True, export_normals=True, export_image_format="AUTO",
    )
    size = OUT_GLB.stat().st_size
    mesh_objs = [o for o in objs if o.type == "MESH"]
    faces = sum(len(o.data.polygons) for o in mesh_objs)
    print(f"[SANAGUSTIN] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
