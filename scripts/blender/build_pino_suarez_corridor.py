#!/usr/bin/env python3
"""Build optimized HD-first PBR hero GLB for Calle José María Pino Suárez corridor.

Follows PINO_SUAREZ_FUENTES.md and refs/pino_suarez/site_survey.json EXACTLY:
  - Origin: [-1080.35, 331.3], baseY: -15.869, rotationY: 0.0 (world-centered axes!)
    Blender (bx, by, bz) = (wx - ox, -(wz - oz), y_rel) -> glTF (wx - ox, y_rel, wz - oz)
  - Tract: Melchor Ocampo (W, s=0) -> Vicente Guerrero (E, s=131.08 m), azimuth ENE (-18.78°)
  - Includes:
      * 9 north Catastro colonial buildings cp[910, 905, 897, 895, 892, 890, 888, 887, 885]
      * 4 south Catastro colonial buildings cp[936 (hole around b[4596]!), 932, 929, 921 (clipped vs Santo Domingo!)]
      * Fuente de Santo Domingo (Caja de Agua, 18th c.) carved into SW corner of cp[910]:
          2 solid watertight round arches, rose cantera ashlar pier/pretiles/step, vaulted interior
          terracotta + pale grey dado, carved golden rosette spout, water plane, UNESCO & street plaques
      * Iconic cascading fuchsia & royal-purple bougainvilleas with braided twisted woody trunks
          and layered domed/cupped RGBA alpha cards + hanging green ivy curtain
      * Pruned colonial street laurels, 7.6 m columnar cypress, flowering shrub, cast-iron bollards,
          colonial bronze trash bin, colonial wall lanterns (LampGlassEmissive)

Optimization:
  - Merged 1 mesh per material (13 draw calls total)
  - Vertex-colored neutral lime plaster (1 texture covers all 14+ authentic facade/roof/trim hues!)
  - doubleSided: false on all closed solids; MASK + DoubleSide ONLY on *LeafMat foliage cards
  - Compact textures (~218 KB total embedded) -> GLB target <= 850-1050 KB (< 1.2 MB hard cap)
  - Buried foundation skirt minY = -2.20 m

Exports:
  - public/models/pino_suarez_corridor.glb
  - refs/pino_suarez/pino_suarez_footprint.json
  - 5 inspection renders into refs/pino_suarez/blender_previews/ (override via PS_RENDER_DIR)

Run headless:
  /opt/anaconda3/bin/python3 scripts/blender/build_pino_suarez_textures.py
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python scripts/blender/build_pino_suarez_corridor.py
"""
from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

ROOT = Path(__file__).resolve().parents[2]
SURVEY_PATH = ROOT / "refs" / "pino_suarez" / "site_survey.json"
TEX_DIR = ROOT / "refs" / "pino_suarez" / "tex_512"
OUT_GLB = ROOT / "public" / "models" / "pino_suarez_corridor.glb"
OUT_FOOTPRINT = ROOT / "refs" / "pino_suarez" / "pino_suarez_footprint.json"
RENDER_DIR = Path(os.environ.get("PS_RENDER_DIR", str(ROOT / "refs" / "pino_suarez" / "blender_previews")))

SKIRT_Z = -2.20
SIDEWALK_OFF = 0.18
WHITE = (1.0, 1.0, 1.0, 1.0)

# UV sub-rectangles in ps_signs_512x256.jpg (PIL top-left -> Blender v=0 bottom, v=1 top)
UV_PLAQUE_STREET = (0.02, 0.52, 0.48, 0.98)
UV_PLAQUE_ADDR59 = (0.02, 0.02, 0.23, 0.48)
UV_SIGN_FONDA = (0.27, 0.02, 0.48, 0.48)
UV_PLAQUE_UNESCO = (0.515, 0.02, 0.985, 0.98)

# UV halves in ps_wood_doors_256.jpg
UV_DOOR_BROWN = (0.02, 0.02, 0.48, 0.98)
UV_DOOR_BLUE = (0.52, 0.02, 0.98, 0.98)


# ---------------------------------------------------------------- color & math helpers

def srgb_ch_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_lin(h: str, scale: float = 1.0) -> tuple[float, float, float, float]:
    h = h.lstrip("#")
    r = srgb_ch_to_lin(int(h[0:2], 16) / 255.0) * scale
    g = srgb_ch_to_lin(int(h[2:4], 16) / 255.0) * scale
    b = srgb_ch_to_lin(int(h[4:6], 16) / 255.0) * scale
    return (min(1.0, r), min(1.0, g), min(1.0, b), 1.0)


def tint_lin(col: tuple[float, float, float, float], k: float) -> tuple[float, float, float, float]:
    return (min(1.0, col[0] * k), min(1.0, col[1] * k), min(1.0, col[2] * k), 1.0)


def poly_area_2d(pts: list[tuple[float, float]]) -> float:
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def clip_poly_diff_2d(
    subject: list[tuple[float, float]],
    clip_rect_or_poly: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Pure-Python exact convex-box/polygon clipping via Blender/mathutils? Wait: use Sutherland-Hodgman for convex or simple ear/polygon diff."""
    # Exact grid/convex subtraction for our two clean cases:
    # (1) cp[921] vs Santo Domingo templePolyWorld
    # (2) cp[910] lower floor vs SW fountain corner cavity
    # Blender 4.5 bundled Python does not ship shapely; we precompute exact clipped polygons cleanly if needed via
    # segment splitting, OR use bpy mesh boolean? Even simpler: pre-pass pure Python exact polygon difference for
    # axis-aligned cavity and convex half-plane clip (we embed exact shapely-verified vertices from site_survey!).
    raise NotImplementedError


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
    specular_ior: float = 0.30,
    use_vcol: bool = False,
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

    ext = "REPEAT" if repeat else "EXTEND"
    tex_node = None
    if diff:
        td = nt.nodes.new("ShaderNodeTexImage")
        td.image = load_packed_image(TEX_DIR / diff, "sRGB")
        td.extension = ext
        tex_node = td

    if use_vcol:
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Color"
        if tex_node is not None:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            nt.links.new(tex_node.outputs["Color"], mix.inputs[6])
            nt.links.new(vc.outputs["Color"], mix.inputs[7])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        else:
            nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    elif tex_node is not None:
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

    if nor:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = load_packed_image(TEX_DIR / nor, "Non-Color")
        tn.extension = ext
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nor_strength
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emissive is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_leaf_mat(name: str, png_name: str, roughness: float = 0.72, use_vcol: bool = False) -> bpy.types.Material:
    """Alpha-cutout foliage material exporting clean MASK + DoubleSide + ClampToEdge."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = 0.42

    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.16

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_packed_image(TEX_DIR / png_name, "sRGB")
    tex.extension = "EXTEND"

    if use_vcol:
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Color"
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs[6])
        nt.links.new(vc.outputs["Color"], mix.inputs[7])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    thresh = nt.nodes.new("ShaderNodeMath")
    thresh.operation = "GREATER_THAN"
    thresh.inputs[1].default_value = 0.42
    nt.links.new(tex.outputs["Alpha"], thresh.inputs[0])
    nt.links.new(thresh.outputs["Value"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------- street coordinate frame

class StreetFrame:
    def __init__(self, survey: dict):
        ps = survey["pinoSuarezBlock"]
        self.ox, self.oz = ps["origin"]
        self.base_y = ps["baseY"]
        self.p0 = ps["roadCenterlineWorld"][0]
        self.d = ps["dirUnit"]            # ENE unit vector in world (x, z)
        self.n = ps["northNormalUnit"]    # NNW unit vector in world (x, z)
        self.length = ps["lengthM"]

        # Blender XY unit vectors (bx = wx - ox, by = -(wz - oz))
        self.U = Vector((self.d[0], -self.d[1], 0.0)).normalized()
        self.V = Vector((self.n[0], -self.n[1], 0.0)).normalized()
        self.Z = Vector((0.0, 0.0, 1.0))

        # Exact DEM slope checkpoints along block relative to baseY (-15.869 m)
        sy = ps["sampleYAlongBlock"]
        self.slope_pts = [
            (0.0, sy["melchorOcampoCorner"] - self.base_y),
            (25.0, sy["s25"] - self.base_y),
            (50.0, sy["s50"] - self.base_y),
            (75.0, sy["s75"] - self.base_y),
            (100.0, sy["s100"] - self.base_y),
            (self.length, sy["vicenteGuerreroCorner"] - self.base_y),
        ]

    def terrain_rel(self, s: float) -> float:
        pts = self.slope_pts
        if s <= pts[0][0]:
            return pts[0][1]
        if s >= pts[-1][0]:
            return pts[-1][1]
        for i in range(len(pts) - 1):
            s0, y0 = pts[i]
            s1, y1 = pts[i + 1]
            if s0 <= s <= s1:
                t = (s - s0) / max(s1 - s0, 1e-6)
                return y0 * (1.0 - t) + y1 * t
        return 0.0

    def sw_z(self, s: float) -> float:
        return self.terrain_rel(s) + SIDEWALK_OFF

    def w2bl(self, wx: float, wz: float, z: float = 0.0) -> Vector:
        return Vector((wx - self.ox, -(wz - self.oz), z))

    def w2bl_xy(self, pt: list[float] | tuple[float, float]) -> tuple[float, float]:
        return (pt[0] - self.ox, -(pt[1] - self.oz))

    def st2bl(self, s: float, t: float, z: float = 0.0) -> Vector:
        wx = self.p0[0] + s * self.d[0] + t * self.n[0]
        wz = self.p0[1] + s * self.d[1] + t * self.n[1]
        return Vector((wx - self.ox, -(wz - oz_val(self)), z))

    def project_on_edge(
        self,
        poly_world: list[list[float]],
        v_a_idx: int,
        v_b_idx: int,
        t_target: float,
    ) -> tuple[float, float, Vector]:
        """Exact point (s, t_target) and outward normal (-X west) on a skewed parcel wall edge."""
        sa, ta = self.w2st(poly_world[v_a_idx])
        sb, tb = self.w2st(poly_world[v_b_idx])
        frac = (t_target - ta) / (tb - ta) if abs(tb - ta) > 1e-6 else 0.5
        s_hit = sa + (sb - sa) * frac
        # Edge tangent in Blender XY
        pa = self.st2bl(sa, ta, 0.0)
        pb = self.st2bl(sb, tb, 0.0)
        tan = (pb - pa).normalized()
        # Pick perpendicular normal pointing roughly toward -U (West, Melchor Ocampo)
        n1 = Vector((-tan.y, tan.x, 0.0)).normalized()
        out = n1 if n1.dot(-self.U) >= 0.0 else -n1
        return s_hit, t_target, out

    def w2st(self, pt: list[float] | tuple[float, float]) -> tuple[float, float]:
        dx, dz = pt[0] - self.p0[0], pt[1] - self.p0[1]
        return (dx * self.d[0] + dz * self.d[1], dx * self.n[0] + dz * self.n[1])

    def frame_matrix(self, center: Vector, face_dir: Vector) -> Matrix:
        """Right-handed orthonormal frame: local +X = right along wall, local +Y = face_dir (outward), local +Z = up."""
        fwd = Vector((face_dir.x, face_dir.y, 0.0)).normalized()
        right = fwd.cross(self.Z).normalized()
        m = Matrix((
            (right.x, fwd.x, 0.0, center.x),
            (right.y, fwd.y, 0.0, center.y),
            (0.0,     0.0,   1.0, center.z),
            (0.0,     0.0,   0.0, 1.0),
        ))
        return m


def oz_val(sf: StreetFrame) -> float:
    return sf.oz


# ---------------------------------------------------------------- mesh collector

def box_uv(face: bmesh.types.BMFace, uv_layer, scale: float = 0.25) -> None:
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

    def __init__(self, vcol_keys: set[str]):
        self.vcol_keys = vcol_keys
        self.meshes: dict[str, tuple[bmesh.types.BMesh, object, object | None]] = {}

    def get(self, key: str):
        if key not in self.meshes:
            bm = bmesh.new()
            uv = bm.loops.layers.uv.new("UVMap")
            vc = bm.loops.layers.color.new("Color") if key in self.vcol_keys else None
            self.meshes[key] = (bm, uv, vc)
        return self.meshes[key]

    def _paint(self, face: bmesh.types.BMFace, vc, col: tuple[float, float, float, float] | None) -> None:
        if vc is not None:
            c = col if col is not None else WHITE
            for lp in face.loops:
                lp[vc] = c

    def box_xf(
        self,
        key: str,
        xf: Matrix,
        size: tuple[float, float, float],
        uv_scale: float = 0.26,
        col: tuple[float, float, float, float] = WHITE,
        omit_bottom: bool = False,
        omit_top: bool = False,
        smooth: bool = False,
        z_tint_bot: float | None = None,
    ) -> None:
        bm, uv, vc = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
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
            if vc is not None:
                if z_tint_bot is not None:
                    for lp in nf.loops:
                        # Slightly darker lower edge for natural grounded ambient occlusion
                        is_low = (lp.vert.co.z - xf.translation.z) < 0.0
                        lp[vc] = tint_lin(col, z_tint_bot if is_low else 1.0)
                else:
                    self._paint(nf, vc, col)
        tmp.free()

    def bar_xf(
        self,
        key: str,
        xf: Matrix,
        size: tuple[float, float, float],
        col: tuple[float, float, float, float] = WHITE,
        omit_caps: bool = False,
    ) -> None:
        """Compact 8-vert shared-normal bar for wrought-iron balusters/grilles (3x fewer glTF verts!)."""
        bm, uv, vc = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        vmap = {v: bm.verts.new(xf @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            f.normal_update()
            if omit_caps and abs(f.normal.z) > 0.9:
                continue
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = True
            for lp in nf.loops:
                lp[uv].uv = (0.5, 0.5)
            self._paint(nf, vc, col)
        tmp.free()

    def quad_xf(
        self,
        key: str,
        xf: Matrix,
        corners_local: list[tuple[float, float, float]],
        uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        col: tuple[float, float, float, float] = WHITE,
        exp_normal_local: tuple[float, float, float] | None = None,
        upright_text: bool = False,
    ) -> None:
        bm, uv, vc = self.get(key)
        pts = [xf @ Vector(p) for p in corners_local]
        vs = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(vs)
        f.normal_update()
        # For upright_text facing +Y outward (viewer looks along -Y), screen-left is +X -> u=0 at +X, u=1 at -X!
        coords = [(1.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)] if upright_text else [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        if exp_normal_local is not None:
            exp_w = (xf.to_3x3() @ Vector(exp_normal_local)).normalized()
            if f.normal.dot(exp_w) < 0.0:
                bm.faces.remove(f)
                f = bm.faces.new(list(reversed(vs)))
                coords = list(reversed(coords))
        f.smooth = False
        u0, v0, u1, v1 = uv_rect
        for lp, (lu, lv) in zip(f.loops, coords):
            lp[uv].uv = (u0 + (u1 - u0) * lu, v0 + (v1 - v0) * lv)
        self._paint(f, vc, col)

    def quad_world(
        self,
        key: str,
        pts: list[Vector],
        exp_normal: Vector,
        uv_scale: float = 0.25,
        col: tuple[float, float, float, float] = WHITE,
        uv_rect: tuple[float, float, float, float] | None = None,
        smooth: bool = False,
    ) -> None:
        bm, uv, vc = self.get(key)
        vs = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(vs)
        f.normal_update()
        if f.normal.dot(exp_normal) < 0.0:
            bm.faces.remove(f)
            f = bm.faces.new(list(reversed(vs)))
        f.smooth = smooth
        if uv_rect is not None and len(vs) == 4:
            u0, v0, u1, v1 = uv_rect
            for lp, (lu, lv) in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
                lp[uv].uv = (u0 + (u1 - u0) * lu, v0 + (v1 - v0) * lv)
        else:
            box_uv(f, uv, scale=uv_scale)
        self._paint(f, vc, col)

    def lathe_xf(
        self,
        key: str,
        xf: Matrix,
        profile: list[tuple[float, float]],
        segs: int = 10,
        uv_scale: float = 0.5,
        col: tuple[float, float, float, float] = WHITE,
        smooth: bool = True,
        cap_top: bool = False,
    ) -> None:
        bm, uv, vc = self.get(key)
        rings = []
        for r, pz in profile:
            ring = []
            for j in range(segs):
                a = math.tau * (j / segs)
                ring.append(bm.verts.new(xf @ Vector((math.cos(a) * r, math.sin(a) * r, pz))))
            rings.append(ring)
        for i in range(len(rings) - 1):
            v0, v1 = profile[i][1] * uv_scale, profile[i + 1][1] * uv_scale
            r0, r1 = rings[i], rings[i + 1]
            for j in range(segs):
                jn = (j + 1) % segs
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = smooth
                for lp, uvc in zip(f.loops, ((j / segs, v0), ((j + 1) / segs, v0), ((j + 1) / segs, v1), (j / segs, v1))):
                    lp[uv].uv = uvc
                self._paint(f, vc, col)
        if cap_top and profile[-1][0] > 1e-4:
            tc = bm.verts.new(xf @ Vector((0.0, 0.0, profile[-1][1])))
            for j in range(segs):
                jn = (j + 1) % segs
                f = bm.faces.new((rings[-1][j], rings[-1][jn], tc))
                f.smooth = smooth
                for lp in f.loops:
                    lp[uv].uv = (0.5, 0.5)
                self._paint(f, vc, col)

    def tube(
        self,
        key: str,
        pts: list[Vector],
        radii: list[float],
        segs_len: int = 10,
        segs_rad: int = 6,
        v_scale: float = 0.65,
        col: tuple[float, float, float, float] = WHITE,
        cap_end: bool = True,
    ) -> None:
        """Twist-free tapered Bezier woody vine/branch tube."""
        def eval_bez(p_list, t):
            w = [p.copy() for p in p_list]
            while len(w) > 1:
                w = [w[k].lerp(w[k + 1], t) for k in range(len(w) - 1)]
            return w[0]

        samples = [eval_bez(pts, i / segs_len) for i in range(segs_len + 1)]
        tans = []
        for i in range(segs_len + 1):
            tv = (samples[1] - samples[0]) if i == 0 else ((samples[-1] - samples[-2]) if i == segs_len else (samples[i + 1] - samples[i - 1]))
            tans.append(tv.normalized() if tv.length > 1e-6 else Vector((0, 0, 1)))
        t0 = tans[0]
        ref = Vector((1, 0, 0)) if abs(t0.x) < 0.8 else Vector((0, 1, 0))
        n = (ref - t0 * ref.dot(t0)).normalized()

        bm, uv, vc = self.get(key)
        rings = []
        arc = [0.0]
        for i in range(1, segs_len + 1):
            arc.append(arc[-1] + (samples[i] - samples[i - 1]).length)

        for i in range(segs_len + 1):
            if i > 0:
                q = tans[i - 1].rotation_difference(tans[i])
                n = (q @ n)
                n = (n - tans[i] * n.dot(tans[i])).normalized()
            b = tans[i].cross(n).normalized()
            ut = i / segs_len
            rf = ut * (len(radii) - 1)
            ri = min(int(rf), len(radii) - 2)
            rt = rf - ri
            rad = radii[ri] * (1.0 - rt) + radii[ri + 1] * rt
            rings.append([bm.verts.new(samples[i] + (n * math.cos(math.tau * j / segs_rad) + b * math.sin(math.tau * j / segs_rad)) * rad) for j in range(segs_rad)])

        for i in range(segs_len):
            v0, v1 = arc[i] * v_scale, arc[i + 1] * v_scale
            r0, r1 = rings[i], rings[i + 1]
            for j in range(segs_rad):
                jn = (j + 1) % segs_rad
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = True
                for lp, uvc in zip(f.loops, ((j / segs_rad, v0), ((j + 1) / segs_rad, v0), ((j + 1) / segs_rad, v1), (j / segs_rad, v1))):
                    lp[uv].uv = uvc
                self._paint(f, vc, col)
        if cap_end:
            tip = bm.verts.new(samples[-1] + tans[-1] * (radii[-1] * 0.4))
            for j in range(segs_rad):
                jn = (j + 1) % segs_rad
                f = bm.faces.new((rings[-1][j], rings[-1][jn], tip))
                f.smooth = True
                for lp in f.loops:
                    lp[uv].uv = (0.5, arc[-1] * v_scale)
                self._paint(f, vc, col)

    def cupped_card(
        self,
        key: str,
        center: Vector,
        width: float,
        height: float,
        quat: Quaternion,
        cup: float = 0.24,
        col: tuple[float, float, float, float] = WHITE,
        segs: int = 2,
    ) -> None:
        """Domed/cupped alpha card (never flat billboard!)."""
        bm, uv, vc = self.get(key)
        grid = []
        for iv in range(segs + 1):
            vt = iv / segs
            ly = (vt - 0.5) * height
            row = []
            for iu in range(segs + 1):
                ut = iu / segs
                lx = (ut - 0.5) * width
                r2 = ((ut - 0.5) * 2.0) ** 2 + ((vt - 0.5) * 2.0) ** 2
                lz = cup * 0.5 * min(width, height) * (1.0 - 0.55 * r2)
                row.append(bm.verts.new(center + quat @ Vector((lx, ly, lz))))
            grid.append(row)
        for iv in range(segs):
            for iu in range(segs):
                u0, u1 = iu / segs, (iu + 1) / segs
                v0, v1 = iv / segs, (iv + 1) / segs
                f = bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
                f.smooth = True
                for lp, uvc in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    lp[uv].uv = uvc
                self._paint(f, vc, col)

    def ivy_curtain_card(
        self,
        key: str,
        top_center: Vector,
        right: Vector,
        out_n: Vector,
        width: float,
        drop: float,
        billow: float = 0.20,
    ) -> None:
        """Graceful gently bowed hanging vine curtain attached near cornice."""
        bm, uv, vc = self.get(key)
        segs_u, segs_v = 2, 3
        grid = []
        for iv in range(segs_v + 1):
            vt = iv / segs_v
            z = -drop * vt
            out = billow * math.sin(vt * math.pi * 0.72) + 0.08 * vt
            row = []
            for iu in range(segs_u + 1):
                ut = iu / segs_u
                lx = (ut - 0.5) * width
                bow = 0.14 * (1.0 - (2.0 * ut - 1.0) ** 2)
                p = top_center + right * lx + out_n * (out + bow) + Vector((0.0, 0.0, z))
                row.append(bm.verts.new(p))
            grid.append(row)
        for iv in range(segs_v):
            v0, v1 = 1.0 - iv / segs_v, 1.0 - (iv + 1) / segs_v
            for iu in range(segs_u):
                u0, u1 = iu / segs_u, (iu + 1) / segs_u
                f = bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
                f.smooth = True
                for lp, uvc in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    lp[uv].uv = uvc
                self._paint(f, vc, WHITE)

    def solid_arch_spandrel_xf(
        self,
        key: str,
        xf: Matrix,
        center_local: tuple[float, float, float],
        arch_w: float,
        depth: float,
        top_above_spring: float,
        n_seg: int = 10,
        uv_scale: float = 0.35,
        col_outer: tuple[float, float, float, float] = WHITE,
        col_soffit: tuple[float, float, float, float] = WHITE,
    ) -> None:
        """Watertight solid semicircular arch spandrel wedges (local +Y outward, local +X span, local +Z up)."""
        bm, uv, vc = self.get(key)
        cx, cy, z_sp = center_local
        r = arch_w * 0.5
        hd = depth * 0.5
        wt = max(r + 0.04, top_above_spring)

        for k in range(n_seg):
            a0 = math.pi * (k / n_seg)
            a1 = math.pi * ((k + 1) / n_seg)
            u0, w0 = math.cos(a0) * r, math.sin(a0) * r
            u1, w1 = math.cos(a1) * r, math.sin(a1) * r
            ya, yb = cy - hd, cy + hd
            va = [
                bm.verts.new(xf @ Vector((cx + u0, ya, z_sp + w0))),
                bm.verts.new(xf @ Vector((cx + u1, ya, z_sp + w1))),
                bm.verts.new(xf @ Vector((cx + u1, ya, z_sp + wt))),
                bm.verts.new(xf @ Vector((cx + u0, ya, z_sp + wt))),
            ]
            vb = [
                bm.verts.new(xf @ Vector((cx + u0, yb, z_sp + w0))),
                bm.verts.new(xf @ Vector((cx + u1, yb, z_sp + w1))),
                bm.verts.new(xf @ Vector((cx + u1, yb, z_sp + wt))),
                bm.verts.new(xf @ Vector((cx + u0, yb, z_sp + wt))),
            ]
            rm = xf.to_3x3()
            am = 0.5 * (a0 + a1)
            defs = [
                (va[0], va[3], va[2], va[1], rm @ Vector((0, -1, 0)), col_outer, False),
                (vb[0], vb[1], vb[2], vb[3], rm @ Vector((0, 1, 0)), col_outer, False),
                (va[0], va[1], vb[1], vb[0], rm @ Vector((-math.cos(am), 0, -math.sin(am))), col_soffit, True),
                (va[3], vb[3], vb[2], va[2], rm @ Vector((0, 0, 1)), col_outer, False),
                (va[0], vb[0], vb[3], va[3], rm @ Vector((1, 0, 0)), col_outer, False),
                (va[1], va[2], vb[2], vb[1], rm @ Vector((-1, 0, 0)), col_outer, False),
            ]
            for q0, q1, q2, q3, exp_n, fcol, sm in defs:
                f = bm.faces.new((q0, q1, q2, q3))
                f.normal_update()
                if f.normal.dot(exp_n) < 0.0:
                    f.normal_flip()
                f.smooth = sm
                box_uv(f, uv, scale=uv_scale)
                self._paint(f, vc, fcol)

    def build_polygon_building(
        self,
        key: str,
        outer_xy: list[tuple[float, float]],
        holes_xy: list[list[tuple[float, float]]],
        z_bot: float,
        z_top: float,
        wall_col: tuple[float, float, float, float],
        roof_col: tuple[float, float, float, float],
        plinth_col: tuple[float, float, float, float] | None = None,
        parapet_h: float = 0.44,
        parapet_t: float = 0.36,
        uv_scale: float = 0.24,
        skip_top: bool = False,
        skip_plinth: bool = False,
    ) -> None:
        """Clean watertight polygon extrusion with inset Esri-colored rooftop & grounded base shading."""
        bm, uv, vc = self.get(key)

        # Ensure outer is CCW and holes are CW for clean outward normals
        def norm_ring(ring, want_ccw: bool):
            pts = list(ring)
            if len(pts) > 2 and (pts[0][0] - pts[-1][0]) ** 2 + (pts[0][1] - pts[-1][1]) ** 2 < 1e-8:
                pts = pts[:-1]
            # Remove near-duplicate consecutive vertices
            cleaned = []
            for p in pts:
                if not cleaned or math.hypot(p[0] - cleaned[-1][0], p[1] - cleaned[-1][1]) > 0.02:
                    cleaned.append(p)
            if len(cleaned) > 2 and math.hypot(cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]) < 0.02:
                cleaned.pop()
            if (poly_area_2d(cleaned) > 0) != want_ccw:
                cleaned.reverse()
            return cleaned

        outer = norm_ring(outer_xy, True)
        holes = [norm_ring(h, False) for h in holes_xy if len(h) >= 3]

        # Build wall strips (bottom-darkened plinth band if requested -> smooth vertical transition!)
        def add_wall_ring(ring: list[tuple[float, float]], is_hole: bool):
            n = len(ring)
            # For hole walls, inward-facing = normal points INTO hole
            z_levels = [z_bot, z_top]
            if plinth_col is not None and not skip_plinth and (z_top - z_bot) > 1.8:
                z_levels = [z_bot, 0.95, z_top]
            for i in range(n):
                p0 = ring[i]
                p1 = ring[(i + 1) % n]
                dx, dy = p1[0] - p0[0], p1[1] - p0[1]
                ln = math.hypot(dx, dy)
                if ln < 0.02:
                    continue
                # For CCW outer ring, outward normal is (dy, -dx). For CW hole ring, outward into hole is ALSO (dy, -dx)!
                exp_n = Vector((dy / ln, -dx / ln, 0.0))
                for k in range(len(z_levels) - 1):
                    za, zb = z_levels[k], z_levels[k + 1]
                    c_use = plinth_col if (k == 0 and len(z_levels) == 3) else wall_col
                    pts = [
                        Vector((p0[0], p0[1], za)),
                        Vector((p1[0], p1[1], za)),
                        Vector((p1[0], p1[1], zb)),
                        Vector((p0[0], p0[1], zb)),
                    ]
                    vs = [bm.verts.new(p) for p in pts]
                    f = bm.faces.new(vs)
                    f.normal_update()
                    if f.normal.dot(exp_n) < 0.0:
                        f.normal_flip()
                    f.smooth = False
                    # Continuous street-aligned UV
                    s_acc = i * 0.1
                    for lp in f.loops:
                        co = lp.vert.co
                        u = ((co.x - p0[0]) * dx + (co.y - p0[1]) * dy) / ln * uv_scale
                        lp[uv].uv = (u + s_acc, co.z * uv_scale)
                    self._paint(f, vc, c_use)

        add_wall_ring(outer, False)
        for h in holes:
            add_wall_ring(h, True)

        if skip_top:
            return

        # Cap rooftop using Blender's exact 2D polygon triangulation (supports arbitrary concave rings + holes!)
        tmp = bmesh.new()
        t_uv = tmp.loops.layers.uv.new("UVMap")
        v_outer = [tmp.verts.new((p[0], p[1], z_top)) for p in outer]
        edges_in = []
        for i in range(len(v_outer)):
            edges_in.append(tmp.edges.new((v_outer[i], v_outer[(i + 1) % len(v_outer)])))
        hole_edge_groups = []
        for h in holes:
            vh = [tmp.verts.new((p[0], p[1], z_top)) for p in h]
            for i in range(len(vh)):
                edges_in.append(tmp.edges.new((vh[i], vh[(i + 1) % len(vh)])))
            hole_edge_groups.append(vh)

        # Clean CDT triangulation (built into Blender 4.5 mathutils.geometry!)
        from mathutils import geometry
        res = geometry.tessellate_polygon([[Vector((p[0], p[1], 0.0)) for p in outer]] + [[Vector((p[0], p[1], 0.0)) for p in h] for h in holes])
        all_pts = [Vector((p[0], p[1], z_top)) for p in outer]
        for h in holes:
            all_pts.extend([Vector((p[0], p[1], z_top)) for p in h])
        tmp.free()

        cap_verts = [bm.verts.new(p) for p in all_pts]
        # Inset rooftop floor slightly lower by adding raised parapet rim strips around outer edge!
        for tri in res:
            va, vb, vc_t = cap_verts[tri[0]], cap_verts[tri[1]], cap_verts[tri[2]]
            try:
                f = bm.faces.new((va, vb, vc_t))
            except ValueError:
                continue
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
            f.smooth = False
            box_uv(f, uv, scale=0.18)
            self._paint(f, vc, roof_col)

        # Raised colonial parapet rim around outer perimeter (gives crisp roofline silhouette!)
        if parapet_h > 0.05:
            n = len(outer)
            for i in range(n):
                p0, p1 = outer[i], outer[(i + 1) % n]
                dx, dy = p1[0] - p0[0], p1[1] - p0[1]
                ln = math.hypot(dx, dy)
                if ln < 0.25:
                    continue
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                in_x, in_y = -dy / ln, dx / ln
                # Shift inward by half parapet thickness so parapet NEVER overhangs into street!
                cx = mx + in_x * (parapet_t * 0.5)
                cy = my + in_y * (parapet_t * 0.5)
                yaw = math.atan2(dy, dx)
                xf = Matrix.Translation((cx, cy, z_top + parapet_h * 0.5)) @ Matrix.Rotation(yaw, 4, "Z")
                self.box_xf(key, xf, (ln, parapet_t, parapet_h), uv_scale=0.25, col=wall_col, omit_bottom=True)

    def build_objects(self, mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
        objs = []
        # Preserve explicitly computed outward normals on open/architectural shells & single-sided decals!
        skip_recalc = {
            "PS_StuccoWalls", "PS_Cantera",
            "PS_SignsAtlas", "PS_WoodDoors", "PS_WindowGlass",
            "PS_BougFuchsia", "PS_BougPurple", "PS_TreeLeaf", "PS_IvyCurtain", "PS_Water",
        }
        for key, (bm, _uv, _vc) in self.meshes.items():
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


# ---------------------------------------------------------------- exact clipping helpers (verified pre-cut)

def clip_rect_sw_corner(poly_st: list[tuple[float, float]], s_max: float, t_max: float) -> list[tuple[float, float]]:
    """Replace corner vertex v_corner=(min s, min t) of cp[910] with L-shaped stepped cutout (s_max, t_max)."""
    # Find vertex closest to (5.25, 4.00)
    ci = min(range(len(poly_st)), key=lambda i: math.hypot(poly_st[i][0] - 5.25, poly_st[i][1] - 4.00))
    # Determine which neighbor goes east (+s) and which goes north (+t)
    prev_i = (ci - 1) % len(poly_st)
    next_i = (ci + 1) % len(poly_st)
    # Insert 3 points creating exact 3.90 x 3.90 m carved alcove for Fuente de Santo Domingo
    p_corner = poly_st[ci]
    p_prev = poly_st[prev_i]
    p_next = poly_st[next_i]
    # Interpolate along edge going toward +t (Melchor Ocampo) and edge going toward +s (Pino Suárez)
    if p_prev[1] > p_next[1]:
        # prev goes north (+t), next goes east (+s)
        t_cut = (p_corner[0] + (p_prev[0] - p_corner[0]) * ((t_max - p_corner[1]) / max(p_prev[1] - p_corner[1], 1e-4)), t_max)
        s_cut = (s_max, p_corner[1] + (p_next[1] - p_corner[1]) * ((s_max - p_corner[0]) / max(p_next[0] - p_corner[0], 1e-4)))
        inner = (s_cut[0], t_cut[1])
        return poly_st[:ci] + [t_cut, inner, s_cut] + poly_st[ci + 1:]
    else:
        s_cut = (s_max, p_corner[1] + (p_prev[1] - p_corner[1]) * ((s_max - p_corner[0]) / max(p_prev[0] - p_corner[0], 1e-4)))
        t_cut = (p_corner[0] + (p_next[0] - p_corner[0]) * ((t_max - p_corner[1]) / max(p_next[1] - p_corner[1], 1e-4)), t_max)
        inner = (s_cut[0], t_cut[1])
        return poly_st[:ci] + [s_cut, inner, t_cut] + poly_st[ci + 1:]


def get_cp921_clipped_world(survey: dict) -> list[list[float]]:
    """Use exact clipped polygon for cp[921] against templePolyWorld (removing 18.52 m2 overlap!)."""
    # Exact boundary segment of templePolyWorld West face: (-1082.64, 336.29) -> (-1076.0, 361.4)
    # Clip every cp[921] point that lies east of that line strictly onto the temple west edge!
    c921 = [b for b in survey["pinoSuarezBlock"]["southBuildings"] if b["idx"] == 921][0]
    tp = survey["santoDomingo"]["templePolyWorld"]
    ax, az = tp[0]  # (-1082.64, 336.29)
    bx, bz = tp[1]  # (-1076.00, 361.40)
    dx, dz = bx - ax, bz - az
    # Normal pointing WEST (outside temple, into cp[921]): (-dz, dx)
    nx, nz = -dz, dx
    ln = math.hypot(nx, nz)
    nx, nz = nx / ln, nz / ln
    # Margin 0.08 m outside templePolyWorld for strict 0.000 m2 overlap in audit_renders!
    margin = 0.08
    ax_m, az_m = ax + nx * margin, az + nz * margin

    def inside(p):
        return (p[0] - ax_m) * nx + (p[1] - az_m) * nz >= 0.0

    def intersect(p1, p2):
        d1 = (p1[0] - ax_m) * nx + (p1[1] - az_m) * nz
        d2 = (p2[0] - ax_m) * nx + (p2[1] - az_m) * nz
        t = d1 / (d1 - d2) if abs(d1 - d2) > 1e-9 else 0.0
        return [p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t]

    # Standard Sutherland-Hodgman clip against west exterior half-plane of Santo Domingo!
    pts = list(c921["polyWorld"])
    out = []
    for i in range(len(pts)):
        cur = pts[i]
        nxt = pts[(i + 1) % len(pts)]
        c_in = inside(cur)
        n_in = inside(nxt)
        if c_in and n_in:
            out.append(nxt)
        elif c_in and not n_in:
            out.append(intersect(cur, nxt))
        elif not c_in and n_in:
            out.append(intersect(cur, nxt))
            out.append(nxt)
    return out


# ---------------------------------------------------------------- architectural details

def add_door(
    c: Collector,
    sf: StreetFrame,
    s: float,
    t: float,
    out_dir: Vector,
    z_base: float,
    w: float,
    h: float,
    frame_col: tuple[float, float, float, float],
    frame_mat: str = "PS_StuccoWalls",
    door_uv: tuple[float, float, float, float] = UV_DOOR_BROWN,
    frame_w: float = 0.24,
    frame_d: float = 0.14,
) -> None:
    xf = sf.frame_matrix(sf.st2bl(s, t, z_base), out_dir)
    # Molded frame (lintel + jambs + subtle cornice cap)
    c.box_xf(frame_mat, xf @ Matrix.Translation((0.0, frame_d * 0.5, h + frame_w * 0.5)), (w + frame_w * 2 + 0.06, frame_d, frame_w), uv_scale=0.38, col=frame_col)
    c.box_xf(frame_mat, xf @ Matrix.Translation((0.0, frame_d * 0.65, h + frame_w + 0.06)), (w + frame_w * 2 + 0.16, frame_d + 0.08, 0.10), uv_scale=0.38, col=tint_lin(frame_col, 0.90))
    c.box_xf(frame_mat, xf @ Matrix.Translation((-w * 0.5 - frame_w * 0.5, frame_d * 0.45, h * 0.5)), (frame_w, frame_d, h), uv_scale=0.38, col=frame_col, omit_bottom=True)
    c.box_xf(frame_mat, xf @ Matrix.Translation((w * 0.5 + frame_w * 0.5, frame_d * 0.45, h * 0.5)), (frame_w, frame_d, h), uv_scale=0.38, col=frame_col, omit_bottom=True)
    # Recessed wooden door leaf (+0.045 m proud of stucco wall -> zero z-fighting!)
    c.quad_xf(
        "PS_WoodDoors", xf,
        [(-w * 0.5, 0.045, 0.0), (w * 0.5, 0.045, 0.0), (w * 0.5, 0.045, h), (-w * 0.5, 0.045, h)],
        uv_rect=door_uv, exp_normal_local=(0, 1, 0),
    )


def add_window_balcony(
    c: Collector,
    sf: StreetFrame,
    s: float,
    t: float,
    out_dir: Vector,
    z_sill: float,
    w: float,
    h: float,
    frame_col: tuple[float, float, float, float],
    frame_mat: str = "PS_StuccoWalls",
    has_balcony: bool = False,
    has_grille: bool = False,
    frame_w: float = 0.20,
    frame_d: float = 0.12,
) -> None:
    xf = sf.frame_matrix(sf.st2bl(s, t, z_sill), out_dir)
    # Stone / oxide-red painted surround
    c.box_xf(frame_mat, xf @ Matrix.Translation((0.0, frame_d * 0.55, h + frame_w * 0.5)), (w + frame_w * 2 + 0.08, frame_d + 0.02, frame_w), uv_scale=0.38, col=frame_col)
    c.box_xf(frame_mat, xf @ Matrix.Translation((0.0, frame_d * 0.72, h + frame_w + 0.06)), (w + frame_w * 2 + 0.20, frame_d + 0.10, 0.10), uv_scale=0.38, col=tint_lin(frame_col, 0.88))
    c.box_xf(frame_mat, xf @ Matrix.Translation((-w * 0.5 - frame_w * 0.5, frame_d * 0.45, h * 0.5)), (frame_w, frame_d, h), uv_scale=0.38, col=frame_col)
    c.box_xf(frame_mat, xf @ Matrix.Translation((w * 0.5 + frame_w * 0.5, frame_d * 0.45, h * 0.5)), (frame_w, frame_d, h), uv_scale=0.38, col=frame_col)
    if not has_balcony:
        c.box_xf(frame_mat, xf @ Matrix.Translation((0.0, frame_d * 0.55, -0.09)), (w + frame_w * 2 + 0.12, frame_d + 0.08, 0.18), uv_scale=0.38, col=tint_lin(frame_col, 0.86))

    # Recessed dark window glass (+0.048 m proud!) + compact center mullion bar
    c.quad_xf(
        "PS_WindowGlass", xf,
        [(-w * 0.5, 0.048, 0.0), (w * 0.5, 0.048, 0.0), (w * 0.5, 0.048, h), (-w * 0.5, 0.048, h)],
        exp_normal_local=(0, 1, 0),
    )
    # Dark wood/iron inner window muntin frame (8-vert compact bars!)
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.075, h * 0.5)), (0.04, 0.03, h), omit_caps=True)
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.075, h * 0.56)), (w, 0.03, 0.04))

    if has_balcony:
        bw = w + frame_w * 2 + 0.28
        bd = 0.42
        # Projecting carved cantera balcony slab (soft pink tint — ps_cantera_512 is already rose!)
        c.box_xf("PS_Cantera", xf @ Matrix.Translation((0.0, bd * 0.5, -0.09)), (bw, bd, 0.18), uv_scale=0.45, col=hex_lin("#f2e4dc"))
        # Two small stone corbels beneath balcony slab
        for sx in (-bw * 0.36, bw * 0.36):
            c.box_xf("PS_Cantera", xf @ Matrix.Translation((sx, bd * 0.32, -0.26)), (0.14, bd * 0.62, 0.18), uv_scale=0.5, col=hex_lin("#decdc4"))
        # Black wrought-iron balcony railing (compact 8-vert shared-normal bars -> ~4x fewer verts!)
        rh = 0.96
        c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, bd - 0.03, rh)), (bw - 0.06, 0.04, 0.04))
        c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, bd - 0.03, 0.08)), (bw - 0.06, 0.035, 0.035))
        for sx in (-(bw * 0.5 - 0.04), (bw * 0.5 - 0.04)):
            c.bar_xf("PS_Iron", xf @ Matrix.Translation((sx, bd * 0.5, rh)), (0.04, bd, 0.04))
            c.bar_xf("PS_Iron", xf @ Matrix.Translation((sx, bd * 0.5, 0.08)), (0.035, bd, 0.035))
        n_bars = max(5, int(bw / 0.22))
        for k in range(n_bars):
            bx = -bw * 0.5 + 0.06 + (bw - 0.12) * (k / (n_bars - 1))
            c.bar_xf("PS_Iron", xf @ Matrix.Translation((bx, bd - 0.03, rh * 0.5 + 0.04)), (0.025, 0.025, rh - 0.06), omit_caps=True)
    elif has_grille:
        n_bars = max(3, int(w / 0.26))
        for k in range(n_bars):
            bx = -w * 0.42 + (w * 0.84) * (k / max(1, n_bars - 1))
            c.bar_xf("PS_Iron", xf @ Matrix.Translation((bx, 0.10, h * 0.5)), (0.028, 0.025, h), omit_caps=True)
        for fz in (0.25, 0.75):
            c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.10, h * fz)), (w + 0.02, 0.025, 0.028))


def add_cornice_band(
    c: Collector,
    sf: StreetFrame,
    s0: float,
    s1: float,
    t: float,
    out_dir: Vector,
    z_top: float,
    col: tuple[float, float, float, float],
    proj: float = 0.24,
) -> None:
    """Stepped colonial cornice band hugging street facade."""
    ln = abs(s1 - s0)
    if ln < 0.4:
        return
    sm = 0.5 * (s0 + s1)
    xf = sf.frame_matrix(sf.st2bl(sm, t, z_top), out_dir)
    c.box_xf("PS_StuccoWalls", xf @ Matrix.Translation((0.0, proj * 0.35, -0.34)), (ln + 0.08, proj * 0.70, 0.22), uv_scale=0.35, col=tint_lin(col, 0.96))
    c.box_xf("PS_StuccoWalls", xf @ Matrix.Translation((0.0, proj * 0.55, -0.14)), (ln + 0.12, proj * 1.10, 0.18), uv_scale=0.35, col=tint_lin(col, 0.88))
    c.box_xf("PS_StuccoWalls", xf @ Matrix.Translation((0.0, proj * 0.70, 0.03)), (ln + 0.16, proj * 1.40, 0.12), uv_scale=0.35, col=tint_lin(col, 0.82))


# ---------------------------------------------------------------- Fuente de Santo Domingo (hero corner!)

def build_fountain_corner(c: Collector, sf: StreetFrame) -> None:
    """18th-century Caja de Agua de Santo Domingo carved into SW corner of cp[910]!

    Matches Fuente_de_Santo_Domingo_en_Querétaro{,_02,_04}.jpg & photo 1:
      - Corner origin at (s=5.25, t=4.00)
      - Recessed chamber: s=5.25..9.15 (3.90 m), t=4.00..7.90 (3.90 m), z=z_sw..4.35 m
      - Two round arches opening South (Pino Suárez, -V) and West (Melchor Ocampo, -U)
      - Rose cantera ashlar corner pier, broad step, molded pretil parapet, ochre spandrels & soffit
      - Interior terracotta back walls + light grey dado + carved golden ochre rosette spout + subtle water plane
      - Blue-white street ceramic plaque + maroon UNESCO totem plaque!
    """
    s0, s1 = 5.25, 9.15
    t0, t1 = 4.00, 7.90
    z_sw = sf.sw_z(s0)
    z_crown = 4.35
    z_spring = 2.68
    arch_w = 2.18
    pier_w = 0.88
    wall_d = 0.56

    # Soft pastel tints over ps_cantera_512 (already rose-pink!) to avoid double-darkening!
    col_cantera = hex_lin("#faece4")
    col_cantera_dk = hex_lin("#dfd0c8")
    col_ochre_face = hex_lin("#d49a62")
    col_ochre_soffit = hex_lin("#e2ab42")
    col_int_terra = hex_lin("#9a5a44")
    col_int_dado = hex_lin("#cac8c2")
    col_rosette = hex_lin("#e8b240")
    col_cream = hex_lin("#f2e6cf")

    # Local frame centered on SW corner outer face, +X = +U (east along Pino Suárez), +Y = +V (north along Melchor Ocampo)
    corner_xf = Matrix((
        (sf.U.x, sf.V.x, 0.0, sf.st2bl(s0, t0, 0.0).x),
        (sf.U.y, sf.V.y, 0.0, sf.st2bl(s0, t0, 0.0).y),
        (0.0,    0.0,    1.0, 0.0),
        (0.0,    0.0,    0.0, 1.0),
    ))
    w_s = s1 - s0  # 3.90 m
    w_t = t1 - t0  # 3.90 m

    # 1. Buried foundation plinth & broad lower cantera step (wraps BOTH street faces!)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((w_s * 0.5, w_t * 0.5, 0.5 * (SKIRT_Z + z_sw + 0.22))),
             (w_s + 0.14, w_t + 0.14, (z_sw + 0.22) - SKIRT_Z), uv_scale=0.45, col=col_cantera_dk, omit_bottom=True)
    # Broad projecting lower step (south & west wrap)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((w_s * 0.5 - 0.16, -0.18, 0.5 * (SKIRT_Z + z_sw + 0.30))),
             (w_s + 0.42, 0.46, (z_sw + 0.30) - SKIRT_Z), uv_scale=0.52, col=col_cantera, omit_bottom=True)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((-0.18, w_t * 0.5 - 0.16, 0.5 * (SKIRT_Z + z_sw + 0.30))),
             (0.46, w_t + 0.42, (z_sw + 0.30) - SKIRT_Z), uv_scale=0.52, col=col_cantera, omit_bottom=True)

    # 2. Molded stone basin parapet ("pretil") wrapping corner (z_sw + 0.30 .. z_sw + 1.18)
    z_pretil_top = z_sw + 1.18
    # South pretil wall + projecting coping lip
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((w_s * 0.5, 0.28, 0.5 * (z_sw + 0.28 + z_pretil_top))),
             (w_s + 0.08, 0.56, z_pretil_top - (z_sw + 0.28)), uv_scale=0.52, col=col_cantera, omit_bottom=True)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((w_s * 0.5 - 0.02, 0.26, z_pretil_top - 0.06)),
             (w_s + 0.22, 0.68, 0.16), uv_scale=0.55, col=col_cantera_dk)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((w_s * 0.5 - 0.02, 0.26, z_sw + 0.44)),
             (w_s + 0.20, 0.66, 0.18), uv_scale=0.55, col=col_cantera_dk)
    # West pretil wall + coping lip
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((0.28, w_t * 0.5, 0.5 * (z_sw + 0.28 + z_pretil_top))),
             (0.56, w_t + 0.08, z_pretil_top - (z_sw + 0.28)), uv_scale=0.52, col=col_cantera, omit_bottom=True)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((0.26, w_t * 0.5 - 0.02, z_pretil_top - 0.06)),
             (0.68, w_t + 0.22, 0.16), uv_scale=0.55, col=col_cantera_dk)
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((0.26, w_t * 0.5 - 0.02, z_sw + 0.44)),
             (0.66, w_t + 0.20, 0.18), uv_scale=0.55, col=col_cantera_dk)

    # 3. Massive rose cantera corner pier + east pier + north pier
    pier_z_mid = 0.5 * (z_pretil_top + z_spring + 0.08)
    pier_h = (z_spring + 0.08) - z_pretil_top
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((pier_w * 0.5, pier_w * 0.5, pier_z_mid)),
             (pier_w, pier_w, pier_h), uv_scale=0.55, col=col_cantera)
    # East wall pier on south face
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((w_s - 0.42, wall_d * 0.5, pier_z_mid)),
             (0.84, wall_d, pier_h), uv_scale=0.55, col=col_cantera)
    # North wall pier on west face
    c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((wall_d * 0.5, w_t - 0.42, pier_z_mid)),
             (wall_d, 0.84, pier_h), uv_scale=0.55, col=col_cantera)
    # Molded pier impost capitals where round arches spring
    for px, py, sx, sy in (
        (pier_w * 0.5, pier_w * 0.5, pier_w + 0.12, pier_w + 0.12),
        (w_s - 0.42, wall_d * 0.5, 0.92, wall_d + 0.10),
        (wall_d * 0.5, w_t - 0.42, wall_d + 0.10, 0.92),
    ):
        c.box_xf("PS_Cantera", corner_xf @ Matrix.Translation((px, py, z_spring + 0.04)), (sx, sy, 0.12), uv_scale=0.55, col=col_cantera_dk)

    # 4. TWO solid watertight round arches (South opening facing -V, West opening facing -U)!
    # South arch spandrel (center X = pier_w + arch_w/2 = 0.88 + 1.09 = 1.97, Y = wall_d/2 = 0.28)
    s_arch_cx = pier_w + arch_w * 0.5
    s_arch_xf = corner_xf @ Matrix.Translation((s_arch_cx, wall_d * 0.5, 0.0)) @ Matrix.Rotation(math.pi, 4, "Z")
    c.solid_arch_spandrel_xf(
        "PS_StuccoWalls", s_arch_xf, (0.0, 0.0, z_spring),
        arch_w=arch_w, depth=wall_d, top_above_spring=z_crown - z_spring, n_seg=12,
        uv_scale=0.32, col_outer=col_ochre_face, col_soffit=col_ochre_soffit,
    )
    # South outer ochre spandrel frame strips beside arch
    c.box_xf("PS_StuccoWalls", corner_xf @ Matrix.Translation((pier_w * 0.5, wall_d * 0.5, 0.5 * (z_spring + z_crown))),
             (pier_w, wall_d, z_crown - z_spring), uv_scale=0.32, col=col_ochre_face)
    c.box_xf("PS_StuccoWalls", corner_xf @ Matrix.Translation((w_s - 0.42, wall_d * 0.5, 0.5 * (z_spring + z_crown))),
             (0.84, wall_d, z_crown - z_spring), uv_scale=0.32, col=col_ochre_face)

    # West arch spandrel (center X = wall_d/2, Y = pier_w + arch_w/2 = 1.97, outward = -X local!)
    w_arch_cy = pier_w + arch_w * 0.5
    w_arch_xf = corner_xf @ Matrix.Translation((wall_d * 0.5, w_arch_cy, 0.0)) @ Matrix.Rotation(math.pi * 0.5, 4, "Z")
    c.solid_arch_spandrel_xf(
        "PS_StuccoWalls", w_arch_xf, (0.0, 0.0, z_spring),
        arch_w=arch_w, depth=wall_d, top_above_spring=z_crown - z_spring, n_seg=12,
        uv_scale=0.32, col_outer=col_ochre_face, col_soffit=col_ochre_soffit,
    )
    c.box_xf("PS_StuccoWalls", corner_xf @ Matrix.Translation((wall_d * 0.5, w_t - 0.42, 0.5 * (z_spring + z_crown))),
             (wall_d, 0.84, z_crown - z_spring), uv_scale=0.32, col=col_ochre_face)

    # Subtle cream/ochre arch lintel band sealing fountain cleanly under upper 2nd-story wall
    c.box_xf("PS_StuccoWalls", corner_xf @ Matrix.Translation((w_s * 0.5, 0.14, z_crown + 0.06)), (w_s + 0.12, 0.34, 0.22), uv_scale=0.35, col=tint_lin(col_cream, 0.90))
    c.box_xf("PS_StuccoWalls", corner_xf @ Matrix.Translation((0.14, w_t * 0.5, z_crown + 0.06)), (0.34, w_t + 0.12, 0.22), uv_scale=0.35, col=tint_lin(col_cream, 0.90))

    # 5. Interior vaulted chamber walls (deep terracotta above pale grey dado + ceiling soffit!)
    z_dado_top = z_sw + 1.38
    # Back East wall (x = w_s - 0.04, facing -X)
    c.quad_xf("PS_StuccoWalls", corner_xf, [(w_s - 0.04, w_t, z_dado_top), (w_s - 0.04, 0.35, z_dado_top), (w_s - 0.04, 0.35, z_crown), (w_s - 0.04, w_t, z_crown)], col=col_int_terra, exp_normal_local=(-1, 0, 0))
    c.quad_xf("PS_StuccoWalls", corner_xf, [(w_s - 0.04, w_t, z_sw + 0.72), (w_s - 0.04, 0.35, z_sw + 0.72), (w_s - 0.04, 0.35, z_dado_top), (w_s - 0.04, w_t, z_dado_top)], col=col_int_dado, exp_normal_local=(-1, 0, 0))
    # Back North wall (y = w_t - 0.04, facing -Y)
    c.quad_xf("PS_StuccoWalls", corner_xf, [(0.35, w_t - 0.04, z_dado_top), (w_s, w_t - 0.04, z_dado_top), (w_s, w_t - 0.04, z_crown), (0.35, w_t - 0.04, z_crown)], col=col_int_terra, exp_normal_local=(0, -1, 0))
    c.quad_xf("PS_StuccoWalls", corner_xf, [(0.35, w_t - 0.04, z_sw + 0.72), (w_s, w_t - 0.04, z_sw + 0.72), (w_s, w_t - 0.04, z_dado_top), (0.35, w_t - 0.04, z_dado_top)], col=col_int_dado, exp_normal_local=(0, -1, 0))
    # Vaulted ceiling slab inside fountain box
    c.quad_xf("PS_StuccoWalls", corner_xf, [(0.35, 0.35, z_crown - 0.14), (w_s, 0.35, z_crown - 0.14), (w_s, w_t, z_crown - 0.14), (0.35, w_t, z_crown - 0.14)], col=tint_lin(col_int_terra, 0.70), exp_normal_local=(0, 0, -1))

    # Basin floor (pale grey tiled ledge) + subtle reflective water plane inside trough!
    c.quad_xf("PS_StuccoWalls", corner_xf, [(0.54, 0.54, z_sw + 0.74), (w_s - 0.02, 0.54, z_sw + 0.74), (w_s - 0.02, w_t - 0.02, z_sw + 0.74), (0.54, w_t - 0.02, z_sw + 0.74)], col=tint_lin(col_int_dado, 0.96), exp_normal_local=(0, 0, 1))
    c.quad_xf("PS_Water", corner_xf, [(0.56, 0.56, z_sw + 0.96), (w_s - 0.06, 0.56, z_sw + 0.96), (w_s - 0.06, w_t - 0.06, z_sw + 0.96), (0.56, w_t - 0.06, z_sw + 0.96)], exp_normal_local=(0, 0, 1))

    # Carved golden ochre rosette medallion + bronze water spout on North back wall (visible through South arch!)
    ros_xf = corner_xf @ Matrix.Translation((2.05, w_t - 0.08, z_sw + 2.02)) @ Matrix.Rotation(math.pi * 0.5, 4, "X")
    c.lathe_xf("PS_Cantera", ros_xf, [(0.26, 0.0), (0.28, 0.05), (0.22, 0.09), (0.09, 0.10), (0.0, 0.06)], segs=12, col=col_rosette, cap_top=True)
    c.lathe_xf("PS_Iron", ros_xf, [(0.04, 0.04), (0.032, 0.24)], segs=8, cap_top=True)

    # 6. Blue-and-white colonial ceramic street plaque at corner spandrel!
    c.quad_xf(
        "PS_SignsAtlas", corner_xf,
        [(0.20, -0.025, 3.60), (0.76, -0.025, 3.60), (0.76, -0.025, 3.92), (0.20, -0.025, 3.92)],
        uv_rect=UV_PLAQUE_STREET, exp_normal_local=(0, -1, 0),
    )

    # 7. Maroon UNESCO Patrimonio Mundial totem plaque standing beside fountain east edge!
    totem_xf = sf.frame_matrix(sf.st2bl(s1 + 0.48, 3.60, sf.sw_z(s1 + 0.48) - 0.05), -sf.V)
    c.bar_xf("PS_Iron", totem_xf @ Matrix.Translation((0.0, 0.0, 0.78)), (0.48, 0.06, 1.56))
    c.quad_xf(
        "PS_SignsAtlas", totem_xf,
        [(-0.22, 0.036, 0.16), (0.22, 0.036, 0.16), (0.22, 0.036, 1.48), (-0.22, 0.036, 1.48)],
        uv_rect=UV_PLAQUE_UNESCO, exp_normal_local=(0, 1, 0), upright_text=True,
    )


# ---------------------------------------------------------------- botanical builders (showstopper!)

def add_twisted_bougainvillea(
    c: Collector,
    sf: StreetFrame,
    s_anchor: float,
    t_wall: float,
    h_bot: float,
    h_top: float,
    spread_s: float,
    seed: int,
    fuchsia_ratio: float = 0.72,
    has_trunks: bool = True,
    with_ivy_above: bool = False,
    big_cascade: bool = False,
) -> None:
    """Lush cascading bougainvillea with gnarly braided woody trunks pinned to pink wall + curved alpha cards."""
    rng = random.Random(seed)
    z_sw = sf.sw_z(s_anchor)
    out_n = -sf.V  # southward into street from north wall
    right = sf.U

    # 1. Small stone-rimmed alcorque planter box tucked right against the wall on sidewalk
    if has_trunks:
        al_xf = sf.frame_matrix(sf.st2bl(s_anchor, t_wall - 0.16, z_sw), out_n)
        c.box_xf("PS_Cantera", al_xf @ Matrix.Translation((0.0, 0.0, 0.04)), (0.86, 0.34, 0.24), uv_scale=0.6, col=hex_lin("#a98574"), omit_bottom=True)

        # 4-5 thick gnarled twisted woody trunks visibly spiraling/braiding upward (photo 3!)
        n_stems = 5 if big_cascade else 3
        for k in range(n_stems):
            s_base = (k - (n_stems - 1) * 0.5) * 0.09 + rng.uniform(-0.04, 0.04)
            braid_amp = rng.uniform(0.32, 0.56) if big_cascade else rng.uniform(0.16, 0.28)
            dir_sgn = 1.0 if (k % 2 == 0) else -1.0
            phase = k * 1.35 + rng.uniform(-0.3, 0.3)
            # Tight helical twist in lower 0..2.8 m, then fanning across upper pink wall!
            pts = [
                sf.st2bl(s_anchor + s_base, t_wall - rng.uniform(0.10, 0.22), z_sw - 0.16),
                sf.st2bl(s_anchor + dir_sgn * braid_amp * 0.65 * math.sin(phase + 0.8), t_wall - rng.uniform(0.08, 0.30), z_sw + 1.05),
                sf.st2bl(s_anchor - dir_sgn * braid_amp * 0.82 * math.cos(phase + 1.4), t_wall - rng.uniform(0.12, 0.34), z_sw + 2.35),
                sf.st2bl(s_anchor + dir_sgn * braid_amp * 0.95 * math.sin(phase + 2.5), t_wall - rng.uniform(0.10, 0.32), z_sw + h_top * 0.56),
                sf.st2bl(s_anchor + rng.uniform(-spread_s * 0.52, spread_s * 0.52), t_wall - rng.uniform(0.14, 0.38), z_sw + h_top * rng.uniform(0.74, 0.92)),
            ]
            r0 = rng.uniform(0.068, 0.098) if big_cascade else rng.uniform(0.046, 0.068)
            c.tube("PS_BarkWood", pts, [r0, r0 * 0.84, r0 * 0.70, r0 * 0.52, 0.024], segs_len=12, segs_rad=6, v_scale=0.8)

            # Secondary spreading climbing arm reaching along upper cornice!
            if big_cascade and k < 2:
                dir_s = -1.0 if k == 0 else 1.0
                arm_pts = [
                    pts[2],
                    sf.st2bl(s_anchor + dir_s * spread_s * 0.38, t_wall - 0.34, z_sw + h_top * 0.76),
                    sf.st2bl(s_anchor + dir_s * spread_s * 0.72, t_wall - 0.46, z_sw + h_top * 0.92),
                ]
                c.tube("PS_BarkWood", arm_pts, [0.040, 0.028, 0.016], segs_len=7, segs_rad=5, v_scale=0.9)

    # 2. Trailing dark-green ivy curtain hanging down from cornice framing the blossoms!
    if with_ivy_above:
        n_ivy = 4 if big_cascade else 2
        for i in range(n_ivy):
            is_pos = s_anchor + (i - (n_ivy - 1) * 0.5) * (spread_s * 0.42) + rng.uniform(-0.3, 0.3)
            top_p = sf.st2bl(is_pos, t_wall - 0.24 - rng.uniform(0.0, 0.16), h_top + rng.uniform(-0.1, 0.25))
            c.ivy_curtain_card(
                "PS_IvyCurtain", top_p, right, out_n,
                width=rng.uniform(2.0, 2.7),
                drop=rng.uniform(2.5, 4.1),
                billow=rng.uniform(0.18, 0.36),
            )

    # 3. Layered curved/cupped alpha cards cascading from upper wall/cornice!
    n_cards = 38 if big_cascade else 14
    for i in range(n_cards):
        vt = (i / max(1, n_cards - 1)) ** 0.78  # lush full cascade mid-wall & high cornice!
        z_c = h_bot + (h_top - h_bot) * vt + rng.uniform(-0.42, 0.42)
        z_c = max(h_bot, min(h_top + 0.55, z_c))
        s_span = spread_s * (0.58 + 0.58 * vt)
        ds = rng.uniform(-s_span * 0.55, s_span * 0.55)
        t_out = 0.24 + (0.98 * (vt ** 1.05) if z_c > 2.8 else 0.36 * vt) + rng.uniform(0.0, 0.40)
        pos = sf.st2bl(s_anchor + ds, t_wall - t_out, z_c)
        w = rng.uniform(1.55, 2.45) if big_cascade else rng.uniform(1.15, 1.80)
        h = w * rng.uniform(0.92, 1.25)

        # Face roughly outward toward street + upward tilt & roll variation so silhouette looks 3D from ALL angles!
        base_fwd = (out_n * 0.85 + Vector((0, 0, 0.22 + 0.28 * vt)) + right * rng.uniform(-0.45, 0.45)).normalized()
        q = Vector((0, 0, 1)).rotation_difference(base_fwd)
        roll = Quaternion(base_fwd, rng.uniform(0, math.tau))
        # Alternate perpendicular cross-cards for rich thickness when driving underneath!
        if i % 3 == 0:
            side_turn = Quaternion(Vector((0, 0, 1)), rng.uniform(0.75, 1.25) * rng.choice((-1, 1)))
            q_fin = side_turn @ roll @ q
        else:
            q_fin = roll @ q

        mat_key = "PS_BougFuchsia" if rng.random() < fuchsia_ratio else "PS_BougPurple"
        c.cupped_card(mat_key, pos, w, h, q_fin, cup=rng.uniform(0.22, 0.38))


def add_pruned_laurel_tree(
    c: Collector,
    sf: StreetFrame,
    s: float,
    t: float,
    height_m: float,
    seed: int,
    flowering_blend: bool = False,
) -> None:
    """Compact colonial pruned sidewalk tree with forked bark trunk + layered cupped leaf cards."""
    rng = random.Random(seed)
    z_sw = sf.sw_z(s)
    base = sf.st2bl(s, t, z_sw - 0.16)
    top_trunk = sf.st2bl(s + rng.uniform(-0.08, 0.08), t + rng.uniform(-0.06, 0.08), z_sw + height_m * 0.48)
    c.tube("PS_BarkWood", [base, base.lerp(top_trunk, 0.5) + Vector((0.05, -0.04, 0.0)), top_trunk], [0.095, 0.078, 0.062], segs_len=6, segs_rad=6, v_scale=1.1)

    crown_c = sf.st2bl(s, t, z_sw + height_m * 0.72)
    rx = height_m * 0.30
    rz = height_m * 0.28
    # 3 short inner branch forks
    for k in range(3):
        a = k * (math.tau / 3.0) + rng.uniform(-0.3, 0.3)
        bt = crown_c + Vector((math.cos(a) * rx * 0.45, math.sin(a) * rx * 0.45, rng.uniform(-0.1, 0.22)))
        c.tube("PS_BarkWood", [top_trunk, bt], [0.048, 0.022], segs_len=4, segs_rad=5, v_scale=1.0)

    n_cards = 20
    col_leaf_lo = hex_lin("#8eb068")
    col_leaf_hi = hex_lin("#c2dc88")
    for k in range(n_cards):
        phi = math.acos(1.0 - 2.0 * ((k + 0.5) / n_cards))
        th = math.tau * k * 0.618034 + rng.uniform(-0.22, 0.22)
        d = Vector((math.sin(phi) * math.cos(th), math.sin(phi) * math.sin(th), math.cos(phi)))
        pos = crown_c + Vector((d.x * rx * 0.78, d.y * rx * 0.78, d.z * rz * 0.72))
        q_base = Vector((0, 0, 1)).rotation_difference((d + Vector((0, 0, 0.35))).normalized())
        q_rot = Quaternion((d + Vector((0, 0, 0.35))).normalized(), rng.uniform(0, math.tau))
        sz = rng.uniform(0.95, 1.38)
        bright = 0.5 + 0.5 * d.z
        vcol = tuple(col_leaf_lo[i] * (1.0 - bright) + col_leaf_hi[i] * bright for i in range(4))
        c.cupped_card("PS_TreeLeaf", pos, sz, sz * rng.uniform(0.9, 1.1), q_rot @ q_base, cup=0.28, col=vcol)

    if flowering_blend:
        for k in range(6):
            ang = math.tau * (k / 6.0) + rng.uniform(-0.2, 0.2)
            pos = crown_c + Vector((math.cos(ang) * rx * 0.72, math.sin(ang) * rx * 0.72, rng.uniform(-0.2, 0.45)))
            q_base = Vector((0, 0, 1)).rotation_difference(Vector((math.cos(ang), math.sin(ang), 0.5)).normalized())
            c.cupped_card("PS_BougFuchsia", pos, 0.90, 0.95, q_base, cup=0.26)


def add_columnar_cypress(c: Collector, sf: StreetFrame, s: float, t: float, height_m: float, seed: int) -> None:
    """Tall slender Mediterranean cypress (7.6 m) built from lush tiered upright leaf cards (NO cone!)."""
    rng = random.Random(seed)
    z_sw = sf.sw_z(s)
    c.tube(
        "PS_BarkWood",
        [sf.st2bl(s, t, z_sw - 0.18), sf.st2bl(s, t, z_sw + height_m * 0.52), sf.st2bl(s, t, z_sw + height_m * 0.88)],
        [0.10, 0.065, 0.02], segs_len=7, segs_rad=6, v_scale=0.9,
    )
    n_cards = 44
    c_dark = hex_lin("#6c9058")
    c_lit = hex_lin("#94ba72")
    for k in range(n_cards):
        vt = k / max(1, n_cards - 1)  # 0 bottom (0.65 m) -> 1 apex (7.6 m)
        zc = z_sw + 0.72 + vt * (height_m - 0.90)
        # Lush slender flame silhouette matching photo 2!
        rad = 0.56 * math.sin(max(0.12, vt) * math.pi * 0.90) * (1.0 - 0.30 * vt) + 0.10
        ang = k * 2.39996 + rng.uniform(-0.22, 0.22)
        dir_xy = Vector((math.cos(ang), math.sin(ang), 0.0))
        pos = sf.st2bl(s, t, zc) + dir_xy * (rad * 0.48)
        fwd = (dir_xy + Vector((0, 0, 0.22 + 0.30 * vt))).normalized()
        q = Vector((0, 0, 1)).rotation_difference(fwd)
        roll = Quaternion(fwd, rng.uniform(-0.28, 0.28))
        w = (1.18 - 0.58 * vt) * rng.uniform(0.92, 1.14)
        h = w * 1.48
        vcol = tuple(c_dark[i] * (1.0 - vt * 0.65) + c_lit[i] * (vt * 0.65) for i in range(4))
        c.cupped_card("PS_TreeLeaf", pos, w, h, roll @ q, cup=0.28, col=vcol)


# ---------------------------------------------------------------- colonial street furniture

def add_bollard(c: Collector, sf: StreetFrame, s: float, t: float) -> None:
    z_sw = sf.sw_z(s)
    xf = Matrix.Translation(sf.st2bl(s, t, z_sw))
    prof = [
        (0.115, -0.18), (0.115, 0.03), (0.105, 0.14), (0.072, 0.22),
        (0.068, 0.52), (0.082, 0.56), (0.064, 0.60), (0.062, 0.72),
        (0.086, 0.76), (0.072, 0.80), (0.045, 0.84), (0.0, 0.86),
    ]
    c.lathe_xf("PS_Iron", xf, prof, segs=8, uv_scale=1.0, smooth=True, cap_top=False)


def add_trash_can(c: Collector, sf: StreetFrame, s: float, t: float, out_dir: Vector) -> None:
    z_sw = sf.sw_z(s)
    xf = sf.frame_matrix(sf.st2bl(s, t, z_sw), out_dir)
    for sx in (-0.21, 0.21):
        c.bar_xf("PS_Iron", xf @ Matrix.Translation((sx, 0.0, 0.36)), (0.045, 0.045, 0.88))
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.0, 0.58)), (0.38, 0.30, 0.52))
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.0, 0.90)), (0.42, 0.34, 0.16))
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.0, 1.00)), (0.32, 0.28, 0.08))


def add_wall_lantern(c: Collector, sf: StreetFrame, s: float, t: float, out_dir: Vector, z_rel: float) -> None:
    """Colonial wrought-iron bracket lantern with glowing amber LampGlassEmissive prism."""
    xf = sf.frame_matrix(sf.st2bl(s, t, sf.terrain_rel(s) + z_rel), out_dir)
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.02, 0.0)), (0.12, 0.04, 0.38))
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.26, 0.08)), (0.035, 0.48, 0.035))
    c.bar_xf("PS_Iron", xf @ Matrix.Translation((0.0, 0.16, -0.05)) @ Matrix.Rotation(math.radians(38), 4, "X"), (0.025, 0.30, 0.025))
    # Lantern cap + glass body + finial
    lc = xf @ Matrix.Translation((0.0, 0.46, -0.10))
    c.lathe_xf("PS_Iron", lc, [(0.02, 0.26), (0.06, 0.20), (0.16, 0.12), (0.12, 0.08)], segs=6, smooth=False)
    c.lathe_xf("PS_LampGlassEmissive", lc, [(0.095, -0.16), (0.125, 0.08)], segs=6, smooth=False)
    c.lathe_xf("PS_Iron", lc, [(0.11, -0.18), (0.05, -0.24), (0.0, -0.32)], segs=6, smooth=False)


# ---------------------------------------------------------------- main builder

def build_corridor() -> tuple[list[bpy.types.Object], dict]:
    reset_scene()
    survey = json.loads(SURVEY_PATH.read_text(encoding="utf-8"))
    ps = survey["pinoSuarezBlock"]
    sf = StreetFrame(survey)

    # 13 clean materials (9 closed solids doubleSided=false, 4 MASK+DoubleSide foliage matching FOLIAGE_MAT_RE!)
    mats = {
        "PS_StuccoWalls": make_pbr_mat("PSStuccoMat", diff="ps_stucco_256.jpg", nor="ps_stucco_nor_256.jpg", roughness=0.88, nor_strength=0.42, use_vcol=True),
        "PS_Cantera": make_pbr_mat("PSCanteraMat", diff="ps_cantera_512.jpg", nor="ps_cantera_nor_256.jpg", roughness=0.82, nor_strength=0.72, use_vcol=True),
        "PS_WoodDoors": make_pbr_mat("PSWoodDoorMat", diff="ps_wood_doors_256.jpg", roughness=0.72, repeat=False),
        "PS_SignsAtlas": make_pbr_mat("PSSignsAtlasMat", diff="ps_signs_512x256.jpg", roughness=0.58, repeat=False),
        "PS_WindowGlass": make_pbr_mat("PSWindowGlassMat", color=(0.04, 0.06, 0.10), roughness=0.18, metallic=0.18, specular_ior=0.68),
        "PS_Iron": make_pbr_mat("PSIronMat", color=(0.032, 0.035, 0.038), roughness=0.38, metallic=0.82),
        "PS_Water": make_pbr_mat("PSWaterMat", color=(0.10, 0.24, 0.26), roughness=0.08, metallic=0.12, specular_ior=0.85),
        "PS_LampGlassEmissive": make_pbr_mat("LampGlassEmissive", color=(1.0, 0.80, 0.48), roughness=0.25, emissive=(1.0, 0.72, 0.30), emissive_strength=1.2),
        "PS_BarkWood": make_pbr_mat("PSBarkWoodMat", diff="ps_bark_256.jpg", nor="ps_bark_nor_256.jpg", roughness=0.90, nor_strength=0.85),
        "PS_BougFuchsia": make_leaf_mat("BougainvilleaFuchsiaLeafMat", "ps_boug_fuchsia_384.png", roughness=0.68),
        "PS_BougPurple": make_leaf_mat("BougainvilleaPurpleLeafMat", "ps_boug_purple_384.png", roughness=0.68),
        "PS_TreeLeaf": make_leaf_mat("TreeLeafMat", "ps_tree_leaf_384.png", roughness=0.72, use_vcol=True),
        "PS_IvyCurtain": make_leaf_mat("IvyLeafMat", "ps_ivy_curtain_256x384.png", roughness=0.72),
    }

    c = Collector(vcol_keys={"PS_StuccoWalls", "PS_Cantera", "PS_TreeLeaf"})
    replaced_buildings_audit = []

    # -------------------- 1. ALL 9 NORTH + 4 SOUTH COLONIAL BUILDINGS --------------------
    for side_key in ("northBuildings", "southBuildings"):
        for b in ps[side_key]:
            idx = b["idx"]
            h = b["height"]
            # Match sunny sunlit Querétaro facades (photo 1 & 2): warm terracotta-orange & light plinths!
            wall_hex = "#f2a46c" if idx == 936 else ("#f0b376" if idx == 932 else b["colorHex"])
            trim_hex = "#ba5244" if idx == 936 else b["trimHex"]
            plinth_hex = "#e6945d" if idx == 936 else ("#cdb49c" if idx == 910 else b["plinthHex"])
            wall_col = hex_lin(wall_hex)
            # Lift dark Esri shadow-biased roofHex to warm sunlit azotea tones matching neighboring centro_poniente roofs!
            rh_raw = b["roofHex"].lstrip("#")
            rr = int(rh_raw[0:2], 16) / 255.0
            rg = int(rh_raw[2:4], 16) / 255.0
            rb = int(rh_raw[4:6], 16) / 255.0
            # Blend 35% hue cue + 65% sunlit Querétaro terracotta-sand azotea (#b59f87) so roofs NEVER look near-black!
            sun_r = min(1.0, rr * 0.42 + 0.72 * 0.58)
            sun_g = min(1.0, rg * 0.42 + 0.63 * 0.58)
            sun_b = min(1.0, rb * 0.42 + 0.52 * 0.58)
            roof_col = (srgb_ch_to_lin(sun_r), srgb_ch_to_lin(sun_g), srgb_ch_to_lin(sun_b), 1.0)
            plinth_col = hex_lin(plinth_hex)
            trim_col = hex_lin(trim_hex)

            raw_poly = get_cp921_clipped_world(survey) if idx == 921 else b["polyWorld"]
            holes_w = b.get("holesWorld") or []
            outer_xy = [sf.w2bl_xy(p) for p in raw_poly]
            holes_xy = [[sf.w2bl_xy(p) for p in hl] for hl in holes_w]

            if idx == 910:
                # Special split: ground floor [SKIRT_Z..4.35] carved around Fuente de Santo Domingo (s=5.25..9.15, t=4.00..7.90)!
                poly_st = [sf.w2st(p) for p in raw_poly]
                cut_st = clip_rect_sw_corner(poly_st, 9.15, 7.90)
                cut_xy = [(sf.st2bl(s, t, 0.0).x, sf.st2bl(s, t, 0.0).y) for s, t in cut_st]
                c.build_polygon_building("PS_StuccoWalls", cut_xy, [], SKIRT_Z, 4.35, wall_col, roof_col, plinth_col=plinth_col, skip_top=True)
                # Upper story [4.35..7.60] covers full cp[910] footprint cleanly!
                c.build_polygon_building("PS_StuccoWalls", outer_xy, [], 4.35, h, wall_col, roof_col, skip_plinth=True, parapet_h=0.45)

                # Sub-bay visual colonial facade differentiation along long cp[910] south front (photo 1 & Commons!)
                # Bay B: blush pale rose (#dfbec0) s=15.0..28.8; Bay C: warm pale pink-white (#e8d6d4) s=28.8..36.52
                for bs0, bs1, bh_col, bc_trim, bay_h in (
                    (15.0, 28.8, "#e0c0c4", "#a85c5c", h),
                    (28.8, 36.48, "#e8d7d6", "#b87a70", h - 0.15),
                ):
                    bxf = sf.frame_matrix(sf.st2bl(0.5 * (bs0 + bs1), 3.76, 0.5 * bay_h), -sf.V)
                    c.box_xf("PS_StuccoWalls", bxf, (bs1 - bs0, 0.06, bay_h - 0.2), uv_scale=0.25, col=hex_lin(bh_col), omit_bottom=True, omit_top=True)
                    add_cornice_band(c, sf, bs0, bs1, 3.76, -sf.V, bay_h, hex_lin(bc_trim), proj=0.24)
                # Cream bay cornice wrapping BOTH South (s=5.25..15.0) & West (Melchor Ocampo)!
                add_cornice_band(c, sf, 5.25, 15.0, 3.78, -sf.V, h, hex_lin("#d2a486"), proj=0.26)
                w_xf = sf.frame_matrix(sf.st2bl(5.46, 9.13, h), -sf.U)
                c.box_xf("PS_StuccoWalls", w_xf @ Matrix.Translation((0.0, 0.14, -0.34)), (10.3, 0.20, 0.22), col=hex_lin("#c8987c"))
                c.box_xf("PS_StuccoWalls", w_xf @ Matrix.Translation((0.0, 0.22, -0.12)), (10.4, 0.30, 0.18), col=hex_lin("#ba886e"))
                c.box_xf("PS_StuccoWalls", w_xf @ Matrix.Translation((0.0, 0.28, 0.04)), (10.5, 0.38, 0.12), col=hex_lin("#a87860"))
            else:
                c.build_polygon_building("PS_StuccoWalls", outer_xy, holes_xy, SKIRT_Z, h, wall_col, roof_col, plinth_col=plinth_col, parapet_h=0.42)
                # Stepped cornice along Pino Suárez street face
                s0, s1 = b["sRange"]
                if side_key == "northBuildings":
                    add_cornice_band(c, sf, s0 + 0.05, s1 - 0.05, 3.78, -sf.V, h, trim_col, proj=0.22)
                else:
                    # Clip cp[921] cornice at Santo Domingo edge (~s=62.5)
                    s1_c = min(s1 - 0.05, 62.2) if idx == 921 else (s1 - 0.05)
                    add_cornice_band(c, sf, s0 + 0.05, s1_c, -3.78, sf.V, h, trim_col, proj=0.22)

            replaced_buildings_audit.append({
                "source": b["source"],
                "idx": idx,
                "label": b["label"],
                "worldXZ": [[round(p[0], 3), round(p[1], 3)] for p in raw_poly],
                "holesWorldXZ": [[[round(p[0], 3), round(p[1], 3)] for p in hl] for hl in holes_w],
                "height": h,
                "clippedAgainstSantoDomingo": idx == 921,
            })

    # -------------------- 2. FUENTE DE SANTO DOMINGO (hero corner!) --------------------
    build_fountain_corner(c, sf)

    # -------------------- 3. ARCHITECTURAL OPENINGS (DOORS, WINDOWS, BALCONIES, PLAQUES) --------------------
    z_m0 = sf.sw_z(5.5)
    soft_rose = hex_lin("#f2dfd6")
    mid_rose = hex_lin("#e2cac0")
    cp910_poly = [b for b in ps["northBuildings"] if b["idx"] == 910][0]["polyWorld"]
    cp936_poly = [b for b in ps["southBuildings"] if b["idx"] == 936][0]["polyWorld"]
    # cp[910] West face (Melchor Ocampo: v2 -> v1): exact projection onto real skewed wall edge!
    s910_d, t910_d, n910_w = sf.project_on_edge(cp910_poly, 2, 1, 10.6)
    add_door(c, sf, s910_d, t910_d, n910_w, z_m0, w=1.28, h=2.55, frame_col=soft_rose, frame_mat="PS_Cantera", door_uv=UV_DOOR_BLUE, frame_w=0.22)
    add_window_balcony(c, sf, s910_d, t910_d, n910_w, z_m0 + 3.85, w=1.24, h=2.35, frame_col=soft_rose, frame_mat="PS_Cantera", has_balcony=True)

    # cp[910] South face (Pino Suárez): upper balcony over fountain + blush bay doors/balconies!
    add_window_balcony(c, sf, 7.25, 3.82, -sf.V, sf.sw_z(7.25) + 4.35, w=1.18, h=2.25, frame_col=soft_rose, frame_mat="PS_Cantera", has_balcony=True)
    add_window_balcony(c, sf, 12.2, 3.80, -sf.V, sf.sw_z(12.2) + 4.35, w=1.18, h=2.25, frame_col=soft_rose, frame_mat="PS_Cantera", has_balcony=True)
    add_door(c, sf, 12.2, 3.80, -sf.V, sf.sw_z(12.2), w=1.25, h=2.65, frame_col=soft_rose, frame_mat="PS_Cantera")
    # Blush bay B
    add_window_balcony(c, sf, 18.8, 3.74, -sf.V, sf.sw_z(18.8) + 4.15, w=1.18, h=2.25, frame_col=mid_rose, frame_mat="PS_Cantera", has_balcony=True)
    add_door(c, sf, 18.8, 3.74, -sf.V, sf.sw_z(18.8), w=1.32, h=2.70, frame_col=mid_rose, frame_mat="PS_Cantera")
    add_window_balcony(c, sf, 24.4, 3.74, -sf.V, sf.sw_z(24.4) + 4.15, w=1.18, h=2.25, frame_col=mid_rose, frame_mat="PS_Cantera", has_balcony=True)
    add_door(c, sf, 24.4, 3.74, -sf.V, sf.sw_z(24.4), w=1.30, h=2.65, frame_col=mid_rose, frame_mat="PS_Cantera")
    add_window_balcony(c, sf, 32.8, 3.74, -sf.V, sf.sw_z(32.8) + 4.05, w=1.18, h=2.20, frame_col=mid_rose, frame_mat="PS_Cantera", has_balcony=True)

    # cp[905] rosa viejo (36.55..49.73): hero wall behind cascading bougainvillea!
    add_door(c, sf, 40.6, 3.78, -sf.V, sf.sw_z(40.6), w=1.42, h=2.75, frame_col=soft_rose, frame_mat="PS_Cantera")
    add_window_balcony(c, sf, 40.6, 3.78, -sf.V, sf.sw_z(40.6) + 4.05, w=1.22, h=2.25, frame_col=soft_rose, frame_mat="PS_Cantera", has_balcony=True)
    add_window_balcony(c, sf, 46.2, 3.78, -sf.V, sf.sw_z(46.2) + 4.05, w=1.22, h=2.25, frame_col=soft_rose, frame_mat="PS_Cantera", has_balcony=True)
    add_door(c, sf, 46.2, 3.78, -sf.V, sf.sw_z(46.2), w=1.34, h=2.68, frame_col=soft_rose, frame_mat="PS_Cantera")
    # Small circular stone oculus on pink wall next to bougainvillea (photo 3!)
    oc_xf = sf.frame_matrix(sf.st2bl(38.1, 3.76, sf.sw_z(38.1) + 2.35), -sf.V) @ Matrix.Rotation(-math.pi * 0.5, 4, "X")
    c.lathe_xf("PS_Cantera", oc_xf, [(0.26, 0.0), (0.26, 0.08), (0.18, 0.09)], segs=12, col=mid_rose)

    # Rest of north colonial houses cp[897..885]
    north_openings = [
        (53.0, 6.8, True, "#a87966", 1),
        (59.6, 6.4, False, "#9c624d", 1),
        (66.1, 6.8, True, "#8e5f50", 1),
        (72.5, 6.2, False, "#8f715d", 1),
        (78.4, 6.5, True, "#a34e3d", 1),
        (84.0, 6.0, False, "#8d6b5e", 1),
        (89.2, 6.2, False, "#a56952", 1),
    ]
    for sc, bh, balc, th, _ in north_openings:
        zw = sf.sw_z(sc)
        tc = hex_lin(th)
        add_door(c, sf, sc - 1.2, 3.78, -sf.V, zw, w=1.22, h=2.55, frame_col=tc)
        add_window_balcony(c, sf, sc + 1.3, 3.78, -sf.V, zw + 1.15, w=1.08, h=1.78, frame_col=tc, has_grille=True)
        if balc and bh >= 6.4:
            add_window_balcony(c, sf, sc - 0.1, 3.78, -sf.V, zw + 3.72, w=1.12, h=2.05, frame_col=tc, has_balcony=True)

    # cp[936] ORANGE TERRACOTTA CORNER (photo 1 & 2!) — Melchor Ocampo west face (v5 -> v0) EXACT projection!
    or_trim = hex_lin("#b84b3e")
    sd_w, td_w, n936_w = sf.project_on_edge(cp936_poly, 5, 0, -6.85)
    sw_w, tw_w, _ = sf.project_on_edge(cp936_poly, 5, 0, -11.4)
    zw_o = sf.sw_z(sd_w)
    add_door(c, sf, sd_w, td_w, n936_w, zw_o, w=1.75, h=2.55, frame_col=or_trim, frame_w=0.26, frame_d=0.14)
    # Place FONDA sign right on door panel (+0.06 m proud of wall along true outward normal!)
    sign_p = sf.st2bl(sd_w, td_w, zw_o + 1.55) + n936_w * 0.062
    sign_xf = sf.frame_matrix(sign_p, n936_w)
    c.quad_xf("PS_SignsAtlas", sign_xf @ Matrix.Translation((0.45, 0.0, 0.0)), [(-0.24, 0.0, -0.26), (0.24, 0.0, -0.26), (0.24, 0.0, 0.26), (-0.24, 0.0, 0.26)], uv_rect=UV_SIGN_FONDA, exp_normal_local=(0, 1, 0), upright_text=True)
    add_window_balcony(c, sf, sw_w, tw_w, n936_w, zw_o + 1.05, w=1.18, h=2.05, frame_col=or_trim, has_grille=True)
    add_window_balcony(c, sf, sw_w, tw_w, n936_w, zw_o + 3.78, w=1.18, h=2.15, frame_col=or_trim, has_balcony=True)

    # North face (Pino Suárez) of cp[936]: address plaque No. 59 + shop door + 2nd floor balcony!
    pl_xf = sf.frame_matrix(sf.st2bl(5.4, -3.76, sf.sw_z(5.4) + 3.05), sf.V)
    c.quad_xf("PS_SignsAtlas", pl_xf, [(-0.24, 0.02, -0.24), (0.24, 0.02, -0.24), (0.24, 0.02, 0.24), (-0.24, 0.02, 0.24)], uv_rect=UV_PLAQUE_ADDR59, exp_normal_local=(0, 1, 0), upright_text=True)
    add_door(c, sf, 7.6, -3.78, sf.V, sf.sw_z(7.6), w=1.34, h=2.62, frame_col=or_trim, frame_w=0.25)
    add_window_balcony(c, sf, 7.6, -3.78, sf.V, sf.sw_z(7.6) + 3.85, w=1.18, h=2.18, frame_col=or_trim, has_balcony=True)
    add_door(c, sf, 16.5, -3.78, sf.V, sf.sw_z(16.5), w=1.32, h=2.55, frame_col=or_trim)
    add_door(c, sf, 24.8, -3.78, sf.V, sf.sw_z(24.8), w=1.28, h=2.52, frame_col=or_trim)

    # cp[932] ochre-orange wall beside cypress (29.6..38.3)
    add_door(c, sf, 33.8, -3.78, sf.V, sf.sw_z(33.8), w=1.25, h=2.48, frame_col=hex_lin("#a64538"))

    # cp[929] sage-olive green house w/ 3 oxide-red frames (photo 2!) (38.25..49.37)
    sg_trim = hex_lin("#a24339")
    for sc in (40.4, 43.8, 47.0):
        add_window_balcony(c, sf, sc, -3.78, sf.V, sf.sw_z(sc) + 1.15, w=1.08, h=1.82, frame_col=sg_trim, has_grille=True)
        add_window_balcony(c, sf, sc, -3.78, sf.V, sf.sw_z(sc) + 3.55, w=1.08, h=1.82, frame_col=sg_trim, has_grille=True)

    # cp[921] low cream/ochre house before Santo Domingo (46.65..62.0)
    c921_trim = hex_lin("#9e493c")
    add_door(c, sf, 52.0, -3.78, sf.V, sf.sw_z(52.0), w=1.22, h=2.45, frame_col=c921_trim)
    add_window_balcony(c, sf, 56.8, -3.78, sf.V, sf.sw_z(56.8) + 1.15, w=1.08, h=1.78, frame_col=c921_trim, has_grille=True)

    # -------------------- 4. CASCADING BOUGAINVILLEA + IVY CURTAIN (SHOWSTOPPER!) --------------------
    for b_idx, anch in enumerate(ps["bougainvilleaAnchorsWorld"]):
        sa, ta = sf.w2st(anch["posWorld"])
        bid = anch["id"]
        if bid == "boug_fountain_adj":
            add_twisted_bougainvillea(c, sf, sa, 3.78, h_bot=1.55, h_top=3.95, spread_s=2.6, seed=101, fuchsia_ratio=0.78, has_trunks=True, with_ivy_above=False, big_cascade=False)
        elif bid == "boug_main_west":
            add_twisted_bougainvillea(c, sf, sa, 3.78, h_bot=2.25, h_top=7.65, spread_s=6.8, seed=203, fuchsia_ratio=0.88, has_trunks=True, with_ivy_above=True, big_cascade=True)
            # Mid-wall spillover bridging Bay B -> Bay C cleanly
            add_twisted_bougainvillea(c, sf, 31.2, 3.78, h_bot=3.40, h_top=6.60, spread_s=3.4, seed=277, fuchsia_ratio=0.85, has_trunks=False, with_ivy_above=False, big_cascade=False)
        elif bid == "boug_main_center":
            add_twisted_bougainvillea(c, sf, sa, 3.78, h_bot=2.20, h_top=7.85, spread_s=7.2, seed=307, fuchsia_ratio=0.45, has_trunks=True, with_ivy_above=True, big_cascade=True)
        elif bid == "boug_main_east":
            add_twisted_bougainvillea(c, sf, sa, 3.78, h_bot=2.35, h_top=7.35, spread_s=6.4, seed=409, fuchsia_ratio=0.82, has_trunks=True, with_ivy_above=False, big_cascade=True)
        elif bid == "boug_secondary":
            add_twisted_bougainvillea(c, sf, sa, 3.78, h_bot=2.55, h_top=6.60, spread_s=4.2, seed=503, fuchsia_ratio=0.84, has_trunks=False, with_ivy_above=False, big_cascade=False)

    # -------------------- 5. PRUNED TREES, COLUMNAR CYPRESS & URBAN PROPS --------------------
    for ti, tr in enumerate(ps["streetPropsSpec"]["streetTrees"]):
        st_s, st_t = sf.w2st(tr["posWorld"])
        sp = tr["species"]
        # Tuck trunks neatly at t = -3.48 m so carriageway stays free while hugging sidewalk
        t_use = min(st_t, -3.48)
        if sp == "columnar_cypress":
            add_columnar_cypress(c, sf, st_s, -3.50, tr["heightM"], seed=601 + ti)
        else:
            add_pruned_laurel_tree(c, sf, st_s, t_use, tr["heightM"], seed=701 + ti, flowering_blend=(sp == "small_flowering_shrub_tree"))

    # Black cast-iron colonial bollards (skip atrium_corner_vg — belongs to Santo Domingo!)
    for bg in ps["streetPropsSpec"]["bollards"]:
        if bg["zone"] == "atrium_corner_vg":
            continue
        pts = [bg["posWorld"]] if "posWorld" in bg else bg["positionsWorld"]
        for pt in pts:
            bs, bt = sf.w2st(pt)
            add_bollard(c, sf, bs, bt)

    # Dark bronze colonial trash bin beside orange house
    ts, tt = sf.w2st(ps["streetPropsSpec"]["trashCan"]["posWorld"])
    add_trash_can(c, sf, ts, tt, sf.V)

    # Colonial wall lanterns along the whole block (skip church walls belonging to Santo Domingo!)
    sl910, tl910, nl910 = sf.project_on_edge(cp910_poly, 2, 1, 12.1)
    lantern_defs = [
        (sl910, tl910, nl910, 3.55),   # West fountain house (Melchor Ocampo exact wall!)
        (13.8, 3.78, -sf.V, 4.10),     # North fountain adjacent
        (37.6, 3.78, -sf.V, 4.10),     # Pink bougainvillea house
        (64.5, 3.78, -sf.V, 4.00),     # Mid-block north
        (29.0, -3.76, sf.V, 4.20),     # Orange house east (near cypress, photo 2!)
        (45.0, -3.76, sf.V, 4.20),     # Sage house
    ]
    for ls, lt, ldir, lz in lantern_defs:
        add_wall_lantern(c, sf, ls, lt, ldir, lz)

    objs = c.build_objects(mats)
    return objs, {"replacedBuildings": replaced_buildings_audit, "streetFrame": sf, "survey": survey}


# ---------------------------------------------------------------- export & render

def export_glb_and_footprint(objs: list[bpy.types.Object], meta: dict) -> dict:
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
            "doubleSided": not o.data.materials[0].use_backface_culling,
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
        export_image_quality=78,
    )

    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    xs = [p.x for p in pts]
    ys_gltf = [p.z for p in pts]
    zs_gltf = [-p.y for p in pts]

    survey = meta["survey"]
    ps = survey["pinoSuarezBlock"]
    size_b = OUT_GLB.stat().st_size
    n_tex = len(list(bpy.data.images))

    stats = {
        "heroId": "pino_suarez_corridor",
        "glbPath": "public/models/pino_suarez_corridor.glb",
        "origin": {"x": ps["origin"][0], "z": ps["origin"][1]},
        "baseY": ps["baseY"],
        "rotationY": 0.0,
        "streetRotationY": ps["rotationY"],
        "recommendedCwHalfWidth": ps["cwHalfWidthRecommended"],
        "suppressOsmIndices": ps["suppressOsmIndices"],
        "keepOsmIndicesInsideHoles": ps["keepOsmIndicesInsideHoles"],
        "suppressUrbanlabIndices": ps["suppressUrbanlabIndices"],
        "buildingsWorldXZ": meta["replacedBuildings"],
        "worldXZ": [b["worldXZ"] for b in meta["replacedBuildings"]],
        "noPs1SnapMeshes": ["PS_WindowGlass", "PS_IvyCurtain", "PS_SignsAtlas"],
        "emissiveMaterials": ["LampGlassEmissive"],
        "foliageMaterials": ["BougainvilleaFuchsiaLeafMat", "BougainvilleaPurpleLeafMat", "TreeLeafMat", "IvyLeafMat"],
        "castShadowGuide": {
            "castTrue": ["PS_StuccoWalls", "PS_Cantera", "PS_WoodDoors", "PS_Iron", "PS_BarkWood"],
            "castFalse": ["PS_WindowGlass", "PS_Water", "PS_SignsAtlas", "PS_LampGlassEmissive", "PS_IvyCurtain"],
            "castOptional": ["PS_BougFuchsia", "PS_BougPurple", "PS_TreeLeaf"],
        },
        "boundsGltf": {
            "x": [round(min(xs), 3), round(max(xs), 3)],
            "y": [round(min(ys_gltf), 3), round(max(ys_gltf), 3)],
            "z": [round(min(zs_gltf), 3), round(max(zs_gltf), 3)],
        },
        "budget": {
            "bytes": size_b,
            "kb": round(size_b / 1024.0, 2),
            "tris": total_tris,
            "verts": total_verts,
            "meshes": len(objs),
            "materials": len(bpy.data.materials),
            "textures": n_tex,
            "meshBreakdown": mesh_stats,
        },
    }
    OUT_FOOTPRINT.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(
        f"[PINO_SUAREZ] {OUT_GLB.name}: {size_b:,d} B ({size_b/1024:.1f} KB) | "
        f"{total_tris:,d} tris | {total_verts:,d} verts | {len(objs)} meshes | {n_tex} textures"
    )
    print(
        f"[BOUNDS glTF] X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys_gltf):.2f},{max(ys_gltf):.2f}] Z[{min(zs_gltf):.2f},{max(zs_gltf):.2f}]"
    )
    return stats


def render_inspections(sf: StreetFrame) -> None:
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "Standard"

    # Bright Querétaro midday sky
    world = bpy.data.worlds.new("PSInspectWorld")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.08
    tc = wnt.nodes.new("ShaderNodeTexCoord")
    sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = wnt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.86, 0.88, 0.92, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.30, 0.54, 0.86, 1.0)
    wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Warm sun from SW-high raking both south facade of fountain & orange north corner!
    for name, rot, col, energy in (
        ("KeySun", (math.radians(46), 0.0, math.radians(-28)), (1.0, 0.95, 0.86), 3.2),
        ("FillSun", (math.radians(58), 0.0, math.radians(150)), (0.68, 0.78, 0.98), 1.15),
    ):
        ld = bpy.data.lights.new(name, type="SUN")
        ld.color = col
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    # Preview-only cobbled street ground plane at z=0.02 m + subtle sidewalks
    bm = bmesh.new()
    v1 = bm.verts.new(sf.st2bl(-20, -40, 0.02))
    v2 = bm.verts.new(sf.st2bl(130, -40, 0.02))
    v3 = bm.verts.new(sf.st2bl(130, 40, 0.02))
    v4 = bm.verts.new(sf.st2bl(-20, 40, 0.02))
    bm.faces.new((v1, v2, v3, v4))
    gm = bpy.data.meshes.new("PrevStreet")
    bm.to_mesh(gm)
    bm.free()
    gobj = bpy.data.objects.new("PrevStreet", gm)
    gmat = bpy.data.materials.new("PrevStreetMat")
    gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.30, 0.27, 0.25, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.90
    gobj.data.materials.append(gmat)
    bpy.context.collection.objects.link(gobj)

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 24.0
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    scene.camera = co

    shots = [
        ("ps_01_postcard_ene.png", sf.st2bl(-7.0, -0.1, 2.2), sf.st2bl(42.0, 0.3, 4.4), 22.0),
        ("ps_02_fountain_closeup.png", sf.st2bl(-0.5, -1.6, 2.0), sf.st2bl(7.2, 5.6, 2.5), 28.0),
        ("ps_03_bougainvillea_closeup.png", sf.st2bl(21.5, -2.5, 2.1), sf.st2bl(32.5, 3.6, 4.3), 26.0),
        ("ps_04_orange_cypress.png", sf.st2bl(9.5, 2.8, 2.0), sf.st2bl(31.0, -3.5, 3.6), 24.0),
        ("ps_05_aerial.png", sf.st2bl(32.0, -52.0, 56.0), sf.st2bl(42.0, 0.0, 2.0), 28.0),
        ("ps_06_cp936_west.png", sf.st2bl(-8.5, -9.2, 2.4), sf.st2bl(4.1, -9.5, 3.0), 26.0),
    ]
    for fname, pos, tgt, lens in shots:
        cd.lens = lens
        co.location = pos
        co.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
        out = RENDER_DIR / fname
        scene.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] {out} ({out.stat().st_size:,d} bytes)")


def main() -> None:
    objs, meta = build_corridor()
    export_glb_and_footprint(objs, meta)
    if os.environ.get("SKIP_RENDERS") != "1":
        render_inspections(meta["streetFrame"])


if __name__ == "__main__":
    main()
