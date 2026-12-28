#!/usr/bin/env python3
"""Build the Teatro de la República (Querétaro) hero landmark GLB.

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG diffuse maps. Documentation,
palette, layout and footprint audit: TEATRO_REPUBLICA_FUENTES.md.

Alignment is measured, not eyeballed: the walls rise from the exact OSM
way 304920474 outer ring (= game b[39], 966 m2) and every protruding
detail stays within that polygon (audited 0.55 m2 of road-ribbon graze
at the Juarez edge — the real facade sits on the street line).

Local frame: origin = b[39] vertex centroid game (-811.1, -144.9);
Blender X = game +x, Y = game -z, Z = up; export_yup. Contents: white
stucco perimeter walls with gray-cantera base/string bands and corner
pilasters, the chamfered (ochavo) corner facade with 3 black-iron arch
gates, TEATRO DE LA REPUBLICA frieze lettering, upper balcony doors with
iron railings and niche urns, side facades with arched ground doors and
framed upper windows, parapet balustrade, and the taller stage house
over the east slice with its small rear cupola.

Run headless: Blender --background --python scripts/blender/build_teatro.py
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
OUT_GLB = ROOT / "public" / "models" / "teatro_republica.glb"
TEX_DIR = ROOT / "refs" / "teatro_republica" / "tex_256"

ORIGIN_X, ORIGIN_Z = -811.1, -144.9
SKIRT_Z = -0.6
WALL_H = 9.2

# OSM way 304920474 outer ring, game coords (the ochavo is edge D->E... see FUENTES)
B39 = [[-822.1, -155.2], [-797.1, -163.5], [-787.9, -136.3], [-821.0, -125.2], [-827.4, -144.3]]
# Stage house: eastern slice of B39 clipped at game x >= -804 (exact, shapely)
STAGE = [[-787.9, -136.3], [-797.1, -163.5], [-804.0, -161.2], [-804.0, -130.9]]


def B(gx, gz, z=0.0):
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


def ring_of(pts_game):
    return [B(gx, gz)[:2] for gx, gz in pts_game]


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
        """Single quad with 0..1 UVs (lettering panels).

        Winding gives the outward (+Y local) normal, and U decreases along
        local +X so the texture reads correctly (not mirrored) from outside.
        """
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
        "StuccoBlanco": textured_mat("TeatroStuccoMat", "stucco_blanco.jpg", 0.92),
        "CanteraGris": textured_mat("TeatroCanteraGrisMat", "cantera_gris.jpg", 0.95),
        "PlaqueTeatro": textured_mat("TeatroPlaqueMat", "plaque_teatro.jpg", 0.95),
        "CanteraLight": flat_mat("TeatroCanteraLightMat", (0.82, 0.79, 0.73), 0.95),
        "CanteraDark": flat_mat("TeatroCanteraDarkMat", (0.45, 0.42, 0.39), 0.95),
        "RoofLight": flat_mat("TeatroRoofMat", (0.81, 0.78, 0.72), 0.95),
        "WoodDark": flat_mat("TeatroWoodMat", (0.36, 0.23, 0.13), 0.8),
        "IronDark": flat_mat("TeatroIronMat", (0.09, 0.09, 0.10), 0.5, metallic=0.55),
        "GlassDark": flat_mat("TeatroGlassMat", (0.10, 0.13, 0.16), 0.35, metallic=0.2),
        "GoldTrim": flat_mat("TeatroGoldMat", (0.71, 0.57, 0.28), 0.5, metallic=0.5),
    }
    c = Collector()
    ring = ring_of(B39)
    n = len(ring)

    def edge(i):
        return ring[i], ring[(i + 1) % n]

    def edge_frame(i, out=0.0):
        (x1, y1), (x2, y2) = edge(i)
        length = math.hypot(x2 - x1, y2 - y1)
        ex, ey = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -ey, ex
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if nx * mx + ny * my < 0:  # centroid is the local origin
            nx, ny = -nx, -ny
        return (mx + nx * out, my + ny * out), (nx, ny), math.atan2(ey, ex), length

    def point_on_edge(i, t, out=0.0):
        (x1, y1), (x2, y2) = edge(i)
        (mx, my), (nx, ny), yaw, _ln = edge_frame(i, 0.0)
        return (x1 + (x2 - x1) * t + nx * out, y1 + (y2 - y1) * t + ny * out), (nx, ny), yaw

    # ---- Main walls from the exact OSM ring + base/string/cornice bands
    c.ring_walls("StuccoBlanco", ring, SKIRT_Z, WALL_H)
    for i in range(n):
        (mx, my), (nx, ny), yaw, length = edge_frame(i, 0.10)
        c.box("CanteraGris", (mx, my, 0.45), (length + 0.3, 0.22, 1.5), rot_z=yaw)          # plinth
        (mx2, my2), _, _, _ = edge_frame(i, 0.14)
        c.box("CanteraGris", (mx2, my2, 4.75), (length + 0.3, 0.28, 0.35), rot_z=yaw)      # string course
        c.box("CanteraLight", (mx2, my2, 8.95), (length + 0.35, 0.32, 0.5), rot_z=yaw)     # cornice
        # corner pilasters (gray stone strips at each vertex)
        vx, vy = ring[i]
        c.box("CanteraGris", (vx + nx * 0.10, vy + ny * 0.10, 4.6), (0.85, 0.30, 9.2), rot_z=yaw)
    roof_in = [(x * 0.96, y * 0.96) for x, y in ring]
    c.ring_walls("CanteraLight", roof_in, WALL_H, WALL_H + 0.65, flip=True)  # parapet
    c.triangulated("RoofLight", [roof_in], WALL_H + 0.68)

    # ---- Ochavo facade (edge 4: E->A): 3 iron-arch gates, lettering, balconies
    OCH = 4
    (omx, omy), (onx, ony), oyaw, _ = edge_frame(OCH, 0.0)
    for t in (0.22, 0.5, 0.78):
        (gx, gy), (nx, ny), yaw = point_on_edge(OCH, t, 0.10)
        c.box("CanteraGris", (gx, gy, 1.85), (2.3, 0.30, 3.7), rot_z=yaw)                    # arch surround
        c.box("IronDark", (gx + nx * 0.16, gy + ny * 0.16, 1.65), (1.85, 0.16, 3.3), rot_z=yaw)
        c.cyl("IronDark", (gx + nx * 0.16, gy + ny * 0.16, 3.3), 0.92, 0.16, segments=12,
              rot_x=math.pi / 2, rot_z=yaw)
        for bo in (-0.6, -0.2, 0.2, 0.6):  # iron grille bars
            c.box("IronDark", (gx + nx * 0.26 - math.sin(yaw) * bo, gy + ny * 0.26 + math.cos(yaw) * bo, 1.65),
                  (0.05, 0.05, 3.1), rot_z=yaw)
        c.box("CanteraDark", (gx - math.sin(yaw) * 1.35, gy + math.cos(yaw) * 1.35, 3.55), (0.18, 0.18, 0.5), rot_z=yaw)
    # lettering frieze panel across the ochavo
    c.panel("PlaqueTeatro", (omx + onx * 0.22, omy + ony * 0.22, 4.42), 10.6, 0.85, oyaw)
    # upper balcony doors + columns + railing
    for t in (0.22, 0.5, 0.78):
        (gx, gy), (nx, ny), yaw = point_on_edge(OCH, t, 0.10)
        c.box("CanteraGris", (gx, gy, 6.85), (2.0, 0.28, 3.5), rot_z=yaw)
        c.box("WoodDark", (gx + nx * 0.15, gy + ny * 0.15, 6.85), (1.5, 0.18, 3.1), rot_z=yaw)
        c.box("GlassDark", (gx + nx * 0.24, gy + ny * 0.24, 7.45), (1.1, 0.10, 1.2), rot_z=yaw)
        c.box("CanteraLight", (gx + nx * 0.55, gy + ny * 0.55, 5.15), (2.3, 1.1, 0.18), rot_z=yaw)  # balcony slab
        c.box("IronDark", (gx + nx * 1.05, gy + ny * 1.05, 5.85), (2.3, 0.07, 1.15), rot_z=yaw)    # railing
        c.box("IronDark", (gx + nx * 1.05, gy + ny * 1.05, 6.42), (2.3, 0.10, 0.08), rot_z=yaw)
    for t in (0.08, 0.36, 0.64, 0.92):
        (gx, gy), (nx, ny), yaw = point_on_edge(OCH, t, 0.22)
        c.cyl("CanteraLight", (gx, gy, 6.9), 0.16, 3.4, segments=8)
    # niche urns at both ochavo ends, both levels
    for t in (0.07, 0.93):
        for (zc, hh) in ((2.6, 1.6), (7.0, 1.5)):
            (gx, gy), (nx, ny), yaw = point_on_edge(OCH, t, 0.16)
            c.box("CanteraDark", (gx, gy, zc), (0.85, 0.22, hh + 0.5), rot_z=yaw)
            c.cyl("CanteraLight", (gx + nx * 0.22, gy + ny * 0.22, zc - 0.55), 0.16, 0.35, segments=8)
            c.sphere("CanteraLight", (gx + nx * 0.22, gy + ny * 0.22, zc - 0.15), (0.30, 0.30, 0.38))
            c.cyl("CanteraLight", (gx + nx * 0.22, gy + ny * 0.22, zc + 0.30), 0.20, 0.30, segments=8, radius_top=0.26)

    # ---- Side facades: arched ground doors + framed upper windows
    def dress_side(edge_i, doors_ts, wins_ts):
        for t in doors_ts:
            (gx, gy), (nx, ny), yaw = point_on_edge(edge_i, t, 0.10)
            c.box("CanteraGris", (gx, gy, 1.95), (2.0, 0.26, 3.9), rot_z=yaw)
            c.box("WoodDark", (gx + nx * 0.14, gy + ny * 0.14, 1.85), (1.55, 0.16, 3.5), rot_z=yaw)
            c.cyl("WoodDark", (gx + nx * 0.14, gy + ny * 0.14, 3.6), 0.78, 0.16, segments=10,
                  rot_x=math.pi / 2, rot_z=yaw)
        for t in wins_ts:
            (gx, gy), (nx, ny), yaw = point_on_edge(edge_i, t, 0.10)
            c.box("CanteraGris", (gx, gy, 6.9), (1.7, 0.26, 2.9), rot_z=yaw)
            c.box("GlassDark", (gx + nx * 0.15, gy + ny * 0.15, 6.9), (1.25, 0.14, 2.4), rot_z=yaw)
            c.box("WoodDark", (gx + nx * 0.20, gy + ny * 0.20, 6.05), (0.5, 0.10, 0.9), rot_z=yaw)

    dress_side(0, [0.25, 0.5, 0.75], [0.2, 0.42, 0.64, 0.86])   # north (Peralta)
    dress_side(3, [0.3, 0.62], [0.2, 0.45, 0.7, 0.9])          # west (Juarez)
    dress_side(2, [0.45], [0.25, 0.6])                          # south (back)

    # ---- Stage house over the east slice + rear cupola
    stage_ring = ring_of(STAGE)
    c.ring_walls("StuccoBlanco", stage_ring, WALL_H - 0.55, 13.2)
    scx = sum(p[0] for p in stage_ring) / len(stage_ring)
    scy = sum(p[1] for p in stage_ring) / len(stage_ring)
    stage_in = [(scx + (x - scx) * 0.96, scy + (y - scy) * 0.96) for x, y in stage_ring]
    c.triangulated("RoofLight", [stage_in], 13.35)
    cup = B(-796, -146)[:2]
    c.cyl("CanteraLight", (cup[0], cup[1], 13.8), 1.4, 1.1, segments=10)
    c.sphere("CanteraDark", (cup[0], cup[1], 14.35), (1.5, 1.5, 1.0))
    c.cyl("IronDark", (cup[0], cup[1], 15.5), 0.05, 0.9, segments=6)

    objs = c.build(mats, "TeatroRep")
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
    print(f"[TEATRO] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
