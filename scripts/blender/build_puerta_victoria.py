#!/usr/bin/env python3
"""Build the Plaza Puerta La Victoria (mall) hero landmark GLB.

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG maps. Documentation, palette,
layout and footprint audit: PUERTA_VICTORIA_FUENTES.md.

Local frame: origin = b831 vertex centroid game (410.0, 875.5); Blender
X = game +x, Y = game -z, Z = up; export_yup. Contents: the two retail
wings of the mall over their OSM footprint parts (west anchor + east wing
with rooftop photovoltaics), the curved pedestrian track between them,
the two elliptical tensile lonarias (north/south piazzas on branched
masts), the mid-track hypar sail canopy, track-facing terraces with glass
railings and storefront bands, blue slot lighting on the east wing, north
entrance plaza from Av. Constituyentes with sign pylons, planters,
benches, bollards and two generic exhibition sculptures.

Run headless: Blender --background --python scripts/blender/build_puerta_victoria.py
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
OUT_GLB = ROOT / "public" / "models" / "puerta_victoria.glb"
TEX_DIR = ROOT / "refs" / "puerta_victoria" / "tex_256"

ORIGIN_X, ORIGIN_Z = 410.0, 875.5
SKIRT_Z = -0.6
WING_H = 13.2

# Game-coordinate polygons (from OSM b[831] split by the track corridor, §3;
# exact outlines, NOT simplified — a 2 m simplification here overlapped
# centro_sur[2010] by 5 m², and a straight x<388 cut wrongly put the north
# lonaria over the west wing roof; both caught by audit/visual QA)
WEST_WING = [[316.4, 765.8], [307.4, 767.0], [333.8, 974.5], [392.3, 967.1],
             [399.8, 963.8], [405.7, 962.7], [411.5, 993.8], [417.4, 992.7],
             [417.2, 992.0], [408.6, 946.1], [395.8, 926.1], [375.9, 897.2],
             [375.4, 896.3], [374.9, 895.3], [374.5, 894.2], [374.2, 893.1],
             [361.2, 827.1], [361.1, 826.5], [355.1, 783.5], [355.0, 782.4],
             [355.0, 781.2], [355.5, 775.3], [350.9, 774.6], [341.6, 766.0], [314.9, 753.4]]
EAST_WING = [[446.6, 987.4], [456.2, 980.9], [465.9, 949.5], [467.7, 943.8],
             [473.7, 912.3], [471.4, 894.8], [470.5, 888.0], [469.5, 877.9],
             [461.3, 845.6], [446.4, 813.9], [436.8, 793.6], [417.1, 782.0],
             [377.3, 778.2], [377.1, 781.6], [382.9, 823.2], [395.4, 886.6],
             [414.1, 913.8], [414.3, 914.1], [428.3, 936.1], [428.8, 937.0],
             [429.2, 938.0], [429.6, 939.0], [429.8, 940.0], [438.8, 988.0], [438.9, 988.8]]
TRACK = [[438.9, 988.8], [438.8, 988.0], [429.8, 940.0], [429.6, 939.0], [429.2, 938.0],
         [428.8, 937.0], [428.3, 936.1], [414.3, 914.1], [414.1, 913.8], [395.4, 886.6],
         [382.9, 823.2], [377.1, 781.6], [377.3, 778.2], [372.0, 777.7], [355.5, 775.3],
         [355.0, 781.2], [355.0, 782.4], [355.1, 783.5], [361.1, 826.5], [361.2, 827.1],
         [374.2, 893.1], [374.5, 894.2], [374.9, 895.3], [375.4, 896.3], [375.9, 897.2],
         [395.8, 926.1], [408.6, 946.1], [417.2, 992.0], [417.4, 992.7]]
TRACK_LINE = [(368, 754), (366, 782), (372, 825), (385, 891), (405, 920), (419, 942), (428, 990)]


def B(gx, gz, z=0.0):
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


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


def textured_mat(name, tex_file, roughness=0.92, double_sided=False):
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
    if double_sided:
        mat.use_backface_culling = False
    return mat


def flat_mat(name, color, roughness=0.9, metallic=0.0, emissive=None, double_sided=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emissive is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.55
    if double_sided:
        mat.use_backface_culling = False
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

    def hypar(self, mat_name, center, size_x, size_y, yaw, zcorners, seg=6):
        """Hypar (saddle) tensile canopy grid. zcorners = (z++, z-+, z--, z+-) at (+x+y,-x+y,-x-y,+x-y)."""
        bm, uv_layer = self._get(mat_name)
        cx, cy = center
        ca, sa = math.cos(yaw), math.sin(yaw)
        verts = []
        for j in range(seg + 1):
            row = []
            for i in range(seg + 1):
                fx = i / seg * 2 - 1
                fy = j / seg * 2 - 1
                # bilinear saddle interpolation
                z = ((zcorners[0] * (fx + 1) / 2 + zcorners[3] * (1 - (fx + 1) / 2)) * (fy + 1) / 2
                     + (zcorners[1] * (fx + 1) / 2 + zcorners[2] * (1 - (fx + 1) / 2)) * (1 - (fy + 1) / 2))
                lx, ly = fx * size_x / 2, fy * size_y / 2
                wx = cx + lx * ca - ly * sa
                wy = cy + lx * sa + ly * ca
                row.append(bm.verts.new((wx, wy, z)))
            verts.append(row)
        for j in range(seg):
            for i in range(seg):
                nf = bm.faces.new([verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]])
                nf.smooth = True
                nf.normal_update()
                for loop in nf.loops:
                    co = loop.vert.co
                    loop[uv_layer].uv = (co.x * 0.05, co.y * 0.05)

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


def dist_to_track(gx, gz):
    best = 1e9
    best_pt = None
    for i in range(len(TRACK_LINE) - 1):
        ax, az = TRACK_LINE[i]
        bx, bz = TRACK_LINE[i + 1]
        dx, dz = bx - ax, bz - az
        L2 = dx * dx + dz * dz
        t = max(0.0, min(1.0, ((gx - ax) * dx + (gz - az) * dz) / L2)) if L2 > 0 else 0
        px, pz = ax + t * dx, az + t * dz
        d = math.hypot(gx - px, gz - pz)
        if d < best:
            best, best_pt = d, (px, pz)
    return best, best_pt


def build():
    clear_scene()
    mats = {
        "PanelLight": textured_mat("PvPanelMat", "panel_light.jpg", 0.85),
        "SolarDark": textured_mat("PvSolarMat", "solar_dark.jpg", 0.45),
        "PavingMid": textured_mat("PvPavingMat", "paving_mid.jpg", 0.95),
        "Hedge": textured_mat("PvHedgeMat", "hedge.jpg", 0.95),
        "RoofLight": flat_mat("PvRoofLightMat", (0.81, 0.80, 0.77), 0.95),
        "WhitePaint": flat_mat("PvWhiteMat", (0.92, 0.92, 0.90), 0.6),
        "SailWhite": flat_mat("PvSailMat", (0.94, 0.93, 0.90), 0.7, double_sided=True),
        "GlassDark": flat_mat("PvGlassDarkMat", (0.13, 0.17, 0.20), 0.3, metallic=0.3),
        "GlassLight": flat_mat("PvGlassLightMat", (0.62, 0.78, 0.92), 0.35, emissive=(0.45, 0.65, 0.95)),
        "BlueSlot": flat_mat("PvBlueSlotMat", (0.16, 0.42, 0.85), 0.4, emissive=(0.15, 0.40, 0.95)),
        "CanteraDark": flat_mat("PvCanteraDarkMat", (0.45, 0.42, 0.39), 0.95),
        "WoodDark": flat_mat("PvWoodMat", (0.43, 0.29, 0.18), 0.8),
        "Bronze": flat_mat("PvBronzeMat", (0.29, 0.23, 0.16), 0.5, metallic=0.6),
        "GoldTrim": flat_mat("PvGoldMat", (0.78, 0.64, 0.29), 0.5, metallic=0.4),
    }
    c = Collector()

    west_ring = [B(gx, gz)[:2] for gx, gz in WEST_WING]
    east_ring = [B(gx, gz)[:2] for gx, gz in EAST_WING]
    track_ring = [B(gx, gz)[:2] for gx, gz in TRACK]

    # ---- Wings: panel walls, roofs (west light / east photovoltaic), parapets
    for ring, roof_mat, is_east in ((west_ring, "RoofLight", False), (east_ring, "SolarDark", True)):
        c.ring_walls("PanelLight", ring, SKIRT_Z, WING_H)
        ccx = sum(p[0] for p in ring) / len(ring)
        ccy = sum(p[1] for p in ring) / len(ring)
        top_in = [(ccx + (x - ccx) * 0.965, ccy + (y - ccy) * 0.965) for x, y in ring]
        c.triangulated(roof_mat, [top_in], WING_H + 0.35)
        c.ring_walls("PanelLight", top_in, WING_H, WING_H + 0.55, flip=True)
    # (parapet ring above uses the inset ring; walls below use the true outline)

    # ---- Track-facing terraces + storefront bands + blue slots (east wing)
    def edge_mid_game(p1, p2):
        return ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)

    def dress_facade(wing_game, wing_ring, is_east):
        n = len(wing_game)
        ccx = sum(p[0] for p in wing_ring) / len(wing_ring)
        ccy = sum(p[1] for p in wing_ring) / len(wing_ring)
        for i in range(n):
            g1, g2 = wing_game[i], wing_game[(i + 1) % n]
            b1, b2 = wing_ring[i], wing_ring[(i + 1) % n]
            length = math.hypot(b2[0] - b1[0], b2[1] - b1[1])
            if length < 14:
                continue
            mgx, mgz = edge_mid_game(g1, g2)
            d_track, near_pt = dist_to_track(mgx, mgz)
            track_facing = d_track < 17
            yaw = math.atan2(b2[1] - b1[1], b2[0] - b1[0])
            # normal toward track (or away = street) in Blender space
            nx, ny = -math.sin(yaw), math.cos(yaw)
            tb = B(near_pt[0], near_pt[1])[:2]
            mxb, myb = (b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2
            if (tb[0] - mxb) * nx + (tb[1] - myb) * ny < 0:
                nx, ny = -nx, -ny
            if not track_facing:
                nx, ny = -nx, -ny  # street side: band sits on the outer face
            segs = max(1, int(length // 9))
            for s in range(segs):
                t = (s + 0.5) / segs
                ex = b1[0] + (b2[0] - b1[0]) * t
                ey = b1[1] + (b2[1] - b1[1]) * t
                seg_len = length / segs - 0.7
                # ground storefront glass
                c.box("GlassDark", (ex + nx * 0.16, ey + ny * 0.16, 2.1), (seg_len, 0.3, 3.6), rot_z=yaw)
                if track_facing:
                    # terrace slab + glass railing at level 2, second glass band, blue slots east
                    c.box("CanteraDark", (ex + nx * 0.85, ey + ny * 0.85, 4.35), (seg_len + 0.4, 1.7, 0.28), rot_z=yaw)
                    c.box("GlassLight", (ex + nx * 1.62, ey + ny * 1.62, 5.15), (seg_len + 0.4, 0.08, 1.15), rot_z=yaw)
                    c.box("GlassDark", (ex + nx * 0.16, ey + ny * 0.16, 7.1), (seg_len, 0.3, 2.6), rot_z=yaw)
                    if is_east:
                        c.box("BlueSlot", (ex + nx * 0.30, ey + ny * 0.30, 11.0), (seg_len * 0.8, 0.14, 0.45),
                              rot_z=yaw, rot_x=0.0)
                        # diagonal tilt illusion: rotate slot in its plane via rot_y on the box frame
                        c.box("BlueSlot", (ex + nx * 0.30, ey + ny * 0.30, 10.2), (seg_len * 0.55, 0.14, 0.4),
                              rot_z=yaw)
                else:
                    # street side upper glass band
                    c.box("GlassDark", (ex + nx * 0.16, ey + ny * 0.16, 9.6), (seg_len, 0.3, 2.2), rot_z=yaw)

    dress_facade(WEST_WING, west_ring, False)
    dress_facade(EAST_WING, east_ring, True)

    # ---- Track floor + north entrance plaza slab
    c.triangulated("PavingMid", [track_ring], 0.14)
    entrance = [B(gx, gz)[:2] for gx, gz in [[340, 753], [396, 756], [377.3, 778.2], [355.5, 775.3]]]
    c.triangulated("PavingMid", [entrance], 0.14)

    # ---- Lonarias: elliptical saucer canopies on branched masts
    def lonaria(gx, gz, rx, ry, top_z):
        cx_, cy_, _ = B(gx, gz)
        c.sphere("SailWhite", (cx_, cy_, top_z), (rx, ry, 2.1))
        c.sphere("GlassLight", (cx_, cy_, top_z - 0.85), (rx * 0.94, ry * 0.94, 0.55))
        for sgn in (-1, 1):
            mx = cx_ + sgn * rx * 0.42
            c.cyl("WhitePaint", (mx, cy_, top_z / 2), 0.5, top_z - 1.2, segments=10)
            for ba in (-0.7, 0.0, 0.7):
                # branch arms stay UNDER the saucer (centred below its rim)
                c.cyl("WhitePaint", (mx + math.sin(ba) * rx * 0.22, cy_ + math.cos(ba) * ry * 0.20, top_z - 2.3),
                      0.14, rx * 0.5, segments=6, rot_y=math.radians(52), rot_z=ba + (0 if sgn > 0 else math.pi))

    lonaria(366, 782, 17, 13.5, 14.8)
    lonaria(419, 942, 20, 19, 15.4)

    # ---- Mid-track hypar sail canopy + corner masts
    sail_c = B(385, 891)[:2]
    c.hypar("SailWhite", sail_c, 30, 26, -0.36, (14.6, 10.6, 14.6, 10.6))
    for (lx, ly, lz) in ((13, 11, 14.6), (-13, 11, 10.6), (-13, -11, 14.6), (13, -11, 10.6)):
        wx = sail_c[0] + lx * math.cos(-0.36) - ly * math.sin(-0.36)
        wy = sail_c[1] + lx * math.sin(-0.36) + ly * math.cos(-0.36)
        c.cyl("WhitePaint", (wx, wy, lz / 2), 0.28, lz, segments=8)

    # ---- Track furniture: planters, benches, sculptures at the piazzas
    def bench(cx_, cy_, yaw):
        for soy in (-0.16, 0.0, 0.16):
            c.box("WoodDark", (cx_ - math.sin(yaw) * soy, cy_ + math.cos(yaw) * soy, 0.62),
                  (2.3, 0.13, 0.06), rot_z=yaw)
        c.box("WoodDark", (cx_ - math.sin(yaw) * -0.30, cy_ + math.cos(yaw) * -0.30, 1.05),
              (2.3, 0.06, 0.5), rot_z=yaw, rot_x=-0.18)
        for sgn in (-1, 1):
            c.box("CanteraDark", (cx_ + math.cos(yaw) * sgn * 0.85, cy_ + math.sin(yaw) * sgn * 0.85, 0.35),
                  (0.22, 0.55, 0.5), rot_z=yaw)

    # positions along the track centreline (game), offset to both sides
    track_pts = [(366, 800), (370, 845), (380, 870), (398, 905), (412, 925), (424, 962)]
    for (gx, gz) in track_pts:
        for sgn in (-1, 1):
            ox = gx + sgn * 8.2
            oz = gz + (2 if sgn > 0 else -2)
            bx_, by_, _ = B(ox, oz)
            c.box("CanteraDark", (bx_, by_, 0.42), (3.4, 1.3, 0.55), rot_z=-0.36)
            c.sphere("Hedge", (bx_, by_, 0.95), (1.7, 0.62, 0.42), rot_z=-0.36)
            if (gx + gz) % 3 < 1.5:
                bench(bx_ - sgn * 1.6, by_, -0.36 + (math.pi / 2 if sgn > 0 else -math.pi / 2))

    # abstract bronze sculptures in the two piazzas
    for gx, gz in ((352, 792), (434, 956)):
        sx_, sy_, _ = B(gx, gz)
        c.cyl("CanteraDark", (sx_, sy_, 0.35), 1.5, 0.7, segments=12)
        c.cyl("Bronze", (sx_, sy_, 2.2), 0.42, 3.0, segments=10, radius_top=0.08, rot_y=0.32)
        c.sphere("Bronze", (sx_ + 0.55, sy_ + 0.2, 3.6), (0.55, 0.5, 0.85), rot_z=0.4)

    # ---- North entrance: sign pylons (blank panels), bollards, hedge planters
    for gx, gz in ((348, 762), (388, 766)):
        px_, py_, _ = B(gx, gz)
        c.box("PanelLight", (px_, py_, 4.4), (2.6, 0.7, 8.8), rot_z=-0.36)
        c.box("GoldTrim", (px_, py_, 8.2), (2.75, 0.85, 0.5), rot_z=-0.36)
    for i in range(9):
        gx = 348 + i * 5.0
        bx_, by_, _ = B(gx, 759)
        c.cyl("CanteraDark", (bx_, by_, 0.55), 0.10, 0.85, segments=8)
    for gx, gz in ((352, 770), (384, 772)):
        hx_, hy_, _ = B(gx, gz)
        c.box("CanteraDark", (hx_, hy_, 0.4), (7.5, 1.4, 0.6), rot_z=-0.36)
        c.sphere("Hedge", (hx_, hy_, 0.95), (3.6, 0.65, 0.5), rot_z=-0.36)

    objs = c.build(mats, "PuertaVic")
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
    print(f"[PUE] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces)")


build()
