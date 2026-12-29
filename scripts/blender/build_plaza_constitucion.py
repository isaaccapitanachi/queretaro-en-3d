#!/usr/bin/env python3
"""Build the Plaza Constitución hero landmark GLB (post-2000 remodel).

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG diffuse maps. Documentation,
palette, layout and footprint audit: PLAZA_CONSTITUCION_FUENTES.md.

FIX-PLAZAS:
  - Fixed sign bug on outer edge benches (-fx*3.4 pushed ALL 8 edge benches
    OUTSIDE the slab directly into Av. Corregidora, Calle Benito Juárez Sur,
    Portal Bueno and Pino Suárez). Now placed strictly inward inside the slab.
  - Trimmed SLAB_PTS back from vehicular road curbs so EVERY slab edge has
    >= 2.35 m clearance from getRoadCarriagewayHalfWidth (r.w * 0.42 on S/P/T,
    r.w * 0.41 on R/L/V) and even the outermost perimeter step nose sits
    >= 1.35 m behind every vehicular road curb.
  - Pulled entry bollards inward onto the slab top; shortened step ends at
    chamfered corners; deepened retaining wall/step skirts to avoid floating
    on downhill slopes.
  - Enabled backface culling on all materials (doubleSided: false) and enforced
    CCW ring winding before wall/slab triangulation.
  - Automated clearance & point-in-slab assertions run before GLB export.

Local frame (Blender, export_yup): origin = fountain centre game (-675, 152),
X = game +x, Y = game -z, Z = up.

Run headless: /Applications/Blender.app/Contents/MacOS/Blender --background --python scripts/blender/build_plaza_constitucion.py
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

try:
    ROOT = Path(__file__).resolve().parents[2]
except NameError:
    ROOT = Path("/Users/user/Documents/Queretaro en 3D")
OUT_GLB = ROOT / "public" / "models" / "plaza_constitucion.glb"
TEX_DIR = ROOT / "refs" / "plaza_constitucion" / "tex_256"
CITY_JSON = ROOT / "public" / "data" / "queretaro.json"

CITY_DATA = json.loads(CITY_JSON.read_text())

ORIGIN_X, ORIGIN_Z = -675.0, 152.0  # game fountain centre
# Trimmed plaza slab polygon (game coords): original hull clipped >= 2.35 m
# behind every vehicular street carriageway half-width (Av. Corregidora,
# Calle Benito Juárez Sur, Calle José María Pino Suárez).
SLAB_PTS = [
    [-657.48, 116.66],
    [-661.30, 114.90],
    [-699.20, 128.30],
    [-710.52, 133.70],
    [-690.05, 181.19],
    [-673.30, 183.40],
    [-649.60, 173.20],
    [-639.27, 162.21],
]
SLAB_TOP = 0.55


def B(gx: float, gz: float, z: float = 0.0):
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


def G(bx: float, by: float):
    return (ORIGIN_X + bx, ORIGIN_Z - by)


def carriageway_hw(road: dict) -> float:
    k = road["k"]
    if k in ("T", "P", "S"):
        return road["w"] * 0.42
    if k == "D":
        return road["w"] * 0.43
    return road["w"] * 0.41


def dist_pt_seg(px: float, pz: float, x1: float, z1: float, x2: float, z2: float) -> float:
    dx, dz = x2 - x1, z2 - z1
    l2 = dx * dx + dz * dz
    if l2 < 1e-9:
        return math.hypot(px - x1, pz - z1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (pz - z1) * dz) / l2))
    return math.hypot(px - (x1 + t * dx), pz - (z1 + t * dz))


def min_veh_clearance(gx: float, gz: float) -> tuple[float, str]:
    best = (1e9, "")
    for r in CITY_DATA["roads"]:
        if r["k"] == "D":
            continue
        wh = carriageway_hw(r)
        pts = r["p"]
        for i in range(len(pts) - 1):
            x1, z1 = pts[i]
            x2, z2 = pts[i + 1]
            d = dist_pt_seg(gx, gz, x1, z1, x2, z2) - wh
            if d < best[0]:
                best = (d, r.get("n", ""))
    return best


def signed_area(pts) -> float:
    n = len(pts)
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))


def point_in_poly(px: float, py: float, poly) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            x_hit = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_hit:
                inside = not inside
    return inside


def dist_to_poly_edges(px: float, py: float, poly) -> float:
    return min(
        dist_pt_seg(px, py, poly[i][0], poly[i][1], poly[(i + 1) % len(poly)][0], poly[(i + 1) % len(poly)][1])
        for i in range(len(poly))
    )


def box_corners_bl(cx: float, cy: float, sx: float, sy: float, yaw: float):
    ca, sa = math.cos(yaw), math.sin(yaw)
    hx, hy = sx * 0.5, sy * 0.5
    return [
        (cx + ca * dx - sa * dy, cy + sa * dx + ca * dy)
        for dx, dy in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))
    ]


def polys_overlap(poly_a, poly_b, pad: float = 0.0) -> bool:
    """Separating-axis test for two convex 2D polygons (rectangles)."""
    def axes(p):
        for i in range(len(p)):
            dx = p[(i + 1) % len(p)][0] - p[i][0]
            dy = p[(i + 1) % len(p)][1] - p[i][1]
            ln = math.hypot(dx, dy)
            if ln > 1e-6:
                yield (-dy / ln, dx / ln)
    for ax, ay in list(axes(poly_a)) + list(axes(poly_b)):
        pa = [v[0] * ax + v[1] * ay for v in poly_a]
        pb = [v[0] * ax + v[1] * ay for v in poly_b]
        if max(pa) + pad <= min(pb) or max(pb) + pad <= min(pa):
            return False
    return True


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
    mat.use_backface_culling = True
    bsdf = principled(mat)
    bsdf.inputs["Roughness"].default_value = roughness
    img = load_packed_image(TEX_DIR / tex_file)
    if img:
        td = mat.node_tree.nodes.new("ShaderNodeTexImage")
        td.image = img
        td.extension = "REPEAT"
        mat.node_tree.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def flat_mat(name, color, roughness=0.9, metallic=0.0, emissive=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emissive is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.7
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
            nf.normal_update()
            if nf.normal.z < 0:
                nf.normal_flip()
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
        "PavingDark": textured_mat("ConstPavingMat", "paving_dark.jpg", 0.95),
        "CanteraRosa": textured_mat("ConstCanteraRosaMat", "cantera_rosa.jpg", 0.95),
        "Hedge": textured_mat("ConstHedgeMat", "hedge.jpg", 0.95),
        "CanteraDark": flat_mat("ConstCanteraDarkMat", (0.42, 0.38, 0.35), 0.95),
        "CanteraLight": flat_mat("ConstCanteraLightMat", (0.85, 0.76, 0.67), 0.95),
        "WhiteStone": flat_mat("ConstWhiteStoneMat", (0.90, 0.88, 0.83), 0.8),
        "Water": flat_mat("ConstWaterMat", (0.30, 0.49, 0.45), 0.25),
        "JetWhite": flat_mat("ConstJetMat", (0.93, 0.96, 0.97), 0.35),
        "GoldStone": flat_mat("ConstGoldStoneMat", (0.78, 0.64, 0.29), 0.55, metallic=0.25),
        "GlobeWhite": flat_mat("ConstGlobeMat", (0.95, 0.92, 0.82), 0.4, emissive=(1.0, 0.85, 0.55)),
        "WoodDark": flat_mat("ConstWoodMat", (0.43, 0.29, 0.18), 0.8),
        "Flowers": textured_mat("ConstFlowersMat", "flowers.jpg", 0.95),
    }
    c = Collector()
    ring = [B(gx, gz)[:2] for gx, gz in SLAB_PTS]
    if signed_area(ring) < 0:
        ring.reverse()
    ccx = sum(p[0] for p in ring) / len(ring)
    ccy = sum(p[1] for p in ring) / len(ring)
    n = len(ring)

    # Track audited footprints (name, corners_bl)
    audited_props: list[tuple[str, list[tuple[float, float]]]] = []
    audited_steps: list[tuple[str, list[tuple[float, float]]]] = []

    # Elevated cantera slab: deep retaining walls + paved top + tucked clean steps
    # Outermost step nose is strictly +1.00 m from trimmed SLAB_PTS -> >= 1.35 m behind road curbs.
    c.ring_walls("CanteraDark", ring, -0.85, SLAB_TOP)
    c.triangulated("PavingDark", [ring], SLAB_TOP)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 20:
            continue
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        ex, ey = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -ey, ex
        if nx * (mx - ccx) + ny * (my - ccy) < 0:
            nx, ny = -nx, -ny  # outward
        yaw = math.atan2(ey, ex)
        step_len = max(6.0, length - 2.8)  # trim at chamfered corners
        s1_cx, s1_cy = mx + nx * 0.25, my + ny * 0.25
        s2_cx, s2_cy = mx + nx * 0.75, my + ny * 0.75
        c.box("CanteraLight", (s1_cx, s1_cy, (-0.75 + 0.36) * 0.5), (step_len, 0.50, 1.11), rot_z=yaw)
        c.box("CanteraLight", (s2_cx, s2_cy, (-0.75 + 0.18) * 0.5), (step_len, 0.50, 0.93), rot_z=yaw)
        audited_steps.append((f"step_e{i}", box_corners_bl(s2_cx, s2_cy, step_len, 0.50, yaw)))

    # Fountain: annular basin + paved mound with water sheet + dancing jets
    c.cyl("CanteraDark", (0, 0, 0.98), 9.6, 0.9, segments=24)
    c.cyl("CanteraLight", (0, 0, 1.48), 9.9, 0.3, segments=24)
    c.cyl("Water", (0, 0, 1.34), 9.05, 0.14, segments=24)
    c.cyl("PavingDark", (0, 0, 2.24), 8.4, 1.75, segments=24, radius_top=2.3)
    c.cyl("Water", (0, 0, 2.20), 8.62, 1.62, segments=24, radius_top=2.48)
    c.cyl("WhiteStone", (0, 0, 3.28), 1.5, 0.5, segments=12)
    c.cyl("JetWhite", (0, 0, 5.20), 0.52, 3.4, segments=10, radius_top=0.07)
    for k in range(8):
        a = math.radians(k * 45 + 22)
        tilt = 0.45
        dirx, diry, dirz = math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)
        bx, by, bz = dirx * 5.2, diry * 5.2, 2.75
        c.cyl("JetWhite", (bx + dirx * 0.9, by + diry * 0.9, bz + dirz * 0.9), 0.10, 2.0,
              segments=6, radius_top=0.03, rot_y=tilt, rot_z=a)
    for k in range(12):
        a = math.radians(k * 30)
        c.cyl("JetWhite", (math.cos(a) * 7.9, math.sin(a) * 7.9, 1.95), 0.07, 1.15,
              segments=6, radius_top=0.02, rot_y=0.22, rot_z=a)

    # 1. Fixed landmark props first (so secondary planters/benches avoid them)
    placed_boxes: list[tuple[str, list[tuple[float, float]]]] = []

    def can_place(corners, pad=0.35, min_edge=1.2) -> bool:
        for cx, cy in corners:
            if not point_in_poly(cx, cy, ring) or dist_to_poly_edges(cx, cy, ring) < min_edge:
                return False
        for _lbl, other in placed_boxes:
            if polys_overlap(corners, other, pad=pad):
                return False
        return True

    # Golden globe pilasters along the slab edges (inset 2.0 m inward from trimmed slab)
    def edge_points(inset_m, step=13.0):
        pts = []
        for i in range(n):
            x1, y1 = ring[i]
            x2, y2 = ring[(i + 1) % n]
            length = math.hypot(x2 - x1, y2 - y1)
            if length < 8:
                continue
            ex, ey = (x2 - x1) / length, (y2 - y1) / length
            nx, ny = -ey, ex
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            if nx * (mx - ccx) + ny * (my - ccy) > 0:
                nx, ny = -nx, -ny  # inward
            cnt = int(length // step)
            for s in range(cnt + 1):
                t = (s + 0.5) / (cnt + 1)
                pts.append((x1 + (x2 - x1) * t + nx * inset_m, y1 + (y2 - y1) * t + ny * inset_m, nx, ny))
        return pts

    # Leonardo Nierman sculpture (NE quadrant, abstract white forms)
    nx_, ny_, _ = B(-658, 134)
    c.cyl("CanteraDark", (nx_, ny_, SLAB_TOP + 0.25), 1.7, 0.5, segments=12)
    c.cyl("WhiteStone", (nx_, ny_, SLAB_TOP + 2.3), 0.48, 3.6, segments=10, radius_top=0.07,
          rot_y=0.35, rot_z=0.4)
    c.cyl("WhiteStone", (nx_ + 0.8, ny_ + 0.35, SLAB_TOP + 1.9), 0.4, 2.8, segments=10, radius_top=0.06,
          rot_y=-0.3, rot_z=2.2)
    c.sphere("WhiteStone", (nx_ - 0.5, ny_ - 0.3, SLAB_TOP + 2.9), (0.85, 0.28, 1.55), rot_z=0.5)
    nb = box_corners_bl(nx_, ny_, 3.4, 3.4, 0.0)
    audited_props.append(("nierman", nb))
    placed_boxes.append(("nierman", nb))

    # Tourist info booth (SE quadrant, tucked strictly inside trimmed slab) + Qrobici dock row
    bx_, by_, _ = B(-651.0, 166.0)
    c.box("CanteraDark", (bx_, by_, SLAB_TOP + 0.15), (3.6, 3.0, 0.3))
    c.box("CanteraLight", (bx_, by_, SLAB_TOP + 1.5), (3.2, 2.6, 2.1))
    c.box("GoldStone", (bx_, by_, SLAB_TOP + 2.68), (3.9, 3.3, 0.18))
    c.box("CanteraDark", (bx_, by_ - 1.32, SLAB_TOP + 1.9), (2.2, 0.1, 0.75))
    c.box("CanteraDark", (bx_ - 1.62, by_, SLAB_TOP + 1.35), (0.1, 1.1, 1.9))
    ib = box_corners_bl(bx_, by_, 3.9, 3.3, 0.0)
    audited_props.append(("info_booth", ib))
    placed_boxes.append(("info_booth", ib))

    qx_, qy_, _ = B(-668, 176)
    for qi in range(6):
        c.cyl("CanteraDark", (qx_ + qi * 1.1 - 2.75, qy_, SLAB_TOP + 0.5), 0.09, 1.0, segments=8)
    c.box("GoldStone", (qx_ - 2.75, qy_, SLAB_TOP + 1.15), (0.18, 0.5, 1.4))
    c.box("CanteraLight", (qx_ - 2.75, qy_, SLAB_TOP + 1.9), (0.5, 0.16, 0.7))
    qb = box_corners_bl(qx_, qy_, 6.0, 0.7, 0.0)
    audited_props.append(("qrobici", qb))
    placed_boxes.append(("qrobici", qb))

    # Concentric medallion around the fountain
    c.cyl("CanteraDark", (0, 0, SLAB_TOP + 0.03), 12.7, 0.06, segments=28)
    c.cyl("CanteraRosa", (0, 0, SLAB_TOP + 0.045), 11.5, 0.06, segments=28)

    # Longest 4 slab edges -> walkway bands (reserved so beds/planters/benches stay off paths)
    edge_mid = []
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        if length >= 24:
            edge_mid.append(((x1 + x2) / 2, (y1 + y2) / 2, math.atan2(y2 - y1, x2 - x1), length, i))
    edge_mid.sort(key=lambda e: -e[3])
    walkway_boxes = []
    for (mx, my, eyaw, _ln, ei) in edge_mid[:4]:
        ex, ey = math.cos(eyaw), math.sin(eyaw)
        inx, iny = -ey, ex
        if inx * (mx - ccx) + iny * (my - ccy) > 0:
            inx, iny = -inx, -iny
        dist = math.hypot(mx, my)
        ux, uy = mx / dist, my / dist
        start_r = 12.4
        end_r = dist - 1.0
        if end_r - start_r >= 3:
            cxm = ux * (start_r + end_r) / 2
            cym = uy * (start_r + end_r) / 2
            wyaw = math.atan2(uy, ux)
            c.box("CanteraLight", (cxm, cym, SLAB_TOP + 0.045), ((end_r - start_r), 3.6, 0.09), rot_z=wyaw)
            walkway_boxes.append(box_corners_bl(cxm, cym, end_r - start_r + 0.4, 3.8, wyaw))
        # Entry bollards pulled 0.95 m inward onto the slab top
        for sgn in (-1, 1):
            blx = mx + inx * 0.95 + ex * sgn * 2.1
            bly = my + iny * 0.95 + ey * sgn * 2.1
            c.cyl("GoldStone", (blx, bly, SLAB_TOP + 0.35), 0.09, 0.7, segments=8)
            bb = box_corners_bl(blx, bly, 0.24, 0.24, 0.0)
            audited_props.append((f"bollard_e{ei}_{sgn}", bb))
            placed_boxes.append((f"bollard_e{ei}_{sgn}", bb))

    def hits_walkway(corners, pad=0.2):
        return any(polys_overlap(corners, wb, pad=pad) for wb in walkway_boxes)

    # 2. Gold pilasters along edges
    pillar_pts = edge_points(2.0)
    kept_pillars = []
    for idx, (px, py, pnx, pny) in enumerate(pillar_pts):
        if math.hypot(px, py) < 13:
            continue
        pb = box_corners_bl(px, py, 0.90, 0.90, 0.0)
        if not can_place(pb, pad=0.2, min_edge=1.1) or hits_walkway(pb, pad=0.2):
            continue
        kept_pillars.append((px, py, pnx, pny))
        c.box("GoldStone", (px, py, SLAB_TOP + 2.15), (0.55, 0.55, 4.3))
        c.box("GoldStone", (px, py, SLAB_TOP + 4.42), (0.82, 0.82, 0.28))
        c.cyl("GoldStone", (px, py, SLAB_TOP + 4.62), 0.12, 0.18, segments=8)
        c.sphere("GlobeWhite", (px, py, SLAB_TOP + 4.95), (0.32, 0.32, 0.32))
        audited_props.append((f"pillar_{idx}", pb))
        placed_boxes.append((f"pillar_{idx}", pb))

    # 3. Cube planters paired beside alternating pilasters (iconic Plaza Constitución look;
    # placed BEFORE flower beds so shrubs always appear cleanly with zero overlaps)
    for idx, (px, py, pnx, pny) in enumerate(kept_pillars):
        if idx % 2 != 0:
            continue
        ix = px + pnx * 1.85
        iy = py + pny * 1.85
        if math.hypot(ix, iy) < 15.0:
            continue
        cb = box_corners_bl(ix, iy, 1.95, 1.95, 0.0)
        if not can_place(cb, pad=0.30, min_edge=1.6) or hits_walkway(cb, pad=0.3):
            continue
        c.box("CanteraLight", (ix, iy, SLAB_TOP + 0.55), (1.9, 1.9, 1.1))
        c.sphere("Hedge", (ix, iy, SLAB_TOP + 1.55), (1.0, 1.0, 0.78))
        audited_props.append((f"planter_{idx}", cb))
        placed_boxes.append((f"planter_{idx}", cb))

    # 4. Long flower beds inset further inward (clear of pilasters, cube planters, walkways, booth, qrobici)
    for (mx, my, eyaw, _ln, ei) in edge_mid[:4]:
        ex, ey = math.cos(eyaw), math.sin(eyaw)
        inx, iny = -ey, ex
        if inx * (mx - ccx) + iny * (my - ccy) > 0:
            inx, iny = -inx, -iny
        bed_len = 7.4 if _ln < 32 else 8.4
        for t in (0.30, 0.70):
            bx = mx + ex * (t - 0.5) * _ln * 0.62 + inx * 6.0
            by = my + ey * (t - 0.5) * _ln * 0.62 + iny * 6.0
            if math.hypot(bx, by) < 16.5:
                continue
            fb = box_corners_bl(bx, by, bed_len, 2.0, eyaw)
            if not can_place(fb, pad=0.35, min_edge=2.0) or hits_walkway(fb, pad=0.35):
                continue
            c.box("CanteraDark", (bx, by, SLAB_TOP + 0.26), (bed_len - 0.2, 1.8, 0.52), rot_z=eyaw)
            c.box("CanteraRosa", (bx, by, SLAB_TOP + 0.55), (bed_len, 2.0, 0.14), rot_z=eyaw)
            c.box("Flowers", (bx, by, SLAB_TOP + 0.62), (bed_len - 0.8, 1.35, 0.16), rot_z=eyaw)
            audited_props.append((f"flower_e{ei}_{t:.2f}", fb))
            placed_boxes.append((f"flower_e{ei}_{t:.2f}", fb))

    def yaw_facing(fx, fy):
        return math.atan2(-fx, fy)

    def bench(label, cx_, cy_, yaw):
        bb = box_corners_bl(cx_, cy_, 2.35, 0.82, yaw)
        if not can_place(bb, pad=0.3, min_edge=1.35) or hits_walkway(bb, pad=0.2):
            return False
        for soy in (-0.16, 0.0, 0.16):
            ox = -math.sin(yaw) * soy
            oy = math.cos(yaw) * soy
            c.box("WoodDark", (cx_ + ox, cy_ + oy, SLAB_TOP + 0.46), (2.3, 0.13, 0.06), rot_z=yaw)
        for bz_off, bz in ((-0.30, SLAB_TOP + 0.78), (-0.34, SLAB_TOP + 1.02)):
            ox = -math.sin(yaw) * bz_off
            oy = math.cos(yaw) * bz_off
            c.box("WoodDark", (cx_ + ox, cy_ + oy, bz), (2.3, 0.06, 0.16), rot_z=yaw, rot_x=-0.18)
        for sgn in (-1, 1):
            ox = math.cos(yaw) * sgn * 0.85
            oy = math.sin(yaw) * sgn * 0.85
            c.box("CanteraLight", (cx_ + ox, cy_ + oy, SLAB_TOP + 0.22), (0.22, 0.55, 0.44), rot_z=yaw)
        audited_props.append((label, bb))
        placed_boxes.append((label, bb))
        return True

    # 5. Ring of 8 benches facing the fountain
    for k in range(8):
        a = math.radians(k * 45 + 22)
        bx, by = math.cos(a) * 14.6, math.sin(a) * 14.6
        bench(f"bench_ring_{k}", bx, by, yaw_facing(-math.cos(a), -math.sin(a)))

    # 6. Edge benches strictly INWARD inside the slab (+inx * 2.55), facing fountain,
    # nudged along the edge so ZERO overlap with pilasters, planters, beds, or walkways.
    for (mx, my, eyaw, _ln, ei) in edge_mid[:4]:
        ex, ey = math.cos(eyaw), math.sin(eyaw)
        inx, iny = -ey, ex
        if inx * (mx - ccx) + iny * (my - ccy) > 0:
            inx, iny = -inx, -iny
        for t in (-0.34, -0.18, 0.18, 0.34):
            placed = False
            for shift in (0.0, 2.0, -2.0, 3.8, -3.8):
                bx = mx + ex * (t * _ln + shift) + inx * 2.55
                by = my + ey * (t * _ln + shift) + iny * 2.55
                if math.hypot(bx, by) < 15.0:
                    continue
                if bench(f"bench_edge_e{ei}_{t:+.2f}", bx, by, yaw_facing(inx, iny)):
                    placed = True
                    break
            if placed and sum(1 for lbl, _ in audited_props if lbl.startswith(f"bench_edge_e{ei}_")) >= 2:
                break

    # -------------------- strict clearance & containment audit --------------------
    min_slab_veh = 1e9
    slab_who = ""
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        for s in range(21):
            t = s / 20.0
            gx, gz = G(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
            dv, who = min_veh_clearance(gx, gz)
            if dv < min_slab_veh:
                min_slab_veh, slab_who = dv, who

    min_step_veh = 1e9
    step_who = ""
    for label, corners in audited_steps:
        for cx, cy in corners:
            gx, gz = G(cx, cy)
            dv, who = min_veh_clearance(gx, gz)
            if dv < min_step_veh:
                min_step_veh, step_who = dv, f"{label}:{who}"

    min_prop_veh = 1e9
    prop_who = ""
    min_bench_veh = 1e9
    bench_who = ""
    outside_slab = []
    for label, corners in audited_props:
        for cx, cy in corners:
            if not point_in_poly(cx, cy, ring):
                outside_slab.append((label, round(cx, 2), round(cy, 2)))
            gx, gz = G(cx, cy)
            dv, who = min_veh_clearance(gx, gz)
            if dv < min_prop_veh:
                min_prop_veh, prop_who = dv, f"{label}:{who}"
            if label.startswith("bench_"):
                if dv < min_bench_veh:
                    min_bench_veh, bench_who = dv, f"{label}:{who}"

    print(
        f"[CONST] audit: slab_min_veh={min_slab_veh:.2f}m ({slab_who}), "
        f"steps_min_veh={min_step_veh:.2f}m ({step_who}), "
        f"props_min_veh={min_prop_veh:.2f}m ({prop_who}), "
        f"benches_min_veh={min_bench_veh:.2f}m ({bench_who}), "
        f"props_outside_slab={len(outside_slab)}"
    )
    if outside_slab:
        print("[CONST] OUTSIDE SLAB:", outside_slab)
    assert not outside_slab, f"Props outside SLAB_PTS: {outside_slab}"
    assert min_slab_veh >= 2.0, f"Slab too close to road: {min_slab_veh:.2f}m ({slab_who})"
    assert min_step_veh >= 1.2, f"Step too close to road: {min_step_veh:.2f}m ({step_who})"
    assert min_prop_veh >= 1.2, f"Prop too close to road: {min_prop_veh:.2f}m ({prop_who})"
    assert min_bench_veh >= 2.0, f"Bench too close to road: {min_bench_veh:.2f}m ({bench_who})"

    objs = c.build(mats, "PlazaConst")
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
    raw = OUT_GLB.read_bytes()
    jlen = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20:20 + jlen])
    ds = sum(1 for m in g.get("materials", []) if m.get("doubleSided"))
    mesh_objs = [o for o in objs if o.type == "MESH"]
    faces = sum(len(o.data.polygons) for o in mesh_objs)
    print(f"[CONST] exported {OUT_GLB} ({size:,} bytes = {size/1024:.1f} KB, {len(mesh_objs)} meshes, ~{faces} faces, {len(kept_pillars)} pilasters, doubleSided={ds})")
    assert ds == 0, f"plaza_constitucion.glb has {ds} doubleSided materials"


build()
