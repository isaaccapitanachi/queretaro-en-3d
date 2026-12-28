#!/usr/bin/env python3
"""Build the Antiguo Palacio Municipal de Querétaro hero landmark GLB.

HD-first PBR -> PS1 derived (Etapa 8+), same pattern as the other heroes:
merged per-material collectors, packed 256px JPEG maps. Documentation,
palette, layout and footprint audit: PALACIO_MUNICIPAL_FUENTES.md.

Footprint = Catastro pilot footprint cp[777] verbatim (outer ring + its
NW patio hole kept open), south frontage to the Jardín Guerrero across
Andador Madero. The old OSM boxes inside (incl. the patio infill b[4714])
are suppressed in the engine by the filled polygon.

Local frame: origin = cp[777] vertex centroid game (-1027.6, 185.8);
Blender X = game +x, Y = game -z, Z = up; export_yup.

Run headless: Blender --background --python scripts/blender/build_palacio.py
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
OUT_GLB = ROOT / "public" / "models" / "palacio_municipal.glb"
TEX_DIR = ROOT / "refs" / "palacio_municipal" / "tex_256"

ORIGIN_X, ORIGIN_Z = -1027.6, 185.8
SKIRT_Z = -0.4
WALL_H = 10.8

# cp[777] outer ring + patio hole, game coords (verbatim from the pilot JSON)
OUTER = [[-1008.15, 212.33], [-1017.54, 183.85], [-1028.3, 185.89], [-1030.79, 173.2],
         [-1021.64, 171.4], [-1024.1, 163.95], [-1052.29, 174.69], [-1037.88, 221.44]]
HOLE = [[-1046.7, 188.39], [-1049.39, 174.5], [-1035.3, 171.81], [-1032.61, 185.7]]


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
        "CanteraRosa": textured_mat("PalCanteraRosaMat", "cantera_rosa.jpg", 0.95),
        "PlaqueEscudo": textured_mat("PalPlaqueMat", "plaque_escudo.jpg", 0.95),
        "CanteraLight": flat_mat("PalCanteraLightMat", (0.85, 0.76, 0.67), 0.95),
        "CanteraDark": flat_mat("PalCanteraDarkMat", (0.55, 0.42, 0.36), 0.95),
        "RoofMat": flat_mat("PalRoofMat", (0.72, 0.58, 0.48), 0.95),
        "WoodDark": flat_mat("PalWoodMat", (0.43, 0.29, 0.18), 0.8),
        "IronDark": flat_mat("PalIronMat", (0.10, 0.11, 0.12), 0.5, metallic=0.5),
        "GlassDark": flat_mat("PalGlassMat", (0.08, 0.10, 0.13), 0.35, metallic=0.2),
        "Hedge": flat_mat("PalHedgeMat", (0.20, 0.31, 0.17), 0.95),
    }
    c = Collector()
    outer = ring_of(OUTER)
    hole = ring_of(HOLE)
    ocen = centroid(outer)
    n = len(outer)

    # Outer walls (rusticated pink cantera), parapet, roof with patio open
    c.ring_walls("CanteraRosa", outer, SKIRT_Z, WALL_H)
    par_in = [(ocen[0] + (x - ocen[0]) * 0.96, ocen[1] + (y - ocen[1]) * 0.96) for x, y in outer]
    c.ring_walls("CanteraLight", par_in, WALL_H, WALL_H + 0.5, flip=True)
    c.triangulated("RoofMat", [outer, hole], WALL_H + 0.05)
    # patio inner walls + floor
    c.ring_walls("CanteraRosa", hole, -0.2, WALL_H, flip=True)
    c.triangulated("CanteraLight", [hole], 0.12)
    hcen = centroid(hole)
    c.cyl("CanteraDark", (hcen[0], hcen[1], 0.5), 1.7, 0.85, segments=8)
    c.cyl("CanteraLight", (hcen[0], hcen[1], 1.0), 0.3, 0.7, segments=8)
    for (vx, vy) in hole:
        c.box("Hedge", (vx + (hcen[0] - vx) * 0.18, vy + (hcen[1] - vy) * 0.18, 0.55), (1.7, 1.2, 0.9), rot_z=0.4)

    # string courses + corner pilasters on all outer edges
    for i in range(n):
        x1, y1 = outer[i]
        x2, y2 = outer[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        ex, ey = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -ey, ex
        if nx * (mx - ocen[0]) + ny * (my - ocen[1]) < 0:
            nx, ny = -nx, -ny
        yaw = math.atan2(ey, ex)
        c.box("CanteraLight", (mx + nx * 0.12, my + ny * 0.12, 4.1), (length + 0.2, 0.24, 0.4), rot_z=yaw)
        c.box("CanteraLight", (mx + nx * 0.12, my + ny * 0.12, 7.5), (length + 0.2, 0.24, 0.35), rot_z=yaw)
        c.box("CanteraLight", (mx + nx * 0.14, my + ny * 0.14, 10.45), (length + 0.2, 0.28, 0.45), rot_z=yaw)
        c.box("CanteraDark", (x1 + nx * 0.10, y1 + ny * 0.10, WALL_H / 2), (0.8, 0.26, WALL_H), rot_z=yaw)

    # ---- Facade dressing per edge (3 levels like the HMdb photo)
    def edge_frame(i, out=0.0):
        x1, y1 = outer[i]
        x2, y2 = outer[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        ex, ey = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -ey, ex
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if nx * (mx - ocen[0]) + ny * (my - ocen[1]) < 0:
            nx, ny = -nx, -ny
        return (x1, y1), (x2, y2), (nx, ny), math.atan2(ey, ex), length

    def dress_edge(i, ground_ts, mid_ts, top_ts):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        for t in ground_ts:
            wx = x1 + (x2 - x1) * t + nx * 0.14
            wy = y1 + (y2 - y1) * t + ny * 0.14
            c.box("WoodDark", (wx, wy, 1.7), (1.8, 0.20, 3.4), rot_z=yaw)
            c.box("GlassDark", (wx + nx * 0.12, wy + ny * 0.12, 2.3), (1.3, 0.12, 1.8), rot_z=yaw)
        for t in mid_ts:
            wx = x1 + (x2 - x1) * t + nx * 0.14
            wy = y1 + (y2 - y1) * t + ny * 0.14
            c.box("WoodDark", (wx, wy, 5.55), (1.45, 0.18, 2.1), rot_z=yaw)
            c.box("IronDark", (wx + nx * 0.30, wy + ny * 0.30, 5.0), (1.7, 0.07, 0.95), rot_z=yaw)
        for t in top_ts:
            wx = x1 + (x2 - x1) * t + nx * 0.14
            wy = y1 + (y2 - y1) * t + ny * 0.14
            c.box("WoodDark", (wx, wy, 9.0), (1.55, 0.18, 2.6), rot_z=yaw)
            c.box("GlassDark", (wx + nx * 0.12, wy + ny * 0.12, 9.5), (1.05, 0.12, 1.5), rot_z=yaw)
            c.box("CanteraLight", (wx + nx * 0.45, wy + ny * 0.45, 7.8), (2.0, 0.9, 0.16), rot_z=yaw)
            c.box("IronDark", (wx + nx * 0.85, wy + ny * 0.85, 8.45), (2.0, 0.07, 1.2), rot_z=yaw)

    # North frontage polyline edges 5 (to NW corner), 4, 3, 2, 1 — richest dressing
    dress_edge(5, [0.18, 0.82], [0.24, 0.76], [0.2, 0.5, 0.8])
    dress_edge(4, [0.3, 0.7], [0.5], [0.3, 0.7])
    dress_edge(3, [0.35, 0.75], [0.55], [0.3, 0.65])
    dress_edge(2, [0.4, 0.8], [0.6], [0.35, 0.7])
    dress_edge(1, [0.5], [0.5], [0.3, 0.65])
    # West / south / east — sparser
    dress_edge(6, [0.3, 0.6], [0.45], [0.3, 0.6])
    dress_edge(7, [0.25, 0.55, 0.8], [0.4, 0.7], [0.25, 0.55, 0.8])
    dress_edge(0, [0.3, 0.6], [0.45], [0.3, 0.6])

    # ---- Central portal on edge 5: arch recess, pediment, coat-of-arms panel
    (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(5)
    px = (x1 + x2) / 2 + nx * 0.20
    py = (y1 + y2) / 2 + ny * 0.20
    c.box("CanteraDark", (px, py, 2.55), (3.4, 0.35, 5.1), rot_z=yaw)
    c.box("CanteraLight", (px + nx * 0.30, py + ny * 0.30, 2.35), (2.7, 0.22, 4.2), rot_z=yaw)
    c.box("GlassDark", (px + nx * 0.42, py + ny * 0.42, 2.0), (2.1, 0.14, 3.4), rot_z=yaw)
    c.cyl("GlassDark", (px + nx * 0.42, py + ny * 0.42, 3.7), 1.05, 0.14, segments=12,
          rot_x=math.pi / 2, rot_z=yaw)
    # pediment prism above portal
    ex, ey = math.cos(yaw), math.sin(yaw)
    def along(t_along, out_off, z):
        return (px + ex * t_along + nx * out_off, py + ey * t_along + ny * out_off, z)
    tri_f = [along(-3.4, 0.0, WALL_H + 0.5), along(3.4, 0.0, WALL_H + 0.5), along(0, 0.0, WALL_H + 1.9)]
    tri_b = [along(-3.4, 0.55, WALL_H + 0.5), along(3.4, 0.55, WALL_H + 0.5), along(0, 0.55, WALL_H + 1.9)]
    c.prism("CanteraLight", tri_f, tri_b)
    c.cyl("CanteraDark", along(0, 0.30, WALL_H + 2.25), 0.22, 0.8, segments=8, radius_top=0.02)
    # escudo panel between portal and pediment
    c.panel("PlaqueEscudo", (px + nx * 0.34, py + ny * 0.34, 8.9), 5.6, 3.5, yaw)

    objs = c.build(mats, "PalacioMun")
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
    print(f"[PALACIO] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
