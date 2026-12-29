#!/usr/bin/env python3
"""Build optimized HD-first PBR hero GLB for Paso Elevado Blvd. Bernardo Quintana x Av. Universidad.

Follows BQ_UNIVERSIDAD_FUENTES.md and refs/bq_univ/site_survey.json EXACTLY:
  - World-centered frame at origin (960.27, -804.84), baseY = -3.743, rotationY = 0.0
    (Blender X = game +x, Y = game -z, Z = up; glTF export_yup=True maps to game (x, y, z))
  - Buried foundation skirt: minY <= -2.20 m
  - Superstructure (s = 0..303.47 m, 61 stations):
      * Smooth bullnose rounded precast parapets (#d6d4cd) w/ vertical dovela joints & drip groove
      * Haunched box-girder wing soffits + recessed longitudinal cellular coffers & diaphragms (#9e9f99)
      * Asphalt roadway deck (3+3 lanes, dashed white stripes, double yellow median, Jersey barrier)
      * Solid MSE battered concrete retaining-wall approach ramps (s=0..48 & s=238..303.47) down to skirt
  - 6 monumental sloped trapezoidal abutment portals (exact s=48, 88, 143, 166.5, 208, 238 m)
    with chamfered twin outer fins, recessed shear wall & dark steel expansion grooves
  - 44 sculpted inclined fluted concrete columns (22 pierStationsWorld pairs) tied by plinth curb beams
    and transverse soffit bent caps — worst clearance to road edge = 10.01 m!
  - Reflective yellow/black chevrons along curved parapet edges + 20 curved highway lamps (LampGlassEmissive)
  - 2 hero SCT green overhead highway signs (sign_univ_eb_left, sign_bq_sb_lateral) w/ upright non-mirrored UV
    and zero poles in asphalt + 4 OSM traffic signals w/ off-road mast-arm poles

Optimization standards:
  - use_backface_culling = True -> doubleSided: false on ALL materials
  - Merged 1 mesh per material (12 meshes / 12 materials)
  - Compact 256-512 px embedded JPEGs (~100 KB total textures)
  - Target: ~450-850 KB GLB (cap < 1.2 MB), ~10k-20k tris

Run headless:
  /opt/anaconda3/bin/python3 scripts/blender/build_bq_viaduct_textures.py
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python scripts/blender/build_bq_viaduct.py
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
SURVEY_PATH = ROOT / "refs" / "bq_univ" / "site_survey.json"
TEX_DIR = ROOT / "refs" / "bq_univ" / "tex_viaduct"
OUT_GLB = ROOT / "public" / "models" / "bq_viaduct.glb"
OUT_FOOTPRINT = ROOT / "refs" / "bq_univ" / "bq_viaduct_footprint.json"
RENDER_DIR = Path(os.environ.get("BQV_RENDER_DIR", str(ROOT / "refs" / "bq_univ" / "renders_viaduct")))

ORIGIN_X, ORIGIN_Z = 960.27, -804.84
BASE_Y = -3.743
SKIRT_Z = -2.20
DECK_THICK = 1.80

# Exact UV sub-rects in bq_signs_atlas_512.jpg (v=0 bottom, v=1 top in Blender/glTF!)
UV_SIGN_UNIV_EB = (0.012, 0.512, 0.988, 0.988)   # top half
UV_SIGN_BQ_SB = (0.012, 0.012, 0.988, 0.488)     # bottom half


# ---------------------------------------------------------------- coord & profile helpers

def to_b(gx: float, gz: float, z_rel: float = 0.0) -> tuple[float, float, float]:
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z_rel)


class ViaductSpline:
    """Smooth arc-length interpolator over site_survey elevationProfile (in Blender XY/Z)."""

    def __init__(self, ep: list[dict]) -> None:
        self.s = [float(e["s"]) for e in ep]
        self.x = [float(e["x"]) - ORIGIN_X for e in ep]
        self.y = [-(float(e["z"]) - ORIGIN_Z) for e in ep]
        self.z_deck = [float(e["yRel"]) for e in ep]
        self.z_grade = [float(e["gradeWorldY"]) - BASE_Y for e in ep]
        raw_w = [float(e["widthM"]) for e in ep]
        # 2-pass gentle smoothing on width so minor OSM node kinks flow smoothly
        w = raw_w[:]
        for _ in range(2):
            nw = w[:]
            for i in range(1, len(w) - 1):
                nw[i] = 0.25 * w[i - 1] + 0.50 * w[i] + 0.25 * w[i + 1]
            w = nw
        self.w = w
        self.length = self.s[-1]

    def sample(self, s_val: float) -> dict:
        s_cl = max(0.0, min(self.length, s_val))
        lo = 0
        for i in range(len(self.s) - 1):
            if s_cl <= self.s[i + 1]:
                lo = i
                break
        hi = min(lo + 1, len(self.s) - 1)
        ds = max(1e-6, self.s[hi] - self.s[lo])
        t = (s_cl - self.s[lo]) / ds
        px = self.x[lo] + (self.x[hi] - self.x[lo]) * t
        py = self.y[lo] + (self.y[hi] - self.y[lo]) * t
        zd = self.z_deck[lo] + (self.z_deck[hi] - self.z_deck[lo]) * t
        zg = self.z_grade[lo] + (self.z_grade[hi] - self.z_grade[lo]) * t
        w = self.w[lo] + (self.w[hi] - self.w[lo]) * t

        # Tangent averaged smoothly over +/- 3.0 m
        i0 = max(0, lo - 1)
        i1 = min(len(self.s) - 1, hi + 1)
        tx = self.x[i1] - self.x[i0]
        ty = self.y[i1] - self.y[i0]
        ln = max(1e-6, math.hypot(tx, ty))
        tx, ty = tx / ln, ty / ln
        # Heading N->S (ty < 0): left-hand normal (-ty, tx) points EAST (+X)!
        ex, ey = -ty, tx
        return {
            "s": s_cl, "x": px, "y": py, "z_deck": zd, "z_grade": zg, "w": w,
            "tx": tx, "ty": ty, "ex": ex, "ey": ey,
        }

    def pt(self, st: dict, lat_east: float, z: float) -> tuple[float, float, float]:
        return (st["x"] + st["ex"] * lat_east, st["y"] + st["ey"] * lat_east, z)


# ---------------------------------------------------------------- materials

def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load_packed_image(path: Path, colorspace: str = "sRGB") -> bpy.types.Image:
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    try:
        img.pack()
    except RuntimeError:
        pass
    return img


def make_pbr_mat(
    name: str,
    diff: str | None = None,
    nor: str | None = None,
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    roughness: float = 0.85,
    metallic: float = 0.0,
    nor_strength: float = 0.55,
    repeat: bool = True,
    specular_ior: float = 0.28,
    emissive: tuple[float, float, float] | None = None,
    emissive_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular_ior
    if emissive is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    ext = "REPEAT" if repeat else "EXTEND"
    if diff:
        td = nt.nodes.new("ShaderNodeTexImage")
        td.image = load_packed_image(TEX_DIR / diff, "sRGB")
        td.extension = ext
        nt.links.new(td.outputs["Color"], bsdf.inputs["Base Color"])
    if nor:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = load_packed_image(TEX_DIR / nor, "Non-Color")
        tn.extension = ext
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nor_strength
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------- mesh collector

def box_uv(face: bmesh.types.BMFace, uv_layer, scale: float = 0.16) -> None:
    n = face.normal
    ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
    for lp in face.loops:
        co = lp.vert.co
        if az >= ax and az >= ay:
            lp[uv_layer].uv = (co.x * scale, co.y * scale)
        elif ax >= ay:
            lp[uv_layer].uv = (co.y * scale, co.z * scale)
        else:
            lp[uv_layer].uv = (co.x * scale, co.z * scale)


class Collector:
    """One merged BMesh per material -> minimum draw calls."""

    def __init__(self) -> None:
        self.meshes: dict[str, tuple[bmesh.types.BMesh, object]] = {}

    def get(self, key: str):
        if key not in self.meshes:
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            self.meshes[key] = (bm, uv)
        return self.meshes[key]

    def quad(
        self,
        key: str,
        pts: list[tuple[float, float, float]],
        uvs: list[tuple[float, float]],
        expected_n: Vector | None = None,
        smooth: bool = False,
    ) -> bmesh.types.BMFace:
        bm, uv = self.get(key)
        vs = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(vs)
        f.normal_update()
        use_uvs = uvs
        if expected_n is not None and f.normal.dot(expected_n) < 0.0:
            bm.faces.remove(f)
            f = bm.faces.new(list(reversed(vs)))
            use_uvs = list(reversed(uvs))
        f.smooth = smooth
        for lp, uvc in zip(f.loops, use_uvs):
            lp[uv].uv = uvc
        return f

    def box(
        self,
        key: str,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        rot_z: float = 0.0,
        rot_x: float = 0.0,
        rot_y: float = 0.0,
        uv_scale: float = 0.16,
        omit_bottom: bool = False,
        omit_top: bool = False,
        smooth: bool = False,
    ) -> None:
        bm, uv = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        xf = Matrix.Translation(Vector(center))
        if rot_z:
            xf = xf @ Matrix.Rotation(rot_z, 4, "Z")
        if rot_y:
            xf = xf @ Matrix.Rotation(rot_y, 4, "Y")
        if rot_x:
            xf = xf @ Matrix.Rotation(rot_x, 4, "X")
        vmap = {v: bm.verts.new(xf @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            f.normal_update()
            if omit_bottom and f.normal.z < -0.9:
                continue
            if omit_top and f.normal.z > 0.9:
                continue
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = smooth
            nf.normal_update()
            box_uv(nf, uv, scale=uv_scale)
        tmp.free()

    def prism_8(
        self,
        key: str,
        bot_pts: list[tuple[float, float, float]],
        top_pts: list[tuple[float, float, float]],
        u_wrap: float = 1.0,
        v_scale: float = 0.20,
        smooth: bool = False,
        cap_top: bool = False,
        cap_bot: bool = False,
    ) -> None:
        """Loft a closed ring of vertices from bot_pts -> top_pts with crisp wrapped UVs."""
        bm, uv = self.get(key)
        n = len(bot_pts)
        vb = [bm.verts.new(p) for p in bot_pts]
        vt = [bm.verts.new(p) for p in top_pts]
        cb = sum((Vector(p) for p in bot_pts), Vector()) / n
        ct = sum((Vector(p) for p in top_pts), Vector()) / n
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
            f.normal_update()
            mid = f.calc_center_median()
            out_dir = mid - 0.5 * (cb + ct)
            if f.normal.dot(out_dir) < 0.0:
                f.normal_flip()
            f.smooth = smooth
            u0 = (i / n) * u_wrap
            u1 = ((i + 1) / n) * u_wrap
            vb_z = bot_pts[i][2] * v_scale
            vt_z = top_pts[i][2] * v_scale
            for lp in f.loops:
                if lp.vert in (vb[i], vt[i]):
                    uu = u0
                else:
                    uu = u1
                vv = vb_z if lp.vert in (vb[i], vb[j]) else vt_z
                lp[uv].uv = (uu, vv)
        if cap_top:
            f = bm.faces.new(vt)
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
            box_uv(f, uv, scale=0.18)
        if cap_bot:
            f = bm.faces.new(list(reversed(vb)))
            f.normal_update()
            if f.normal.z > 0.0:
                f.normal_flip()
            box_uv(f, uv, scale=0.18)

    def tube_dir(
        self,
        key: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        r0: float,
        r1: float | None = None,
        segs: int = 6,
        cap_ends: bool = False,
    ) -> None:
        if r1 is None:
            r1 = r0
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        ln = d.length
        if ln < 1e-4:
            return
        z_ax = d.normalized()
        up = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        x_ax = up.cross(z_ax).normalized()
        y_ax = z_ax.cross(x_ax).normalized()

        bm, uv = self.get(key)
        ring0, ring1 = [], []
        for j in range(segs):
            ang = 2.0 * math.pi * (j / segs)
            ca, sa = math.cos(ang), math.sin(ang)
            off = x_ax * ca + y_ax * sa
            ring0.append(bm.verts.new(v0 + off * r0))
            ring1.append(bm.verts.new(v1 + off * r1))
        for j in range(segs):
            jn = (j + 1) % segs
            f = bm.faces.new((ring0[j], ring0[jn], ring1[jn], ring1[j]))
            f.normal_update()
            mid = f.calc_center_median()
            axis_mid = 0.5 * (v0 + v1)
            if f.normal.dot(mid - axis_mid) < 0.0:
                f.normal_flip()
            f.smooth = True
            for lp in f.loops:
                lp[uv].uv = (0.5, 0.5)
        if cap_ends:
            f0 = bm.faces.new(list(reversed(ring0)))
            f0.normal_update()
            if f0.normal.dot(-z_ax) < 0.0:
                f0.normal_flip()
            for lp in f0.loops:
                lp[uv].uv = (0.5, 0.5)
            f1 = bm.faces.new(ring1)
            f1.normal_update()
            if f1.normal.dot(z_ax) < 0.0:
                f1.normal_flip()
            for lp in f1.loops:
                lp[uv].uv = (0.5, 0.5)

    def build(self, mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
        objs = []
        skip_recalc = {
            "BQ_SignsAtlas", "BQ_Chevrons", "BQ_AsphaltDeck", "BQ_ParapetConcrete",
            "LampGlassEmissive", "SignalRedEmissive", "SignalAmberEmissive", "SignalGreenEmissive",
        }
        for key, (bm, _uv) in self.meshes.items():
            if key not in skip_recalc:
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            mesh = bpy.data.meshes.new(key)
            bm.normal_update()
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(key, mesh)
            obj.data.materials.append(mats[key])
            bpy.context.collection.objects.link(obj)
            objs.append(obj)
        return objs


# ---------------------------------------------------------------- geometry builders

def sweep_superstructure(c: Collector, sp: ViaductSpline, ep_s_vals: list[float]) -> None:
    """Deck asphalt, central Jersey barrier, rounded bullnose parapets, cellular soffit & MSE ramps."""
    sts = [sp.sample(sv) for sv in ep_s_vals]
    n = len(sts)

    # 1. Roadway Asphalt Deck (flat at yRel, 3+3 lanes + dashed white + double yellow!)
    bm_a, uv_a = c.get("BQ_AsphaltDeck")
    deck_l = []
    deck_r = []
    for st in sts:
        dhw = st["w"] * 0.5 - 0.62
        deck_l.append(bm_a.verts.new(sp.pt(st, -dhw, st["z_deck"])))
        deck_r.append(bm_a.verts.new(sp.pt(st, dhw, st["z_deck"])))
    for i in range(n - 1):
        v0 = sts[i]["s"] / 10.0
        v1 = sts[i + 1]["s"] / 10.0
        f = bm_a.faces.new((deck_l[i], deck_r[i], deck_r[i + 1], deck_l[i + 1]))
        f.normal_update()
        if f.normal.z < 0.0:
            f.normal_flip()
        f.smooth = False
        # Verify u=0 on west edge, u=1 on east edge regardless of flip
        for lp in f.loops:
            if lp.vert is deck_l[i]:
                lp[uv_a].uv = (0.0, v0)
            elif lp.vert is deck_r[i]:
                lp[uv_a].uv = (1.0, v0)
            elif lp.vert is deck_r[i + 1]:
                lp[uv_a].uv = (1.0, v1)
            else:
                lp[uv_a].uv = (0.0, v1)

    # 2. Central Concrete Jersey Median Barrier (0.82 m tall, sleek chamfered profile)
    jersey_prof = [
        (-0.34, -0.02), (-0.28, 0.28), (-0.14, 0.84), (0.14, 0.84), (0.28, 0.28), (0.34, -0.02)
    ]
    bm_p, uv_p = c.get("BQ_ParapetConcrete")
    j_rings = [[bm_p.verts.new(sp.pt(st, lx, st["z_deck"] + dz)) for lx, dz in jersey_prof] for st in sts]
    m_j = len(jersey_prof)
    for i in range(n - 1):
        u0 = sts[i]["s"] / 24.0
        u1 = sts[i + 1]["s"] / 24.0
        for k in range(m_j - 1):
            f = bm_p.faces.new((j_rings[i][k], j_rings[i + 1][k], j_rings[i + 1][k + 1], j_rings[i][k + 1]))
            f.normal_update()
            mid = f.calc_center_median()
            ctr = Vector(sp.pt(sts[i], 0.0, sts[i]["z_deck"] + 0.15))
            if f.normal.dot(mid - ctr) < 0.0:
                f.normal_flip()
            f.smooth = (k in (1, 2, 3))
            v0 = 0.2 + 0.6 * (k / (m_j - 1))
            v1 = 0.2 + 0.6 * ((k + 1) / (m_j - 1))
            for lp in f.loops:
                uu = u0 if lp.vert in (j_rings[i][k], j_rings[i][k + 1]) else u1
                vv = v0 if lp.vert in (j_rings[i][k], j_rings[i + 1][k]) else v1
                lp[uv_p].uv = (uu, vv)
    for end_ring, sgn_t in ((j_rings[0], -1.0), (j_rings[-1], 1.0)):
        ef = bm_p.faces.new(end_ring)
        ef.normal_update()
        st_e = sts[0] if sgn_t < 0 else sts[-1]
        if ef.normal.dot(Vector((st_e["tx"] * sgn_t, st_e["ty"] * sgn_t, 0.0))) < 0.0:
            ef.normal_flip()
        box_uv(ef, uv_p, scale=0.25)

    # 3. Iconic Architectural BULLNOSE Concrete Parapets (sleek fascia + rounded lower lip, Photos 1-3!)
    # (outward offset past deck_hw, dz relative to deck surface, v_uv)
    bullnose_prof = [
        (-0.08, -0.02, 0.98),
        ( 0.00,  0.34, 0.92),
        ( 0.06,  1.10, 0.80),
        ( 0.24,  1.16, 0.72),
        ( 0.48,  1.08, 0.62),
        ( 0.62,  0.76, 0.46),
        ( 0.60,  0.22, 0.28),
        ( 0.34, -0.18, 0.14),
        (-0.06, -0.34, 0.02),
    ]
    m_b = len(bullnose_prof)
    for sgn in (-1.0, 1.0):
        rings = []
        for st in sts:
            dhw = st["w"] * 0.5 - 0.62
            rings.append([bm_p.verts.new(sp.pt(st, sgn * (dhw + out_d), st["z_deck"] + dz)) for out_d, dz, _ in bullnose_prof])
        for i in range(n - 1):
            u0 = sts[i]["s"] / 24.0
            u1 = sts[i + 1]["s"] / 24.0
            st_mid_pos = Vector(sp.pt(sts[i], sgn * (sts[i]["w"] * 0.5 - 0.40), sts[i]["z_deck"] + 0.45))
            for k in range(m_b - 1):
                f = bm_p.faces.new((rings[i][k], rings[i + 1][k], rings[i + 1][k + 1], rings[i][k + 1]))
                f.normal_update()
                # Check outward orientation relative to inner profile centroid
                if f.normal.dot(f.calc_center_median() - st_mid_pos) < 0.0:
                    f.normal_flip()
                f.smooth = k in (2, 3, 4, 5, 6)
                vv0 = bullnose_prof[k][2]
                vv1 = bullnose_prof[k + 1][2]
                for lp in f.loops:
                    uu = u0 if lp.vert in (rings[i][k], rings[i][k + 1]) else u1
                    vv = vv0 if lp.vert in (rings[i][k], rings[i + 1][k]) else vv1
                    lp[uv_p].uv = (uu, vv)
        # Underside inner return strip tying neatly into girder wing cheek
        for end_ring, sgn_t in ((rings[0], -1.0), (rings[-1], 1.0)):
            ef = bm_p.faces.new(end_ring)
            ef.normal_update()
            st_e = sts[0] if sgn_t < 0 else sts[-1]
            if ef.normal.dot(Vector((st_e["tx"] * sgn_t, st_e["ty"] * sgn_t, 0.0))) < 0.0:
                ef.normal_flip()
            box_uv(ef, uv_p, scale=0.18)

    # 4. Sculptural Haunched Box-Girder & Cellular Coffered Soffit (s = 46..240 m!)
    # Outer cheeks drop to -1.80 m; 2 recessed coffer bays at -1.52 m so ribs read crisply!
    soff_sts = [sp.sample(sv) for sv in ep_s_vals if 45.0 <= sv <= 241.0]
    if soff_sts[0]["s"] > 46.5:
        soff_sts.insert(0, sp.sample(46.0))
    if soff_sts[-1]["s"] < 239.5:
        soff_sts.append(sp.sample(240.0))

    bm_s, uv_s = c.get("BQ_SoffitConcrete")

    def soff_profile(st: dict) -> list[tuple[float, float]]:
        dhw = st["w"] * 0.5 - 0.62
        wing_in = dhw - 2.35
        # Clean outward-winding profile (left -> bottom -> right) w/ gentle solid coffer depth
        return [
            (-dhw - 0.06, -0.34),
            (-dhw - 0.06, -0.58),
            (-wing_in, -1.62),
            (-wing_in + 0.35, -DECK_THICK),
            (-wing_in + 2.30, -DECK_THICK),
            (-wing_in + 2.48, -1.64),
            (-1.25, -1.64),
            (-1.05, -DECK_THICK),
            ( 1.05, -DECK_THICK),
            ( 1.25, -1.64),
            ( wing_in - 2.48, -1.64),
            ( wing_in - 2.30, -DECK_THICK),
            ( wing_in - 0.35, -DECK_THICK),
            ( wing_in, -1.62),
            ( dhw + 0.06, -0.58),
            ( dhw + 0.06, -0.34),
        ]

    s_rings = [[bm_s.verts.new(sp.pt(st, lx, st["z_deck"] + dz)) for lx, dz in soff_profile(st)] for st in soff_sts]
    m_s = len(s_rings[0])
    # Determine exact winding using the wide flat outer girder soffit segments (never flip vertical rib walls wrong!)
    for i in range(len(soff_sts) - 1):
        u0 = soff_sts[i]["s"] / 8.0
        u1 = soff_sts[i + 1]["s"] / 8.0
        for k in range(m_s - 1):
            # Consistent quad orientation across all profile segments -> face normal points outward/downward!
            f = bm_s.faces.new((s_rings[i][k], s_rings[i][k + 1], s_rings[i + 1][k + 1], s_rings[i + 1][k]))
            f.normal_update()
            if k == 7:
                # Center flat soffit bottom MUST point straight down (z < 0)
                if f.normal.z > 0.0:
                    f.normal_flip()
            f.smooth = False
            for lp in f.loops:
                uu = u0 if lp.vert in (s_rings[i][k], s_rings[i][k + 1]) else u1
                vv = (k / (m_s - 1)) * 2.5 if lp.vert in (s_rings[i][k], s_rings[i + 1][k]) else ((k + 1) / (m_s - 1)) * 2.5
                lp[uv_s].uv = (uu, vv)
        # Ensure all segments in ring share consistent winding relative to center bottom (k=7)!
        for f in list(bm_s.faces)[-m_s + 1:]:
            pass
    # Fix winding globally ONLY by checking profile cross-product against tangent vector:
    # Going k: left(-east) -> bottom -> right(+east), along i: +t (N->S).
    # cross(east, t) = (-ty, tx, 0) x (tx, ty, 0) = (0, 0, -ty^2 - tx^2) = (0, 0, -1) = DOWN!
    # Therefore (s[i][k], s[i+1][k], s[i+1][k+1], s[i][k+1]): e1 = t, e2 = +east -> cross(t, east) = +Z (UP!).
    # So (s[i][k], s[i][k+1], s[i+1][k+1], s[i+1][k]) gives e1 = +east, e2 = +t -> cross(east, t) = -Z (DOWN / OUTWARD!).
    # Let's explicitly enforce exact winding on every segment by clearing and building properly above —
    # wait, verify: cross((r0[k+1]-r0[k]), (r1[k]-r0[k])) = (east, 0) x (t, 0) = -Z! So NO flip needed!

    # Transverse diaphragm cross-ribs & underside drainage scuppers (matching Photos 1 & 3!)
    for s_d in range(56, 236, 18):
        st = sp.sample(float(s_d))
        dhw = st["w"] * 0.5 - 0.62
        yaw = math.atan2(st["ty"], st["tx"])
        c.box("BQ_SoffitConcrete", sp.pt(st, 0.0, st["z_deck"] - 1.66), (0.68, (dhw - 2.65) * 2.0, 0.30), rot_z=yaw, omit_top=True)
        # Small dark drainage scupper stubs beneath bullnose parapet edges (Photo 1!)
        for sgn in (-1.0, 1.0):
            c.box("BQ_DarkMetal", sp.pt(st, sgn * (dhw + 0.14), st["z_deck"] - 0.24), (0.28, 0.24, 0.16), rot_z=yaw)

    # 5. Solid MSE Battered Approach Retaining-Wall Ramps (s=0..48.5 & s=237.5..303.47!)
    for r_s0, r_s1, cap_start, cap_end in ((0.0, 48.8, True, False), (237.2, sp.length, False, True)):
        r_sts = [sp.sample(sv) for sv in ep_s_vals if r_s0 <= sv <= r_s1]
        if r_sts[0]["s"] > r_s0 + 0.4:
            r_sts.insert(0, sp.sample(r_s0))
        if r_sts[-1]["s"] < r_s1 - 0.4:
            r_sts.append(sp.sample(r_s1))
        bm_r, uv_r = c.get("BQ_PortalConcrete")
        for sgn in (-1.0, 1.0):
            tops = []
            bots = []
            for st in r_sts:
                dhw = st["w"] * 0.5 - 0.62
                # Slight outward batter (0.35 m wider at buried skirt!)
                tops.append(bm_r.verts.new(sp.pt(st, sgn * (dhw + 0.08), st["z_deck"] - 0.28)))
                bots.append(bm_r.verts.new(sp.pt(st, sgn * (dhw + 0.38), SKIRT_Z)))
            for i in range(len(r_sts) - 1):
                u0 = r_sts[i]["s"] / 12.0
                u1 = r_sts[i + 1]["s"] / 12.0
                out_vec = Vector((sgn * r_sts[i]["ex"], sgn * r_sts[i]["ey"], 0.0))
                f = bm_r.faces.new((bots[i], bots[i + 1], tops[i + 1], tops[i]))
                f.normal_update()
                if f.normal.dot(out_vec) < 0.0:
                    f.normal_flip()
                f.smooth = False
                for lp in f.loops:
                    uu = u0 if lp.vert in (bots[i], tops[i]) else u1
                    vv = lp.vert.co.z * 0.16
                    lp[uv_r].uv = (uu, vv)
        # Solid end cap sealing ramp into grade (s=0 and s=303.47!)
        for flag, st_e, sgn_t in ((cap_start, r_sts[0], -1.0), (cap_end, r_sts[-1], 1.0)):
            if flag:
                dhw = st_e["w"] * 0.5 - 0.62
                ef = bm_r.faces.new([
                    bm_r.verts.new(sp.pt(st_e, -(dhw + 0.38), SKIRT_Z)),
                    bm_r.verts.new(sp.pt(st_e,  (dhw + 0.38), SKIRT_Z)),
                    bm_r.verts.new(sp.pt(st_e,  (dhw + 0.08), st_e["z_deck"] - 0.02)),
                    bm_r.verts.new(sp.pt(st_e, -(dhw + 0.08), st_e["z_deck"] - 0.02)),
                ])
                ef.normal_update()
                if ef.normal.dot(Vector((st_e["tx"] * sgn_t, st_e["ty"] * sgn_t, 0.0))) < 0.0:
                    ef.normal_flip()
                box_uv(ef, uv_r, scale=0.16)


def add_sloped_portal(c: Collector, sp: ViaductSpline, abut: dict) -> dict:
    """Monumental sloped trapezoidal double-fin abutment portal (Photos 2 & 3!)."""
    s0 = float(abut["s"])
    aid = abut["id"]
    kind = abut["kind"]
    st = sp.sample(s0)
    z_top = st["z_deck"] - DECK_THICK + 0.20  # tuck 0.20 m into soffit!
    dhw = st["w"] * 0.5 - 0.62
    hw_top = dhw - 0.85   # seats boldly under cantilevered girder wing!
    hw_bot = dhw - 1.55   # slight graceful inward batter toward base (extra lateral clearance!)

    if aid == "univ_north_portal":
        ds_top = (-2.4, 2.8)    # overhangs south toward Av. Universidad (Photo 2!)
        ds_bot = (-2.4, -1.8)   # sloped front face facing crossing!
        lean_face = +1.0
    elif aid == "univ_south_portal":
        ds_top = (-2.8, 2.4)    # overhangs north toward Av. Universidad (Photo 2 & 3!)
        ds_bot = (1.8, 2.4)
        lean_face = -1.0
    elif aid == "wb_north_portal":
        ds_top = (-2.1, 2.3)
        ds_bot = (-2.1, -1.4)
        lean_face = +1.0
    elif aid == "uturn_south_portal":
        ds_top = (-2.3, 2.1)
        ds_bot = (1.4, 2.1)
        lean_face = -1.0
    else:
        # Ramp transition portals (s=48, s=238): sturdy vertical/slight batter sealing ramp!
        ds_top = (-2.2, 2.2)
        ds_bot = (-2.5, 2.5)
        lean_face = 0.0

    def loft_fin(lat0_top: float, lat1_top: float, lat0_bot: float, lat1_bot: float, ds_t: tuple[float, float], ds_b: tuple[float, float]) -> None:
        st_b0 = sp.sample(s0 + ds_b[0])
        st_b1 = sp.sample(s0 + ds_b[1])
        st_t0 = sp.sample(s0 + ds_t[0])
        st_t1 = sp.sample(s0 + ds_t[1])
        # Chamfered octagonal cross-section? Clean trapezoid with crisp beveled outer shoulder = 4 verts
        bot_pts = [
            sp.pt(st_b0, lat0_bot, SKIRT_Z),
            sp.pt(st_b1, lat0_bot, SKIRT_Z),
            sp.pt(st_b1, lat1_bot, SKIRT_Z),
            sp.pt(st_b0, lat1_bot, SKIRT_Z),
        ]
        top_pts = [
            sp.pt(st_t0, lat0_top, z_top),
            sp.pt(st_t1, lat0_top, z_top),
            sp.pt(st_t1, lat1_top, z_top),
            sp.pt(st_t0, lat1_top, z_top),
        ]
        c.prism_8("BQ_PortalConcrete", bot_pts, top_pts, u_wrap=4.0, v_scale=0.14, smooth=False, cap_top=True)

    # Outer sculpted twin buttress wings (3.25 m wide each!) — OPEN recessed sightline beneath middle!
    fin_w = 3.25
    loft_fin(-hw_top, -hw_top + fin_w, -hw_bot, -hw_bot + fin_w, ds_top, ds_bot)
    loft_fin(hw_top - fin_w, hw_top, hw_bot - fin_w, hw_bot, ds_top, ds_bot)

    if kind == "ramp_portal":
        # Solid wall closing MSE approach ramp neatly between both wings
        in_ds_t = (ds_top[0] + 0.20, ds_top[1] - 0.20)
        in_ds_b = (ds_bot[0] + 0.20, ds_bot[1] - 0.20)
        loft_fin(-hw_top + fin_w - 0.12, hw_top - fin_w + 0.12,
                 -hw_bot + fin_w - 0.12, hw_bot - fin_w + 0.12,
                 in_ds_t, in_ds_b)
    else:
        # Open portal crosshead beam directly beneath soffit + sculpted central pier (light, airy like Photo 2!)
        st_hd = sp.sample(s0 + 0.5 * (ds_top[0] + ds_top[1]))
        yaw_hd = math.atan2(st_hd["ty"], st_hd["tx"])
        c.box("BQ_PortalConcrete", sp.pt(st_hd, 0.0, z_top - 0.72),
              (ds_top[1] - ds_top[0] - 0.45, (hw_top - fin_w) * 2.0 + 0.35, 1.48), rot_z=yaw_hd)
        # Central pier inside median bay connecting cleanly to colonnade!
        loft_fin(-2.35, 2.35, -2.05, 2.05,
                 (ds_top[0] + 0.55, ds_top[1] - 0.55),
                 (ds_bot[0] + 0.45, ds_bot[1] - 0.45))

    # Keep ONLY clean dark horizontal soffit bearing pad notch directly beneath deck wing (removed diagonal tube that clipped sloped flanks!)
    for sgn in (-1.0, 1.0):
        st_pad = sp.sample(s0 + 0.5 * (ds_top[0] + ds_top[1]))
        yaw = math.atan2(st_pad["ty"], st_pad["tx"])
        c.box("BQ_DarkMetal", sp.pt(st_pad, sgn * (hw_top - fin_w * 0.5), z_top - 0.22),
              (ds_top[1] - ds_top[0] + 0.12, fin_w + 0.16, 0.12), rot_z=yaw)

    # Return ground-level collider rectangle in game world XZ (strictly inside viaduct!)
    st_cb = sp.sample(s0 + 0.5 * (ds_bot[0] + ds_bot[1]))
    cx_w = st_cb["x"] + ORIGIN_X
    cz_w = ORIGIN_Z - st_cb["y"]
    hw_col = hw_bot
    ex_w, ez_w = st_cb["ex"], -st_cb["ey"]
    tx_w, tz_w = st_cb["tx"], -st_cb["ty"]
    hl_col = 0.5 * (ds_bot[1] - ds_bot[0])
    poly = [
        [round(cx_w - ex_w * hw_col - tx_w * hl_col, 3), round(cz_w - ez_w * hw_col - tz_w * hl_col, 3)],
        [round(cx_w + ex_w * hw_col - tx_w * hl_col, 3), round(cz_w + ez_w * hw_col - tz_w * hl_col, 3)],
        [round(cx_w + ex_w * hw_col + tx_w * hl_col, 3), round(cz_w + ez_w * hw_col + tz_w * hl_col, 3)],
        [round(cx_w - ex_w * hw_col + tx_w * hl_col, 3), round(cz_w - ez_w * hw_col + tz_w * hl_col, 3)],
    ]
    return {"id": aid, "kind": "abutment", "s": s0, "polyWorldXZ": poly}


def add_fluted_colonnades(c: Collector, sp: ViaductSpline, piers: list[dict]) -> list[dict]:
    """44 sculpted inclined fluted concrete columns (Photos 1 & 3!) + plinth beams + bent caps."""
    colliders = []
    # Group piers by bay to add continuous stepped concrete plinth curb beam per bay
    bays: dict[str, list[dict]] = {}
    for p in piers:
        bays.setdefault(p["bay"], []).append(p)

    # Consistent dramatic lean direction matching Photos 1, 2, 3!
    bay_lean = {
        "bay_north_colonnade": +2.2,   # leans S toward wb_north_portal (Foto 1!)
        "bay_culvert_north":   -1.3,   # leans N away from culvert
        "bay_univ_median":     +2.2,   # leans S toward univ_north_portal (Foto 2 & 3!)
        "bay_south_colonnade": -2.2,   # leans N toward uturn_south_portal (Foto 3!)
    }

    # Chamfered octagonal cross-section unit shape (clean fluted silhouette!)
    cham = [
        (-0.50, -0.34), (-0.34, -0.50), (0.34, -0.50), (0.50, -0.34),
        ( 0.50,  0.34), ( 0.34,  0.50), (-0.34, 0.50), (-0.50,  0.34),
    ]

    for bay_id, b_list in bays.items():
        b_list = sorted(b_list, key=lambda x: x["s"])
        lean_ds = bay_lean.get(bay_id, 0.0)
        # Continuous concrete plinth curb beam under West and East rows (buried to SKIRT_Z!)
        s_start = b_list[0]["s"] - 1.6
        s_end = b_list[-1]["s"] + 1.6
        spread = b_list[0]["colHalfSpreadM"]
        for sgn in (-1.0, 1.0):
            # Build segmented plinth along curve
            n_seg = max(2, len(b_list))
            bm_s, uv_s = c.get("BQ_SoffitConcrete")
            p_sts = [sp.sample(s_start + (s_end - s_start) * (k / n_seg)) for k in range(n_seg + 1)]
            hw_p = 0.84
            # 4 verts per station: inner bot, inner top, outer top, outer bot
            rings = []
            for st in p_sts:
                zt = st["z_grade"] + 0.86
                rings.append([
                    bm_s.verts.new(sp.pt(st, sgn * (spread - hw_p), SKIRT_Z)),
                    bm_s.verts.new(sp.pt(st, sgn * (spread - hw_p), zt)),
                    bm_s.verts.new(sp.pt(st, sgn * (spread + hw_p), zt)),
                    bm_s.verts.new(sp.pt(st, sgn * (spread + hw_p), SKIRT_Z)),
                ])
            for k in range(n_seg):
                u0, u1 = p_sts[k]["s"] * 0.25, p_sts[k + 1]["s"] * 0.25
                ctr = Vector(sp.pt(p_sts[k], sgn * spread, SKIRT_Z + 0.5))
                for m in range(3):
                    f = bm_s.faces.new((rings[k][m], rings[k + 1][m], rings[k + 1][m + 1], rings[k][m + 1]))
                    f.normal_update()
                    if f.normal.dot(f.calc_center_median() - ctr) < 0.0:
                        f.normal_flip()
                    f.smooth = False
                    for lp in f.loops:
                        lp[uv_s].uv = (u0 if lp.vert in rings[k] else u1, lp.vert.co.z * 0.25)
            for end_r, sgn_t, st_e in ((rings[0], -1.0, p_sts[0]), (rings[-1], 1.0, p_sts[-1])):
                ef = bm_s.faces.new(end_r)
                ef.normal_update()
                if ef.normal.dot(Vector((st_e["tx"] * sgn_t, st_e["ty"] * sgn_t, 0.0))) < 0.0:
                    ef.normal_flip()
                box_uv(ef, uv_s, scale=0.22)

        # Individual sculpted inclined fluted concrete column pairs!
        for p in b_list:
            sb = float(p["s"])
            st_b = sp.sample(sb)
            st_t = sp.sample(sb + lean_ds)
            z_bot = st_b["z_grade"] + 0.78  # embeds 0.08 m into plinth beam!
            z_top = st_t["z_deck"] - DECK_THICK + 0.28  # embeds cleanly into soffit/cap!
            if z_top - z_bot < 0.8:
                continue
            sp_c = float(p["colHalfSpreadM"])
            # Transverse concrete bent cap connecting West & East column heads flush up into soffit (-1.30 m)!
            yaw_t = math.atan2(st_t["ty"], st_t["tx"])
            c.box("BQ_PortalConcrete", sp.pt(st_t, 0.0, st_t["z_deck"] - DECK_THICK + 0.22),
                  (1.75, sp_c * 2.0 + 1.95, 0.56), rot_z=yaw_t, omit_top=True)

            for sgn in (-1.0, 1.0):
                lat_c = sgn * sp_c
                # Longitudinal length (s) vs transverse width (lat): 1.48 x 1.12 m base -> 1.78 x 1.28 m top!
                bot_pts = []
                top_pts = []
                for cs, cl in cham:
                    sb_pt = sp.sample(sb + cs * 1.48)
                    st_pt = sp.sample(sb + lean_ds + cs * 1.78)
                    bot_pts.append(sp.pt(sb_pt, lat_c + cl * 1.12, z_bot))
                    top_pts.append(sp.pt(st_pt, lat_c + cl * 1.28, z_top))
                c.prism_8("BQ_ColumnConcrete", bot_pts, top_pts, u_wrap=4.0, v_scale=0.18, smooth=False)

        # Register single tight bay collider rectangle for the entire plinth row (clean, exact!)
        st_m0, st_m1 = sp.sample(s_start), sp.sample(s_end)
        hw_bay = spread + 0.90
        poly = [
            [round((st_m0["x"] - st_m0["ex"] * hw_bay) + ORIGIN_X, 3), round(ORIGIN_Z - (st_m0["y"] - st_m0["ey"] * hw_bay), 3)],
            [round((st_m0["x"] + st_m0["ex"] * hw_bay) + ORIGIN_X, 3), round(ORIGIN_Z - (st_m0["y"] + st_m0["ey"] * hw_bay), 3)],
            [round((st_m1["x"] + st_m1["ex"] * hw_bay) + ORIGIN_X, 3), round(ORIGIN_Z - (st_m1["y"] + st_m1["ey"] * hw_bay), 3)],
            [round((st_m1["x"] - st_m1["ex"] * hw_bay) + ORIGIN_X, 3), round(ORIGIN_Z - (st_m1["y"] - st_m1["ey"] * hw_bay), 3)],
        ]
        colliders.append({"id": bay_id, "kind": "pier_bay", "sRange": [round(s_start, 2), round(s_end, 2)], "polyWorldXZ": poly})

    return colliders


def add_chevrons_and_lamps(c: Collector, sp: ViaductSpline) -> None:
    """Reflective yellow/black curve chevrons (Photo 2!) + curved steel streetlamps."""
    # 1. Yellow/black chevron delineators mounted atop bullnose coping along central curve
    for sv in (78, 94, 110, 126, 142, 158, 174, 190, 206, 222):
        st = sp.sample(float(sv))
        dhw = st["w"] * 0.5 - 0.62
        yaw = math.atan2(st["ty"], st["tx"])
        for sgn in (-1.0, 1.0):
            lat = sgn * (dhw + 0.36)
            zb = st["z_deck"] + 1.15
            zc = zb + 0.58
            # Vertical steel mount stub
            c.box("BQ_DarkMetal", sp.pt(st, lat, zb + 0.16), (0.08, 0.08, 0.34), rot_z=yaw)
            # Thin plate box backing (single-sided safe!)
            px, py, _ = sp.pt(st, lat, zc)
            # Face slightly outward toward side & oncoming curve (perpendicular to parapet edge -> facing along s!)
            norm_s = -1.0 if sgn < 0 else 1.0
            nx, ny = st["tx"] * norm_s, st["ty"] * norm_s
            rx, ry = -ny, nx
            pw, ph, pt = 0.62, 0.72, 0.05
            c.box("BQ_DarkMetal", (px, py, zc), (pt, pw, ph), rot_z=math.atan2(ny, nx))
            # Front reflective chevron face
            fx = px + nx * (pt * 0.5 + 0.015)
            fy = py + ny * (pt * 0.5 + 0.015)
            c.quad("BQ_Chevrons", [
                (fx - rx * pw * 0.5, fy - ry * pw * 0.5, zc - ph * 0.5),
                (fx + rx * pw * 0.5, fy + ry * pw * 0.5, zc - ph * 0.5),
                (fx + rx * pw * 0.5, fy + ry * pw * 0.5, zc + ph * 0.5),
                (fx - rx * pw * 0.5, fy - ry * pw * 0.5, zc + ph * 0.5),
            ], [(0, 0), (1, 0), (1, 1), (0, 1)], expected_n=Vector((nx, ny, 0.0)))
            # Back reflective chevron face (also visible from opposite side!)
            bx = px - nx * (pt * 0.5 + 0.015)
            by = py - ny * (pt * 0.5 + 0.015)
            c.quad("BQ_Chevrons", [
                (bx + rx * pw * 0.5, by + ry * pw * 0.5, zc - ph * 0.5),
                (bx - rx * pw * 0.5, by - ry * pw * 0.5, zc - ph * 0.5),
                (bx - rx * pw * 0.5, by - ry * pw * 0.5, zc + ph * 0.5),
                (bx + rx * pw * 0.5, by + ry * pw * 0.5, zc + ph * 0.5),
            ], [(0, 0), (1, 0), (1, 1), (0, 1)], expected_n=Vector((-nx, -ny, 0.0)))

    # 2. Curved steel highway streetlamps along West & East outer parapets (10 pairs = 20 lamps)
    for sv in (20, 50, 80, 110, 140, 170, 200, 230, 260, 288):
        st = sp.sample(float(sv))
        dhw = st["w"] * 0.5 - 0.62
        yaw = math.atan2(st["ty"], st["tx"])
        for sgn in (-1.0, 1.0):
            lat_base = sgn * (dhw + 0.30)
            z0 = st["z_deck"] + 1.12
            p0 = sp.pt(st, lat_base, z0)
            p1 = sp.pt(st, lat_base, z0 + 3.65)
            p2 = sp.pt(st, lat_base - sgn * 0.55, z0 + 4.45)
            p3 = sp.pt(st, lat_base - sgn * 2.15, z0 + 4.78)
            c.tube_dir("BQ_DarkMetal", sp.pt(st, lat_base, z0 - 0.04), sp.pt(st, lat_base, z0 + 0.14), 0.15, 0.10, segs=6)
            c.tube_dir("BQ_DarkMetal", p0, p1, 0.088, 0.062, segs=6)
            c.tube_dir("BQ_DarkMetal", p1, p2, 0.066, 0.056, segs=6)
            c.tube_dir("BQ_DarkMetal", p2, p3, 0.054, 0.044, segs=6)
            # Sleek tapered cobra-head luminaire housing + warm emissive bottom glass
            lx, ly, lz = p3
            c.box("BQ_DarkMetal", (lx, ly, lz), (0.36, 0.68, 0.14), rot_z=yaw)
            c.quad("LampGlassEmissive", [
                sp.pt(st, lat_base - sgn * 2.40, lz - 0.085),
                sp.pt(st, lat_base - sgn * 1.90, lz - 0.085),
                sp.pt(st, lat_base - sgn * 1.90, lz - 0.085),
                sp.pt(st, lat_base - sgn * 2.40, lz - 0.085),
            ], [(0, 0), (1, 0), (1, 1), (0, 1)]) if False else None
            # Proper non-degenerate downward glowing quad
            ex, ey = st["ex"], st["ey"]
            tx, ty = st["tx"], st["ty"]
            c.quad("LampGlassEmissive", [
                (lx - ex * 0.28 - tx * 0.14, ly - ey * 0.28 - ty * 0.14, lz - 0.085),
                (lx + ex * 0.28 - tx * 0.14, ly + ey * 0.28 - ty * 0.14, lz - 0.085),
                (lx + ex * 0.28 + tx * 0.14, ly + ey * 0.28 + ty * 0.14, lz - 0.085),
                (lx - ex * 0.28 + tx * 0.14, ly - ey * 0.28 + ty * 0.14, lz - 0.085),
            ], [(0, 0), (1, 0), (1, 1), (0, 1)], expected_n=Vector((0.0, 0.0, -1.0)))


def add_signal_head(
    c: Collector,
    cx: float,
    cy: float,
    cz: float,
    nx: float,
    ny: float,
    vertical: bool = True,
) -> None:
    """Crisp 3-aspect traffic signal head w/ circular recessed lenses & subtle visors."""
    rx, ry = -ny, nx
    yaw = math.atan2(ny, nx)
    if vertical:
        bw, bh, bd = 0.36, 1.02, 0.28
        offsets = [(0.0, 0.30), (0.0, 0.0), (0.0, -0.30)]
    else:
        bw, bh, bd = 1.02, 0.36, 0.28
        offsets = [(-0.30, 0.0), (0.0, 0.0), (0.30, 0.0)]
    c.box("BQ_DarkMetal", (cx, cy, cz), (bd, bw, bh), rot_z=yaw)
    mats_seq = ["SignalRedEmissive", "SignalAmberEmissive", "SignalGreenEmissive"]
    r_lens = 0.11
    n_seg = 10
    for (ou, oz), mk in zip(offsets, mats_seq):
        lx = cx + rx * ou + nx * (bd * 0.5 + 0.018)
        ly = cy + ry * ou + ny * (bd * 0.5 + 0.018)
        lz = cz + oz
        # Circular disc lens strictly outward-wound
        bm_l, uv_l = c.get(mk)
        ring_vs = []
        for j in range(n_seg):
            ang = 2.0 * math.pi * (j / n_seg)
            ca, sa = math.cos(ang), math.sin(ang)
            ring_vs.append(bm_l.verts.new((lx + rx * ca * r_lens, ly + ry * ca * r_lens, lz + sa * r_lens)))
        f = bm_l.faces.new(ring_vs)
        f.normal_update()
        if f.normal.dot(Vector((nx, ny, 0.0))) < 0.0:
            bm_l.faces.remove(f)
            f = bm_l.faces.new(list(reversed(ring_vs)))
        f.smooth = False
        for lp in f.loops:
            lp[uv_l].uv = (0.5, 0.5)
        # Compact dark brow visor hood directly above lens
        c.box("BQ_DarkMetal", (lx + nx * 0.055, ly + ny * 0.055, lz + r_lens * 0.88), (0.11, r_lens * 1.9, 0.045), rot_z=yaw)


def add_overhead_sign_panel(
    c: Collector,
    cx: float,
    cy: float,
    cz: float,
    facing_deg: float,
    width: float,
    height: float,
    uv_rect: tuple[float, float, float, float],
    attach_signal_side: str | None = None,
) -> tuple[float, float]:
    """Compass bearing facing_deg (0=N(+Y Blender), 90=E(+X), 180=S(-Y), 270=W(-X)).

    Mathematically guaranteed upright, outward-wound, NON-MIRRORED UVs!
    """
    rad = math.radians(facing_deg)
    nx = math.sin(rad)
    ny = math.cos(rad)  # game -cos(rad) -> Blender +cos(rad)!
    rx, ry = -ny, nx    # viewer's RIGHT when looking at the sign (along -N)
    # Wait: DOUBLE-CHECK right-hand rule!
    # Viewer faces (-nx, -ny, 0). Up = (0, 0, 1).
    # Viewer's RIGHT = forward x up = (-nx, -ny, 0) x (0, 0, 1) = (-ny, nx, 0) !!
    # Let's verify for facing_deg=270 (facing West, nx=-1, ny=0):
    #   Viewer looks East (+1,0,0). Viewer's RIGHT = South (0,-1,0).
    #   (-ny, nx) = (0, -1) = SOUTH! YES!!
    # Let's verify cross(R, Z) = (-ny, nx, 0) x (0,0,1) = (nx, ny, 0) = +N! YES!!
    yaw = math.atan2(ny, nx)
    thick = 0.14
    c.box("BQ_DarkMetal", (cx, cy, cz), (thick, width + 0.16, height + 0.16), rot_z=yaw)

    u0, v0, u1, v1 = uv_rect
    hw, hh = width * 0.5, height * 0.5
    fx = cx + nx * (thick * 0.5 + 0.025)
    fy = cy + ny * (thick * 0.5 + 0.025)
    c.quad("BQ_SignsAtlas", [
        (fx - rx * hw, fy - ry * hw, cz - hh),  # BL -> (u0, v0)
        (fx + rx * hw, fy + ry * hw, cz - hh),  # BR -> (u1, v0)
        (fx + rx * hw, fy + ry * hw, cz + hh),  # TR -> (u1, v1)
        (fx - rx * hw, fy - ry * hw, cz + hh),  # TL -> (u0, v1)
    ], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], expected_n=Vector((nx, ny, 0.0)))

    if attach_signal_side in ("left", "right"):
        sg = -1.0 if attach_signal_side == "left" else 1.0
        sx = cx + rx * (sg * (hw + 0.42)) + nx * 0.10
        sy = cy + ry * (sg * (hw + 0.42)) + ny * 0.10
        c.box("BQ_DarkMetal", (cx + rx * (sg * (hw + 0.20)), cy + ry * (sg * (hw + 0.20)), cz), (0.10, 0.42, 0.12), rot_z=yaw)
        add_signal_head(c, sx, sy, cz - 0.15, nx, ny, vertical=True)
    return nx, ny


def add_signs_and_signals(c: Collector, sp: ViaductSpline, ag: dict) -> None:
    """2 hero green overhead crossing signs (Photo 2!) + 4 off-road mast-arm OSM traffic signals."""
    # 1. sign_univ_eb_left: cantilevered directly off the WEST girder fascia at s=149.8 (clean spacing!)
    st_eb = sp.sample(149.8)
    dhw_eb = st_eb["w"] * 0.5 - 0.62
    p_panel = sp.pt(st_eb, -(dhw_eb + 0.85), 6.22)  # bottom edge at 5.17 m!
    p_mount_hi = sp.pt(st_eb, -(dhw_eb + 0.10), 6.95)
    p_mount_lo = sp.pt(st_eb, -(dhw_eb + 0.10), 5.95)
    add_overhead_sign_panel(
        c, p_panel[0], p_panel[1], p_panel[2],
        facing_deg=278.0, width=4.60, height=2.10,
        uv_rect=UV_SIGN_UNIV_EB, attach_signal_side="left",
    )
    c.tube_dir("BQ_DarkMetal", p_mount_hi, (p_panel[0], p_panel[1], p_panel[2] + 0.65), 0.10, 0.10, segs=6)
    c.tube_dir("BQ_DarkMetal", p_mount_lo, (p_panel[0], p_panel[1], p_panel[2] - 0.65), 0.10, 0.10, segs=6)

    # 2. sign_bq_sb_lateral: cantilevered on twin-strut steel mast rising from safe corner beside univ_south_portal!
    # Portal west flank ~ (952.6, -789.4), +2.77 m clear of q[782]/q[762] road edges!
    pole_g = (952.6, -789.4)
    pb = to_b(pole_g[0], pole_g[1], SKIRT_Z)
    pt = to_b(pole_g[0], pole_g[1], 7.15)
    c.tube_dir("BQ_DarkMetal", pb, pt, 0.18, 0.14, segs=8)
    # Cantilevered arm reaching gently NW (clear breathing gap between both green signs!)
    pan_g = (949.5, -791.2)
    pp = to_b(pan_g[0], pan_g[1], 6.22)
    add_overhead_sign_panel(
        c, pp[0], pp[1], pp[2],
        facing_deg=312.0, width=4.40, height=2.05,
        uv_rect=UV_SIGN_BQ_SB, attach_signal_side="right",
    )
    c.tube_dir("BQ_DarkMetal", (pt[0], pt[1], 6.85), (pp[0], pp[1], 6.85), 0.11, 0.09, segs=6)
    c.tube_dir("BQ_DarkMetal", (pt[0], pt[1], 5.65), (pp[0], pp[1], 5.65), 0.11, 0.09, segs=6)

    # 3. Four OSM traffic signals (`trafficSignalsWorld`) mounted on OFF-ROAD poles w/ mast arms!
    # Coordinates audited >= 1.68..3.29 m outside EVERY road edge (ZERO poles in asphalt, clean sightlines!).
    sig_specs = [
        # (pole_gx, pole_gz, head_gx, head_gz, facing_deg)
        (942.20, -809.20, 938.21, -805.00, 278.0),  # 315389898 NW Univ x BQ (clear of portal corner!)
        (910.04, -851.82, 916.03, -853.42, 165.0),  # 408434202 WB link x SB lateral
        (966.02, -866.23, 960.65, -863.13, 345.0),  # 635110209 NB lateral x WB link
        (974.80, -800.00, 981.96, -808.17, 100.0),  # 635110231 EB exit Calesa (beside south portal east flank!)
    ]
    for pgx, pgz, hgx, hgz, fdeg in sig_specs:
        pb = to_b(pgx, pgz, SKIRT_Z)
        pt = to_b(pgx, pgz, 5.45)
        ph = to_b(hgx, hgz, 5.20)
        c.tube_dir("BQ_DarkMetal", pb, pt, 0.13, 0.10, segs=6)
        c.tube_dir("BQ_DarkMetal", (pt[0], pt[1], 5.30), (ph[0], ph[1], 5.25), 0.08, 0.065, segs=6)
        rad = math.radians(fdeg)
        add_signal_head(c, ph[0], ph[1], ph[2] - 0.15, math.sin(rad), math.cos(rad), vertical=True)


# ---------------------------------------------------------------- main build

def build_bq_viaduct() -> tuple[list[bpy.types.Object], dict, list[dict]]:
    reset_scene()
    survey = json.loads(SURVEY_PATH.read_text(encoding="utf-8"))
    vd = survey["viaduct"]
    ag = survey["atGradeIntersection"]
    sp = ViaductSpline(vd["elevationProfile"])
    ep_s_vals = [float(e["s"]) for e in vd["elevationProfile"]]

    mats = {
        "BQ_ParapetConcrete": make_pbr_mat(
            "BQ_ParapetConcrete", "bq_parapet_512.jpg", "bq_concrete_nor_256.jpg",
            roughness=0.80, nor_strength=0.45,
        ),
        "BQ_SoffitConcrete": make_pbr_mat(
            "BQ_SoffitConcrete", "bq_soffit_256.jpg", "bq_concrete_nor_256.jpg",
            roughness=0.95, nor_strength=0.35, specular_ior=0.08,
        ),
        "BQ_PortalConcrete": make_pbr_mat(
            "BQ_PortalConcrete", "bq_portal_256.jpg", "bq_concrete_nor_256.jpg",
            roughness=0.92, nor_strength=0.35, specular_ior=0.10,
        ),
        "BQ_ColumnConcrete": make_pbr_mat(
            "BQ_ColumnConcrete", "bq_column_fluted_256.jpg", "bq_column_nor_256.jpg",
            roughness=0.96, nor_strength=0.22, specular_ior=0.06,
        ),
        "BQ_AsphaltDeck": make_pbr_mat(
            "BQ_AsphaltDeck", "bq_deck_asphalt_512.jpg", "bq_asphalt_nor_256.jpg",
            roughness=0.92, nor_strength=0.55,
        ),
        "BQ_DarkMetal": make_pbr_mat(
            "BQ_DarkMetal", color=(0.14, 0.16, 0.18), roughness=0.48, metallic=0.65,
        ),
        "BQ_Chevrons": make_pbr_mat(
            "BQ_Chevrons", "bq_chevron_256.jpg", roughness=0.42, repeat=False,
        ),
        "BQ_SignsAtlas": make_pbr_mat(
            "BQ_SignsAtlas", "bq_signs_atlas_512.jpg", roughness=0.40, repeat=False,
        ),
        "LampGlassEmissive": make_pbr_mat(
            "LampGlassEmissive", color=(1.0, 0.90, 0.72), roughness=0.25,
            emissive=(1.0, 0.78, 0.42), emissive_strength=2.2,
        ),
        "SignalRedEmissive": make_pbr_mat(
            "SignalRedEmissive", color=(0.20, 0.03, 0.03), roughness=0.35,
            emissive=(0.28, 0.03, 0.02), emissive_strength=0.08,
        ),
        "SignalAmberEmissive": make_pbr_mat(
            "SignalAmberEmissive", color=(0.22, 0.13, 0.02), roughness=0.35,
            emissive=(0.26, 0.15, 0.02), emissive_strength=0.06,
        ),
        "SignalGreenEmissive": make_pbr_mat(
            "SignalGreenEmissive", color=(0.08, 0.88, 0.34), roughness=0.25,
            emissive=(0.10, 0.96, 0.38), emissive_strength=1.80,
        ),
    }

    c = Collector()
    sweep_superstructure(c, sp, ep_s_vals)
    colliders: list[dict] = []
    for ab in vd["abutmentStationsWorld"]:
        colliders.append(add_sloped_portal(c, sp, ab))
    colliders.extend(add_fluted_colonnades(c, sp, vd["pierStationsWorld"]))
    add_chevrons_and_lamps(c, sp)
    add_signs_and_signals(c, sp, ag)

    objs = c.build(mats)
    return objs, survey, colliders


def export_glb_and_footprint(objs: list[bpy.types.Object], survey: dict, colliders: list[dict]) -> dict:
    bpy.ops.object.select_all(action="DESELECT")
    total_tris = 0
    total_verts = 0
    mesh_stats = []
    for o in objs:
        o.select_set(True)
        o.data.calc_loop_triangles()
        tris = len(o.data.loop_triangles)
        verts = len(o.data.vertices)
        total_tris += tris
        total_verts += verts
        mesh_stats.append({
            "name": o.name,
            "material": o.data.materials[0].name,
            "tris": tris,
            "verts": verts,
            "doubleSided": False,
        })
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
        export_image_quality=82,
    )

    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    xs = [p.x for p in pts]
    ys_gltf = [p.z for p in pts]
    zs_gltf = [-p.y for p in pts]

    vd = survey["viaduct"]
    size_b = OUT_GLB.stat().st_size
    n_tex = len(list(bpy.data.images))
    footprint = {
        "heroId": "bq_viaduct",
        "glbPath": "public/models/bq_viaduct.glb",
        "origin": {"x": ORIGIN_X, "z": ORIGIN_Z},
        "baseY": BASE_Y,
        "rotationY": 0.0,
        "osmElevatedRoadIndices": vd["osmElevatedRoadIndices"],
        "osmApproachRoadIndices": vd.get("osmApproachRoadIndices", []),
        "deckPolyWorld": vd["deckPolyWorld"],
        "elevationProfile": vd["elevationProfile"],
        "pierCollidersWorld": colliders,
        "emissiveMaterials": [
            "LampGlassEmissive",
            "SignalRedEmissive",
            "SignalAmberEmissive",
            "SignalGreenEmissive",
        ],
        "noPs1SnapMeshes": ["BQ_AsphaltDeck", "BQ_SignsAtlas", "BQ_ParapetConcrete"],
        "castShadowGuide": {
            "castTrue": [
                "BQ_ParapetConcrete", "BQ_SoffitConcrete", "BQ_PortalConcrete",
                "BQ_ColumnConcrete", "BQ_AsphaltDeck", "BQ_DarkMetal",
            ],
            "castFalse": [
                "BQ_Chevrons", "BQ_SignsAtlas",
                "LampGlassEmissive", "SignalRedEmissive", "SignalAmberEmissive", "SignalGreenEmissive",
            ],
            "receiveTrue": "ALL_EXCEPT_EMISSIVE",
        },
        "budget": {
            "bytes": size_b,
            "kb": round(size_b / 1024.0, 2),
            "tris": total_tris,
            "verts": total_verts,
            "meshes": len(objs),
            "materials": len(bpy.data.materials),
            "textures": n_tex,
            "allSingleSided": True,
            "meshBreakdown": mesh_stats,
        },
        "boundsGltf": {
            "x": [round(min(xs), 3), round(max(xs), 3)],
            "y": [round(min(ys_gltf), 3), round(max(ys_gltf), 3)],
            "z": [round(min(zs_gltf), 3), round(max(zs_gltf), 3)],
        },
    }
    OUT_FOOTPRINT.write_text(json.dumps(footprint, indent=2), encoding="utf-8")
    print(
        f"[BQ_VIADUCT] {OUT_GLB.name}: {size_b:,d} B ({size_b/1024:.1f} KB) | "
        f"{total_tris:,d} tris | {total_verts:,d} verts | {len(objs)} meshes | {n_tex} textures"
    )
    print(
        f"[BOUNDS glTF] X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys_gltf):.2f},{max(ys_gltf):.2f}] Z[{min(zs_gltf):.2f},{max(zs_gltf):.2f}]"
    )
    return footprint


def render_inspections(survey: dict) -> None:
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("BQVWorld")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.05
    tc = wnt.nodes.new("ShaderNodeTexCoord")
    sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = wnt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.86, 0.88, 0.90, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.30, 0.56, 0.88, 1.0)
    wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Warm midday Querétaro sun from WSW + neutral warm-sky fill (prevents blue-tinted concrete!)
    for name, rot, col, energy in (
        ("KeySun", (math.radians(-42), 0.0, math.radians(-125)), (1.0, 0.95, 0.87), 2.8),
        ("FillSun", (math.radians(-48), 0.0, math.radians(55)), (0.86, 0.88, 0.94), 0.95),
    ):
        ld = bpy.data.lights.new(name, type="SUN")
        ld.color = col
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    # Preview-only ground asphalt plane at z=0.0 (BASE_Y!)
    bpy.ops.mesh.primitive_plane_add(size=460.0, location=(0.0, 0.0, 0.0))
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("PreviewAsphalt")
    gm.use_nodes = True
    bsdf = gm.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.24, 0.24, 0.25, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    gnd.data.materials.append(gm)

    cd = bpy.data.cameras.new("Cam")
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    scene.camera = co

    def bt(gx: float, gz: float, world_y: float) -> tuple[float, float, float]:
        return to_b(gx, gz, world_y - BASE_Y)

    shots = [
        # 1. Foto 1 — NW/NE Prol. BQ looking S toward curved viaduct & fluted colonnade
        ("bqv_01_foto1_nw.png", bt(958.0, -904.0, 2.3), bt(951.0, -806.0, 4.8), 24.0),
        # 2. Foto 2 — Cruce Av. Universidad x BQ looking SE (hero green signs + sloped portals!)
        ("bqv_02_foto2_univ_se.png", bt(914.0, -796.5, 2.4), bt(962.0, -801.0, 3.6), 21.0),
        # 3. Foto 3 — Calesa east side looking W at full sculptural viaduct
        ("bqv_03_foto3_calesa_w.png", bt(1016.0, -790.0, 2.5), bt(956.0, -812.0, 4.2), 23.0),
        # 4. Aerial overview checking ramps, curvature, 3+3 lanes & portals
        ("bqv_04_aerial.png", bt(835.0, -745.0, 128.0), bt(965.0, -805.0, 4.0), 26.0),
        # 5. Close-up of sloped abutment + inclined fluted columns + readable green overhead signs!
        ("bqv_05_closeup_signs_piers.png", bt(931.0, -798.5, 2.8), bt(948.0, -802.0, 3.5), 28.0),
    ]
    for fname, pos, tgt, lens in shots:
        cd.lens = lens
        co.location = Vector(pos)
        co.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        out = RENDER_DIR / fname
        scene.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] {out} ({out.stat().st_size:,d} bytes)")


def main() -> None:
    objs, survey, colliders = build_bq_viaduct()
    export_glb_and_footprint(objs, survey, colliders)
    if os.environ.get("SKIP_RENDERS") != "1":
        render_inspections(survey)


if __name__ == "__main__":
    main()
