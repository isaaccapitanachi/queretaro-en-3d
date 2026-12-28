#!/usr/bin/env python3
"""Build the Catedral de Queretaro (San Felipe Neri) hero landmark GLB.

HD-first PBR -> PS1 derived (Etapa 8+), same pattern as the other heroes:
merged per-material collectors, packed 256px JPEG maps. Documentation,
palette, layout and footprint audit: CATEDRAL_FUENTES.md.

Footprint = OSM way 315793296 verbatim (= game b[5], cruciform plan):
tezontle-and-grey-cantera facade to the south with atrio stairs, single
unfinished tower behind the facade west third, octagonal dome over the
crossing, sacristy dome at the north presbytery, east side portal.
The procedural church in city.ts remains only as the .catch fallback.

Local frame: origin = b[5] vertex centroid game (-1208.4, 185.3);
Blender X = game +x, Y = game -z, Z = up; export_yup.

Run headless: Blender --background --python scripts/blender/build_catedral.py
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
OUT_GLB = ROOT / "public" / "models" / "catedral.glb"
TEX_DIR = ROOT / "refs" / "catedral" / "tex_256"

ORIGIN_X, ORIGIN_Z = -1208.4, 185.3
SKIRT_Z = -0.4
WALL_H = 13.5

# b[5] outer ring, game coords (OSM way 315793296 verbatim from queretaro.json)
OUTER = [[-1196.0, 173.5], [-1203.9, 175.6], [-1206.2, 165.6], [-1218.5, 168.4],
         [-1216.2, 178.4], [-1226.0, 180.3], [-1222.6, 192.1], [-1213.5, 190.0],
         [-1207.8, 214.8], [-1195.5, 212.0], [-1201.2, 187.2], [-1193.0, 185.5]]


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
        "Tezontle": textured_mat("CatTezontleMat", "tezontle.jpg", 0.97),
        "StuccoCrema": textured_mat("CatStuccoCremaMat", "stucco_crema.jpg", 0.95),
        "CanteraGris": textured_mat("CatCanteraGrisMat", "cantera_gris.jpg", 0.95),
        "RoofTile": flat_mat("CatRoofMat", (0.34, 0.15, 0.10), 0.95),
        "DomeRed": flat_mat("CatDomeMat", (0.36, 0.09, 0.06), 0.85),
        "WoodDark": flat_mat("CatWoodMat", (0.16, 0.09, 0.05), 0.8),
        "IronDark": flat_mat("CatIronMat", (0.10, 0.11, 0.12), 0.5, metallic=0.5),
        "GlassDark": flat_mat("CatGlassMat", (0.08, 0.10, 0.13), 0.35, metallic=0.2),
    }
    c = Collector()
    outer = ring_of(OUTER)
    ocen = centroid(outer)
    n = len(outer)

    # Nave walls (cream stucco) + cornice/string courses on every edge
    c.ring_walls("StuccoCrema", outer, SKIRT_Z, WALL_H)
    c.triangulated("RoofTile", [outer], WALL_H - 0.15)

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
        c.box("CanteraGris", (mx + nx * 0.14, my + ny * 0.14, WALL_H - 0.45), (ln + 0.2, 0.30, 0.55), rot_z=yaw)
        c.box("CanteraGris", (mx + nx * 0.10, my + ny * 0.10, 7.6), (ln + 0.15, 0.22, 0.35), rot_z=yaw)

    # Buttresses on the long nave flanks + transept west arm
    def buttress(i, t):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        wx, wy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        c.box("CanteraGris", (wx + nx * 0.30, wy + ny * 0.30, 5.2), (1.5, 0.62, 10.4), rot_z=yaw)
        c.box("CanteraGris", (wx + nx * 0.22, wy + ny * 0.22, 11.4), (1.3, 0.45, 2.2), rot_z=yaw)

    buttress(7, 0.30); buttress(7, 0.62); buttress(7, 0.88)
    buttress(9, 0.25); buttress(9, 0.55); buttress(9, 0.85)
    buttress(3, 0.5); buttress(4, 0.5); buttress(10, 0.5)

    # Tall flank windows
    def flank_window(i, t):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        wx, wy = x1 + (x2 - x1) * t + nx * 0.13, y1 + (y2 - y1) * t + ny * 0.13
        c.box("CanteraGris", (wx, wy, 9.3), (1.6, 0.20, 3.6), rot_z=yaw)
        c.box("GlassDark", (wx + nx * 0.12, wy + ny * 0.12, 9.3), (1.15, 0.14, 3.0), rot_z=yaw)

    for t in (0.18, 0.46, 0.74):
        flank_window(7, t)
    for t in (0.15, 0.40, 0.68):
        flank_window(9, t)
    flank_window(0, 0.5)

    # ---- Roofs: nave pitched prism (facade -> presbytery) + transept prism
    def P(gx, gz, z):
        return Vector(B(gx, gz, z))
    f_mid = P(-1201.6, 212.0, WALL_H - 0.2)
    n_mid = P(-1210.5, 170.0, WALL_H - 0.2)
    axis = (n_mid - f_mid); axis.z = 0; axis.normalize()
    perp = Vector((-axis.y, axis.x, 0.0))
    hwN, rhN = 7.4, WALL_H + 3.3
    tri_s = [tuple(f_mid - perp * hwN), tuple(f_mid + perp * hwN), (f_mid.x, f_mid.y, rhN)]
    tri_n = [tuple(n_mid - perp * hwN), tuple(n_mid + perp * hwN), (n_mid.x, n_mid.y, rhN)]
    c.prism("RoofTile", tri_s, tri_n)
    w_mid = P(-1223.5, 186.0, WALL_H - 0.2)
    e_mid = P(-1196.0, 186.0, WALL_H - 0.2)
    hwT, rhT = 6.6, WALL_H + 2.5
    tri_w = [(w_mid.x, w_mid.y - hwT, w_mid.z), (w_mid.x, w_mid.y + hwT, w_mid.z), (w_mid.x, w_mid.y, rhT)]
    tri_e = [(e_mid.x, e_mid.y - hwT, e_mid.z), (e_mid.x, e_mid.y + hwT, e_mid.z), (e_mid.x, e_mid.y, rhT)]
    c.prism("RoofTile", tri_w, tri_e)

    # ---- Main dome over the crossing (game -1207, 185) + sacristy dome (-1211, 172)
    dx_, dy_, _ = B(-1207, 185)
    c.cyl("CanteraGris", (dx_, dy_, WALL_H + 2.6), 6.2, 3.4, segments=8)
    c.sphere("DomeRed", (dx_, dy_, WALL_H + 5.2), (6.5, 6.5, 4.8))
    c.cyl("CanteraGris", (dx_, dy_, WALL_H + 10.6), 1.7, 2.4, segments=8)
    c.cyl("DomeRed", (dx_, dy_, WALL_H + 12.6), 2.1, 1.8, segments=8, radius_top=0.25)
    c.box("IronDark", (dx_, dy_, WALL_H + 14.3), (0.12, 0.12, 1.8))
    c.box("IronDark", (dx_, dy_, WALL_H + 14.3), (1.1, 0.12, 0.12))
    sx_, sy_, _ = B(-1211, 172)
    c.cyl("StuccoCrema", (sx_, sy_, WALL_H + 1.6), 3.4, 2.6, segments=8)
    c.sphere("DomeRed", (sx_, sy_, WALL_H + 3.4), (3.7, 3.7, 2.6))
    c.cyl("CanteraGris", (sx_, sy_, WALL_H + 6.0), 0.8, 1.4, segments=8)
    c.box("IronDark", (sx_, sy_, WALL_H + 7.2), (0.1, 0.1, 1.2))
    c.box("IronDark", (sx_, sy_, WALL_H + 7.2), (0.8, 0.1, 0.1))

    # ---- Tower (game centre -1205, 206; 6x6 m, behind the facade west third)
    tx_, ty_, _ = B(-1205, 206)
    c.box("Tezontle", (tx_, ty_, 7.5), (6.0, 6.0, 15.0))
    c.box("CanteraGris", (tx_, ty_, 15.2), (6.6, 6.6, 0.55))
    c.box("CanteraGris", (tx_, ty_, 19.4), (5.6, 5.6, 8.0))
    c.box("CanteraGris", (tx_, ty_, 23.7), (6.8, 6.8, 0.6))
    c.box("Tezontle", (tx_, ty_, 24.5), (5.2, 5.2, 1.0))
    for (ox, oy, yaw) in [(0, -2.86, 0.0), (0, 2.86, 0.0), (-2.86, 0, math.pi / 2), (2.86, 0, math.pi / 2)]:
        for sgn in (-1, 1):
            along = sgn * 1.35
            wx, wy = tx_ + ox + (along if yaw == 0.0 else 0), ty_ + oy + (0 if yaw == 0.0 else along)
            c.box("GlassDark", (wx, wy, 20.0), (1.5, 0.16, 4.4) if yaw == 0.0 else (0.16, 1.5, 4.4))
    for (ox, oy) in [(0, -3.05), (0, 3.05)]:
        c.box("GlassDark", (tx_ + ox, ty_ + oy, 9.5), (1.4, 0.16, 2.6))
    for (ox, oy) in [(-3.05, 0), (3.05, 0)]:
        c.box("GlassDark", (tx_ + ox, ty_ + oy, 9.5), (0.16, 1.4, 2.6))
    c.cyl("IronDark", (tx_, ty_, 28.6), 0.07, 7.4, segments=6)

    # ---- Facade (south edge index 8): tezontle front, grey cantera orders
    (x1, y1), (x2, y2), (nx, ny), yaw, ln = edge_frame(8)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    ex, ey = math.cos(yaw), math.sin(yaw)
    def at(t, out):
        return (x1 + (x2 - x1) * t + nx * out, y1 + (y2 - y1) * t + ny * out)
    c.box("Tezontle", (mx + nx * 0.30, my + ny * 0.30, 8.75), (ln + 1.4, 0.55, 17.5), rot_z=yaw)
    c.box("CanteraGris", (mx + nx * 0.42, my + ny * 0.42, 1.0), (ln + 0.8, 0.8, 2.0), rot_z=yaw)
    c.box("CanteraGris", (mx + nx * 0.48, my + ny * 0.48, 10.9), (ln + 0.7, 0.7, 0.75), rot_z=yaw)
    c.box("CanteraGris", (mx + nx * 0.45, my + ny * 0.45, 15.6), (ln + 0.5, 0.6, 0.6), rot_z=yaw)
    # door + arch + relief medallion
    px, py = at(0.5, 0.62)
    for sgn in (-1, 1):  # door jambs (frame is open: the door reads between them)
        c.box("CanteraGris", (px + ex * sgn * 1.55, py + ey * sgn * 1.55, 2.9), (0.7, 0.55, 5.8), rot_z=yaw)
    c.box("CanteraGris", (px, py, 6.05), (3.8, 0.55, 0.7), rot_z=yaw)
    c.box("WoodDark", (px + nx * 0.08, py + ny * 0.08, 2.35), (2.7, 0.30, 4.7), rot_z=yaw)
    c.cyl("WoodDark", (px + nx * 0.10, py + ny * 0.10, 4.7), 1.35, 0.26, segments=12, rot_x=math.pi / 2, rot_z=yaw)
    c.cyl("CanteraGris", (px + nx * 0.14, py + ny * 0.14, 7.3), 1.7, 0.22, segments=16, rot_x=math.pi / 2, rot_z=yaw)
    c.cyl("Tezontle", (px + nx * 0.22, py + ny * 0.22, 7.3), 1.15, 0.20, segments=16, rot_x=math.pi / 2, rot_z=yaw)
    # six columns (3 per side) on pedestals with capitals
    for t in (0.13, 0.26, 0.39, 0.61, 0.74, 0.87):
        wx, wy = at(t, 0.95)
        c.box("CanteraGris", (wx - nx * 0.15, wy - ny * 0.15, 0.9), (1.0, 0.8, 1.8), rot_z=yaw)
        c.cyl("CanteraGris", (wx, wy, 6.0), 0.30, 8.4, segments=10)
        c.box("CanteraGris", (wx, wy, 10.45), (0.9, 0.65, 0.5), rot_z=yaw)
    # choir window with cross mullion, paired columns, medallions
    wx, wy = at(0.5, 0.62)
    c.box("CanteraGris", (wx - nx * 0.10, wy - ny * 0.10, 13.3), (2.3, 0.40, 3.3), rot_z=yaw)
    c.box("GlassDark", (wx + nx * 0.02, wy + ny * 0.02, 13.3), (1.65, 0.26, 2.7), rot_z=yaw)
    c.box("IronDark", (wx + nx * 0.34, wy + ny * 0.34, 13.3), (0.14, 0.10, 2.7), rot_z=yaw)
    c.box("IronDark", (wx + nx * 0.34, wy + ny * 0.34, 13.3), (1.65, 0.10, 0.14), rot_z=yaw)
    for t in (0.24, 0.35, 0.65, 0.76):
        cxp, cyp = at(t, 0.80)
        c.cyl("CanteraGris", (cxp, cyp, 13.3), 0.22, 3.2, segments=8)
    for t, zz in ((0.16, 13.3), (0.84, 13.3), (0.34, 16.3), (0.66, 16.3)):
        mxp, myp = at(t, 0.66)
        c.cyl("CanteraGris", (mxp, myp, zz), 0.72, 0.28, segments=12, rot_x=math.pi / 2, rot_z=yaw)
    for t in (0.10, 0.90):
        mxp, myp = at(t, 0.64)
        c.cyl("GlassDark", (mxp - nx * 0.14, myp - ny * 0.14, 4.2), 0.45, 0.12, segments=12, rot_x=math.pi / 2, rot_z=yaw)
    # pediment prism + finial cross over the centre
    def falong(t_along, out_off, z):
        return (mx + ex * t_along + nx * out_off, my + ey * t_along + ny * out_off, z)
    tri_f = [falong(-3.2, 0.30, 17.6), falong(3.2, 0.30, 17.6), falong(0, 0.30, 19.4)]
    tri_b = [falong(-3.2, 0.95, 17.6), falong(3.2, 0.95, 17.6), falong(0, 0.95, 19.4)]
    c.prism("CanteraGris", tri_f, tri_b)
    c.sphere("CanteraGris", falong(0, 0.62, 19.7), (0.35, 0.35, 0.35))
    c.box("IronDark", falong(0, 0.62, 20.7), (0.10, 0.10, 1.6))
    c.box("IronDark", falong(0, 0.62, 20.7), (0.9, 0.10, 0.10))
    # atrio stairs (4 wide steps south of the facade)
    for i in range(4):
        hh = 1.45 - i * 0.34
        out_i = 0.55 + i * 0.88
        c.box("CanteraGris", (mx + nx * out_i, my + ny * out_i, hh / 2 - 0.15), (ln + 3.0, 0.92, hh), rot_z=yaw)

    # ---- East side portal on the transept tip (edge 11)
    (x1, y1), (x2, y2), (nx, ny), yaw_e, _ln = edge_frame(11)
    wx, wy = x1 + (x2 - x1) * 0.35, y1 + (y2 - y1) * 0.35
    c.box("CanteraGris", (wx + nx * 0.30, wy + ny * 0.30, 2.6), (3.2, 0.45, 5.2), rot_z=yaw_e)
    c.box("WoodDark", (wx + nx * 0.48, wy + ny * 0.48, 2.0), (2.1, 0.26, 4.0), rot_z=yaw_e)
    c.cyl("WoodDark", (wx + nx * 0.48, wy + ny * 0.48, 4.0), 1.05, 0.26, segments=12, rot_x=math.pi / 2, rot_z=yaw_e)
    c.box("CanteraGris", (wx + nx * 0.42, wy + ny * 0.42, 5.9), (3.6, 0.5, 0.6), rot_z=yaw_e)
    c.cyl("CanteraGris", (wx + nx * 0.45, wy + ny * 0.45, 7.4), 0.85, 0.3, segments=12, rot_x=math.pi / 2, rot_z=yaw_e)

    objs = c.build(mats, "Catedral")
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
    print(f"[CATEDRAL] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
