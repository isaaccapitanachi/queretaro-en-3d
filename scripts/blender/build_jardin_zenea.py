#!/usr/bin/env python3
"""Build the Jardín Zenea + Templo de San Francisco hero landmark GLB.

HD-first PBR -> PS1 derived (Etapa 8+), patterned on the Santa Rosa hero:
merged per-material collectors (few draw calls), packed 256px JPEG diffuse
maps, flat-shaded stone/iron, smooth domes. Documentation, palette, layout
and footprint math: JARDIN_ZENEA_FUENTES.md (read it before tweaking).

Local frame (Blender, export_yup): origin = game lm.jardin_zenea (-756.9, -1.4),
X = game +x (east), Y = game -z (north), Z = up. The temple sits ~109 m east
of the kiosk in its own PCA frame (centroid (-648, 2.1), theta=-0.3623 rad)
over OSM relation 4147402. Buried skirt to z=-0.8.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 --python scripts/blender/build_jardin_zenea.py
Or via Blender MCP: execute_blender_code with
  exec(compile(open(<this file>).read(), <path>, 'exec'), {'__file__': <path>, '__name__': '__main__'})
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

try:
    ROOT = Path(__file__).resolve().parents[2]
except NameError:  # exec'd via MCP without __file__
    ROOT = Path("/Users/user/Documents/Queretaro en 3D")
OUT_GLB = ROOT / "public" / "models" / "jardin_zenea.glb"
TEX_DIR = ROOT / "refs" / "jardin_zenea" / "tex_256"

ORIGIN_X, ORIGIN_Z = -756.9, -1.4  # game lm.jardin_zenea (kiosk centre)
# Temple PCA frame (game coords): centroid + long-axis angle
TCX, TCZ, TTHETA = -648.0, 2.1, -0.3623
TU = (math.cos(TTHETA), math.sin(TTHETA))       # game (x,z) along nave, facade->apse
TV = (-math.sin(TTHETA), math.cos(TTHETA))      # game (x,z) across nave, north->south
TROT = -TTHETA  # Blender rot_z so box +X follows TU (Blender Y = -game z)

SKIRT_Z = -0.8


def game_to_blender(gx: float, gz: float, z: float) -> tuple[float, float, float]:
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


def temple_pt(u: float, v: float, z: float) -> tuple[float, float, float]:
    gx = TCX + TU[0] * u + TV[0] * v
    gz = TCZ + TU[1] * u + TV[1] * v
    return game_to_blender(gx, gz, z)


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


def textured_mat(name: str, tex_file: str, color, roughness=0.9):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    img = load_packed_image(TEX_DIR / tex_file)
    if img:
        nt = mat.node_tree
        td = nt.nodes.new("ShaderNodeTexImage")
        td.image = img
        td.extension = "REPEAT"
        nt.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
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
                u = cum[i] * 0.22 if loop.vert in (bot[i], top[i]) else cum[j] * 0.22
                loop[uv_layer].uv = (u, loop.vert.co.z * 0.22)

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
        "StuccoRojo": textured_mat("JzStuccoRojoMat", "stucco_rojo.jpg", (0.69, 0.29, 0.21), 0.92),
        "CanteraRosa": textured_mat("JzCanteraRosaMat", "cantera_rosa.jpg", (0.76, 0.60, 0.49), 0.95),
        "RoofCream": textured_mat("JzRoofCreamMat", "roof_cream.jpg", (0.85, 0.79, 0.66), 0.9),
        "Hedge": textured_mat("JzHedgeMat", "hedge.jpg", (0.20, 0.31, 0.17), 0.95),
        "Flowers": textured_mat("JzFlowersMat", "flowers.jpg", (0.45, 0.45, 0.30), 0.95),
        "CanteraLight": flat_mat("JzCanteraLightMat", (0.85, 0.76, 0.67), 0.95),
        "CanteraDark": flat_mat("JzCanteraDarkMat", (0.66, 0.49, 0.40), 0.95),
        "DomeTerra": flat_mat("JzDomeTerraMat", (0.73, 0.54, 0.39), 0.85),
        "DomePink": flat_mat("JzDomePinkMat", (0.71, 0.60, 0.55), 0.85),
        "WhiteStone": flat_mat("JzWhiteStoneMat", (0.91, 0.89, 0.85), 0.8),
        "IronDark": flat_mat("JzIronMat", (0.09, 0.11, 0.12), 0.55, metallic=0.55),
        "RoofIron": flat_mat("JzRoofIronMat", (0.22, 0.27, 0.25), 0.6, metallic=0.35),
        "WoodDark": flat_mat("JzWoodMat", (0.43, 0.29, 0.18), 0.8),
        "GlassDark": flat_mat("JzGlassDarkMat", (0.07, 0.09, 0.11), 0.35, metallic=0.2),
        "Water": flat_mat("JzWaterMat", (0.25, 0.49, 0.45), 0.25),
        "GoldTrim": flat_mat("JzGoldMat", (0.54, 0.43, 0.23), 0.45, metallic=0.7),
    }
    c = Collector()

    # Temple-local helpers: boxes/cyls aligned to the nave axis (rot_z = TROT)
    def tbox(mat, uc, vc, su, sv, z0, z1, rot_x=0.0):
        c.box(mat, temple_pt(uc, vc, (z0 + z1) / 2), (su, sv, z1 - z0), rot_z=TROT, rot_x=rot_x)

    def tcyl(mat, uc, vc, r, z0, z1, segments=10, r_top=None, axis="z"):
        ctr = temple_pt(uc, vc, (z0 + z1) / 2)
        if axis == "z":
            c.cyl(mat, ctr, r, z1 - z0, segments=segments, radius_top=r_top, rot_z=TROT)
        elif axis == "u":  # axis along nave (facade doors/arches)
            c.cyl(mat, ctr, r, z1 - z0, segments=segments, radius_top=r_top, rot_y=math.pi / 2, rot_z=TROT)
        else:  # axis along v (across nave)
            c.cyl(mat, ctr, r, z1 - z0, segments=segments, radius_top=r_top, rot_x=math.pi / 2, rot_z=TROT)

    def tsphere(mat, uc, vc, zc, rx, ry, rz):
        c.sphere(mat, temple_pt(uc, vc, zc), (rx, ry, rz), rot_z=TROT)

    # ---- Temple nave, roof, apse
    tbox("StuccoRojo", -3, 0, 46, 14, SKIRT_Z, 10.5)
    # pitched cream roof: two slabs tilted around the nave axis (ridge up)
    for sgn, vc in ((1, 3.55), (-1, -3.55)):
        ctr = temple_pt(-3, vc, 11.75)
        c.box("RoofCream", ctr, (47.2, 8.4, 0.35), rot_z=TROT, rot_x=-sgn * 0.40)
    tcyl("StuccoRojo", 20, 0, 7, SKIRT_Z, 10.5, segments=14)  # apse (half buried in nave)
    tsphere("RoofCream", 20, 0, 10.4, 7.1, 7.1, 3.0)

    # ---- Facade (west end, u=-26): cantera portal, door, choir window, oculus, espadaña
    for sgn in (-1, 1):
        tbox("CanteraRosa", -26.35, sgn * 2.3, 0.8, 1.0, 0, 6.4)   # pilasters
        tbox("CanteraLight", -26.45, sgn * 3.3, 0.6, 0.7, 0, 5.2)  # outer jambs
    tbox("CanteraRosa", -26.35, 0, 0.8, 6.4, 6.0, 7.3)             # entablature
    tbox("CanteraLight", -26.5, 0, 0.5, 2.2, 7.3, 8.1)             # frieze block
    tbox("WoodDark", -26.1, 0, 0.35, 3.2, 0.1, 4.4)                # door leaf
    tcyl("WoodDark", -26.1, 0, 1.6, 4.3, 4.65, segments=12, axis="u")  # arch top
    tbox("CanteraRosa", -26.15, 0, 0.3, 2.4, 7.9, 9.7)             # choir window surround
    tbox("GlassDark", -26.3, 0, 0.22, 1.7, 8.15, 9.45)
    tcyl("CanteraRosa", -26.2, 0, 0.78, 9.75, 10.05, segments=12, axis="u")  # oculus ring
    tcyl("GlassDark", -26.35, 0, 0.52, 9.8, 10.0, segments=12, axis="u")
    # espadaña over facade centre
    tbox("CanteraRosa", -25.7, 0, 0.7, 3.4, 10.8, 13.4)
    tbox("GlassDark", -25.7, 0, 0.8, 1.5, 11.6, 12.8)
    tcyl("IronDark", -25.7, 0, 0.05, 13.4, 14.3, segments=6)
    c.box("IronDark", temple_pt(-25.7, 0, 13.95), (0.7, 0.08, 0.08), rot_z=TROT)

    # ---- Tower (NW of facade): 3 bodies, paired arches, gallonada dome, cross
    tbox("CanteraRosa", -23, -10, 8, 8, SKIRT_Z, 13.0)
    tbox("CanteraLight", -23, -10, 8.5, 8.5, 6.4, 7.0)
    tbox("CanteraLight", -23, -10, 8.5, 8.5, 12.5, 13.1)
    # body-1 arched openings: west + north faces (tower faces the garden/street)
    for off in (-1.9, 1.9):
        tbox("GlassDark", -27.05, -10 + off, 0.25, 1.5, 8.2, 11.2)
        tcyl("GlassDark", -27.05, -10 + off, 0.75, 11.0, 11.35, segments=10, axis="u")
        tbox("GlassDark", -23 + off, -14.05, 1.5, 0.25, 8.2, 11.2)
        tcyl("GlassDark", -23 + off, -14.05, 0.75, 11.0, 11.35, segments=10, axis="v")
    # body-2
    tbox("CanteraRosa", -23, -10, 7, 7, 13.1, 19.6)
    tbox("CanteraLight", -23, -10, 7.5, 7.5, 19.1, 19.7)
    for off in (-1.7, 1.7):
        tbox("GlassDark", -26.55, -10 + off, 0.25, 1.4, 15.2, 18.2)
        tcyl("GlassDark", -26.55, -10 + off, 0.7, 18.0, 18.35, segments=10, axis="u")
        tbox("GlassDark", -23 + off, -13.55, 1.4, 0.25, 15.2, 18.2)
        tcyl("GlassDark", -23 + off, -13.55, 0.7, 18.0, 18.35, segments=10, axis="v")
        # south + east faces too (seen from street/aerial)
        tbox("GlassDark", -23 + off, -6.45, 1.4, 0.25, 15.2, 18.2)
        tbox("GlassDark", -19.45, -10 + off, 0.25, 1.4, 15.2, 18.2)
    # body-3 octagonal + cornice + dome
    tcyl("CanteraRosa", -23, -10, 3.5, 19.7, 24.4, segments=8)
    for du, dv, ax in ((-3.55, 0, "u"), (3.55, 0, "u"), (0, -3.55, "v"), (0, 3.55, "v")):
        if ax == "u":
            tbox("GlassDark", -23 + du, -10, 0.25, 1.3, 21.2, 23.4)
        else:
            tbox("GlassDark", -23, -10 + dv, 1.3, 0.25, 21.2, 23.4)
    tcyl("CanteraLight", -23, -10, 4.0, 24.4, 25.0, segments=8)
    tsphere("DomePink", -23, -10, 24.9, 3.45, 3.45, 2.7)
    tcyl("CanteraRosa", -23, -10, 0.72, 27.2, 28.4, segments=8)
    tsphere("DomePink", -23, -10, 28.3, 0.8, 0.8, 0.65)
    tcyl("IronDark", -23, -10, 0.05, 28.7, 30.1, segments=6)
    c.box("IronDark", temple_pt(-23, -10, 29.6), (0.85, 0.08, 0.08), rot_z=TROT)
    c.box("GoldTrim", temple_pt(-23, -10, 29.6), (0.9, 0.05, 0.05), rot_z=TROT)
    # corner pinnacles on body-1 top
    for du in (-3.6, 3.6):
        for dv in (-3.6, 3.6):
            tcyl("CanteraLight", -23 + du, -10 + dv, 0.3, 13.1, 13.9, segments=6, r_top=0.03)

    # ---- Sanctuary dome over presbytery (u=+13)
    tcyl("StuccoRojo", 13, 0, 4.3, 10.5, 13.4, segments=8)
    tcyl("CanteraLight", 13, 0, 4.6, 13.4, 13.9, segments=8)
    tsphere("DomeTerra", 13, 0, 13.8, 4.45, 4.45, 3.1)
    tcyl("CanteraRosa", 13, 0, 0.85, 16.4, 17.4, segments=8)
    tsphere("DomeTerra", 13, 0, 17.35, 0.9, 0.9, 0.7)
    tcyl("IronDark", 13, 0, 0.05, 17.9, 19.1, segments=6)
    c.box("IronDark", temple_pt(13, 0, 18.7), (0.75, 0.07, 0.07), rot_z=TROT)

    # ---- South chapel annex (Tercera Orden), west end
    tbox("StuccoRojo", -17, 11, 16, 8, SKIRT_Z, 8.0)
    for sgn, vc in ((1, 13.55), (-1, 8.45)):
        ctr = temple_pt(-17, vc, 9.05)
        c.box("RoofCream", ctr, (16.8, 5.6, 0.3), rot_z=TROT, rot_x=-sgn * 0.40)
    tbox("CanteraRosa", -25.15, 11, 0.6, 3.6, 0, 5.2)      # west portal frame
    tbox("WoodDark", -25.0, 11, 0.3, 2.2, 0.1, 3.8)
    tbox("CanteraRosa", -20, 15.05, 2.6, 0.25, 4.6, 6.6)  # south window surround
    tbox("GlassDark", -20, 15.2, 1.9, 0.22, 4.85, 6.35)

    # ---- Buttresses + high windows along nave
    for uu in (-18, -10, -2, 6, 14):
        for sgn in (-1, 1):
            ctr = temple_pt(uu, sgn * 7.55, 4.2)
            c.box("CanteraLight", ctr, (1.3, 1.5, 9.2), rot_z=TROT, rot_x=-sgn * 0.16)
    for uu in (-18, -6, 6, 16):
        for sgn in (-1, 1):
            tbox("CanteraRosa", uu, sgn * 7.08, 2.2, 0.22, 6.2, 9.3)
            tbox("GlassDark", uu, sgn * 7.18, 1.5, 0.22, 6.5, 9.0)
            tcyl("GlassDark", uu, sgn * 7.18, 0.75, 8.9, 9.25, segments=10, axis="v")

    # ---- Atrio west of facade: terrace, low wall with gate, steps
    tbox("CanteraLight", -30.5, 0, 9, 19, -0.35, 0.22)
    for sgn in (-1, 1):
        tbox("CanteraRosa", -34.7, sgn * 5.55, 0.55, 7.9, 0.0, 1.05)   # west wall segments
        tbox("CanteraRosa", -32.0, sgn * 9.3, 5.4, 0.55, 0.0, 1.05)    # side walls
        tbox("CanteraLight", -34.7, sgn * 1.7, 0.9, 0.9, 0.0, 1.5)     # gate posts
    tbox("CanteraLight", -35.6, 0, 1.4, 3.2, -0.45, 0.05)               # outer step
    tbox("CanteraLight", -35.05, 0, 0.8, 3.2, -0.45, 0.22)

    # ---- Kiosk (origin): octagonal pink base, iron railing/columns, roof + dome
    c.cyl("CanteraDark", (0, 0, 0.42), 6.2, 1.45, segments=8, radius_top=5.9)  # base skirt..floor
    c.cyl("CanteraRosa", (0, 0, 1.22), 5.7, 0.16, segments=8)                  # floor slab
    for k in range(4):  # stairs at face centres E/N/W/S
        a = math.radians(k * 90)
        for si, (rr, zz, hh) in enumerate(((6.55, 0.18, 0.55), (6.15, 0.52, 0.5))):
            c.box("CanteraRosa", (math.cos(a) * rr, math.sin(a) * rr, zz), (1.1, 2.6, hh), rot_z=a)
    dead = {0, 2, 4, 6}  # column faces with stairs get no railing (faces at 0/90/180/270 deg)
    col_pts = []
    for k in range(8):
        a = math.radians(22.5 + k * 45)
        x, y = math.cos(a) * 5.0, math.sin(a) * 5.0
        col_pts.append((x, y, a))
        c.cyl("IronDark", (x, y, 3.45), 0.10, 4.3, segments=8)
        c.cyl("IronDark", (x, y, 5.52), 0.17, 0.22, segments=8)
        c.cyl("IronDark", (x, y, 1.42), 0.16, 0.24, segments=8)
        # scroll brackets: two diagonal struts from column toward roof centre
        for sgn in (-1, 1):
            ta = a + sgn * math.radians(38)
            bx, by = math.cos(a) * 4.55, math.sin(a) * 4.55
            c.box("IronDark", (bx, by, 5.05), (0.07, 0.07, 1.35), rot_z=ta, rot_y=-0.62)
    for k in range(8):  # railings on diagonal faces only
        face_a = math.radians(k * 45)
        if int(round(math.degrees(face_a))) % 90 == 0:
            continue
        mx, my = math.cos(face_a) * 4.62, math.sin(face_a) * 4.62
        c.box("WoodDark", (mx, my, 2.28), (0.14, 3.9, 0.12), rot_z=face_a)
        c.box("IronDark", (mx, my, 1.48), (0.08, 3.9, 0.10), rot_z=face_a)
        for bi in range(-3, 4):
            off = bi * 0.52
            bx = mx - math.sin(face_a) * off
            by = my + math.cos(face_a) * off
            c.cyl("IronDark", (bx, by, 1.88), 0.028, 0.8, segments=5)
    # roof: valance band + octagonal cone + central dome + crest
    c.cyl("IronDark", (0, 0, 5.52), 6.95, 0.42, segments=8)
    c.cyl("RoofIron", (0, 0, 6.62), 6.9, 2.05, segments=8, radius_top=1.75)
    c.cyl("CanteraLight", (0, 0, 7.82), 1.78, 0.45, segments=8)
    c.sphere("CanteraLight", (0, 0, 8.0), (1.72, 1.72, 1.25))
    c.cyl("IronDark", (0, 0, 9.55), 0.05, 1.3, segments=6)
    c.cyl("IronDark", (0, 0, 9.85), 0.34, 0.07, segments=12, rot_x=math.radians(90))
    c.cyl("GoldTrim", (0, 0, 10.35), 0.11, 0.45, segments=6, radius_top=0.01)
    c.cyl("IronDark", (0, 0, 5.15), 0.035, 0.7, segments=5)       # lantern rod
    c.cyl("GlassDark", (0, 0, 4.68), 0.19, 0.34, segments=6)     # hanging lantern

    # ---- Fuente de Hebe (west of kiosk): basin, swans, Hebe statue
    FX, FY = -16.1, 4.6  # Blender local of game (-773, -6)
    c.cyl("WhiteStone", (FX, FY, 0.33), 3.6, 0.95, segments=16)
    c.cyl("WhiteStone", (FX, FY, 0.91), 3.78, 0.24, segments=16)
    c.cyl("Water", (FX, FY, 0.84), 3.15, 0.10, segments=16)
    c.cyl("WhiteStone", (FX, FY, 1.05), 1.15, 0.5, segments=12)
    c.cyl("WhiteStone", (FX, FY, 1.95), 0.62, 1.3, segments=10, radius_top=0.82)
    c.cyl("WhiteStone", (FX, FY, 2.62), 0.98, 0.18, segments=12)
    c.sphere("WhiteStone", (FX, FY, 2.95), (1.78, 1.78, 0.62))  # mid bowl
    for k in range(4):  # swans at diagonals
        a = math.radians(45 + k * 90)
        sx, sy = FX + math.cos(a) * 1.28, FY + math.sin(a) * 1.28
        c.cyl("WhiteStone", (sx, sy, 3.02), 0.52, 0.16, segments=10)
        c.sphere("WhiteStone", (sx, sy, 3.28), (0.52, 0.36, 0.30), rot_z=a)
        nx, ny = FX + math.cos(a) * 1.62, FY + math.sin(a) * 1.62
        c.cyl("WhiteStone", (nx, ny, 3.62), 0.09, 0.72, segments=6, rot_y=0.5, rot_z=a)
        c.sphere("WhiteStone", (FX + math.cos(a) * 1.78, FY + math.sin(a) * 1.78, 3.98), (0.13, 0.13, 0.13))
        for sgn in (-1, 1):
            wa = a + sgn * math.radians(55)
            wx, wy = sx + math.cos(wa) * 0.42, sy + math.sin(wa) * 0.42
            c.box("WhiteStone", (wx, wy, 3.42), (0.62, 0.07, 0.34), rot_z=wa, rot_x=0.5)
    c.cyl("WhiteStone", (FX, FY, 3.85), 0.34, 1.25, segments=10)
    c.cyl("WhiteStone", (FX, FY, 3.55), 0.55, 0.2, segments=10)
    c.cyl("WhiteStone", (FX, FY, 4.52), 1.0, 0.22, segments=12)  # Hebe pedestal disc
    # Hebe statue: dress, torso, head, raised pitcher arm
    c.cyl("WhiteStone", (FX, FY, 5.06), 0.35, 0.88, segments=10, radius_top=0.20)
    c.cyl("WhiteStone", (FX + 0.05, FY, 5.68), 0.19, 0.52, segments=8, radius_top=0.16)
    c.sphere("WhiteStone", (FX + 0.06, FY, 6.08), (0.16, 0.16, 0.18))
    c.sphere("WhiteStone", (FX - 0.05, FY - 0.08, 6.16), (0.09, 0.09, 0.09))
    c.cyl("WhiteStone", (FX + 0.30, FY, 6.18), 0.055, 0.78, segments=6, rot_y=-0.95)  # raised arm
    c.cyl("WhiteStone", (FX + 0.62, FY, 6.48), 0.10, 0.24, segments=6, radius_top=0.07)  # pitcher
    c.cyl("WhiteStone", (FX - 0.26, FY, 5.62), 0.055, 0.62, segments=6, rot_y=0.55)   # lowered arm

    # ---- Jardineras: quadrant planter polygons from queretaro.json parks
    QUADRANTS = [
        [(-729.1, -1.0), (-729.6, 1.2), (-730.4, 3.1), (-731.5, 4.8), (-734.2, 7.1), (-732.8, 10.8), (-730.8, 11.2), (-729.0, 12.7), (-715.6, 7.5), (-719.8, -4.2)],
        [(-747.5, 5.2), (-755.6, 7.9), (-756.5, 10.2), (-752.2, 20.4), (-751.0, 20.0), (-749.8, 20.6), (-748.1, 20.0), (-747.6, 18.8), (-744.0, 17.5), (-742.2, 17.7), (-740.8, 17.2), (-740.4, 16.2), (-739.1, 15.7), (-738.9, 14.7), (-737.4, 12.4), (-738.9, 8.5), (-741.1, 8.5), (-743.0, 8.1), (-745.8, 6.6)],
        [(-750.1, 25.4), (-745.3, 37.0), (-743.3, 36.4), (-741.4, 37.0), (-739.8, 38.7), (-730.6, 35.2), (-729.7, 32.1), (-733.4, 22.8), (-734.6, 22.6), (-735.8, 22.2), (-736.7, 21.6), (-737.6, 20.8)],
        [(-728.9, 21.0), (-728.2, 20.1), (-727.6, 19.1), (-727.3, 18.1), (-727.2, 17.0), (-713.9, 12.1), (-709.9, 23.5), (-710.7, 27.7), (-722.6, 32.2), (-724.9, 31.3)],
        [(-770.9, -31.8), (-772.5, -27.8), (-769.4, -20.4), (-754.2, -26.1), (-753.5, -28.9), (-756.5, -36.6)],
        [(-750.1, -38.7), (-751.1, -36.7), (-749.0, -31.2), (-745.0, -29.5), (-730.7, -34.8), (-732.1, -38.8), (-734.0, -39.5), (-735.6, -38.8), (-737.5, -39.3), (-738.1, -40.6), (-741.3, -41.6)],
        [(-743.6, -25.1), (-745.2, -21.4), (-743.5, -17.0), (-741.5, -11.8), (-738.7, -12.0), (-736.7, -11.6), (-734.7, -10.8), (-732.0, -8.7), (-722.4, -11.7), (-729.1, -30.4), (-730.4, -30.6), (-731.9, -30.1), (-732.4, -29.2)],
    ]

    def inset_ring(pts_bl, factor):
        cx = sum(p[0] for p in pts_bl) / len(pts_bl)
        cy = sum(p[1] for p in pts_bl) / len(pts_bl)
        return [(cx + (x - cx) * factor, cy + (y - cy) * factor) for x, y in pts_bl]

    for quad in QUADRANTS:
        bl = [game_to_blender(gx, gz, 0)[:2] for gx, gz in quad]
        c.ring_walls("CanteraRosa", bl, -0.35, 0.5)
        c.triangulated("Flowers", [inset_ring(bl, 0.93)], 0.52)
        c.triangulated("Hedge", [inset_ring(bl, 0.78)], 0.80)
        c.ring_walls("Hedge", inset_ring(bl, 0.78), 0.52, 0.80, flip=True)

    # Macetones: surviving iron planters on cantera bases near the central circle
    for gx, gz in ((-766.5, 10.5), (-745.5, -12.5)):
        bx, by, _ = game_to_blender(gx, gz, 0)
        c.box("CanteraRosa", (bx, by, 0.28), (1.35, 1.35, 0.95))
        c.cyl("IronDark", (bx, by, 1.05), 0.98, 0.65, segments=10, radius_top=0.82)
        c.sphere("Hedge", (bx, by, 1.62), (1.02, 1.02, 0.72))

    objs = c.build(mats, "JardinZenea")
    for o in objs:
        o.select_set(True)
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
        export_image_format="AUTO",
    )
    size = OUT_GLB.stat().st_size
    mesh_objs = [o for o in objs if o.type == "MESH"]
    faces = sum(len(o.data.polygons) for o in mesh_objs)
    print(f"[JARDINZ] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
