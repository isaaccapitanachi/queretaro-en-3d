#!/usr/bin/env python3
"""Build the Casa de la Corregidora hero GLB (Plaza de Armas mansion block).

Second INAH-priority hero (MONUMENTOS-1 inventory): replaces the raw OSM
boxes intersecting the lot (b[5511], b[5512], b[5541], b[805] sliver) and the
zenea-pilot footprint generated over it (suppressed in city.ts by exact
polygon intersection). Footprint = OSM way 34855779 outer ring (relation
12112800 "Palacio de Gobierno", same mansion complex) with its two inner
courtyard rings (ways 890158536 / 890158537), converted to game metres and
rotated to a local PCA frame (long axis NW-SE):

  - Blender X = local u (NW-SE axis), Y = local north-west axis
  - Origin = vertex-centroid of the outer ring in game coords
    (-543.44, -53.88); in-game group rotation.y = -0.792
  - Height: walls to +9.0, parapet to +9.7, buried skirt to -1.6

Reference (Wikimedia Commons "Casa de la Corregidora (Querétaro, México)",
photo GPS = OSM node 8274170755): white two-storey colonial mansion, flat
azotea behind a parapet with stone pináculos, centered stone portal with
coat of arms and an espadaña bell-gable above it on the SE facade,
balconied French windows above, barred windows at ground floor, two
interior patios.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 --python scripts/blender/build_casa_corregidora.py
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
OUT_GLB = ROOT / "public" / "models" / "casa_corregidora.glb"

# Outer ring + courtyard rings in Blender local (X=u, Y=-v), from OSM way
# 34855779 / 890158536 / 890158537 via PCA frame (see docstring).
OUTER = [(-17.9, 40.1), (-27.6, 7.2), (-14.1, 3.3), (-17.0, -6.9), (-18.6, -12.5),
         (-3.1, -17.0), (4.2, -19.1), (6.5, -11.2), (23.0, -16.0), (29.8, 7.4), (34.9, 24.7)]
INNER1 = [(-8.3, -7.7), (-5.8, 1.0), (6.5, -2.5), (4.0, -11.2)]
INNER2 = [(-14.9, 24.9), (-12.8, 30.9), (-6.5, 28.6), (-8.6, 22.8)]
WALL_H = 9.0
SKIRT_Z = -1.6


# ---------------------------------------------------------------- materials

def principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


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
        self.meshes = {}  # name -> (bmesh, uv_layer)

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

    def box(self, mat_name, center, size, rot_z=0.0, bevel=0.0):
        bm, uv_layer = self._get(mat_name)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        if bevel > 0.0:
            bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        xform = self._xform(center, rot_z=rot_z)
        vmap = {v: bm.verts.new(xform @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = False
            nf.normal_update()
            for loop in nf.loops:
                co = loop.vert.co
                loop[uv_layer].uv = ((co.x + co.y) * 0.3, co.z * 0.3)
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
                loop[uv_layer].uv = ((co.x + co.y) * 0.3, co.z * 0.3)

    def ring_walls(self, mat_name, ring, z_bot, z_top, flip=False):
        bm, uv_layer = self._get(mat_name)
        pts = list(reversed(ring)) if flip else ring
        n = len(pts)
        bot = [bm.verts.new((x, y, z_bot)) for x, y in pts]
        top = [bm.verts.new((x, y, z_top)) for x, y in pts]
        for i in range(n):
            j = (i + 1) % n
            nf = bm.faces.new([bot[i], bot[j], top[j], top[i]])
            nf.smooth = False
            for loop in nf.loops:
                co = loop.vert.co
                loop[uv_layer].uv = ((co.x + co.y) * 0.3, co.z * 0.3)

    def triangulated(self, mat_name, rings_pts, z, flip=False):
        """Flat triangulated sheet over polygon-with-holes rings at height z."""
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
                loop[uv_layer].uv = (co.x * 0.3, co.y * 0.3)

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


# ---------------------------------------------------------------- facade helpers

def seg_normal(p, q, center=(0.0, 0.0)):
    dx, dy = q[0] - p[0], q[1] - p[1]
    nx, ny = dy, -dx
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    if nx * (mx - center[0]) + ny * (my - center[1]) < 0:
        nx, ny = -nx, -ny
    ln = math.hypot(nx, ny) or 1.0
    return (nx / ln, ny / ln), math.atan2(ny, nx)


def facade_point(p, q, t, normal, out=0.18):
    return (p[0] + (q[0] - p[0]) * t + normal[0] * out, p[1] + (q[1] - p[1]) * t + normal[1] * out)


# ---------------------------------------------------------------- build

def clear_scene():
    # NOTE: never read_factory_settings here — via MCP it kills the addon
    # socket server. Deleting objects keeps preferences/addons alive.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)
    for mat in list(bpy.data.materials):
        if mat.users == 0:
            bpy.data.materials.remove(mat)


def build():
    clear_scene()
    mats = {
        "Stucco": flat_mat("CasaStuccoMat", (0.89, 0.85, 0.77), roughness=0.92),
        "StuccoDark": flat_mat("CasaStuccoDarkMat", (0.81, 0.75, 0.65), roughness=0.92),
        "Stone": flat_mat("CasaStoneMat", (0.54, 0.51, 0.46), roughness=0.95),
        "StoneLight": flat_mat("CasaStoneLightMat", (0.73, 0.70, 0.64), roughness=0.9),
        "RoofTile": flat_mat("CasaRoofMat", (0.48, 0.27, 0.17), roughness=0.9),
        "Dark": flat_mat("CasaDarkMat", (0.10, 0.09, 0.08), roughness=0.7),
        "Wood": flat_mat("CasaWoodMat", (0.15, 0.07, 0.03), roughness=0.8),
        "Iron": flat_mat("CasaIronMat", (0.10, 0.10, 0.11), roughness=0.45, metallic=0.6),
        "Bell": flat_mat("CasaBellMat", (0.28, 0.24, 0.19), roughness=0.5, metallic=0.6),
    }
    c = Collector()

    # Mass: outer walls, courtyard walls, roof sheet, buried bottom, court floors
    c.ring_walls("Stucco", OUTER, SKIRT_Z, WALL_H)
    c.ring_walls("StuccoDark", INNER1, 0.0, WALL_H, flip=True)
    c.ring_walls("StuccoDark", INNER2, 0.0, WALL_H, flip=True)
    c.triangulated("RoofTile", [OUTER, INNER1, INNER2], WALL_H + 0.03)
    c.triangulated("Stone", [OUTER, INNER1, INNER2], SKIRT_Z, flip=True)
    c.triangulated("StoneLight", [INNER1], 0.07)
    c.triangulated("StoneLight", [INNER2], 0.07)

    # Parapet + cornice band following every outer edge
    n = len(OUTER)
    for i in range(n):
        p, q = OUTER[i], OUTER[(i + 1) % n]
        normal, yaw = seg_normal(p, q)
        mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        length = math.hypot(q[0] - p[0], q[1] - p[1])
        c.box("Stucco", (mx, my, WALL_H + 0.35), (0.38, length + 0.3, 0.7), rot_z=yaw)
        c.box("StoneLight", (mx + normal[0] * 0.12, my + normal[1] * 0.12, WALL_H - 0.45),
              (0.5, length, 0.35), rot_z=yaw)

    # SE facade (photo front): portal + espadaña centered on segment (23,-16)->(29.8,7.4)
    fa, fb = (6.5, -11.2), (34.9, 24.7)
    # facade polyline points along the SE side
    facade = [(4.2, -19.1), (6.5, -11.2), (23.0, -16.0), (29.8, 7.4), (34.9, 24.7)]
    portal_pt = (27.6, 2.0)
    p_normal, p_yaw = seg_normal((23.0, -16.0), (29.8, 7.4))
    pb = (portal_pt[0] + p_normal[0] * 0.35, portal_pt[1] + p_normal[1] * 0.35)
    # Stone portal surround: pilasters + lintel + arched dark leaf with wood doors
    for sgn in (-1, 1):
        off = (math.cos(p_yaw + math.pi / 2) * sgn * 2.9, math.sin(p_yaw + math.pi / 2) * sgn * 2.9)
        c.box("Stone", (pb[0] + off[0], pb[1] + off[1], 2.6), (0.7, 1.1, 5.2), rot_z=p_yaw)
    c.box("Stone", (pb[0], pb[1], 5.45), (0.7, 6.9, 0.8), rot_z=p_yaw)
    c.box("StoneLight", (pb[0] + p_normal[0] * 0.15, pb[1] + p_normal[1] * 0.15, 6.15), (0.55, 3.2, 0.9), rot_z=p_yaw)  # coat-of-arms block
    c.box("Dark", (pb[0] - p_normal[0] * 0.1, pb[1] - p_normal[1] * 0.1, 2.2), (0.4, 4.4, 4.4), rot_z=p_yaw)
    c.cyl("Dark", (pb[0] - p_normal[0] * 0.1, pb[1] - p_normal[1] * 0.1, 4.4), 2.2, 0.4,
          segments=12, rot_y=math.pi / 2, rot_z=p_yaw)
    for sgn in (-1, 1):
        off = (math.cos(p_yaw + math.pi / 2) * sgn * 1.05, math.sin(p_yaw + math.pi / 2) * sgn * 1.05)
        c.box("Wood", (pb[0] + p_normal[0] * 0.22 + off[0], pb[1] + p_normal[1] * 0.22 + off[1], 1.9), (0.3, 2.0, 3.8), rot_z=p_yaw)
    c.box("Stone", (pb[0] + p_normal[0] * 0.9, pb[1] + p_normal[1] * 0.9, 0.18), (1.8, 6.4, 0.36), rot_z=p_yaw)

    # Espadaña bell-gable above the portal
    eb = (pb[0] - p_normal[0] * 0.3, pb[1] - p_normal[1] * 0.3)
    c.box("Stucco", (eb[0], eb[1], WALL_H + 1.1), (0.65, 5.2, 2.2), rot_z=p_yaw)
    c.box("StuccoDark", (eb[0], eb[1], WALL_H + 2.45), (0.65, 3.6, 0.7), rot_z=p_yaw)
    c.box("Dark", (eb[0] + p_normal[0] * 0.3, eb[1] + p_normal[1] * 0.3, WALL_H + 1.25), (0.3, 1.7, 1.5), rot_z=p_yaw)
    c.cyl("Bell", (eb[0] + p_normal[0] * 0.3, eb[1] + p_normal[1] * 0.3, WALL_H + 1.55), 0.42, 0.5,
          segments=8, radius_top=0.30, rot_z=p_yaw)
    c.box("Iron", (eb[0], eb[1], WALL_H + 3.3), (0.09, 0.09, 1.1), rot_z=p_yaw)
    c.box("Iron", (eb[0], eb[1], WALL_H + 3.55), (0.09, 0.7, 0.09), rot_z=p_yaw)
    c.cyl("Iron", (eb[0], eb[1], WALL_H + 4.4), 0.045, 3.6, segments=6)

    # Windows along the SE facade segments (skip near portal)
    def dist2d(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    for i in range(len(facade) - 1):
        p, q = facade[i], facade[i + 1]
        normal, yaw = seg_normal(p, q)
        seg_len = dist2d(p, q)
        steps = max(1, int(seg_len // 5.5))
        for s in range(steps + 1):
            if s == steps and i < len(facade) - 2:
                continue  # joint handled as next segment's start (avoid doubled corner windows)
            pt = facade_point(p, q, s / steps, normal)
            if dist2d(pt, portal_pt) < 6.0:
                continue
            # upper balconied window
            c.box("StoneLight", (pt[0], pt[1], 6.4), (0.3, 2.1, 2.6), rot_z=yaw)
            c.box("Dark", (pt[0] + normal[0] * 0.12, pt[1] + normal[1] * 0.12, 6.4), (0.25, 1.6, 2.2), rot_z=yaw)
            c.box("StoneLight", (pt[0] + normal[0] * 0.45, pt[1] + normal[1] * 0.45, 5.25), (0.9, 2.2, 0.16), rot_z=yaw)
            c.box("Iron", (pt[0] + normal[0] * 0.82, pt[1] + normal[1] * 0.82, 5.75), (0.07, 2.1, 0.85), rot_z=yaw)
            # ground barred window
            c.box("Stone", (pt[0], pt[1], 2.0), (0.3, 1.9, 2.2), rot_z=yaw)
            c.box("Dark", (pt[0] + normal[0] * 0.12, pt[1] + normal[1] * 0.12, 2.0), (0.25, 1.4, 1.8), rot_z=yaw)
            for bo in (-0.45, 0.0, 0.45):
                off = (math.cos(yaw + math.pi / 2) * bo, math.sin(yaw + math.pi / 2) * bo)
                c.box("StoneLight", (pt[0] + normal[0] * 0.3 + off[0], pt[1] + normal[1] * 0.3 + off[1], 2.0), (0.1, 0.12, 1.8), rot_z=yaw)

    # Sparse windows on the remaining sides
    for i in range(n):
        p, q = OUTER[i], OUTER[(i + 1) % n]
        # skip SE facade segments (already detailed)
        if (p, q) in [((4.2, -19.1), (6.5, -11.2)), ((6.5, -11.2), (23.0, -16.0)),
                      ((23.0, -16.0), (29.8, 7.4)), ((29.8, 7.4), (34.9, 24.7))]:
            continue
        normal, yaw = seg_normal(p, q)
        seg_len = math.hypot(q[0] - p[0], q[1] - p[1])
        steps = max(1, int(seg_len // 9))
        for s in range(steps + 1):
            pt = facade_point(p, q, s / steps, normal)
            c.box("Dark", (pt[0], pt[1], 6.2), (0.25, 1.4, 1.9), rot_z=yaw)
            c.box("Dark", (pt[0], pt[1], 2.1), (0.25, 1.2, 1.6), rot_z=yaw)

    # Stone pináculos along the parapet
    for i in range(n):
        p, q = OUTER[i], OUTER[(i + 1) % n]
        normal, yaw = seg_normal(p, q)
        seg_len = math.hypot(q[0] - p[0], q[1] - p[1])
        steps = max(1, int(seg_len // 7))
        for s in range(steps + 1):
            pt = (p[0] + (q[0] - p[0]) * s / steps, p[1] + (q[1] - p[1]) * s / steps)
            c.cyl("Stone", (pt[0], pt[1], WALL_H + 0.95), 0.30, 0.55, segments=6)
            c.cyl("Stone", (pt[0], pt[1], WALL_H + 1.45), 0.30, 0.5, segments=6, radius_top=0.02)

    objs = c.build(mats, "Casa")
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
    print(f"[CASA] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
