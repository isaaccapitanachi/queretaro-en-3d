#!/usr/bin/env python3
"""Build the Jardín Guerrero and Plaza de Armas hero landmark GLBs.

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG maps. Documentation, palette,
layout and footprint audits: JARDIN_GUERRERO_FUENTES.md +
PLAZA_ARMAS_FUENTES.md.

FIX-PLAZAS:
  - Removed solid 3.6–4.0 m perimeter hedge walls that boxed both plazas in
    against the sidewalks/streets (real Querétaro plazas are completely open
    at eye level).
  - Replaced with low cantera rosa / warm stone curb/pretil (<= 0.36 m above
    local paving, end piers <= 0.41 m) following the DEM slope, wide open
    access axes on all sides (10–16 m), and small low interior planters/setos
    (<= 0.44 m above local paving, set back from the pedestrian perimeter).
  - Enabled backface culling on every material (doubleSided: false).
  - Kept strictly inside GUERRERO_PARK / ARMAS_PARK with >= 2.0 m clearance
    behind vehicular road carriageways (getRoadCarriagewayHalfWidth).

Exports:
  - public/models/jardin_guerrero.glb   origin lm.jardin_guerrero (-1057.1, 96.9)
  - public/models/plaza_armas.glb       origin lm.plaza_armas (-483.5, -2.4)
Local frame (Blender, export_yup): X = game +x, Y = game -z, Z = up.

Run headless: /Applications/Blender.app/Contents/MacOS/Blender --background --python scripts/blender/build_plazas.py
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

try:
    ROOT = Path(__file__).resolve().parents[2]
except NameError:
    ROOT = Path("/Users/user/Documents/Queretaro en 3D")
OUT_DIR = ROOT / "public" / "models"
TEX_DIR = ROOT / "refs" / "plazas" / "tex_256"
DATA_DIR = ROOT / "public" / "data"

PARK_SURFACE_OFF = 0.078  # pk.k === 'S' in src/city.ts buildParksMesh
SKIRT_DROP = 0.70

CITY_DATA = json.loads((DATA_DIR / "queretaro.json").read_text())
DEM_DATA = json.loads((DATA_DIR / "queretaro_dem.json").read_text())


# ---------------------------------------------------------------- terrain & road helpers

def sample_y(x: float, z: float) -> float:
    nx, nz = DEM_DATA["nx"], DEM_DATA["nz"]
    x0, x1 = DEM_DATA["xMin"], DEM_DATA["xMax"]
    z0, z1 = DEM_DATA["zMin"], DEM_DATA["zMax"]
    u = max(0.0, min(1.0, (x - x0) / (x1 - x0))) * (nx - 1)
    v = max(0.0, min(1.0, (z - z0) / (z1 - z0))) * (nz - 1)
    ix0 = min(int(u), nx - 2)
    iz0 = min(int(v), nz - 2)
    tx = u - ix0
    tz = v - iz0
    h = DEM_DATA["heights"]
    top = h[iz0 * nx + ix0] * (1.0 - tx) + h[iz0 * nx + ix0 + 1] * tx
    bot = h[(iz0 + 1) * nx + ix0] * (1.0 - tx) + h[(iz0 + 1) * nx + ix0 + 1] * tx
    return top * (1.0 - tz) + bot * tz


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


def min_veh_clearance(px: float, pz: float) -> tuple[float, str]:
    best = (1e9, "")
    for r in CITY_DATA["roads"]:
        if r["k"] == "D":
            continue
        wh = carriageway_hw(r)
        pts = r["p"]
        for i in range(len(pts) - 1):
            x1, z1 = pts[i]
            x2, z2 = pts[i + 1]
            d = dist_pt_seg(px, pz, x1, z1, x2, z2) - wh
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


def edge_offset_ring(pts, offsets):
    """Offset polygon ring inward by per-edge distance (positive = inward)."""
    n = len(pts)
    sgn = 1.0 if signed_area(pts) > 0 else -1.0
    lines = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        ln = math.hypot(x2 - x1, y2 - y1)
        if ln < 1e-6:
            lines.append(None)
            continue
        tx, ty = (x2 - x1) / ln, (y2 - y1) / ln
        nx, ny = -ty * sgn, tx * sgn
        d = offsets[i]
        lines.append((x1 + nx * d, y1 + ny * d, tx, ty, nx, ny))
    out = []
    for i in range(n):
        l1 = lines[(i - 1) % n]
        l2 = lines[i]
        if l1 is None or l2 is None:
            out.append(tuple(pts[i]))
            continue
        p1x, p1y, d1x, d1y = l1[0], l1[1], l1[2], l1[3]
        p2x, p2y, d2x, d2y = l2[0], l2[1], l2[2], l2[3]
        det = d1x * d2y - d1y * d2x
        if abs(det) < 0.08:
            out.append(((p1x + p2x) * 0.5, (p1y + p2y) * 0.5))
        else:
            t = ((p2x - p1x) * d2y - (p2y - p1y) * d2x) / det
            ix, iy = p1x + t * d1x, p1y + t * d1y
            lim = max(offsets[(i - 1) % n], offsets[i]) * 2.8
            if math.hypot(ix - pts[i][0], iy - pts[i][1]) > lim:
                out.append(((p1x + p2x) * 0.5, (p1y + p2y) * 0.5))
            else:
                out.append((ix, iy))
    return out


def compute_safe_curb_ring(park_pts, base_inset=2.0, min_veh_margin=2.25):
    """Per-edge inward offset so curb stays strictly inside park & behind road curbs."""
    offsets = []
    n = len(park_pts)
    for i in range(n):
        x1, z1 = park_pts[i]
        x2, z2 = park_pts[(i + 1) % n]
        mn = min(
            min_veh_clearance(x1 + (x2 - x1) * (s / 12.0), z1 + (z2 - z1) * (s / 12.0))[0]
            for s in range(13)
        )
        need = base_inset if mn >= min_veh_margin + base_inset else max(base_inset, min_veh_margin - mn + 0.35)
        offsets.append(need)
    return edge_offset_ring(park_pts, offsets)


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


def textured_mat(name, tex_file, color, roughness=0.9):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    img = load_packed_image(TEX_DIR / tex_file)
    if img:
        td = mat.node_tree.nodes.new("ShaderNodeTexImage")
        td.image = img
        td.extension = "REPEAT"
        mat.node_tree.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
    mat.diffuse_color = (*color, 1.0)
    return mat


def flat_mat(name, color, roughness=0.9, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = principled(mat)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    mat.diffuse_color = (*color, 1.0)
    return mat


def make_mats():
    return {
        "CanteraRosa": textured_mat("PlCanteraRosaMat", "cantera_rosa.jpg", (0.76, 0.60, 0.49), 0.95),
        "Hedge": textured_mat("PlHedgeMat", "hedge.jpg", (0.20, 0.31, 0.17), 0.95),
        "Flowers": textured_mat("PlFlowersMat", "flowers.jpg", (0.48, 0.42, 0.30), 0.95),
        "CanteraLight": flat_mat("PlCanteraLightMat", (0.85, 0.76, 0.67), 0.95),
        "CanteraDark": flat_mat("PlCanteraDarkMat", (0.64, 0.47, 0.39), 0.95),
        "DogStone": flat_mat("PlDogStoneMat", (0.69, 0.50, 0.41), 0.92),
        "Bronze": flat_mat("PlBronzeMat", (0.29, 0.23, 0.16), 0.5, metallic=0.6),
        "BronzeLight": flat_mat("PlBronzeLightMat", (0.35, 0.27, 0.19), 0.55, metallic=0.5),
        "WhiteStone": flat_mat("PlWhiteStoneMat", (0.90, 0.88, 0.83), 0.8),
        "IronDark": flat_mat("PlIronMat", (0.09, 0.11, 0.12), 0.55, metallic=0.55),
        "Water": flat_mat("PlWaterMat", (0.30, 0.50, 0.46), 0.25),
        "GoldTrim": flat_mat("PlGoldMat", (0.54, 0.43, 0.23), 0.45, metallic=0.7),
    }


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

    def build(self, mats, prefix):
        objs = []
        for mat_name, (bm, _uv) in self.meshes.items():
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            mesh = bpy.data.meshes.new(f"{prefix}_{mat_name}")
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(f"{prefix}_{mat_name}", mesh)
            obj.data.materials.append(mats[mat_name])
            bpy.context.collection.objects.link(obj)
            objs.append(obj)
        return objs


def clear_objects():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)


def export_glb(objs, filename, tag):
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    path = OUT_DIR / filename
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True,
        export_yup=True, export_apply=True, export_materials="EXPORT",
        export_texcoords=True, export_normals=True, export_image_format="AUTO",
    )
    size = path.stat().st_size
    raw = path.read_bytes()
    jlen = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20:20 + jlen])
    ds = sum(1 for m in g.get("materials", []) if m.get("doubleSided"))
    mesh_objs = [o for o in objs if o.type == "MESH"]
    faces = sum(len(o.data.polygons) for o in mesh_objs)
    print(f"[{tag}] exported {path} ({size:,} bytes = {size/1024:.1f} KB, {len(mesh_objs)} meshes, ~{faces} faces, doubleSided={ds})")
    assert size < 250 * 1024, f"{filename} exceeded 250 KB cap: {size}"
    assert ds == 0, f"{filename} has {ds} doubleSided materials"


def subtract_intervals(length: float, gaps: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Return solid [a, b] intervals in [0, length] after subtracting open gaps."""
    segs = [(0.0, length)]
    for g0, g1 in sorted(gaps):
        g0 = max(0.0, min(length, g0))
        g1 = max(0.0, min(length, g1))
        if g1 <= g0:
            continue
        nxt = []
        for a, b in segs:
            if g1 <= a or g0 >= b:
                nxt.append((a, b))
            else:
                if g0 > a + 0.5:
                    nxt.append((a, g0))
                if g1 < b - 0.5:
                    nxt.append((g1, b))
        segs = nxt
    return [(a, b) for a, b in segs if b - a >= 1.2]


def build_low_perimeter(
    c: Collector,
    tag: str,
    park_pts,
    curb_ring_game,
    ox: float,
    oz: float,
    gap_fn,
    planter_ok_fn,
    planter_inset: float = 2.0,
    with_flowers_alt: bool = True,
):
    """Build low cantera rosa curb/pretil (<= 0.36 m, end piers <= 0.41 m) +
    wide open access axes + low interior planters/setos (<= 0.44 m), following DEM slope."""
    base_y = sample_y(ox, oz)

    def B(gx: float, gz: float, z: float = 0.0):
        return (gx - ox, -(gz - oz), z)

    def pz_at(gx: float, gz: float) -> float:
        return sample_y(gx, gz) - base_y + PARK_SURFACE_OFF

    def add_box_span(mat_name, gx, gz, z_bot, z_top, length, width, yaw_bl):
        bx, by, _ = B(gx, gz)
        h = z_top - z_bot
        c.box(mat_name, (bx, by, 0.5 * (z_bot + z_top)), (length, width, h), rot_z=yaw_bl)

    n = len(curb_ring_game)
    sgn_g = 1.0 if signed_area(curb_ring_game) > 0 else -1.0
    min_curb_veh = 1e9
    max_curb_h = 0.0
    max_planter_h = 0.0
    curb_count = 0
    planter_count = 0
    outside_park = 0

    for i in range(n):
        x1, z1 = curb_ring_game[i]
        x2, z2 = curb_ring_game[(i + 1) % n]
        length = math.hypot(x2 - x1, z2 - z1)
        if length < 1.5:
            continue
        tx, tz = (x2 - x1) / length, (z2 - z1) / length
        # inward normal in game (x, z)
        inx, inz = -tz * sgn_g, tx * sgn_g
        # Blender angle for game tangent (tx, -tz)
        yaw_bl = math.atan2(-tz, tx)

        gaps = gap_fn(i, x1, z1, x2, z2, length)
        solids = subtract_intervals(length, gaps)

        for a, b in solids:
            seg_len = b - a
            # Low end piers only at opening edges when solid segment >= 2.0 m (no orphan piers)
            for end_s, is_open in ((a, a > 0.25 and seg_len >= 2.0), (b, b < length - 0.25 and seg_len >= 2.0)):
                if not is_open:
                    continue
                pgx, pgz = x1 + tx * end_s, z1 + tz * end_s
                pz = pz_at(pgx, pgz)
                add_box_span("CanteraRosa", pgx, pgz, pz - SKIRT_DROP, pz + 0.34, 0.64, 0.64, yaw_bl)
                add_box_span("CanteraLight", pgx, pgz, pz + 0.34, pz + 0.41, 0.74, 0.74, yaw_bl)
                max_curb_h = max(max_curb_h, 0.41)

            # Subdivide solid curb into <= 12.0 m chunks to hug DEM slope cleanly
            n_sub = max(1, int(math.ceil(seg_len / 12.0)))
            sub_len = seg_len / n_sub
            for k in range(n_sub):
                sa = a + k * sub_len
                sb = sa + sub_len
                sm = 0.5 * (sa + sb)
                mgx, mgz = x1 + tx * sm, z1 + tz * sm
                pz = pz_at(mgx, mgz)
                # Verify outer corners stay inside park and >= 1.8 m behind vehicular road curbs
                for end_t in (sa, sm, sb):
                    egx, egz = x1 + tx * end_t, z1 + tz * end_t
                    for side in (-0.30, 0.30):
                        cgx, cgz = egx + inx * side, egz + inz * side
                        if not point_in_poly(cgx, cgz, park_pts):
                            outside_park += 1
                        dv, _ = min_veh_clearance(cgx, cgz)
                        min_curb_veh = min(min_curb_veh, dv)
                # Slight overlap at chunk joins so no hairline gaps appear
                pad = 0.06
                add_box_span("CanteraRosa", mgx, mgz, pz - SKIRT_DROP, pz + 0.28, sub_len + pad, 0.48, yaw_bl)
                add_box_span("CanteraLight", mgx, mgz, pz + 0.28, pz + 0.36, sub_len + pad, 0.58, yaw_bl)
                max_curb_h = max(max_curb_h, 0.36)
                curb_count += 1

            # Low interior planters/setos (<= 0.44 m), set well back from the curb
            if seg_len >= 9.0:
                usable = seg_len - 3.6
                n_beds = max(1, int(usable // 11.0))
                slot = usable / n_beds
                bed_len = min(5.4, max(3.6, slot - 2.6))
                for bi in range(n_beds):
                    bm_s = a + 1.8 + (bi + 0.5) * slot
                    bgx = x1 + tx * bm_s + inx * planter_inset
                    bgz = z1 + tz * bm_s + inz * planter_inset
                    if not planter_ok_fn(bgx, bgz, bed_len):
                        continue
                    # Also ensure all 4 planter corners sit inside park & >= 2.0 m from roads
                    ok_bounds = True
                    for du in (-bed_len * 0.5 - 0.1, bed_len * 0.5 + 0.1):
                        for dv_ in (-0.65, 0.65):
                            cgx = bgx + tx * du + inx * dv_
                            cgz = bgz + tz * du + inz * dv_
                            if not point_in_poly(cgx, cgz, park_pts):
                                ok_bounds = False
                            if min_veh_clearance(cgx, cgz)[0] < 2.0:
                                ok_bounds = False
                    if not ok_bounds:
                        continue
                    pz = pz_at(bgx, bgz)
                    add_box_span("CanteraRosa", bgx, bgz, pz - SKIRT_DROP, pz + 0.25, bed_len, 1.10, yaw_bl)
                    add_box_span("CanteraLight", bgx, bgz, pz + 0.25, pz + 0.30, bed_len + 0.10, 1.20, yaw_bl)
                    bed_mat = "Flowers" if (with_flowers_alt and (planter_count % 3 == 1)) else "Hedge"
                    add_box_span(bed_mat, bgx, bgz, pz + 0.18, pz + 0.43, bed_len - 0.34, 0.84, yaw_bl)
                    max_planter_h = max(max_planter_h, 0.43)
                    planter_count += 1

    print(
        f"[{tag}] perimeter audit: curb_chunks={curb_count}, low_planters={planter_count}, "
        f"max_curb_h={max_curb_h:.2f}m, max_planter_h={max_planter_h:.2f}m, "
        f"min_veh_clearance={min_curb_veh:.2f}m, outside_park={outside_park}"
    )
    assert outside_park == 0, f"{tag}: {outside_park} curb sample(s) fell outside park polygon!"
    assert min_curb_veh >= 1.5, f"{tag}: curb too close to vehicular road ({min_curb_veh:.2f} m)"
    assert max_curb_h <= 0.42, f"{tag}: curb height {max_curb_h:.2f} > 0.42 m"
    assert max_planter_h <= 0.45, f"{tag}: planter height {max_planter_h:.2f} > 0.45 m"


# ---------------------------------------------------------------- Jardín Guerrero

GUERRERO_PARK = [[-1013.0, 151.1], [-1056.2, 166.5], [-1057.3, 162.7], [-1081.0, 83.5],
                 [-1080.2, 77.4], [-1078.2, 73.6], [-1073.8, 70.3], [-1071.3, 69.4],
                 [-1067.7, 68.1], [-1042.8, 59.3], [-1041.4, 58.8], [-1021.8, 122.6]]


def build_guerrero(mats):
    OX, OZ = -1057.1, 96.9
    base_y = sample_y(OX, OZ)

    def B(gx, gz, z=0.0):
        return (gx - OX, -(gz - OZ), z)

    def pz_at(gx, gz):
        return sample_y(gx, gz) - base_y + PARK_SURFACE_OFF

    c = Collector()

    # Low cantera rosa perimeter curb with wide openings on all 4 axes
    curb_ring = compute_safe_curb_ring(GUERRERO_PARK, base_inset=1.8, min_veh_margin=2.25)

    def guerrero_gaps(i, x1, z1, x2, z2, length):
        # E0->1 (south, facing Palacio Municipal / Madero): 11 m central opening
        if i == 0 and length > 20:
            return [(length * 0.5 - 5.5, length * 0.5 + 5.5)]
        # E2->3 (west, long ~80 m side along Calle Vicente Guerrero):
        # two generous 10 m openings aligned with fountain (~gz 100) and statue (~gz 142)
        if i == 2 and length > 50:
            return [(length * 0.25 - 5.0, length * 0.25 + 5.0),
                    (length * 0.72 - 5.5, length * 0.72 + 5.5)]
        # E8->9 (north, 16 de Septiembre): 10 m opening
        if i == 8 and length > 16:
            return [(length * 0.5 - 5.0, length * 0.5 + 5.0)]
        # E10->11 (east, ~64 m side toward Andador Fco. I. Madero / Santa Clara): 12 m opening
        if i == 10 and length > 40:
            return [(length * 0.5 - 6.0, length * 0.5 + 6.0)]
        # E11->0 (SE diagonal toward Andador Madero): keep wide open
        if i == 11 and length > 18:
            return [(length * 0.5 - 5.5, length * 0.5 + 5.5)]
        return []

    def guerrero_planter_ok(gx, gz, bed_len):
        # Keep clear of elongated fountain (-1050, 100) half-extents (5.5 x 19.0) + walkway buffer
        if abs(gx - (-1050.0)) < 5.5 + 2.8 + bed_len * 0.35 and abs(gz - 100.0) < 19.0 + 3.0 + bed_len * 0.35:
            return False
        # Keep clear of Vicente Guerrero statue & fence (-1052, 142) r=3.8 + walkway buffer
        if math.hypot(gx - (-1052.0), gz - 142.0) < 6.8 + bed_len * 0.5:
            return False
        return True

    build_low_perimeter(
        c, "JZG", GUERRERO_PARK, curb_ring, OX, OZ,
        guerrero_gaps, guerrero_planter_ok, planter_inset=1.9, with_flowers_alt=False,
    )

    # Fountain: elongated cantera basin (stadium) along N-S at game (-1050, 100)
    fx, fy, _ = B(-1050, 100)
    c.box("CanteraDark", (fx, fy, -0.10), (9.4, 26.5, 1.15))  # skirt grounded well below terrain
    for sgn in (-1, 1):
        c.box("CanteraRosa", (fx + sgn * 4.25, fy, 0.55), (0.95, 26.5, 1.0))
        c.box("CanteraLight", (fx + sgn * 4.25, fy, 1.05), (1.3, 26.9, 0.22))
        c.cyl("CanteraRosa", (fx, fy + sgn * 13.25, 0.25), 4.7, 1.6, segments=12)
        c.cyl("CanteraLight", (fx, fy + sgn * 13.25, 1.05), 4.9, 0.22, segments=12)
    c.box("Water", (fx, fy, 0.82), (7.6, 25.0, 0.12))
    for sgn in (-1, 1):
        c.cyl("Water", (fx, fy + sgn * 13.25, 0.82), 3.9, 0.12, segments=12)
    # central tiered fountain (white cantera)
    c.cyl("WhiteStone", (fx, fy, 1.35), 1.15, 1.9, segments=12, radius_top=0.85)
    c.sphere("WhiteStone", (fx, fy, 2.5), (2.35, 2.35, 0.68))
    c.cyl("WhiteStone", (fx, fy, 3.35), 0.34, 1.5, segments=10)
    c.sphere("WhiteStone", (fx, fy, 4.25), (1.4, 1.4, 0.5))
    c.cyl("WhiteStone", (fx, fy, 4.85), 0.26, 0.9, segments=8, radius_top=0.18)
    c.sphere("WhiteStone", (fx, fy, 5.45), (0.30, 0.30, 0.34))
    for sgn in (-1, 1):  # end fountains
        ey = fy + sgn * 9.5
        c.cyl("WhiteStone", (fx, ey, 1.1), 0.85, 1.4, segments=10, radius_top=0.62)
        c.sphere("WhiteStone", (fx, ey, 1.95), (1.5, 1.5, 0.5))
        c.sphere("WhiteStone", (fx, ey, 2.55), (0.24, 0.24, 0.28))

    # Monument to Vicente Guerrero: bronze statue on cantera pedestal + iron fence
    sx, sy, _ = B(-1052, 142)
    sz = pz_at(-1052, 142) - 0.078  # keep statue aligned right on local terrain
    c.box("CanteraDark", (sx, sy, (sz - 0.55 + sz + 0.50) * 0.5), (2.7, 2.7, 1.05))
    c.box("CanteraRosa", (sx, sy, sz + 1.45), (1.95, 1.95, 1.9))
    c.box("CanteraLight", (sx, sy, sz + 2.54), (2.45, 2.45, 0.28))
    c.box("IronDark", (sx, sy - 1.02, sz + 1.5), (1.35, 0.12, 0.9))  # plaque (south face)
    for sgn in (-1, 1):
        c.cyl("Bronze", (sx + sgn * 0.17, sy, sz + 3.16), 0.115, 0.98, segments=8)
        c.box("Bronze", (sx + sgn * 0.17, sy - 0.10, sz + 2.72), (0.16, 0.34, 0.09))
    c.cyl("Bronze", (sx, sy, sz + 3.92), 0.35, 0.58, segments=10, radius_top=0.27)   # coat skirt
    c.cyl("Bronze", (sx, sy, sz + 4.58), 0.25, 0.78, segments=10, radius_top=0.28)   # torso
    c.sphere("Bronze", (sx, sy, sz + 4.95), (0.54, 0.32, 0.24))                      # shoulders
    for sgn in (-1, 1):
        c.box("Bronze", (sx + sgn * 0.40, sy, sz + 4.35), (0.14, 0.15, 0.85), rot_y=-sgn * 0.22)
        c.box("GoldTrim", (sx + sgn * 0.33, sy, sz + 4.98), (0.26, 0.20, 0.09))      # epaulettes
    c.sphere("Bronze", (sx, sy, sz + 5.28), (0.175, 0.175, 0.20))                    # head
    c.cyl("Bronze", (sx, sy, sz + 5.46), 0.185, 0.13, segments=10)                   # cap
    c.box("Bronze", (sx, sy - 0.16, sz + 5.42), (0.24, 0.18, 0.04))                  # cap brim
    c.box("Bronze", (sx - 0.34, sy, sz + 3.55), (0.05, 0.05, 0.9), rot_y=0.12)       # sword
    c.cyl("GoldTrim", (sx - 0.32, sy, sz + 3.98), 0.045, 0.14, segments=6)
    # fence square 5.4 m (posts buried to avoid floating on slope)
    for dx in (-2.7, 2.7):
        for dy in (-2.7, 2.7):
            c.cyl("IronDark", (sx + dx, sy + dy, sz + 0.48), 0.05, 1.36, segments=6)
    for sgn in (-1, 1):
        c.box("IronDark", (sx, sy + sgn * 2.7, sz + 1.08), (5.5, 0.07, 0.09))
        c.box("IronDark", (sx, sy + sgn * 2.7, sz + 0.52), (5.5, 0.06, 0.07))
        c.box("IronDark", (sx + sgn * 2.7, sy, sz + 1.08), (0.07, 5.5, 0.09))
        c.box("IronDark", (sx + sgn * 2.7, sy, sz + 0.52), (0.06, 5.5, 0.07))
        for t in (-1.8, -0.9, 0.9, 1.8):
            c.cyl("IronDark", (sx + t, sy + sgn * 2.7, sz + 0.8), 0.022, 0.56, segments=5)
            c.cyl("IronDark", (sx + sgn * 2.7, sy + t, sz + 0.8), 0.022, 0.56, segments=5)
    return c.build(mats, "JzGuerrero")


# ---------------------------------------------------------------- Plaza de Armas

ARMAS_PARK = [[-485.3, 41.2], [-447.7, 21.7], [-476.5, -39.5], [-488.0, -36.8],
              [-496.8, -40.4], [-506.0, -36.3], [-520.6, -26.6]]


def build_armas(mats):
    OX, OZ = -483.5, -2.4
    base_y = sample_y(OX, OZ)

    def pz_at(gx, gz):
        return sample_y(gx, gz) - base_y + PARK_SURFACE_OFF

    c = Collector()

    # Low cantera rosa perimeter curb with wide openings on all 4 axes
    curb_ring = compute_safe_curb_ring(ARMAS_PARK, base_inset=1.8, min_veh_margin=2.25)

    def armas_gaps(i, x1, z1, x2, z2, length):
        # E0->1 (south, Andador Libertad): 12 m opening
        if i == 0 and length > 24:
            return [(length * 0.5 - 6.0, length * 0.5 + 6.0)]
        # E1->2 (east, Av. Luis Pasteur Sur — user screenshot view): 16 m wide opening!
        if i == 1 and length > 40:
            return [(length * 0.5 - 8.0, length * 0.5 + 8.0)]
        # E5->6 (north/NW, Andador 5 de Mayo): 8 m opening
        if i == 5 and length > 14:
            return [(length * 0.5 - 4.0, length * 0.5 + 4.0)]
        # E6->0 (west, facing Casa de la Corregidora portals): 18 m wide opening!
        if i == 6 and length > 40:
            return [(length * 0.5 - 9.0, length * 0.5 + 9.0)]
        return []

    # East edge E1->2 runs slightly closer to the fountain: inset & trim the 4
    # iconic quadrant flower planters so none clip the low perimeter curb.
    prot = 0.478
    planter_centers_bl = []
    for cxo, cyo in ((11.2, 10.2), (-13.2, 10.2), (11.2, -10.2), (-13.2, -10.2)):
        rx = cxo * math.cos(prot) - cyo * math.sin(prot)
        ry = cxo * math.sin(prot) + cyo * math.cos(prot)
        planter_centers_bl.append((rx, ry, OX + rx, OZ - ry))

    def armas_planter_ok(gx, gz, bed_len):
        # Clear of central Fuente del Marqués (r=7.45 + generous walkway)
        if math.hypot(gx - OX, gz - OZ) < 11.5 + bed_len * 0.5:
            return False
        # Clear of the 4 iconic raised quadrant flower planters (10.2 x 4.4 m)
        for _rx, _ry, pgx, pgz in planter_centers_bl:
            if math.hypot(gx - pgx, gz - pgz) < 8.4 + bed_len * 0.35:
                return False
        return True

    build_low_perimeter(
        c, "JZA", ARMAS_PARK, curb_ring, OX, OZ,
        armas_gaps, armas_planter_ok, planter_inset=1.9, with_flowers_alt=True,
    )

    # Fuente del Marqués: circular basin + square cantera pedestal + 4 dogs + statue
    c.cyl("CanteraRosa", (0, 0, -0.05), 7.2, 1.70, segments=20)
    c.cyl("CanteraLight", (0, 0, 0.92), 7.45, 0.28, segments=20)
    c.cyl("Water", (0, 0, 0.72), 6.7, 0.12, segments=20)
    c.box("CanteraDark", (0, 0, 0.5), (5.15, 5.15, 0.5))
    c.box("CanteraRosa", (0, 0, 1.55), (4.6, 4.6, 2.5))
    for k in range(4):
        a = math.radians(k * 90)
        c.box("CanteraLight", (math.cos(a) * 2.34, math.sin(a) * 2.34, 1.55), (0.12, 2.5, 1.5), rot_z=a)
        c.box("CanteraDark", (math.cos(a) * 2.40, math.sin(a) * 2.40, 1.55), (0.08, 2.1, 1.15), rot_z=a)
    c.box("CanteraLight", (0, 0, 2.99), (5.3, 5.3, 0.38))
    for k in range(4):
        a = math.radians(45 + k * 90)
        px, py = math.cos(a) * 2.42, math.sin(a) * 2.42

        def L(fwd, side, z):
            return (px + math.cos(a) * fwd - math.sin(a) * side,
                    py + math.sin(a) * fwd + math.cos(a) * side, z)

        c.sphere("DogStone", L(0, 0, 3.52), (0.80, 0.35, 0.37), rot_z=a)
        c.sphere("DogStone", L(0.52, 0, 3.44), (0.42, 0.33, 0.34), rot_z=a)
        c.sphere("DogStone", L(0.88, 0, 3.28), (0.27, 0.25, 0.27), rot_z=a)
        c.cyl("DogStone", L(1.12, 0, 3.16), 0.105, 0.42, segments=8, rot_y=math.radians(108), rot_z=a)
        for sgn in (-1, 1):
            c.box("DogStone", L(0.80, sgn * 0.24, 3.30), (0.30, 0.07, 0.36), rot_z=a + sgn * 0.4)
            c.cyl("DogStone", L(0.55, sgn * 0.19, 3.28), 0.07, 0.5, segments=6)
        c.cyl("DogStone", L(-0.62, 0, 3.78), 0.065, 0.62, segments=6, rot_y=math.radians(38), rot_z=a)
        c.cyl("DogStone", L(0.72, 0, 3.20), 0.17, 0.55, segments=8, rot_x=math.radians(90), rot_z=a)
    c.box("CanteraRosa", (0, 0, 4.28), (3.1, 3.1, 2.2))
    c.box("CanteraLight", (0, 0, 5.42), (3.45, 3.45, 0.3))
    c.box("CanteraRosa", (0, 0, 5.75), (2.55, 2.55, 0.42))
    for k in range(4):
        a = math.radians(k * 90)
        c.box("CanteraDark", (math.cos(a) * 1.58, math.sin(a) * 1.58, 4.35), (0.1, 1.9, 1.25), rot_z=a)
    c.box("CanteraLight", (0, 0, 6.13), (1.55, 1.55, 0.35))
    for sgn in (-1, 1):
        c.cyl("BronzeLight", (sgn * 0.19, 0, 6.82), 0.13, 1.05, segments=8)
        c.box("BronzeLight", (sgn * 0.19, -0.08, 6.34), (0.17, 0.36, 0.10))
    c.cyl("BronzeLight", (0, 0, 7.62), 0.44, 0.95, segments=10, radius_top=0.32)
    c.cyl("BronzeLight", (0, 0, 8.42), 0.29, 0.85, segments=10, radius_top=0.31)
    c.sphere("BronzeLight", (0, 0, 8.82), (0.60, 0.35, 0.27))
    for sgn in (-1, 1):
        c.box("BronzeLight", (sgn * 0.44, 0, 8.22), (0.14, 0.15, 0.9), rot_y=-sgn * 0.18)
    c.sphere("BronzeLight", (0, 0, 9.16), (0.19, 0.19, 0.22))
    c.cyl("BronzeLight", (0, 0, 9.36), 0.31, 0.07, segments=12)
    c.sphere("BronzeLight", (0, 0, 9.40), (0.22, 0.22, 0.14))

    # Four iconic raised flower planters in the quadrants, seated cleanly on DEM slope
    curb_ring_bl = [(gx - OX, -(gz - OZ)) for gx, gz in curb_ring]
    for idx_p, (rx, ry, gx, gz) in enumerate(planter_centers_bl):
        # Verify all 4 outer corners stay strictly inside curb_ring with >= 1.5 m walkway clearance
        pw, pd = 10.2, 4.4
        ca, sa = math.cos(prot), math.sin(prot)
        corners_game = [
            (gx + ca * dx - sa * dy, gz - (sa * dx + ca * dy))
            for dx, dy in ((-pw * 0.5, -pd * 0.5), (pw * 0.5, -pd * 0.5), (pw * 0.5, pd * 0.5), (-pw * 0.5, pd * 0.5))
        ]
        inside_ok = all(point_in_poly(cx, cz, curb_ring) for cx, cz in corners_game)
        min_edge_d = min(
            dist_pt_seg(cx, cz, curb_ring[j][0], curb_ring[j][1], curb_ring[(j + 1) % len(curb_ring)][0], curb_ring[(j + 1) % len(curb_ring)][1])
            for cx, cz in corners_game for j in range(len(curb_ring))
        )
        print(f"[JZA] quadrant planter {idx_p}: inside_curb={inside_ok}, min_curb_gap={min_edge_d:.2f}m, center_dist={math.hypot(rx, ry):.2f}m")
        assert inside_ok and min_edge_d >= 0.8, f"Armas quadrant planter {idx_p} too close to curb ({min_edge_d:.2f}m)"
        pz = pz_at(gx, gz)
        c.box("CanteraDark", (rx, ry, (pz - 0.70 + pz + 0.55) * 0.5), (pw - 0.2, pd - 0.2, 1.25), rot_z=prot)
        c.box("CanteraRosa", (rx, ry, pz + 0.63), (pw, pd, 0.20), rot_z=prot)
        c.box("Flowers", (rx, ry, pz + 0.77), (pw - 0.9, pd - 0.9, 0.16), rot_z=prot)
    return c.build(mats, "JzArmas")


def main():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)
    mats = make_mats()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    objs_g = build_guerrero(mats)
    export_glb(objs_g, "jardin_guerrero.glb", "JZG")
    clear_objects()
    objs_a = build_armas(mats)
    export_glb(objs_a, "plaza_armas.glb", "JZA")


main()
