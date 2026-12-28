#!/usr/bin/env python3
"""Build the Museo Regional de Querétaro (ex Convento de San Francisco) hero GLB.

HD-first PBR -> PS1 derived (Etapa 8+). Documentation, palette, layout and
footprint audit: MUSEO_REGIONAL_FUENTES.md. The footprint is OSM relation
4147401 verbatim: outer ring + its two cloister patios kept open as holes.

Local frame: origin = outer-ring centroid game (-636.1, 63.2);
Blender X = game +x, Y = game -z, Z = up; export_yup.

Run headless: Blender --background --python scripts/blender/build_museo.py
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
OUT_GLB = ROOT / "public" / "models" / "museo_regional.glb"
TEX_DIR = ROOT / "refs" / "museo_regional" / "tex_256"

ORIGIN_X, ORIGIN_Z = -636.1, 63.2
SKIRT_Z = -0.4
WALL_H = 9.5

OUTER = [[-672.3, 32.9], [-644.9, 105.3], [-599.7, 88.1], [-622.4, 28.2], [-636.4, 33.6], [-641.2, 21.1]]
HOLE_N = [[-662.7, 32.9], [-643.9, 25.9], [-636.8, 44.1], [-656.3, 51.4]]   # main cloister
HOLE_S = [[-651.8, 65.7], [-621.2, 53.9], [-610.4, 80.7], [-641.9, 93.5]]   # south patio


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
        "StuccoRojo": textured_mat("MuseoStuccoRojoMat", "stucco_rojo.jpg", 0.92),
        "CanteraRosa": textured_mat("MuseoCanteraRosaMat", "cantera_rosa.jpg", 0.95),
        "RoofTile": flat_mat("MuseoRoofTileMat", (0.62, 0.36, 0.27), 0.95),
        "Ochre": flat_mat("MuseoOchreMat", (0.79, 0.64, 0.36), 0.92),
        "CanteraLight": flat_mat("MuseoCanteraLightMat", (0.85, 0.76, 0.67), 0.95),
        "CanteraDark": flat_mat("MuseoCanteraDarkMat", (0.45, 0.40, 0.36), 0.95),
        "WoodDark": flat_mat("MuseoWoodMat", (0.36, 0.23, 0.13), 0.8),
        "IronDark": flat_mat("MuseoIronMat", (0.10, 0.11, 0.12), 0.5, metallic=0.5),
        "GlassDark": flat_mat("MuseoGlassMat", (0.08, 0.10, 0.13), 0.35, metallic=0.2),
        "Water": flat_mat("MuseoWaterMat", (0.30, 0.49, 0.45), 0.25),
        "Hedge": flat_mat("MuseoHedgeMat", (0.20, 0.31, 0.17), 0.95),
    }
    c = Collector()
    outer = ring_of(OUTER)
    hole_n = ring_of(HOLE_N)
    hole_s = ring_of(HOLE_S)
    ocen = centroid(outer)

    # Outer walls (red stucco), parapet, roof sheet with both patios open
    c.ring_walls("StuccoRojo", outer, SKIRT_Z, WALL_H)
    par_in = [(ocen[0] + (x - ocen[0]) * 0.96, ocen[1] + (y - ocen[1]) * 0.96) for x, y in outer]
    c.ring_walls("CanteraRosa", par_in, WALL_H, WALL_H + 0.55, flip=True)
    c.triangulated("RoofTile", [outer, hole_n, hole_s], WALL_H + 0.08)

    # Ochre string course + cornice bands along every outer edge
    n = len(outer)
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
        c.box("Ochre", (mx + nx * 0.12, my + ny * 0.12, 5.0), (length + 0.2, 0.24, 0.35), rot_z=yaw)
        c.box("Ochre", (mx + nx * 0.14, my + ny * 0.14, 9.15), (length + 0.2, 0.28, 0.4), rot_z=yaw)

    # Patio inner walls (cantera) + arcade arch recesses, two levels per edge
    for hole in (hole_n, hole_s):
        hcen = centroid(hole)
        c.ring_walls("CanteraRosa", hole, -0.2, WALL_H, flip=True)
        c.triangulated("CanteraLight", [hole], 0.12)
        nh = len(hole)
        for (vx, vy) in hole:
            c.cyl("CanteraLight", (vx, vy, WALL_H / 2), 0.30, WALL_H + 0.2, segments=8)
        for i in range(nh):
            x1, y1 = hole[i]
            x2, y2 = hole[(i + 1) % nh]
            length = math.hypot(x2 - x1, y2 - y1)
            ex, ey = (x2 - x1) / length, (y2 - y1) / length
            nx, ny = -ey, ex
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            if nx * (mx - hcen[0]) + ny * (my - hcen[1]) > 0:
                nx, ny = -nx, -ny  # toward the wall (away from patio centre)
            yaw = math.atan2(ey, ex)
            steps = max(2, int(length // 4.2))
            for s in range(steps):
                t = (s + 0.5) / steps
                ax = x1 + (x2 - x1) * t + nx * 0.06
                ay = y1 + (y2 - y1) * t + ny * 0.06
                c.box("GlassDark", (ax, ay, 1.85), (2.0, 0.14, 3.4), rot_z=yaw)   # ground arcade
                c.box("GlassDark", (ax, ay, 6.3), (2.0, 0.14, 2.7), rot_z=yaw)    # upper arcade
                c.box("CanteraLight", (ax, ay, 4.55), (2.2, 0.18, 0.3), rot_z=yaw)  # arcade band

    # Main patio fountain (octagonal cantera basin + pedestal bowl)
    fc = centroid(hole_n)
    c.cyl("CanteraDark", (fc[0], fc[1], 0.55), 2.7, 0.95, segments=8)
    c.cyl("CanteraLight", (fc[0], fc[1], 1.08), 2.9, 0.22, segments=8)
    c.cyl("Water", (fc[0], fc[1], 1.05), 2.45, 0.12, segments=8)
    c.cyl("CanteraLight", (fc[0], fc[1], 1.55), 0.38, 1.0, segments=8)
    c.sphere("CanteraLight", (fc[0], fc[1], 2.15), (1.15, 1.15, 0.42))
    c.cyl("CanteraLight", (fc[0], fc[1], 2.55), 0.12, 0.5, segments=6)

    # South patio planters (trees already render from the canopy layer)
    sc = centroid(hole_s)
    for dx, dy in ((-6, -4), (6, -3), (-5, 5), (5, 4)):
        c.box("CanteraLight", (sc[0] + dx, sc[1] + dy, 0.32), (3.0, 1.4, 0.5), rot_z=0.5)
        c.sphere("Hedge", (sc[0] + dx, sc[1] + dy, 0.78), (1.45, 0.68, 0.42), rot_z=0.5)

    # ---- Facade dressing helpers (outer edges)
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

    def dress_edge(i, upper_ts, ground_ts):
        (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(i)
        for t in upper_ts:
            wx = x1 + (x2 - x1) * t + nx * 0.14
            wy = y1 + (y2 - y1) * t + ny * 0.14
            c.box("Ochre", (wx, wy, 7.55), (1.85, 0.22, 2.7), rot_z=yaw)
            c.box("GlassDark", (wx + nx * 0.12, wy + ny * 0.12, 7.45), (1.35, 0.14, 2.2), rot_z=yaw)
            c.box("WoodDark", (wx + nx * 0.18, wy + ny * 0.18, 6.55), (0.45, 0.10, 0.7), rot_z=yaw)
            c.box("CanteraLight", (wx + nx * 0.30, wy + ny * 0.30, 6.18), (1.7, 0.55, 0.14), rot_z=yaw)
        for t in ground_ts:
            wx = x1 + (x2 - x1) * t + nx * 0.14
            wy = y1 + (y2 - y1) * t + ny * 0.14
            c.box("Ochre", (wx, wy, 2.0), (2.05, 0.22, 3.4), rot_z=yaw)
            c.box("GlassDark", (wx + nx * 0.12, wy + ny * 0.12, 1.9), (1.55, 0.14, 2.9), rot_z=yaw)

    # West facade to Corregidora (edge 0) with the museum entrance portal
    dress_edge(0, [0.12, 0.26, 0.62, 0.76, 0.9], [0.08, 0.2, 0.7, 0.84])
    (x1, y1), (x2, y2), (nx, ny), yaw, _ln = edge_frame(0)
    t_portal = 0.45
    px = x1 + (x2 - x1) * t_portal + nx * 0.18
    py = y1 + (y2 - y1) * t_portal + ny * 0.18
    c.box("Ochre", (px, py, 2.35), (3.4, 0.4, 4.7), rot_z=yaw)
    c.box("WoodDark", (px + nx * 0.18, py + ny * 0.18, 2.05), (2.5, 0.22, 4.1), rot_z=yaw)
    c.cyl("WoodDark", (px + nx * 0.18, py + ny * 0.18, 4.05), 1.25, 0.22, segments=12,
          rot_x=math.pi / 2, rot_z=yaw)
    c.box("Ochre", (px + nx * 0.22, py + ny * 0.22, 5.15), (3.8, 0.34, 0.55), rot_z=yaw)
    # South + east facades, sparse
    dress_edge(1, [0.25, 0.5, 0.75], [0.2, 0.55, 0.85])
    dress_edge(2, [0.2, 0.45, 0.7, 0.9], [0.3, 0.65])

    objs = c.build(mats, "MuseoReg")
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
    print(f"[MUSEO] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
