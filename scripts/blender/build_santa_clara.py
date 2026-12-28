#!/usr/bin/env python3
"""Build the Templo de Santa Clara (Parroquia del Sagrado Corazon) hero GLB.

HD-first PBR -> PS1 derived (Etapa 8+), same pattern as the other heroes:
merged per-material collectors, packed 256px JPEG maps. Documentation,
palette, layout and footprint audit: SANTA_CLARA_FUENTES.md.

Footprint = OSM way 380472221 verbatim (12-node survey polygon converted
to game coords; game b[4788] is only a subset of it): cream stucco nave
WNW-ESE with twin cantera portals (east facade + south flank), buttresses
with gargoyles, talavera dome over the west crossing, 3-body tower with
talavera cupola at the NE corner, atrio terrace and the Tresguerras
Fuente de Neptuno at its landmark position.

Local frame: origin = way vertex centroid game (-993.4, 116.1);
Blender X = game +x, Y = game -z, Z = up; export_yup.

Run headless: Blender --background --python scripts/blender/build_santa_clara.py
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
OUT_GLB = ROOT / "public" / "models" / "santa_clara.glb"
TEX_DIR = ROOT / "refs" / "santa_clara" / "tex_256"

ORIGIN_X, ORIGIN_Z = -993.4, 116.1
SKIRT_Z = -0.4
WALL_H = 12.5

# OSM way 380472221 converted to game coords (verbatim nodes order):
# survey polygon of the whole temple (game b[4788] is only a 170 m2 subset)
OUTER = [[-1013.2, 116.6], [-1008.5, 128.8], [-1002.7, 126.6], [-1001.6, 129.3],
         [-990.5, 125.1], [-991.5, 122.3], [-949.5, 106.2], [-954.2, 93.9],
         [-996.3, 110.1], [-997.1, 108.1], [-1008.2, 112.4], [-1007.5, 114.3]]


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
        "StuccoCrema": textured_mat("ScStuccoCremaMat", "stucco_crema.jpg", 0.95),
        "CanteraRosa": textured_mat("ScCanteraRosaMat", "cantera_rosa.jpg", 0.95),
        "Talavera": textured_mat("ScTalaveraMat", "talavera.jpg", 0.55),
        "RoofDark": flat_mat("ScRoofMat", (0.30, 0.20, 0.14), 0.95),
        "DrumRed": flat_mat("ScDrumRedMat", (0.50, 0.20, 0.14), 0.9),
        "WoodDark": flat_mat("ScWoodMat", (0.16, 0.09, 0.05), 0.8),
        "IronDark": flat_mat("ScIronMat", (0.10, 0.11, 0.12), 0.5, metallic=0.5),
        "GlassDark": flat_mat("ScGlassMat", (0.08, 0.10, 0.13), 0.35, metallic=0.2),
        "WaterFlat": flat_mat("ScWaterMat", (0.20, 0.38, 0.42), 0.25),
    }
    c = Collector()
    outer = ring_of(OUTER)
    ocen = centroid(outer)
    n = len(outer)

    # Walls (cream stucco like the south flank in the garden photos)
    c.ring_walls("StuccoCrema", outer, SKIRT_Z, WALL_H)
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
        c.box("CanteraRosa", (mx + nx * 0.13, my + ny * 0.13, WALL_H - 0.4), (ln + 0.2, 0.28, 0.5), rot_z=yaw)
        c.box("CanteraRosa", (mx + nx * 0.09, my + ny * 0.09, 7.4), (ln + 0.15, 0.20, 0.32), rot_z=yaw)

    # Buttresses + gargoyles on the long flanks
    def buttress(i, t):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        wx, wy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        c.box("CanteraRosa", (wx + nx * 0.28, wy + ny * 0.28, 4.9), (1.4, 0.58, 9.8), rot_z=yaw)
        c.box("CanteraRosa", (wx + nx * 0.20, wy + ny * 0.20, 10.6), (1.2, 0.42, 2.0), rot_z=yaw)
        c.box("CanteraRosa", (wx + nx * 0.55, wy + ny * 0.55, WALL_H - 0.55), (0.45, 0.85, 0.38), rot_z=yaw)

    buttress(5, 0.12); buttress(5, 0.55); buttress(5, 0.82)
    buttress(7, 0.40); buttress(7, 0.72)
    buttress(1, 0.5); buttress(11, 0.5)

    # Rectangular cantera-framed flank windows
    def flank_window(i, t):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        wx, wy = x1 + (x2 - x1) * t + nx * 0.12, y1 + (y2 - y1) * t + ny * 0.12
        c.box("CanteraRosa", (wx, wy, 8.6), (1.5, 0.20, 2.6), rot_z=yaw)
        c.box("GlassDark", (wx + nx * 0.11, wy + ny * 0.11, 8.6), (1.05, 0.14, 2.1), rot_z=yaw)

    for t in (0.22, 0.52, 0.82):
        flank_window(7, t)
    for t in (0.45, 0.68, 0.90):
        flank_window(5, t)

    # ---- Roofs: nave prism along the WNW-ESE axis + west transept prism
    def P(gx, gz, z):
        return Vector(B(gx, gz, z))
    a_w = P(-1010.0, 116.5, WALL_H - 0.2)
    a_e = P(-954.0, 101.5, WALL_H - 0.2)
    axis = (a_e - a_w); axis.z = 0; axis.normalize()
    perp = Vector((-axis.y, axis.x, 0.0))
    hwN, rhN = 6.9, WALL_H + 2.9
    tri_w = [tuple(a_w - perp * hwN), tuple(a_w + perp * hwN), (a_w.x, a_w.y, rhN)]
    tri_e = [tuple(a_e - perp * hwN), tuple(a_e + perp * hwN), (a_e.x, a_e.y, rhN)]
    c.prism("RoofDark", tri_w, tri_e)
    t_s = P(-1003.0, 127.0, WALL_H - 0.2)
    t_n = P(-1003.0, 110.5, WALL_H - 0.2)
    taxis = (t_n - t_s); taxis.z = 0; taxis.normalize()
    tperp = Vector((-taxis.y, taxis.x, 0.0))
    hwT, rhT = 6.2, WALL_H + 2.2
    tri_s = [tuple(t_s - tperp * hwT), tuple(t_s + tperp * hwT), (t_s.x, t_s.y, rhT)]
    tri_n = [tuple(t_n - tperp * hwT), tuple(t_n + tperp * hwT), (t_n.x, t_n.y, rhT)]
    c.prism("RoofDark", tri_s, tri_n)

    # ---- Talavera dome over the west crossing (game -1003, 116)
    dx_, dy_, _ = B(-1003, 116)
    c.cyl("StuccoCrema", (dx_, dy_, WALL_H + 2.0), 6.2, 3.2, segments=8)
    for k in range(8):
        ang = k * math.pi / 4 + math.pi / 8
        c.box("DrumRed", (dx_ + 6.1 * math.cos(ang), dy_ + 6.1 * math.sin(ang), WALL_H + 2.2),
              (0.85, 0.6, 3.6), rot_z=ang)
    c.sphere("Talavera", (dx_, dy_, WALL_H + 4.6), (6.6, 6.6, 5.2))
    c.cyl("CanteraRosa", (dx_, dy_, WALL_H + 10.4), 1.8, 2.2, segments=8)
    c.cyl("Talavera", (dx_, dy_, WALL_H + 12.1), 2.1, 1.6, segments=8, radius_top=0.3)
    c.box("IronDark", (dx_, dy_, WALL_H + 13.6), (0.12, 0.12, 1.7))
    c.box("IronDark", (dx_, dy_, WALL_H + 13.6), (1.1, 0.12, 0.12))

    # ---- Tower at the NE corner of the east facade (game -956, 101)
    tx_, ty_, _ = B(-956, 101)
    tyaw = math.atan2(axis.y, axis.x)
    tex_, tey_ = math.cos(tyaw), math.sin(tyaw)
    tnx, tny = -tey_, tex_
    c.box("CanteraRosa", (tx_, ty_, 8.5), (4.5, 4.5, 17.0), rot_z=tyaw)
    c.box("CanteraRosa", (tx_, ty_, 12.2), (4.95, 4.95, 0.5), rot_z=tyaw)
    c.box("CanteraRosa", (tx_, ty_, 17.2), (5.3, 5.3, 0.55), rot_z=tyaw)
    for (ox, oy) in [(2.28, 0), (-2.28, 0), (0, 2.28), (0, -2.28)]:
        wx = tx_ + tex_ * ox + tnx * oy
        wy = ty_ + tey_ * ox + tny * oy
        sz = (0.16, 1.5, 3.8) if abs(ox) > 0.1 else (1.5, 0.16, 3.8)
        c.box("GlassDark", (wx, wy, 14.6), sz, rot_z=tyaw)
        c.box("GlassDark", (wx, wy, 8.8), sz, rot_z=tyaw)
    c.cyl("CanteraRosa", (tx_, ty_, 18.6), 2.3, 2.2, segments=8)
    c.sphere("Talavera", (tx_, ty_, 20.3), (2.6, 2.6, 2.3))
    c.cyl("CanteraRosa", (tx_, ty_, 22.6), 0.65, 1.3, segments=8)
    c.box("IronDark", (tx_, ty_, 23.8), (0.09, 0.09, 1.3))
    c.box("IronDark", (tx_, ty_, 23.8), (0.75, 0.09, 0.09))

    # ---- East facade portal (edge 6): cantera portal, paired pilasters, espadana
    (x1, y1), (x2, y2), (nx, ny), yaw, ln = edge_frame(6)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    ex, ey = math.cos(yaw), math.sin(yaw)
    def at(t, out):
        return (x1 + (x2 - x1) * t + nx * out, y1 + (y2 - y1) * t + ny * out)
    c.box("CanteraRosa", (mx + nx * 0.16, my + ny * 0.16, WALL_H + 0.3), (ln + 0.6, 0.4, 0.6), rot_z=yaw)
    c.box("CanteraRosa", (mx + nx * 0.14, my + ny * 0.14, 6.4), (ln + 0.4, 0.32, 0.5), rot_z=yaw)
    px, py = at(0.5, 0.30)
    for sgn in (-1, 1):
        c.box("CanteraRosa", (px + ex * sgn * 1.45, py + ey * sgn * 1.45, 2.7), (0.65, 0.5, 5.4), rot_z=yaw)
        c.box("CanteraRosa", (px + ex * sgn * 2.55, py + ey * sgn * 2.55, 3.4), (0.55, 0.42, 6.8), rot_z=yaw)
        c.box("CanteraRosa", (px + ex * sgn * 2.55, py + ey * sgn * 2.55, 7.1), (0.8, 0.5, 0.5), rot_z=yaw)
    c.box("CanteraRosa", (px, py, 5.7), (3.6, 0.5, 0.65), rot_z=yaw)
    c.box("WoodDark", (px + nx * 0.10, py + ny * 0.10, 2.2), (2.5, 0.28, 4.4), rot_z=yaw)
    c.cyl("WoodDark", (px + nx * 0.12, py + ny * 0.12, 4.4), 1.25, 0.26, segments=12, rot_x=math.pi / 2, rot_z=yaw)
    wx, wy = at(0.5, 0.28)
    c.box("CanteraRosa", (wx, wy, 9.3), (1.9, 0.4, 2.9), rot_z=yaw)
    c.box("GlassDark", (wx + nx * 0.14, wy + ny * 0.14, 9.3), (1.35, 0.26, 2.35), rot_z=yaw)
    for sgn in (-1, 1):
        mxp, myp = at(0.5, 0.30)
        c.cyl("CanteraRosa", (mxp + ex * sgn * 2.55, myp + ey * sgn * 2.55, 10.9), 0.62, 0.26, segments=10, rot_x=math.pi / 2, rot_z=yaw)
    # espadana over the centre with arched opening + cross
    c.box("CanteraRosa", (mx + nx * 0.24, my + ny * 0.24, WALL_H + 1.55), (3.6, 0.5, 2.5), rot_z=yaw)
    c.box("GlassDark", (mx + nx * 0.42, my + ny * 0.42, WALL_H + 1.35), (1.3, 0.3, 1.7), rot_z=yaw)
    c.box("IronDark", (mx + nx * 0.30, my + ny * 0.30, WALL_H + 3.3), (0.10, 0.10, 1.3))
    c.box("IronDark", (mx + nx * 0.30, my + ny * 0.30, WALL_H + 3.3), (0.8, 0.10, 0.10))
    # atrio terrace + steps east of the facade
    c.box("CanteraRosa", (mx + nx * 1.6, my + ny * 1.6, 0.18), (ln + 1.2, 3.4, 0.55), rot_z=yaw)
    c.box("CanteraRosa", (mx + nx * 3.6, my + ny * 3.6, 0.02), (ln + 1.2, 1.0, 0.30), rot_z=yaw)

    # ---- South side portal (edge 5, t=0.30) facing the Andador Madero
    (x1, y1), (x2, y2), (nx, ny), yaw_s, _ln = edge_frame(5)
    wx, wy = x1 + (x2 - x1) * 0.30 + nx * 0.26, y1 + (y2 - y1) * 0.30 + ny * 0.26
    c.box("CanteraRosa", (wx, wy, 2.5), (3.0, 0.45, 5.0), rot_z=yaw_s)
    c.box("WoodDark", (wx + nx * 0.20, wy + ny * 0.20, 1.9), (2.0, 0.26, 3.8), rot_z=yaw_s)
    c.cyl("WoodDark", (wx + nx * 0.20, wy + ny * 0.20, 3.8), 1.0, 0.24, segments=12, rot_x=math.pi / 2, rot_z=yaw_s)
    c.box("CanteraRosa", (wx + nx * 0.22, wy + ny * 0.22, 5.5), (3.4, 0.5, 0.6), rot_z=yaw_s)
    c.cyl("CanteraRosa", (wx + nx * 0.28, wy + ny * 0.28, 6.7), 0.7, 0.28, segments=12, rot_x=math.pi / 2, rot_z=yaw_s)

    # ---- Fuente de Neptuno at its landmark position (game -925.5, 111.8)
    fx_, fy_, _ = B(-925.5, 111.8)
    c.cyl("CanteraRosa", (fx_, fy_, 0.45), 3.2, 0.9, segments=10)
    c.cyl("CanteraRosa", (fx_, fy_, 0.95), 3.45, 0.28, segments=10)
    c.cyl("WaterFlat", (fx_, fy_, 0.92), 2.85, 0.12, segments=10)
    c.cyl("CanteraRosa", (fx_, fy_, 1.5), 0.5, 1.8, segments=8)
    c.cyl("CanteraRosa", (fx_, fy_, 2.45), 1.15, 0.4, segments=10)
    c.sphere("CanteraRosa", (fx_, fy_, 3.0), (0.42, 0.42, 0.55))

    objs = c.build(mats, "SantaClara")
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
    print(f"[SANTACLARA] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
