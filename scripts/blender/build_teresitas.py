#!/usr/bin/env python3
"""Build the Templo de Teresitas + Conservatorio José Guadalupe Velázquez hero.

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG maps. Documentation, palette,
layout and footprint audit: TERESITAS_CONSERVATORIO_FUENTES.md.

Local frame: origin = temple centroid game (-387.1, 270.8); Blender
X = game +x, Y = game -z, Z = up; export_yup. Contents: neoclassical temple
(hexastyle Ionic portico facing Reforma, podium + front escalinata, nave,
campanario, apse), Reforma/Curia wing (pink cantera frontage with gold
lettering), Vergara conservatory wing (entrance stairs east), and the three
exterior bronze statues (Fray Junípero Serra, Prof. Eduardo Loarca Castillo,
Josefa Vergara) on their terraces/plints.

Run headless: Blender --background --python scripts/blender/build_teresitas.py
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
OUT_GLB = ROOT / "public" / "models" / "teresitas_conservatorio.glb"
TEX_DIR = ROOT / "refs" / "teresitas" / "tex_256"

ORIGIN_X, ORIGIN_Z = -387.1, 270.8
TCX, TCZ, TTHETA = -387.1, 270.8, 1.2175  # temple nave axis (u toward apse/south)
TU = (math.cos(TTHETA), math.sin(TTHETA))
TV = (-math.sin(TTHETA), math.cos(TTHETA))
TROT = -TTHETA  # Blender rot_z so box +X follows TU
SKIRT_Z = -0.8


def B(gx, gz, z=0.0):
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


def temple_pt(u, v, z):
    gx = TCX + TU[0] * u + TV[0] * v
    gz = TCZ + TU[1] * u + TV[1] * v
    return B(gx, gz, z)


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
        """Triangular prism between two parallel triangles (Blender pts)."""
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

    def ring_walls(self, mat_name, ring, z_bot, z_top, flip=False):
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
                u = cum[i] * 0.13 if loop.vert in (bot[i], top[i]) else cum[j] * 0.13
                loop[uv_layer].uv = (u, loop.vert.co.z * 0.13)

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
        "CanteraGris": textured_mat("TerCanteraGrisMat", "cantera_gris.jpg", 0.95),
        "CanteraRosa": textured_mat("TerCanteraRosaMat", "cantera_rosa.jpg", 0.95),
        "PlaqueCuria": textured_mat("TerPlaqueCuriaMat", "plaque_curia.jpg", 0.95),
        "PlaqueCons": textured_mat("TerPlaqueConsMat", "plaque_conservatorio.jpg", 0.95),
        "PavingDark": textured_mat("TerPavingMat", "paving_dark.jpg", 0.95),
        "Hedge": textured_mat("TerHedgeMat", "hedge.jpg", 0.95),
        "CanteraLight": flat_mat("TerCanteraLightMat", (0.87, 0.82, 0.74), 0.95),
        "CanteraDark": flat_mat("TerCanteraDarkMat", (0.45, 0.40, 0.36), 0.95),
        "RoofCream": flat_mat("TerRoofCreamMat", (0.78, 0.63, 0.43), 0.95),
        "Ochre": flat_mat("TerOchreMat", (0.79, 0.64, 0.36), 0.92),
        "WoodDark": flat_mat("TerWoodMat", (0.36, 0.22, 0.12), 0.8),
        "IronDark": flat_mat("TerIronMat", (0.10, 0.11, 0.12), 0.5, metallic=0.5),
        "GlassDark": flat_mat("TerGlassMat", (0.08, 0.10, 0.13), 0.35, metallic=0.2),
        "Bronze": flat_mat("TerBronzeMat", (0.29, 0.23, 0.16), 0.5, metallic=0.6),
        "GoldTrim": flat_mat("TerGoldMat", (0.71, 0.57, 0.28), 0.5, metallic=0.5),
    }
    c = Collector()

    def tbox(mat, uc, vc, su, sv, z0, z1, rot_x=0.0):
        c.box(mat, temple_pt(uc, vc, (z0 + z1) / 2), (su, sv, z1 - z0), rot_z=TROT, rot_x=rot_x)

    def tcyl(mat, uc, vc, r, z0, z1, segments=10, r_top=None, axis="z"):
        ctr = temple_pt(uc, vc, (z0 + z1) / 2)
        if axis == "z":
            c.cyl(mat, ctr, r, z1 - z0, segments=segments, radius_top=r_top, rot_z=TROT)
        elif axis == "u":
            c.cyl(mat, ctr, r, z1 - z0, segments=segments, radius_top=r_top, rot_y=math.pi / 2, rot_z=TROT)
        else:
            c.cyl(mat, ctr, r, z1 - z0, segments=segments, radius_top=r_top, rot_x=math.pi / 2, rot_z=TROT)

    # ---- Nave (pink cantera sides), ochre clerestory band, cream roof, apse
    tbox("CanteraRosa", -1.5, 0, 37, 15, SKIRT_Z, 11.0)
    for sgn in (-1, 1):
        tbox("Ochre", -2, sgn * 6.9, 34, 1.1, 11.0, 13.3)
        ctr = temple_pt(-1.5, sgn * 3.7, 12.55)
        c.box("RoofCream", ctr, (38.5, 8.6, 0.35), rot_z=TROT, rot_x=-sgn * 0.42)
    tcyl("CanteraRosa", 17, 0, 7.5, SKIRT_Z, 11.0, segments=14)
    c.sphere("RoofCream", temple_pt(17, 0, 10.9), (7.5, 7.5, 3.0), rot_z=TROT)
    # gray volute buttresses on the ochre band (visible behind the pediment)
    for uu in (-16, -8, 0, 8):
        for sgn in (-1, 1):
            tbox("CanteraGris", uu, sgn * 7.6, 1.1, 0.7, 11.2, 13.6)

    # ---- Portico: podium, front escalinata, 6 Ionic columns, entablature, pediment
    tbox("CanteraGris", -23.2, 0, 6.4, 22, -0.3, 1.1)
    for i in range(5):  # wide front stairs descending toward Reforma (-u)
        top = 1.1 - 0.22 * (i + 1)
        tbox("CanteraLight", -26.65 - 0.55 * i, 0, 0.55, 22, -0.3, top)
    for vc in (-9, -5.4, -1.8, 1.8, 5.4, 9):
        tbox("CanteraGris", -25.0, vc, 1.3, 1.3, 1.1, 1.55)          # base
        tcyl("CanteraGris", -25.0, vc, 0.53, 1.55, 10.15, segments=12)  # fluted shaft (smooth cyl)
        tbox("CanteraGris", -25.0, vc, 1.3, 1.3, 10.15, 10.55)       # capital block
        tcyl("CanteraGris", -25.0, vc, 0.30, 10.05, 10.45, segments=8, axis="v")  # volute roll
        tbox("CanteraLight", -25.0, vc, 1.45, 1.45, 10.55, 10.78)    # abacus
    tbox("CanteraGris", -22.8, 0, 6.0, 22.6, 10.78, 12.3)            # entablature
    tbox("CanteraLight", -22.8, 0, 6.3, 23.0, 12.05, 12.35)          # dentil band
    tri_f = [temple_pt(-25.9, -11.3, 12.35), temple_pt(-25.9, 11.3, 12.35), temple_pt(-25.9, 0, 15.9)]
    tri_b = [temple_pt(-19.7, -11.3, 12.35), temple_pt(-19.7, 11.3, 12.35), temple_pt(-19.7, 0, 15.9)]
    c.prism("CanteraGris", tri_f, tri_b)
    tcyl("CanteraLight", -26.05, 0, 1.15, 13.55, 13.95, segments=16, axis="u")  # medallion (z centre 13.75)
    tcyl("CanteraDark", -26.2, 0, 0.82, 13.6, 13.9, segments=16, axis="u")
    tcyl("IronDark", -22.8, 0, 0.05, 15.9, 17.2, segments=6)         # apex cross
    c.box("IronDark", temple_pt(-22.8, 0, 16.75), (0.85, 0.08, 0.08), rot_z=TROT)

    # ---- Facade wall behind columns: main door, side doors, oculus windows
    tbox("CanteraGris", -20.2, 0, 0.9, 22, 1.1, 10.7)
    tbox("WoodDark", -20.75, 0, 0.35, 3.4, 1.1, 5.1)
    tcyl("WoodDark", -20.75, 0, 1.7, 4.95, 5.35, segments=12, axis="u")
    for sgn in (-1, 1):
        tbox("WoodDark", -20.75, sgn * 8.6, 0.35, 2.0, 1.1, 4.1)
        tcyl("WoodDark", -20.75, sgn * 8.6, 1.0, 3.95, 4.3, segments=10, axis="u")
        tcyl("CanteraLight", -20.8, sgn * 5.4, 0.98, 7.35, 7.7, segments=14, axis="u")  # oculus ring
        tcyl("GlassDark", -20.9, sgn * 5.4, 0.72, 7.4, 7.65, segments=14, axis="u")
        c.box("CanteraDark", temple_pt(-21.0, sgn * 5.4, 7.52), (0.18, 1.35, 0.12), rot_z=TROT)
        c.box("CanteraDark", temple_pt(-21.0, sgn * 5.4, 7.52), (0.18, 0.12, 1.35), rot_z=TROT)

    # ---- Campanario behind the portico (east side): 2 bodies, bells, pyramid cap
    tbox("CanteraRosa", -18.5, -7.5, 7, 7, SKIRT_Z, 13.5)
    tbox("CanteraLight", -18.5, -7.5, 7.6, 7.6, 13.2, 13.8)
    for off in (-1.7, 1.7):  # belfry arches west + north faces with bells
        tbox("GlassDark", -22.05, -7.5 + off, 0.25, 1.5, 10.2, 12.9)
        tcyl("GlassDark", -22.05, -7.5 + off, 0.75, 12.75, 13.1, segments=10, axis="u")
        c.cyl("IronDark", temple_pt(-21.9, -7.5 + off, 12.15), 0.30, 0.55, segments=8, radius_top=0.16, rot_z=TROT)
        tbox("GlassDark", -18.5 + off, -11.05, 1.5, 0.25, 10.2, 12.9)
        tcyl("GlassDark", -18.5 + off, -11.05, 0.75, 12.75, 13.1, segments=10, axis="v")
    tbox("CanteraRosa", -18.5, -7.5, 5.6, 5.6, 13.8, 18.4)
    tbox("GlassDark", -21.35, -7.5, 0.25, 1.4, 15.4, 17.6)
    tcyl("GlassDark", -21.35, -7.5, 0.7, 17.45, 17.8, segments=10, axis="u")
    tbox("CanteraLight", -18.5, -7.5, 6.2, 6.2, 18.3, 18.8)
    tcyl("CanteraDark", -18.5, -7.5, 4.3, 18.8, 20.9, segments=4, r_top=0.3)
    tcyl("IronDark", -18.5, -7.5, 0.05, 20.9, 22.1, segments=6)
    c.box("IronDark", temple_pt(-18.5, -7.5, 21.65), (0.8, 0.07, 0.07), rot_z=TROT)

    # nave side barred windows
    for uu in (-10, 0, 10):
        for sgn in (-1, 1):
            tbox("GlassDark", uu, sgn * 7.55, 1.7, 0.22, 5.2, 7.6)
            for bo in (-0.5, 0.0, 0.5):
                tbox("IronDark", uu + bo, sgn * 7.68, 0.09, 0.1, 5.2, 7.6)

    # ---- Reforma wing (Curia): pink cantera frontage strip west of the temple.
    # South end stops at z~240: Calle Reforma's axis crosses the strip's SE
    # corner beyond that (axis (-411,243) -> (-438,255)); the strip must not
    # be crossed by the street (user-reported). The freed SE ground becomes
    # atrio wall + planter+Hedge below.
    rw_pts = [[-429, 153], [-410, 157], [-409, 238], [-427, 240]]
    rw = [B(gx, gz)[:2] for gx, gz in rw_pts]
    c.ring_walls("CanteraRosa", rw, -0.4, 9.0)
    rw_in = [(sum(p[0] for p in rw) / 4 + (x - sum(p[0] for p in rw) / 4) * 0.94,
             sum(p[1] for p in rw) / 4 + (y - sum(p[1] for p in rw) / 4) * 0.94) for x, y in rw]
    c.triangulated("CanteraDark", [rw_in], 9.02)
    c.ring_walls("CanteraRosa", rw_in, 9.0, 9.55, flip=True)
    # west-face windows (edge pts[3]->pts[0] in Blender ring = game west edge)
    def edge_windows(ring_game, count, z0, z1, mat="GlassDark", balcony=False):
        p1 = B(*ring_game[0])[:2]
        p2 = B(*ring_game[1])[:2]
        yaw = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        for i in range(count):
            t = (i + 0.5) / count
            wx = p1[0] + (p2[0] - p1[0]) * t
            wy = p1[1] + (p2[1] - p1[1]) * t
            # outward normal (away from overall centroid at origin-ish): use ring centroid
            c.box(mat, (wx, wy, (z0 + z1) / 2), (0.22, 1.5, z1 - z0), rot_z=yaw + math.pi / 2)
            if balcony:
                nx, ny = -math.sin(yaw), math.cos(yaw)
                if nx * wx + ny * wy < 0:
                    nx, ny = -nx, -ny
                c.box("CanteraLight", (wx + nx * 0.45, wy + ny * 0.45, z0 - 0.12), (1.9, 0.85, 0.16), rot_z=yaw)
                c.box("IronDark", (wx + nx * 0.82, wy + ny * 0.82, z0 + 0.42), (1.9, 0.07, 0.85), rot_z=yaw)

    edge_windows([(-429, 153), (-427, 240)], 6, 5.9, 7.7, balcony=True)
    edge_windows([(-429, 153), (-427, 240)], 6, 2.0, 3.5)
    # CURIA DIOCESANA gold plaque on the west face
    _p1 = B(-429, 153)[:2]
    _p2 = B(-427, 240)[:2]
    _my = (_p1[1] + _p2[1]) / 2
    _mx = (_p1[0] + _p2[0]) / 2
    _yaw = math.atan2(_p2[1] - _p1[1], _p2[0] - _p1[0])
    c.box("PlaqueCuria", (_mx - 0.18, _my, 7.4), (0.16, 11.0, 2.0), rot_z=_yaw)

    # Serra statue terrace + bronze Fray Junípero Serra (cross + staff) facing Reforma
    sx_, sy_, _ = B(-407, 236)
    syaw = math.radians(100)  # facing west-northwest toward Reforma
    c.box("CanteraLight", (sx_, sy_, 0.18), (4.6, 3.8, 0.36), rot_z=syaw)
    c.box("CanteraDark", (sx_, sy_, 0.52), (1.7, 1.3, 0.35), rot_z=syaw)
    def local(off_fwd, off_side, z):
        return (sx_ + math.cos(syaw) * off_fwd - math.sin(syaw) * off_side,
                sy_ + math.sin(syaw) * off_fwd + math.cos(syaw) * off_side, z)
    c.cyl("Bronze", local(0, 0, 1.45), 0.46, 1.6, segments=10, radius_top=0.34, rot_z=syaw)  # habit skirt
    c.cyl("Bronze", local(0, 0, 2.55), 0.32, 0.85, segments=10, radius_top=0.30, rot_z=syaw)  # torso
    c.sphere("Bronze", local(0, 0, 2.98), (0.42, 0.30, 0.24), rot_z=syaw)                      # shoulders/cape
    c.sphere("Bronze", local(0.03, 0, 3.28), (0.19, 0.19, 0.22), rot_z=syaw)                   # head
    c.cyl("Bronze", local(0.55, 0.38, 3.35), 0.085, 1.05, segments=8, rot_y=-0.95, rot_z=syaw)  # raised right arm
    c.box("Bronze", local(0.95, 0.62, 4.05), (0.09, 0.09, 1.35), rot_z=syaw)                    # cross upright
    c.box("Bronze", local(0.95, 0.62, 4.35), (0.09, 0.62, 0.09), rot_z=syaw)                    # cross bar
    c.cyl("Bronze", local(0.15, -0.48, 2.0), 0.045, 2.3, segments=6, rot_y=0.18, rot_z=syaw)    # staff

    # Atrio fence where the wing was shortened (keeps the street corner tidy
    # without crossing Calle Reforma): low pink wall + planter cube
    _aw1 = B(-409, 240)
    _aw2 = B(-411, 266)
    _amx, _amy = (_aw1[0] + _aw2[0]) / 2, (_aw1[1] + _aw2[1]) / 2
    _ayaw = math.atan2(_aw2[1] - _aw1[1], _aw2[0] - _aw1[0])
    c.box("CanteraRosa", (_amx, _amy, 0.55), (27.0, 0.45, 1.1), rot_z=_ayaw)
    _apx, _apy, _ = B(-418, 256)
    c.box("IronDark", (_apx, _apy, 0.55), (1.5, 1.5, 1.1))
    c.sphere("Hedge", (_apx, _apy, 1.65), (0.95, 0.95, 0.85))

    # planter cubes with topiary along the Reforma frontage (per exterior.jpg)
    for gx, gz in ((-431, 196), (-431, 255)):
        px_, py_, _ = B(gx, gz)
        c.box("IronDark", (px_, py_, 0.55), (1.5, 1.5, 1.1))
        c.sphere("Hedge", (px_, py_, 1.65), (0.95, 0.95, 0.85))

    # ---- Vergara wing (Conservatory): east frontage on Josefa Vergara
    vw_pts = [[-352, 308], [-314, 311], [-315, 352], [-350, 350]]
    vw = [B(gx, gz)[:2] for gx, gz in vw_pts]
    c.ring_walls("CanteraRosa", vw, -0.4, 9.5)
    vw_cx = sum(p[0] for p in vw) / 4
    vw_cy = sum(p[1] for p in vw) / 4
    vw_in = [(vw_cx + (x - vw_cx) * 0.94, vw_cy + (y - vw_cy) * 0.94) for x, y in vw]
    c.triangulated("CanteraDark", [vw_in], 9.52)
    c.ring_walls("CanteraRosa", vw_in, 9.5, 10.05, flip=True)
    edge_windows([(-314, 311), (-315, 352)], 4, 6.2, 8.0, balcony=True)
    edge_windows([(-314, 311), (-315, 352)], 4, 2.2, 3.8)
    # entrance portal on the east face + stairs down to the terrace
    ex_, ey_, _ = B(-315, 329)
    c.box("CanteraLight", (ex_, ey_, 2.6), (0.35, 4.6, 3.4))
    c.box("WoodDark", (ex_ + 0.12, ey_, 2.2), (0.3, 2.6, 2.9))
    c.box("PlaqueCons", (ex_ + 0.22, ey_, 5.1), (0.18, 6.4, 1.5))
    for si in range(5):
        top = 1.35 - 0.27 * si
        c.box("CanteraLight", (ex_ + 0.55 + si * 0.55, ey_, top / 2 - 0.25), (0.62, 4.4, top + 0.5))
    # Loarca statue on the terrace tight against the entrance stairs (north
    # flank of the stair landing, touching the east facade — aligned with
    # the door, same side of the street)
    lx_, ly_, _ = B(-312, 323)
    c.box("CanteraLight", (lx_, ly_, 0.18), (3.8, 3.2, 0.36))
    c.box("CanteraDark", (lx_, ly_, 0.85), (1.5, 1.1, 1.0))
    c.cyl("Bronze", (lx_, ly_, 1.85), 0.30, 1.05, segments=10)                    # legs/torso suit
    c.cyl("Bronze", (lx_, ly_, 2.55), 0.33, 0.85, segments=10, radius_top=0.34)   # chest
    c.sphere("Bronze", (lx_, ly_, 3.02), (0.20, 0.20, 0.23))                      # head
    c.box("Bronze", (lx_ + 0.30, ly_, 2.35), (0.16, 0.5, 0.65), rot_y=-0.25)       # arm holding book
    c.box("WoodDark", (lx_ + 0.42, ly_, 2.2), (0.10, 0.42, 0.55), rot_y=-0.25)     # book
    c.box("Bronze", (lx_ - 0.38, ly_, 2.3), (0.15, 0.15, 0.85), rot_y=0.18)        # other arm

    # Josefa Vergara statue at the Reforma x Vergara corner (set west of the
    # street ribbon edge so the plinth reads on the temple corner, not on the road)
    jx_, jy_, _ = B(-366, 234)
    c.box("CanteraDark", (jx_, jy_, 0.65), (1.9, 1.9, 1.3))
    c.box("CanteraLight", (jx_, jy_, 1.38), (2.1, 2.1, 0.18))
    c.cyl("Bronze", (jx_, jy_, 2.05), 0.52, 1.15, segments=10, radius_top=0.30)    # dress
    c.cyl("Bronze", (jx_, jy_, 2.85), 0.27, 0.7, segments=10, radius_top=0.25)     # torso
    c.sphere("Bronze", (jx_, jy_, 3.35), (0.19, 0.19, 0.21))                       # head
    c.sphere("Bronze", (jx_ - 0.06, jy_ + 0.10, 3.48), (0.11, 0.11, 0.11))         # bun
    c.box("Bronze", (jx_ + 0.22, jy_ - 0.28, 2.62), (0.14, 0.42, 0.16), rot_x=0.4)  # arms + book
    c.box("WoodDark", (jx_ + 0.24, jy_ - 0.40, 2.55), (0.34, 0.08, 0.44), rot_x=0.4)

    objs = c.build(mats, "Teresitas")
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
    print(f"[TERE] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
