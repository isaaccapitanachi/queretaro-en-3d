#!/usr/bin/env python3
"""Build optimized HD-first PBR hero GLB for Templo de Santa Rosa de Viterbo.

Follows SANTA_ROSA_FUENTES.md and refs/santa_rosa/site_survey.json EXACTLY:
  - Origin (0,0,0) = b[7] centroid (-1207.225, 547.950), rotationY = 0.327739 rad (+18.778°)
  - Blender axes (glTF export_yup=True maps Blender (x, y, z) -> glTF (x, z, -y)):
      * Blender +X = East (Tower + CEART wing, up to +29.05 m)
      * Blender -X = West (flush w/ Calle Ezequiel Montes at -29.10 m, ZERO overhang!)
      * Blender +Y = North main facade (Plaza Mariano de las Casas / Calle Arteaga):
          - core north wall: +8.15 (Bay 5 botareles projects +0.50 m -> +8.65)
          - atrium platform: +8.15 .. +10.45 (y = +0.85 m west/center; +0.42 m east tower apron)
          - north steps:     +10.45 .. +11.90 (4-5 continuous cantera steps; 2 east under tower)
      * Blender -Y = South CEART cloister wall (-8.17)
      * Blender +Z = Up (buried skirt minY=-2.20 m, nave cornice +18.4, balustrade +20.1,
                          pinnacles +22.8, crossing dome cross +39.6, tower cross +42.0)

Optimization targets (ESTETICA.md + user request):
  - Merged 1 mesh / 1 draw call per material (14 meshes total)
  - No hidden interior/bottom faces
  - Smart atlas + compact 256-512 px embedded JPEGs (~185 KB total textures)
  - Target: ~14k-22k tris, ~550-850 KB GLB (hard cap < 1.2 MB)

Exports:
  - public/models/santa_rosa_viterbo.glb
  - refs/santa_rosa/santa_rosa_footprint.json (exact worldXZ hull + budget stats)
  - 4 inspection renders in BRAIN_DIR (configurable via SR_RENDER_DIR env var)

Run headless:
  /opt/anaconda3/bin/python3 scripts/blender/build_santa_rosa_textures.py
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python scripts/blender/build_santa_rosa.py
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
SURVEY_PATH = ROOT / "refs" / "santa_rosa" / "site_survey.json"
TEX_DIR = ROOT / "refs" / "santa_rosa" / "tex_512"
OUT_GLB = ROOT / "public" / "models" / "santa_rosa_viterbo.glb"
OUT_FOOTPRINT = ROOT / "refs" / "santa_rosa" / "santa_rosa_footprint.json"

RENDER_DIR = Path(
    os.environ.get(
        "SR_RENDER_DIR",
        "/Users/user/.gemini/antigravity/brain/daaba288-5aa7-47fc-b331-0067c17e2f69",
    )
)

# Exact constants matching site_survey.json
CORE_X0 = -29.10   # West (flush with Ezequiel Montes sidewalk!)
CORE_X1 = 29.05    # East (Tower / CEART wing)
CORE_YS = -8.17    # South (CEART cloister side, glTF lz=+8.17)
CORE_YN = 8.15     # North main facade (glTF lz=-8.15)
BAY5_YN = 8.65     # Projecting Bay 5 wall (glTF lz=-8.65)
ATRIUM_YN = 10.45  # Outer atrium terrace edge (glTF lz=-10.45)
STEPS_YN = 11.90   # Bottom north step edge (glTF lz=-11.90)

SKIRT_Z = -2.20
ATRIUM_Z = 0.85
TOWER_APRON_Z = 0.42
NAVE_H = 18.40
ROOF_Z = 18.22

# Exact UV sub-regions in sr_facade_atlas_512.jpg (padded slightly to avoid mip bleeding)
UV_ASHLAR = (0.015, 0.515, 0.485, 0.985)    # Q1: Slate-grey faux ashlar
UV_DIAMOND = (0.515, 0.515, 0.735, 0.985)   # Q2: Terracotta diamond vertical frieze
UV_BOT_FAN = (0.768, 0.515, 0.985, 0.985)   # Q3: Radial botarel fan voussoirs
UV_WIN_SCR = (0.015, 0.015, 0.985, 0.485)   # Q4: Window scrollwork header & border
# Sub-regions in sr_arch_field_256.jpg (256x384: top 256x256 arch, bottom 256x128 crimson roof)
UV_ARCH_SQ = (0.004, 0.340, 0.996, 0.996)
UV_ARCH_LEGS = (0.004, 0.342, 0.996, 0.348)
UV_ROOF_CRIMSON = (0.02, 0.02, 0.98, 0.31)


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
    rough_map: str | None = None,
    color: tuple[float, float, float] = (1.0, 1.0, 1.0),
    roughness: float = 0.85,
    metallic: float = 0.0,
    nor_strength: float = 0.65,
    repeat: bool = True,
    specular_ior: float = 0.30,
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
    if rough_map:
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = load_packed_image(TEX_DIR / rough_map, "Non-Color")
        tr.extension = ext
        nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------- mesh collector

def box_uv(face: bmesh.types.BMFace, uv_layer, scale: float = 0.22) -> None:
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

    def box(
        self,
        key: str,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        rot_x: float = 0.0,
        rot_y: float = 0.0,
        rot_z: float = 0.0,
        uv_scale: float = 0.22,
        uv_rect: tuple[float, float, float, float] | None = None,
        uv_tile_xy: tuple[float, float] = (1.0, 1.0),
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
            if uv_rect is not None:
                u0, v0, u1, v1 = uv_rect
                # Local cube coordinates map cleanly into sub-atlas UV rectangle
                n = f.normal
                for lp, ov in zip(nf.loops, f.verts):
                    if abs(n.z) > 0.7:
                        lu = (ov.co.x / max(size[0], 1e-4)) + 0.5
                        lv = (ov.co.y / max(size[1], 1e-4)) + 0.5
                    elif abs(n.x) > 0.7:
                        lu = (ov.co.y / max(size[1], 1e-4)) + 0.5
                        lv = (ov.co.z / max(size[2], 1e-4)) + 0.5
                    else:
                        lu = (ov.co.x / max(size[0], 1e-4)) + 0.5
                        lv = (ov.co.z / max(size[2], 1e-4)) + 0.5
                    lp[uv].uv = (u0 + (u1 - u0) * max(0.0, min(1.0, lu)),
                                 v0 + (v1 - v0) * max(0.0, min(1.0, lv)))
            else:
                box_uv(nf, uv, scale=uv_scale)
        tmp.free()

    def quad_atlas(
        self,
        key: str,
        corners: list[tuple[float, float, float]],
        uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        u_tile: float = 1.0,
        v_tile: float = 1.0,
        flip: bool = False,
        clamp: bool = True,
    ) -> None:
        """Single planar quad (BL, BR, TR, TL) mapped precisely onto uv_rect."""
        bm, uv = self.get(key)
        vs = [bm.verts.new(p) for p in corners]
        if flip:
            vs = list(reversed(vs))
        f = bm.faces.new(vs)
        f.smooth = False
        u0, v0, u1, v1 = uv_rect
        coords = [(0.0, 0.0), (u_tile, 0.0), (u_tile, v_tile), (0.0, v_tile)]
        if flip:
            coords = list(reversed(coords))
        for lp, (lu, lv) in zip(f.loops, coords):
            if clamp:
                lu = max(0.0, min(1.0, lu))
                lv = max(0.0, min(1.0, lv))
            lp[uv].uv = (u0 + (u1 - u0) * lu, v0 + (v1 - v0) * lv)

    def ashlar_strip(
        self,
        key: str,
        cx: float,
        cy: float,
        z0: float,
        z1: float,
        w: float,
        d: float,
        face_normal: str = "N",
        uv_rect: tuple[float, float, float, float] = UV_ASHLAR,
        repeat_z_m: float = 2.6,
    ) -> None:
        """Segmented vertical pilaster strip so non-wrapping atlas sub-rects tile cleanly!"""
        h = z1 - z0
        n_seg = max(1, int(round(h / repeat_z_m)))
        sh = h / n_seg
        hx, hy = w * 0.5, d * 0.5
        for i in range(n_seg):
            za = z0 + i * sh
            zb = za + sh
            # Front + side quads strictly outward-wound (flip=True for BL,BR,TR,TL vertical quads!)
            if face_normal == "N":
                self.quad_atlas(key, [(cx - hx, cy + hy, za), (cx + hx, cy + hy, za),
                                      (cx + hx, cy + hy, zb), (cx - hx, cy + hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx - hx, cy - hy, za), (cx - hx, cy + hy, za),
                                      (cx - hx, cy + hy, zb), (cx - hx, cy - hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx + hx, cy + hy, za), (cx + hx, cy - hy, za),
                                      (cx + hx, cy - hy, zb), (cx + hx, cy + hy, zb)], uv_rect, flip=True)
            elif face_normal == "S":
                self.quad_atlas(key, [(cx + hx, cy - hy, za), (cx - hx, cy - hy, za),
                                      (cx - hx, cy - hy, zb), (cx + hx, cy - hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx - hx, cy - hy, za), (cx - hx, cy + hy, za),
                                      (cx - hx, cy + hy, zb), (cx - hx, cy - hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx + hx, cy + hy, za), (cx + hx, cy - hy, za),
                                      (cx + hx, cy - hy, zb), (cx + hx, cy + hy, zb)], uv_rect, flip=True)
            elif face_normal == "W":
                self.quad_atlas(key, [(cx - hx, cy - hy, za), (cx - hx, cy + hy, za),
                                      (cx - hx, cy + hy, zb), (cx - hx, cy - hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx - hx, cy + hy, za), (cx + hx, cy + hy, za),
                                      (cx + hx, cy + hy, zb), (cx - hx, cy + hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx + hx, cy - hy, za), (cx - hx, cy - hy, za),
                                      (cx - hx, cy - hy, zb), (cx + hx, cy - hy, zb)], uv_rect, flip=True)
            elif face_normal == "E":
                self.quad_atlas(key, [(cx + hx, cy + hy, za), (cx + hx, cy - hy, za),
                                      (cx + hx, cy - hy, zb), (cx + hx, cy + hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx - hx, cy + hy, za), (cx + hx, cy + hy, za),
                                      (cx + hx, cy + hy, zb), (cx - hx, cy + hy, zb)], uv_rect, flip=True)
                self.quad_atlas(key, [(cx + hx, cy - hy, za), (cx - hx, cy - hy, za),
                                      (cx - hx, cy - hy, zb), (cx + hx, cy - hy, zb)], uv_rect, flip=True)

    def lathe(
        self,
        key: str,
        profile: list[tuple[float, float]],
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        segs: int = 12,
        rot_offset: float = 0.0,
        lobe_count: int = 0,
        lobe_amp: float = 0.0,
        uv_scale: float = 0.25,
        smooth: bool = True,
        cap_bottom: bool = False,
        cap_top: bool = False,
    ) -> None:
        bm, uv = self.get(key)
        cx, cy, cz = center
        rings = []
        for r_base, pz in profile:
            ring = []
            for j in range(segs):
                ang = rot_offset + 2.0 * math.pi * (j / segs)
                r = r_base
                if lobe_count > 0 and lobe_amp != 0.0 and r > 0.05:
                    r += lobe_amp * r_base * math.cos(lobe_count * ang)
                ring.append(bm.verts.new((cx + math.cos(ang) * r, cy + math.sin(ang) * r, cz + pz)))
            rings.append(ring)

        for i in range(len(rings) - 1):
            v0 = profile[i][1] * uv_scale
            v1 = profile[i + 1][1] * uv_scale
            r0, r1 = rings[i], rings[i + 1]
            for j in range(segs):
                jn = (j + 1) % segs
                u0, u1 = (j / segs) * 2.0, ((j + 1) / segs) * 2.0
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.smooth = smooth
                for lp, uvc in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    lp[uv].uv = uvc

        if cap_bottom and profile[0][0] > 1e-4:
            bc = bm.verts.new((cx, cy, cz + profile[0][1]))
            for j in range(segs):
                jn = (j + 1) % segs
                f = bm.faces.new((rings[0][jn], rings[0][j], bc))
                f.smooth = False
                for lp in f.loops:
                    lp[uv].uv = (0.5, 0.5)
        if cap_top and profile[-1][0] > 1e-4:
            tc = bm.verts.new((cx, cy, cz + profile[-1][1]))
            for j in range(segs):
                jn = (j + 1) % segs
                f = bm.faces.new((rings[-1][j], rings[-1][jn], tc))
                f.smooth = smooth
                for lp in f.loops:
                    lp[uv].uv = (0.5, 0.5)

    def disc_faced(
        self,
        key: str,
        center: tuple[float, float, float],
        radius: float,
        normal: str = "N",
        segs: int = 16,
        thickness: float = 0.08,
    ) -> None:
        """Thin circular dial disk UV-mapped [0..1] cleanly onto clock/medallion texture."""
        bm, uv = self.get(key)
        cx, cy, cz = center
        front_vs = []
        back_vs = []
        for j in range(segs):
            ang = 2.0 * math.pi * j / segs
            cu, sv = math.cos(ang), math.sin(ang)
            if normal == "N":
                front_vs.append(bm.verts.new((cx - cu * radius, cy + thickness, cz + sv * radius)))
                back_vs.append(bm.verts.new((cx - cu * radius, cy, cz + sv * radius)))
            elif normal == "E":
                front_vs.append(bm.verts.new((cx + thickness, cy + cu * radius, cz + sv * radius)))
                back_vs.append(bm.verts.new((cx, cy + cu * radius, cz + sv * radius)))
            elif normal == "W":
                front_vs.append(bm.verts.new((cx - thickness, cy - cu * radius, cz + sv * radius)))
                back_vs.append(bm.verts.new((cx, cy - cu * radius, cz + sv * radius)))
            elif normal == "S":
                front_vs.append(bm.verts.new((cx + cu * radius, cy - thickness, cz + sv * radius)))
                back_vs.append(bm.verts.new((cx + cu * radius, cy, cz + sv * radius)))
        # Ensure normal faces outward
        f = bm.faces.new(front_vs)
        f.normal_update()
        expected = Vector({"N": (0, 1, 0), "S": (0, -1, 0), "E": (1, 0, 0), "W": (-1, 0, 0)}[normal])
        if f.normal.dot(expected) < 0:
            bm.faces.remove(f)
            f = bm.faces.new(list(reversed(front_vs)))
            ring_pairs = list(reversed(front_vs))
        else:
            ring_pairs = front_vs
        f.smooth = False
        for lp, v in zip(f.loops, ring_pairs):
            # Project onto [0..1] upright clock coordinates
            d = v.co - Vector(center)
            if normal == "N":
                u = 0.5 - (d.x / (2.0 * radius))
                vv = 0.5 + (d.z / (2.0 * radius))
            elif normal == "E":
                u = 0.5 + (d.y / (2.0 * radius))
                vv = 0.5 + (d.z / (2.0 * radius))
            elif normal == "W":
                u = 0.5 - (d.y / (2.0 * radius))
                vv = 0.5 + (d.z / (2.0 * radius))
            else:
                u = 0.5 + (d.x / (2.0 * radius))
                vv = 0.5 + (d.z / (2.0 * radius))
            lp[uv].uv = (u, vv)
        # Side rim quads
        for j in range(segs):
            jn = (j + 1) % segs
            sf = bm.faces.new((front_vs[j], back_vs[j], back_vs[jn], front_vs[jn]))
            sf.smooth = True
            for lp in sf.loops:
                lp[uv].uv = (0.04, 0.5)

    def bar(
        self,
        key: str,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        smooth: bool = True,
        omit_caps: bool = False,
    ) -> None:
        """Compact 8-vert shared-normal box for thin iron bars/balusters (3x fewer glTF verts!)."""
        bm, uv = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        xf = Matrix.Translation(Vector(center))
        vmap = {v: bm.verts.new(xf @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            f.normal_update()
            if omit_caps and abs(f.normal.z) > 0.9:
                continue
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = smooth
            for lp in nf.loops:
                lp[uv].uv = (0.5, 0.5)
        tmp.free()

    def build(self, mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
        objs = []
        for key, (bm, _uv) in self.meshes.items():
            # Preserve hand-wound planar quad normals on single-sided mural/glass meshes!
            if key not in ("SR_FacadeArt", "SR_ArchField", "SR_WoodDoors", "SR_BotarelSculpt", "SR_WindowGlass"):
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            if key == "SR_CanteraLight":
                for f in bm.faces:
                    c_pt = f.calc_center_median()
                    if -17.3 < c_pt.x < -7.5 and BAY5_YN + 0.02 < c_pt.y < BAY5_YN + 0.28 and 11.4 < c_pt.z < 16.4:
                        f.normal_update()
                        if f.normal.y < 0.0:
                            f.normal_flip()
            mesh = bpy.data.meshes.new(key)
            bm.normal_update()
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(key, mesh)
            obj.data.materials.append(mats[key])
            bpy.context.collection.objects.link(obj)
            objs.append(obj)
        return objs


# ---------------------------------------------------------------- architectural builders

def add_grated_window(
    c: Collector,
    cx: float,
    wall_y: float,
    cz: float,
    w: float,
    h: float,
    normal: str = "N",
    with_scroll: bool = False,
) -> None:
    """Projecting rose-cantera window frame + recessed dark glass + crisp iron grate."""
    ft = 0.24  # stone frame width
    fd = 0.20  # frame projection
    if normal == "N":
        if with_scroll:
            sw, sh = w + 1.55, h + 1.50
            c.quad_atlas(
                "SR_FacadeArt",
                [(cx - sw * 0.5, wall_y + 0.03, cz - sh * 0.40),
                 (cx + sw * 0.5, wall_y + 0.03, cz - sh * 0.40),
                 (cx + sw * 0.5, wall_y + 0.03, cz + sh * 0.60),
                 (cx - sw * 0.5, wall_y + 0.03, cz + sh * 0.60)],
                UV_WIN_SCR, flip=True,
            )
        # Molded stone frame (top, bot, L, R)
        c.box("SR_Cantera", (cx, wall_y + fd * 0.5, cz + h * 0.5 + ft * 0.5), (w + ft * 2 + 0.16, fd + 0.06, ft + 0.08))
        c.box("SR_Cantera", (cx, wall_y + fd * 0.5, cz - h * 0.5 - ft * 0.5), (w + ft * 2 + 0.10, fd + 0.04, ft))
        c.box("SR_Cantera", (cx - w * 0.5 - ft * 0.5, wall_y + fd * 0.5, cz), (ft, fd, h))
        c.box("SR_Cantera", (cx + w * 0.5 + ft * 0.5, wall_y + fd * 0.5, cz), (ft, fd, h))
        # Dark recessed glass (proud of stucco/mural by 0.10 m to avoid PS1 snap clipping!)
        c.quad_atlas("SR_WindowGlass", [(cx - w * 0.5, wall_y + 0.10, cz - h * 0.5),
                                        (cx + w * 0.5, wall_y + 0.10, cz - h * 0.5),
                                        (cx + w * 0.5, wall_y + 0.10, cz + h * 0.5),
                                        (cx - w * 0.5, wall_y + 0.10, cz + h * 0.5)], flip=True)
        # Crisp wrought-iron grille bars (compact 8-vert bars)
        for bx_o in (-0.30, 0.0, 0.30):
            c.bar("SR_Iron", (cx + bx_o * w, wall_y + 0.18, cz), (0.048, 0.042, h))
        for bz_o in (-0.32, 0.0, 0.32):
            c.bar("SR_Iron", (cx, wall_y + 0.18, cz + bz_o * h), (w, 0.042, 0.048))
    elif normal == "W":
        # Recessed flush so NOTHING protrudes west of wall_y (-29.10); SR_Walls sits at -29.05!
        fx = wall_y + 0.08
        c.box("SR_Cantera", (fx, cx, cz + h * 0.5 + ft * 0.5), (0.16, w + ft * 2 + 0.12, ft + 0.06))
        c.box("SR_Cantera", (fx, cx, cz - h * 0.5 - ft * 0.5), (0.16, w + ft * 2 + 0.08, ft))
        c.box("SR_Cantera", (fx, cx - w * 0.5 - ft * 0.5, cz), (0.16, ft, h))
        c.box("SR_Cantera", (fx, cx + w * 0.5 + ft * 0.5, cz), (0.16, ft, h))
        c.quad_atlas("SR_WindowGlass", [(wall_y - 0.012, cx - w * 0.5, cz - h * 0.5),
                                        (wall_y - 0.012, cx + w * 0.5, cz - h * 0.5),
                                        (wall_y - 0.012, cx + w * 0.5, cz + h * 0.5),
                                        (wall_y - 0.012, cx - w * 0.5, cz + h * 0.5)], flip=True)
        for bo in (-0.28, 0.0, 0.28):
            c.bar("SR_Iron", (wall_y - 0.002, cx + bo * w, cz), (0.025, 0.048, h))
            c.bar("SR_Iron", (wall_y - 0.002, cx, cz + bo * h), (0.025, w, 0.048))
    elif normal == "S":
        c.box("SR_Cantera", (cx, wall_y - fd * 0.5, cz + h * 0.5 + ft * 0.5), (w + ft * 2, fd, ft))
        c.box("SR_Cantera", (cx, wall_y - fd * 0.5, cz - h * 0.5 - ft * 0.5), (w + ft * 2, fd, ft))
        c.box("SR_Cantera", (cx - w * 0.5 - ft * 0.5, wall_y - fd * 0.5, cz), (ft, fd, h))
        c.box("SR_Cantera", (cx + w * 0.5 + ft * 0.5, wall_y - fd * 0.5, cz), (ft, fd, h))
        c.quad_atlas("SR_WindowGlass", [(cx + w * 0.5, wall_y - 0.09, cz - h * 0.5),
                                        (cx - w * 0.5, wall_y - 0.09, cz - h * 0.5),
                                        (cx - w * 0.5, wall_y - 0.09, cz + h * 0.5),
                                        (cx + w * 0.5, wall_y - 0.09, cz + h * 0.5)], flip=True)
    elif normal == "E":
        c.box("SR_Cantera", (wall_y + fd * 0.5, cx, cz + h * 0.5 + ft * 0.5), (fd, w + ft * 2, ft))
        c.box("SR_Cantera", (wall_y + fd * 0.5, cx, cz - h * 0.5 - ft * 0.5), (fd, w + ft * 2, ft))
        c.box("SR_Cantera", (wall_y + fd * 0.5, cx - w * 0.5 - ft * 0.5, cz), (fd, ft, h))
        c.box("SR_Cantera", (wall_y + fd * 0.5, cx + w * 0.5 + ft * 0.5, cz), (fd, ft, h))
        c.quad_atlas("SR_WindowGlass", [(wall_y + 0.09, cx + w * 0.5, cz - h * 0.5),
                                        (wall_y + 0.09, cx - w * 0.5, cz - h * 0.5),
                                        (wall_y + 0.09, cx - w * 0.5, cz + h * 0.5),
                                        (wall_y + 0.09, cx + w * 0.5, cz + h * 0.5)], flip=True)


def add_pinnacle(c: Collector, x: float, y: float, z_base: float, scale: float = 1.0) -> None:
    """Querétaro stepped baroque pyramidal pinnacle + concave neck + finial orb."""
    s = scale
    c.box("SR_CanteraLight", (x, y, z_base + 0.38 * s), (1.02 * s, 1.02 * s, 0.76 * s), omit_bottom=True)
    c.box("SR_Cantera", (x, y, z_base + 0.84 * s), (1.16 * s, 1.16 * s, 0.16 * s))
    c.lathe(
        "SR_CanteraLight",
        [(0.46 * s, 0.92 * s), (0.30 * s, 1.25 * s), (0.50 * s, 1.56 * s), (0.48 * s, 1.66 * s),
         (0.08 * s, 2.95 * s), (0.20 * s, 3.12 * s), (0.22 * s, 3.24 * s), (0.12 * s, 3.38 * s), (0.0, 3.44 * s)],
        center=(x, y, z_base), segs=4, rot_offset=math.pi / 4.0, smooth=False,
    )


def add_urn(c: Collector, x: float, y: float, z_base: float, scale: float = 1.0) -> None:
    """Bulbous baroque stone urn finial atop each botarel inverted volute."""
    s = scale
    prof = [
        (0.46 * s, 0.0), (0.46 * s, 0.22 * s), (0.24 * s, 0.44 * s),
        (0.62 * s, 0.82 * s), (0.72 * s, 1.18 * s), (0.52 * s, 1.54 * s),
        (0.28 * s, 1.72 * s), (0.34 * s, 1.84 * s), (0.12 * s, 2.08 * s), (0.0, 2.18 * s),
    ]
    c.lathe("SR_CanteraLight", prof, center=(x, y, z_base), segs=10, smooth=True)


def add_cross(c: Collector, x: float, y: float, z_base: float, height: float = 2.0, double_bar: bool = False) -> None:
    c.box("SR_Iron", (x, y, z_base + height * 0.5), (0.10, 0.10, height))
    c.box("SR_Iron", (x, y, z_base + height * 0.68), (height * 0.56, 0.09, 0.09))
    if double_bar:
        c.box("SR_Iron", (x, y, z_base + height * 0.84), (height * 0.36, 0.08, 0.08))
    c.lathe("SR_Iron", [(0.0, 0.0), (0.14, 0.10), (0.14, 0.22), (0.0, 0.30)], center=(x, y, z_base - 0.05), segs=6, smooth=True)


def add_twin_portal(c: Collector, cx: float, wall_y: float, z_floor: float) -> None:
    """Rich baroque portal in rose-brown cantera w/ arched carved wood doors & upper saint niche."""
    pw = 4.65
    pd = 0.56
    # Base plinths flanking doorway (warm rose-brown cantera matching real Exterior_06.jpg!)
    for sgn in (-1.0, 1.0):
        px = cx + sgn * 1.65
        # Flanking double fluted pilasters
        c.box("SR_Cantera", (px, wall_y + pd * 0.48, z_floor + 2.75), (1.28, pd, 5.50), omit_bottom=True)
        c.box("SR_Cantera", (px, wall_y + pd * 0.62, z_floor + 0.55), (1.42, pd + 0.16, 1.10), omit_bottom=True)
        c.box("SR_Cantera", (px - sgn * 0.28, wall_y + pd + 0.10, z_floor + 3.0), (0.36, 0.22, 4.10))
        c.box("SR_Cantera", (px + sgn * 0.28, wall_y + pd + 0.10, z_floor + 3.0), (0.36, 0.22, 4.10))
        c.box("SR_Cantera", (px, wall_y + pd + 0.14, z_floor + 5.20), (1.36, 0.30, 0.34))

    # Spandrel header above round arch + carved rose-cantera escutcheon keystone
    c.box("SR_Cantera", (cx, wall_y + pd * 0.50, z_floor + 5.22), (pw, pd + 0.04, 1.56))
    c.box("SR_Cantera", (cx, wall_y + pd + 0.14, z_floor + 4.82), (0.62, 0.28, 0.78))
    c.box("SR_CanteraLight", (cx, wall_y + pd + 0.24, z_floor + 4.86), (0.38, 0.12, 0.48))
    # Heavy projecting stepped entablature cornice
    c.box("SR_Cantera", (cx, wall_y + pd + 0.20, z_floor + 6.18), (pw + 0.55, pd + 0.42, 0.42))
    c.box("SR_CanteraLight", (cx, wall_y + pd + 0.32, z_floor + 6.50), (pw + 0.85, pd + 0.64, 0.24))

    # Recessed dark carved wood double door (proud of wall by 0.24 m, zero acne/z-fighting!)
    dw, dh = 2.38, 4.55
    dy = wall_y + 0.24
    c.quad_atlas("SR_WoodDoors", [(cx - dw * 0.5, dy, z_floor),
                                  (cx + dw * 0.5, dy, z_floor),
                                  (cx + dw * 0.5, dy, z_floor + dh),
                                  (cx - dw * 0.5, dy, z_floor + dh)], flip=True)
    # Molded stone archivolts framing doorway
    n_seg = 10
    r_in = dw * 0.5
    r_out = r_in + 0.28
    bm, uv = c.get("SR_Cantera")
    for i in range(n_seg):
        a0 = math.pi * (i / n_seg)
        a1 = math.pi * ((i + 1) / n_seg)
        z_sp = z_floor + dh - r_in
        p = [
            bm.verts.new((cx + math.cos(a0) * r_in, wall_y + 0.12, z_sp + math.sin(a0) * r_in)),
            bm.verts.new((cx + math.cos(a0) * r_out, wall_y + pd + 0.08, z_sp + math.sin(a0) * r_out)),
            bm.verts.new((cx + math.cos(a1) * r_out, wall_y + pd + 0.08, z_sp + math.sin(a1) * r_out)),
            bm.verts.new((cx + math.cos(a1) * r_in, wall_y + 0.12, z_sp + math.sin(a1) * r_in)),
        ]
        f = bm.faces.new(p)
        f.smooth = True
        box_uv(f, uv, scale=0.35)

    # Upper baroque niche register (San Francisco / Santa Rosa de Viterbo)
    nz0 = z_floor + 6.62
    c.box("SR_Cantera", (cx, wall_y + pd * 0.42, nz0 + 1.80), (4.20, pd * 0.85, 3.60))
    # Recessed dark shell niche cavity
    c.box("SR_CanteraLight", (cx, wall_y + pd * 0.55, nz0 + 0.28), (1.70, 0.50, 0.56))
    c.quad_atlas("SR_WindowGlass", [(cx - 0.62, wall_y + pd * 0.72, nz0 + 0.56),
                                    (cx + 0.62, wall_y + pd * 0.72, nz0 + 0.56),
                                    (cx + 0.62, wall_y + pd * 0.72, nz0 + 2.55),
                                    (cx - 0.62, wall_y + pd * 0.72, nz0 + 2.55)])
    # Stylized sculpted saint figure inside niche
    c.lathe(
        "SR_CanteraLight",
        [(0.28, 0.0), (0.30, 0.18), (0.24, 0.80), (0.26, 1.25),
         (0.18, 1.48), (0.11, 1.56), (0.16, 1.72), (0.10, 1.88), (0.0, 1.92)],
        center=(cx, wall_y + pd * 0.82, nz0 + 0.58), segs=7, smooth=True,
    )
    # Paired colonnettes & side mini-obelisks flanking niche
    for sgn in (-1.0, 1.0):
        c.lathe("SR_Cantera", [(0.16, 0.0), (0.14, 2.75)], center=(cx + sgn * 1.15, wall_y + pd + 0.05, nz0 + 0.25), segs=6, smooth=True)
        c.box("SR_Cantera", (cx + sgn * 1.78, wall_y + pd * 0.88, nz0 + 1.50), (0.55, 0.42, 3.00))
        add_pinnacle(c, cx + sgn * 1.95, wall_y + pd * 0.82, nz0 + 3.00, scale=0.36)
    # Upper niche entablature cornice
    c.box("SR_Cantera", (cx, wall_y + pd + 0.14, nz0 + 3.40), (4.65, pd + 0.30, 0.42))
    c.box("SR_CanteraLight", (cx, wall_y + pd + 0.22, nz0 + 3.68), (4.85, pd + 0.42, 0.18))

    # Threshold stone step right before wooden door
    c.box("SR_AtriumStairs", (cx, wall_y + 0.42, z_floor + 0.08), (3.40, 0.84, 0.16), omit_bottom=True)


def add_botarel(c: Collector, cx: float, wall_y: float, z_atrium: float) -> None:
    """Iconic monumental curled inverted flying buttress (botarel) of Santa Rosa de Viterbo!

    Exact anatomy verified in Exterior_01.jpg, Santa_Rosa_del_Viterbo_Queretaro.JPG & mascarón photo:
      1. Stepped rose-cantera plinth + faux-ashlar square pier (atrium -> z=8.15 m)
      2. Polychromed grotesque mascarón bas-relief cartouche facing North (+Y)
      3. Sweeping inverted baroque S-scroll fan volute with radial grey/cream voussoir bands
      4. Bulbous carved stone urn finial perched atop the inner shoulder
    """
    pw = 1.56
    pier_y0 = wall_y
    pier_y1 = wall_y + 1.78  # 8.65 + 1.78 = 10.43 (sits flush ON atrium ledge <= 10.45!)
    pier_yc = 0.5 * (pier_y0 + pier_y1)
    pier_d = pier_y1 - pier_y0

    # Stepped rose-cantera plinth base on atrium
    c.box("SR_Cantera", (cx, pier_yc, z_atrium + 0.55), (pw + 0.32, pier_d + 0.24, 1.10), omit_bottom=True)
    c.box("SR_CanteraLight", (cx, pier_yc, z_atrium + 1.18), (pw + 0.22, pier_d + 0.16, 0.18))

    # Faux-ashlar pier shaft
    c.ashlar_strip("SR_FacadeArt", cx, pier_yc, z_atrium + 1.25, 7.95, pw, pier_d, face_normal="N", uv_rect=UV_ASHLAR, repeat_z_m=2.2)
    # Terracotta diamond vertical strip inlaid down pier north face
    c.quad_atlas(
        "SR_FacadeArt",
        [(cx - 0.36, pier_y1 + 0.03, z_atrium + 1.45), (cx + 0.36, pier_y1 + 0.03, z_atrium + 1.45),
         (cx + 0.36, pier_y1 + 0.03, 7.65), (cx - 0.36, pier_y1 + 0.03, 7.65)],
        UV_DIAMOND, flip=True,
    )
    # Molded overhanging pier cornice cap
    c.box("SR_CanteraLight", (cx, pier_yc + 0.06, 8.08), (pw + 0.38, pier_d + 0.34, 0.28))
    c.box("SR_Cantera", (cx, pier_yc + 0.12, 8.32), (pw + 0.52, pier_d + 0.44, 0.24))

    # Sculpted polychromed grotesque mascarón cartouche proudly facing North (+Y)!
    # Cantera stone block sides/cap + mascarón medallion UV strictly on front (+Y) face!
    c.box("SR_Cantera", (cx, pier_y1 + 0.16, 8.92), (1.26, 0.34, 1.40))
    c.quad_atlas(
        "SR_BotarelSculpt",
        [(cx - 0.62, pier_y1 + 0.35, 8.22), (cx + 0.62, pier_y1 + 0.35, 8.22),
         (cx + 0.62, pier_y1 + 0.35, 9.62), (cx - 0.62, pier_y1 + 0.35, 9.62)],
        (0.0, 0.0, 1.0, 1.0), flip=True,
    )

    # True swept radial-ribbed inverted baroque scroll volute (Santa_Rosa_del_Viterbo_Queretaro.JPG!)
    # Clean non-self-intersecting outward belly + tight high eye curl CLEAR above the mascarón!
    bm_fan, uv_fan = c.get("SR_FacadeArt")
    bm_rim, uv_rim = c.get("SR_CanteraLight")
    hw = 0.64  # volute half-width along X (total width 1.28 m)

    # Upper inner curve (wall -> saddle -> tight eye spiral) and outer convex sweep (wall -> belly -> curl tip)
    # Parameterized cleanly around an open sweeping C/J-scroll with ZERO inner-normal folding!
    n_arc = 14
    inner_pts = []
    outer_pts = []
    for i in range(n_arc + 1):
        t = i / n_arc
        # Sweep angle from upper wall (pi*0.58) down through bottom saddle (-pi*0.5) up & out to tip (-pi*0.02 -> +pi*0.42)
        if t <= 0.62:
            u = t / 0.62
            ang = math.radians(170.0 + u * 165.0)  # 170° (back-up) -> 270° (bottom over pier) -> 335° (forward-up)
            cy_c, cz_c = wall_y + 1.45, 11.40
            r_in = 0.68
            r_out = 1.62 - 0.16 * u
            inner_pts.append((cy_c + math.cos(ang) * r_in, cz_c + math.sin(ang) * r_in))
            outer_pts.append((cy_c + math.cos(ang) * r_out, cz_c + math.sin(ang) * r_out))
        else:
            # Graceful curling tip spiral hooking inward atop outer prow (no folding!)
            u = (t - 0.62) / 0.38
            ang = math.radians(-25.0 + u * 135.0)  # sweeps upward (-25°) over forward bulge to top (+110°)
            cy_c, cz_c = wall_y + 2.08, 11.15
            r_in = 0.22 * (1.0 - 0.45 * u)
            r_out = 1.04 - 0.44 * u
            inner_pts.append((cy_c + math.cos(ang) * r_in, cz_c + math.sin(ang) * r_in))
            outer_pts.append((cy_c + math.cos(ang) * r_out, cz_c + math.sin(ang) * r_out))

    # Anchor first point firmly inside Bay 5 nave wall!
    inner_pts[0] = (wall_y - 0.08, 12.10)
    outer_pts[0] = (wall_y - 0.08, 13.05)

    u0, v0, u1, v1 = UV_BOT_FAN
    for side in (-1.0, 1.0):
        xs = cx + side * hw
        ring_in = [bm_fan.verts.new((xs, p[0], p[1])) for p in inner_pts]
        ring_out = [bm_fan.verts.new((xs, p[0], p[1])) for p in outer_pts]
        for i in range(n_arc):
            va = v0 + (v1 - v0) * (i / n_arc)
            vb = v0 + (v1 - v0) * ((i + 1) / n_arc)
            if side > 0:
                vs = (ring_in[i], ring_out[i], ring_out[i + 1], ring_in[i + 1])
                uvs = ((u0, va), (u1, va), (u1, vb), (u0, vb))
            else:
                vs = (ring_out[i], ring_in[i], ring_in[i + 1], ring_out[i + 1])
                uvs = ((u1, va), (u0, va), (u0, vb), (u1, vb))
            f = bm_fan.faces.new(vs)
            f.normal_update()
            if f.normal.x * side < 0.0:
                f.normal_flip()
            f.smooth = True
            for lp, uvc in zip(f.loops, uvs):
                lp[uv_fan].uv = uvc

    # Sculpted stone soffit & outer rim connecting -X and +X faces
    ri_l = [bm_rim.verts.new((cx - hw - 0.03, p[0], p[1])) for p in inner_pts]
    ri_r = [bm_rim.verts.new((cx + hw + 0.03, p[0], p[1])) for p in inner_pts]
    ro_l = [bm_rim.verts.new((cx - hw - 0.03, p[0], p[1])) for p in outer_pts]
    ro_r = [bm_rim.verts.new((cx + hw + 0.03, p[0], p[1])) for p in outer_pts]
    for i in range(n_arc):
        for q in (
            (ri_l[i], ri_l[i + 1], ri_r[i + 1], ri_r[i]),
            (ro_l[i], ro_r[i], ro_r[i + 1], ro_l[i + 1]),
        ):
            f = bm_rim.faces.new(q)
            f.smooth = True
            box_uv(f, uv_rim, scale=0.32)
    f_end = bm_rim.faces.new((ri_l[-1], ro_l[-1], ro_r[-1], ri_r[-1]))
    box_uv(f_end, uv_rim, scale=0.32)

    # Solid support shoulder rising unbroken from pier cap (8.30) straight up to urn pedestal (12.88)!
    # Embedded into nave wall (wall_y - 0.10) so urn + block NEVER float from ANY viewing angle!
    c.box("SR_Cantera", (cx, wall_y + 0.62, 10.55), (1.24, 1.36, 4.60), omit_bottom=True)
    # Recessed stone saddle molding cap where the bulbous urn seats solidly
    c.box("SR_CanteraLight", (cx, wall_y + 0.68, 12.88), (1.12, 1.24, 0.22))
    add_urn(c, cx, wall_y + 0.68, 12.96, scale=0.84)


def add_open_belfry_tier(
    c: Collector,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    width: float,
    pier_w: float,
    arch_w: float,
    arch_h: float,
    bell_scale: float = 1.0,
) -> None:
    """Truly hollow 4-sided stone belfry tier with semicircular arches + suspended bronze bell!"""
    hw = width * 0.5
    z_floor = z0
    z_spring = z0 + arch_h - arch_w * 0.5
    # Four corner stone piers with stepped pilasters
    px_off = hw - pier_w * 0.5
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            px, py = cx + sx * px_off, cy + sy * px_off
            c.box("SR_Cantera", (px, py, (z0 + z1) * 0.5), (pier_w, pier_w, z1 - z0))
            # Projecting paired corner pilasters
            c.box("SR_Cantera", (px + sx * 0.14, py, (z0 + z1) * 0.5), (0.30, pier_w * 0.72, z1 - z0 - 0.5))
            c.box("SR_Cantera", (px, py + sy * 0.14, (z0 + z1) * 0.5), (pier_w * 0.72, 0.30, z1 - z0 - 0.5))

    # Spandrel lintel band above arch spring line on all 4 sides
    top_h = z1 - (z0 + arch_h)
    c.box("SR_Cantera", (cx, cy - hw + pier_w * 0.5, z1 - top_h * 0.5), (arch_w + 0.15, pier_w, top_h))
    c.box("SR_Cantera", (cx, cy + hw - pier_w * 0.5, z1 - top_h * 0.5), (arch_w + 0.15, pier_w, top_h))
    c.box("SR_Cantera", (cx - hw + pier_w * 0.5, cy, z1 - top_h * 0.5), (pier_w, arch_w + 0.15, top_h))
    c.box("SR_Cantera", (cx + hw - pier_w * 0.5, cy, z1 - top_h * 0.5), (pier_w, arch_w + 0.15, top_h))

    # Solid watertight arch spandrel wedges (front + back + curved intrados + top) on all 4 sides!
    bm, uv = c.get("SR_Cantera")
    r = arch_w * 0.5
    n_seg = 8
    wt = r + 0.06  # meets lintel cleanly at z0 + arch_h
    hd = pier_w * 0.48
    for side_dir in ("N", "S", "E", "W"):
        if side_dir in ("N", "S"):
            y_mid = cy + (hw - pier_w * 0.5 if side_dir == "N" else -hw + pier_w * 0.5)
            out_n = Vector((0.0, 1.0 if side_dir == "N" else -1.0, 0.0))
        else:
            x_mid = cx + (hw - pier_w * 0.5 if side_dir == "E" else -hw + pier_w * 0.5)
            out_n = Vector((1.0 if side_dir == "E" else -1.0, 0.0, 0.0))

        for k in range(n_seg):
            a0 = math.pi * (k / n_seg)
            a1 = math.pi * ((k + 1) / n_seg)
            u0, w0 = math.cos(a0) * r, math.sin(a0) * r
            u1, w1 = math.cos(a1) * r, math.sin(a1) * r
            # 8 corners of a solid spandrel wedge (inner arch edge -> top lintel)
            if side_dir in ("N", "S"):
                ya, yb = y_mid - hd, y_mid + hd
                v_a = [bm.verts.new((cx + u0, ya, z_spring + w0)),
                       bm.verts.new((cx + u1, ya, z_spring + w1)),
                       bm.verts.new((cx + u1, ya, z_spring + wt)),
                       bm.verts.new((cx + u0, ya, z_spring + wt))]
                v_b = [bm.verts.new((cx + u0, yb, z_spring + w0)),
                       bm.verts.new((cx + u1, yb, z_spring + w1)),
                       bm.verts.new((cx + u1, yb, z_spring + wt)),
                       bm.verts.new((cx + u0, yb, z_spring + wt))]
                face_defs = [
                    (v_a[0], v_a[3], v_a[2], v_a[1], Vector((0, -1, 0))),  # -Y face
                    (v_b[0], v_b[1], v_b[2], v_b[3], Vector((0, 1, 0))),   # +Y face
                    (v_a[0], v_a[1], v_b[1], v_b[0], Vector((-math.cos((a0 + a1) * 0.5), 0, -math.sin((a0 + a1) * 0.5)))),  # curved soffit
                    (v_a[3], v_b[3], v_b[2], v_a[2], Vector((0, 0, 1))),   # top cap
                    (v_a[0], v_b[0], v_b[3], v_a[3], Vector((1, 0, 0))),   # end cap 0
                    (v_a[1], v_a[2], v_b[2], v_b[1], Vector((-1, 0, 0))),  # end cap 1
                ]
            else:
                xa, xb = x_mid - hd, x_mid + hd
                v_a = [bm.verts.new((xa, cy + u0, z_spring + w0)),
                       bm.verts.new((xa, cy + u1, z_spring + w1)),
                       bm.verts.new((xa, cy + u1, z_spring + wt)),
                       bm.verts.new((xa, cy + u0, z_spring + wt))]
                v_b = [bm.verts.new((xb, cy + u0, z_spring + w0)),
                       bm.verts.new((xb, cy + u1, z_spring + w1)),
                       bm.verts.new((xb, cy + u1, z_spring + wt)),
                       bm.verts.new((xb, cy + u0, z_spring + wt))]
                face_defs = [
                    (v_a[0], v_a[1], v_a[2], v_a[3], Vector((-1, 0, 0))),  # -X face
                    (v_b[0], v_b[3], v_b[2], v_b[1], Vector((1, 0, 0))),   # +X face
                    (v_a[0], v_b[0], v_b[1], v_a[1], Vector((0, -math.cos((a0 + a1) * 0.5), -math.sin((a0 + a1) * 0.5)))),  # curved soffit
                    (v_a[3], v_a[2], v_b[2], v_b[3], Vector((0, 0, 1))),   # top cap
                    (v_a[0], v_a[3], v_b[3], v_b[0], Vector((0, 1, 0))),   # end cap 0
                    (v_a[1], v_b[1], v_b[2], v_a[2], Vector((0, -1, 0))),  # end cap 1
                ]
            for q0, q1, q2, q3, exp_n in face_defs:
                f = bm.faces.new((q0, q1, q2, q3))
                f.normal_update()
                if f.normal.dot(exp_n) < 0.0:
                    f.normal_flip()
                f.smooth = (abs(exp_n.z) > 0.2 and abs(exp_n.z) < 0.99)
                box_uv(f, uv, scale=0.35)

    # Dark inner bell chamber floor & suspended bronze bell!
    c.box("SR_Cantera", (cx, cy, z_floor + 0.15), (width - 0.6, width - 0.6, 0.30))
    c.lathe(
        "SR_Bronze",
        [(0.62 * bell_scale, 0.0), (0.50 * bell_scale, 0.25 * bell_scale),
         (0.38 * bell_scale, 0.78 * bell_scale), (0.30 * bell_scale, 1.15 * bell_scale),
         (0.16 * bell_scale, 1.32 * bell_scale), (0.0, 1.40 * bell_scale)],
        center=(cx, cy, z_floor + 1.05 * bell_scale), segs=10, smooth=True,
    )
    # Crossbar hanger
    c.box("SR_Iron", (cx, cy, z_floor + 2.55 * bell_scale), (width - 1.2, 0.10, 0.12))


def build_crossing_dome(c: Collector, cx: float, cy: float, z_base: float) -> None:
    """Iconic octagonal crossing dome: rose-cantera drum w/ ringed half-columns + salmon/talavera 8 gores."""
    r_drum = 5.45
    z_drum_top = 26.20
    # Stepped octagonal plinth base on crimson roof
    c.lathe("SR_Cantera", [(r_drum + 0.45, 0.0), (r_drum + 0.45, 0.85), (r_drum + 0.15, 1.15)],
            center=(cx, cy, z_base), segs=8, rot_offset=math.pi / 8.0, smooth=False)

    # Main octagonal drum wall
    c.lathe("SR_Cantera", [(r_drum, 1.0), (r_drum, z_drum_top - z_base - 0.75)],
            center=(cx, cy, z_base), segs=8, rot_offset=math.pi / 8.0, smooth=False, uv_scale=0.18)

    # 8 arched glazed drum windows + broken curved pediments + 8 pairs of ringed corner half-columns!
    for i in range(8):
        # Face midpoint angle
        ang_f = (2.0 * math.pi * i / 8.0)
        nx, ny = math.cos(ang_f), math.sin(ang_f)
        ap = r_drum * math.cos(math.pi / 8.0)  # distance to flat octagonal face
        fx, fy = cx + nx * (ap + 0.04), cy + ny * (ap + 0.04)
        rot_z = ang_f - math.pi * 0.5
        # Molded window surround
        c.box("SR_Cantera", (fx, fy, 22.85), (2.25, 0.36, 3.65), rot_z=rot_z)
        # Dark recessed arched glazing
        c.box("SR_WindowGlass", (fx + nx * 0.12, fy + ny * 0.12, 22.80), (1.35, 0.18, 2.75), rot_z=rot_z)
        # Iron cross muntins
        c.box("SR_Iron", (fx + nx * 0.22, fy + ny * 0.22, 22.80), (0.06, 0.05, 2.70), rot_z=rot_z)
        c.box("SR_Iron", (fx + nx * 0.22, fy + ny * 0.22, 23.05), (1.32, 0.05, 0.06), rot_z=rot_z)
        # Ornate curved pediment cap over drum window
        c.box("SR_CanteraLight", (fx + nx * 0.18, fy + ny * 0.18, 24.85), (2.75, 0.44, 0.36), rot_z=rot_z)

        # Corner angle (between faces): paired ringed/banded baroque half-columns (Exterior_01.jpg!)
        ang_c = (2.0 * math.pi * i / 8.0) + math.pi / 8.0
        tx, ty = -math.sin(ang_c), math.cos(ang_c)
        for off in (-0.42, 0.42):
            col_x = cx + math.cos(ang_c) * (r_drum + 0.12) + tx * off
            col_y = cy + math.sin(ang_c) * (r_drum + 0.12) + ty * off
            ring_prof = []
            for k in range(4):
                zk = 1.65 + k * 1.42
                ring_prof.extend([(0.24, zk), (0.41, zk + 0.36), (0.24, zk + 0.84)])
            c.lathe("SR_Cantera", ring_prof, center=(col_x, col_y, z_base), segs=6, smooth=True)
        # Miniature corner pinnacle perched on drum cornice above ringed column pair!
        px = cx + math.cos(ang_c) * (r_drum + 0.28)
        py = cy + math.sin(ang_c) * (r_drum + 0.28)
        add_pinnacle(c, px, py, z_drum_top, scale=0.46)

    # Heavy projecting octagonal drum entablature cornice
    c.lathe("SR_Cantera", [(r_drum + 0.12, z_drum_top - z_base - 0.80), (r_drum + 0.62, z_drum_top - z_base - 0.38),
                           (r_drum + 0.66, z_drum_top - z_base)],
            center=(cx, cy, z_base), segs=8, rot_offset=math.pi / 8.0, smooth=False)

    # 8-gore terracotta-salmon media naranja shell mapped EXACTLY gore-by-gore onto sr_dome_gore_512.jpg!
    shell_prof = [
        (5.45, 26.20),
        (5.32, 27.55),
        (4.92, 29.05),
        (4.24, 30.65),
        (3.26, 32.15),
        (2.14, 33.40),
        (1.42, 34.25),
    ]
    bm_s, uv_s = c.get("SR_DomeShell")
    n_ring = len(shell_prof)
    for g in range(8):
        a0 = (2.0 * math.pi * g / 8.0) - math.pi / 8.0
        a1 = (2.0 * math.pi * (g + 1) / 8.0) - math.pi / 8.0
        # Build 2 columns of vertices per gore so each gore gets clean isolated [0..1] UVs!
        col0 = []
        col1 = []
        for r, z in shell_prof:
            col0.append(bm_s.verts.new((cx + math.cos(a0) * r, cy + math.sin(a0) * r, z)))
            col1.append(bm_s.verts.new((cx + math.cos(a1) * r, cy + math.sin(a1) * r, z)))
        for i in range(n_ring - 1):
            v0 = i / (n_ring - 1)
            v1 = (i + 1) / (n_ring - 1)
            f = bm_s.faces.new((col0[i], col1[i], col1[i + 1], col0[i + 1]))
            f.smooth = True
            for lp, uvc in zip(f.loops, ((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1))):
                lp[uv_s].uv = uvc

        # Projecting carved rose-cantera rib along each ridge angle a0!
        bm_rib, uv_rib = c.get("SR_Cantera")
        ang_m = a0
        tx, ty = -math.sin(ang_m), math.cos(ang_m)
        rx_n, ry_n = math.cos(ang_m), math.sin(ang_m)
        rib_hw = 0.22
        l_in, r_in, l_out, r_out = [], [], [], []
        for r, z in shell_prof:
            # Slightly inset inner base + bold proud outer rib spine
            l_in.append(bm_rib.verts.new((cx + rx_n * (r - 0.12) - tx * rib_hw, cy + ry_n * (r - 0.12) - ty * rib_hw, z)))
            r_in.append(bm_rib.verts.new((cx + rx_n * (r - 0.12) + tx * rib_hw, cy + ry_n * (r - 0.12) + ty * rib_hw, z)))
            l_out.append(bm_rib.verts.new((cx + rx_n * (r + 0.28) - tx * (rib_hw * 0.72), cy + ry_n * (r + 0.28) - ty * (rib_hw * 0.72), z)))
            r_out.append(bm_rib.verts.new((cx + rx_n * (r + 0.28) + tx * (rib_hw * 0.72), cy + ry_n * (r + 0.28) + ty * (rib_hw * 0.72), z)))
        for i in range(n_ring - 1):
            for q in (
                (l_out[i], r_out[i], r_out[i + 1], l_out[i + 1]),
                (l_in[i], l_out[i], l_out[i + 1], l_in[i + 1]),
                (r_out[i], r_in[i], r_in[i + 1], r_out[i + 1]),
            ):
                rf = bm_rib.faces.new(q)
                rf.smooth = True
                box_uv(rf, uv_rib, scale=0.35)

    # Octagonal lantern (hollow open arches + mini ribbed domelet + patriarchal cross!)
    c.lathe("SR_Cantera", [(1.68, 34.10), (1.68, 34.72), (1.42, 34.90)], center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)
    for i in range(8):
        ang = (2.0 * math.pi * i / 8.0) + math.pi / 8.0
        c.box("SR_Cantera", (cx + math.cos(ang) * 1.28, cy + math.sin(ang) * 1.28, 35.85), (0.36, 0.36, 2.00), rot_z=ang)
    # Dark inner lantern glass shaft so open arches look rich at night & day
    c.lathe("SR_WindowGlass", [(0.86, 34.80), (0.86, 36.75)], center=(cx, cy, 0.0), segs=8, smooth=True)
    # Lantern cornice & ribbed cap domelet
    c.lathe("SR_Cantera", [(1.58, 36.75), (1.72, 37.00), (1.35, 37.20), (0.98, 37.62), (0.32, 37.98), (0.0, 38.08)],
            center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=True)
    add_cross(c, cx, cy, 38.00, height=1.65, double_bar=True)


def build_santa_rosa() -> list[bpy.types.Object]:
    reset_scene()

    mats = {
        "SR_Walls": make_pbr_mat("SRStuccoMat", diff="sr_stucco_512.jpg", nor="sr_stucco_nor_256.jpg", roughness=0.90, nor_strength=0.45),
        "SR_FacadeArt": make_pbr_mat("SRFacadeArtMat", diff="sr_facade_atlas_512.jpg", roughness=0.88, repeat=False),
        "SR_ArchField": make_pbr_mat("SRArchFieldMat", diff="sr_arch_field_256.jpg", roughness=0.86, repeat=False),
        "SR_Cantera": make_pbr_mat("SRCanteraMat", diff="sr_cantera_512.jpg", nor="sr_cantera_nor_256.jpg", roughness=0.82, nor_strength=0.72),
        "SR_CanteraLight": make_pbr_mat("SRCanteraLightMat", diff="sr_cantera_light_256.jpg", roughness=0.84),
        "SR_BotarelSculpt": make_pbr_mat("SRMascaronMat", diff="sr_mascaron_256.jpg", roughness=0.78, repeat=False),
        "SR_DomeShell": make_pbr_mat("SRDomeShellMat", diff="sr_dome_gore_512.jpg", rough_map="sr_dome_rough_64x128.jpg", roughness=1.0, specular_ior=0.48, repeat=False),
        "SR_TowerBulb": make_pbr_mat("SRTowerSlateMat", diff="sr_slate_256.jpg", roughness=0.46, specular_ior=0.48),
        "SR_AtriumStairs": make_pbr_mat("SRAtriumMat", diff="sr_atrium_512.jpg", nor="sr_atrium_nor_256.jpg", roughness=0.82, nor_strength=0.60),
        "SR_WoodDoors": make_pbr_mat("SRWoodDoorMat", diff="sr_door_256.jpg", roughness=0.74, repeat=False),
        "SR_ClockDial": make_pbr_mat("SRClockDialMat", diff="sr_clock_256.jpg", roughness=0.62, repeat=False),
        "SR_Iron": make_pbr_mat("SRIronMat", color=(0.04, 0.042, 0.048), roughness=0.38, metallic=0.86),
        "SR_Bronze": make_pbr_mat("SRBronzeMat", color=(0.28, 0.21, 0.14), roughness=0.40, metallic=0.80),
        "SR_WindowGlass": make_pbr_mat("SRWindowDarkMat", color=(0.025, 0.032, 0.048), roughness=0.22, metallic=0.15, specular_ior=0.60),
    }

    c = Collector()

    # 1. Buried foundation skirt across ENTIRE footprint (nave + atrium + steps) — NEVER floats!
    # Main nave foundation: -29.10..+29.05 x -8.17..+8.15, buried to -2.20
    c.box("SR_Cantera", (0.5 * (CORE_X0 + CORE_X1), 0.5 * (CORE_YS + CORE_YN), 0.5 * (SKIRT_Z + ATRIUM_Z)),
          (CORE_X1 - CORE_X0, CORE_YN - CORE_YS, ATRIUM_Z - SKIRT_Z), omit_bottom=True)

    # 2. ATRIUM PLATFORM & CONTINUOUS NORTH STEPS (lz=-11.90..-8.15 -> by=+8.15..+11.90)
    # West/Center elevated atrium (-29.10 .. +22.90, height +0.85 m)
    w_atr_x0, w_atr_x1 = CORE_X0, 22.90
    w_atr_xc = 0.5 * (w_atr_x0 + w_atr_x1)
    w_atr_w = w_atr_x1 - w_atr_x0
    # Solid atrium slab buried down to -2.20 m
    c.box("SR_AtriumStairs", (w_atr_xc, 0.5 * (CORE_YN + ATRIUM_YN), 0.5 * (SKIRT_Z + ATRIUM_Z)),
          (w_atr_w, ATRIUM_YN - CORE_YN, ATRIUM_Z - SKIRT_Z), uv_scale=0.32, omit_bottom=True)

    # 4 continuous north steps descending from ATRIUM_YN (+10.45, z=+0.85) to STEPS_YN (+11.90, z=+0.00)!
    # Riser 0 sits buried down to -2.20 m so ground slope never reveals a gap!
    n_steps = 4
    run_per = (STEPS_YN - ATRIUM_YN) / n_steps  # 0.3625 m tread depth
    for s in range(n_steps):
        top_z = ATRIUM_Z - (s + 1) * (ATRIUM_Z / (n_steps + 1))  # 0.68, 0.51, 0.34, 0.17
        y_a = ATRIUM_YN + s * run_per
        y_b = y_a + run_per
        z_bot = SKIRT_Z if s == n_steps - 1 else (top_z - 0.35)
        c.box("SR_AtriumStairs", (w_atr_xc, 0.5 * (y_a + y_b), 0.5 * (z_bot + top_z)),
              (w_atr_w, run_per, top_z - z_bot), uv_scale=0.35, omit_bottom=True)

    # East tower apron (22.90 .. 29.05): sits slightly lower (+0.42 m) w/ 2 broad low steps!
    e_atr_x0, e_atr_x1 = 22.90, CORE_X1
    e_atr_xc = 0.5 * (e_atr_x0 + e_atr_x1)
    e_atr_w = e_atr_x1 - e_atr_x0
    c.box("SR_AtriumStairs", (e_atr_xc, 0.5 * (CORE_YN + ATRIUM_YN), 0.5 * (SKIRT_Z + TOWER_APRON_Z)),
          (e_atr_w, ATRIUM_YN - CORE_YN, TOWER_APRON_Z - SKIRT_Z), uv_scale=0.32, omit_bottom=True)
    # 2 broad steps in front of tower apron
    for s in range(2):
        top_z = TOWER_APRON_Z - (s + 1) * 0.14  # 0.28, 0.14
        y_a = ATRIUM_YN + s * 0.725
        y_b = y_a + 0.725
        z_bot = SKIRT_Z if s == 1 else -0.20
        c.box("SR_AtriumStairs", (e_atr_xc, 0.5 * (y_a + y_b), 0.5 * (z_bot + top_z)),
              (e_atr_w, 0.725, top_z - z_bot), uv_scale=0.35, omit_bottom=True)

    # 8 squat carved square stone bollards (mojoneras) along atrium step edge (Santa_Rosa_del_Viterbo_Queretaro.JPG!)
    for mx in (-27.8, -22.5, -18.0, -12.4, -6.9, -4.4, 2.2, 16.5):
        c.box("SR_CanteraLight", (mx, ATRIUM_YN - 0.10, ATRIUM_Z + 0.30), (0.44, 0.44, 0.60), omit_bottom=True)
        c.box("SR_CanteraLight", (mx, ATRIUM_YN - 0.10, ATRIUM_Z + 0.63), (0.50, 0.50, 0.08))

    # 3. MAIN NAVE BODY (ivory-cream stucco #e6dccb, 58.15 x 16.32 m, height 18.40 m)
    # West face inset 0.05 m (-29.05) so west rose zócalo & pilasters sit proud at -29.10 with ZERO z-fighting!
    c.box("SR_Walls", (0.5 * ((CORE_X0 + 0.05) + CORE_X1), 0.5 * (CORE_YS + CORE_YN), 0.5 * (ATRIUM_Z + NAVE_H)),
          (CORE_X1 - (CORE_X0 + 0.05), CORE_YN - CORE_YS, NAVE_H - ATRIUM_Z), uv_scale=0.14, omit_bottom=True, omit_top=True)

    # Projecting Bay 5 wall (+0.50 m north: bx = -20.00 .. -4.85)
    b5_x0, b5_x1 = -20.00, -4.85
    c.box("SR_Walls", (0.5 * (b5_x0 + b5_x1), 0.5 * (CORE_YN + BAY5_YN), 0.5 * (ATRIUM_Z + NAVE_H)),
          (b5_x1 - b5_x0, BAY5_YN - CORE_YN, NAVE_H - ATRIUM_Z), uv_scale=0.14, omit_bottom=True, omit_top=True)

    # Rose-brown cantera zócalo / wainscot running along north, west, east & upper south base!
    # North zócalo Bay 0..4 (height 1.36 m -> top 2.21 m)
    c.box("SR_Cantera", (0.5 * (b5_x1 + CORE_X1), CORE_YN + 0.06, ATRIUM_Z + 0.68), (CORE_X1 - b5_x1, 0.16, 1.36), omit_bottom=True)
    # Taller rose zócalo Bay 5 (top 2.77 m)
    c.box("SR_Cantera", (0.5 * (b5_x0 + b5_x1), BAY5_YN + 0.06, ATRIUM_Z + 0.96), (b5_x1 - b5_x0, 0.16, 1.92), omit_bottom=True)
    # Taller rose zócalo Bay 6 (-29.10..-20.00, top 2.77 m) & matching west wall flush at -29.10!
    c.box("SR_Cantera", (0.5 * (CORE_X0 + b5_x0), CORE_YN + 0.06, ATRIUM_Z + 0.96), (b5_x0 - CORE_X0, 0.16, 1.92), omit_bottom=True)
    c.box("SR_Cantera", (CORE_X0 + 0.10, 0.5 * (CORE_YS + CORE_YN), 0.5 * (SKIRT_Z + 2.77)),
          (0.20, CORE_YN - CORE_YS, 2.77 - SKIRT_Z), omit_bottom=True)

    # 4. MAIN PERIMETER CORNICE (18.40 m) & VISIBLE CRIMSON ROOF (18.66 m — drone 2023!)
    # Strictly flush at west X=-29.10 (zero overhang toward Ezequiel Montes!)
    c.box("SR_Cantera", (0.5 * (CORE_X0 + CORE_X1) + 0.02, 0.5 * (CORE_YS + CORE_YN), NAVE_H - 0.36),
          (CORE_X1 - CORE_X0 + 0.04, CORE_YN - CORE_YS + 0.26, 0.72), omit_top=True)
    c.box("SR_CanteraLight", (0.5 * (CORE_X0 + CORE_X1) + 0.04, 0.5 * (CORE_YS + CORE_YN), NAVE_H + 0.10),
          (CORE_X1 - CORE_X0 + 0.08, CORE_YN - CORE_YS + 0.34, 0.24))
    # Bay 5 cornice projection
    c.box("SR_Cantera", (0.5 * (b5_x0 + b5_x1), BAY5_YN + 0.16, NAVE_H - 0.36), (b5_x1 - b5_x0 + 0.24, 0.36, 0.72), omit_top=True)
    c.box("SR_CanteraLight", (0.5 * (b5_x0 + b5_x1), BAY5_YN + 0.20, NAVE_H + 0.10), (b5_x1 - b5_x0 + 0.32, 0.44, 0.24))
    # Flat crimson red waterproofed roof slab sitting PROUD at z=18.64 m inside balustrade (matches drone 2023!)
    c.quad_atlas("SR_ArchField", [(CORE_X0 + 0.35, CORE_YS + 0.35, NAVE_H + 0.26),
                                  (CORE_X1 - 0.35, CORE_YS + 0.35, NAVE_H + 0.26),
                                  (CORE_X1 - 0.35, CORE_YN - 0.35, NAVE_H + 0.26),
                                  (CORE_X0 + 0.35, CORE_YN - 0.35, NAVE_H + 0.26)],
                 UV_ROOF_CRIMSON)

    # 5. SCULPTED 3D SCALLOPED BALUSTRADE / CRESTERÍA (y=18.4..20.1 m) + 11 PINNACLES!
    def add_balustrade_run(p0: tuple[float, float], p1: tuple[float, float], z_b: float) -> None:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(dx, dy)
        yaw = math.atan2(dy, dx)
        mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        c.box("SR_CanteraLight", (mx, my, z_b + 0.22), (ln, 0.46, 0.44), rot_z=yaw, omit_bottom=True)
        c.box("SR_CanteraLight", (mx, my, z_b + 1.50), (ln, 0.42, 0.24), rot_z=yaw)
        # Compact balusters spaced ~1.30 m (clean solid silhouette, minimal tris/verts!)
        cnt = max(2, int(ln // 1.30))
        for k in range(cnt):
            t = (k + 0.5) / cnt
            bx = p0[0] + dx * t
            by = p0[1] + dy * t
            c.bar("SR_CanteraLight", (bx, by, z_b + 0.92), (0.34, 0.34, 0.96), smooth=True, omit_caps=True)

    # Skip tower footprint (+22.9..+29.05) along north edge
    add_balustrade_run((CORE_X0 + 0.35, CORE_YN - 0.15), (b5_x0, CORE_YN - 0.15), NAVE_H + 0.20)
    add_balustrade_run((b5_x0, BAY5_YN - 0.15), (b5_x1, BAY5_YN - 0.15), NAVE_H + 0.20)
    add_balustrade_run((b5_x1, CORE_YN - 0.15), (22.90, CORE_YN - 0.15), NAVE_H + 0.20)
    add_balustrade_run((CORE_X0 + 0.22, CORE_YS + 0.22), (CORE_X0 + 0.22, CORE_YN - 0.15), NAVE_H + 0.20)
    add_balustrade_run((CORE_X1 - 0.22, CORE_YS + 0.22), (CORE_X1 - 0.22, CORE_YN - 0.15), NAVE_H + 0.20)
    add_balustrade_run((CORE_X0 + 0.22, CORE_YS + 0.22), (CORE_X1 - 0.22, CORE_YS + 0.22), NAVE_H + 0.20)

    # 7 prominent north pinnacles + 4 side/south corner pinnacles (exact drone photo count!)
    for px, py in [
        (-28.60, CORE_YN - 0.10), (-20.00, BAY5_YN - 0.05), (-4.85, BAY5_YN - 0.05),
        (2.25, CORE_YN - 0.05), (8.65, CORE_YN - 0.05), (17.55, CORE_YN - 0.05), (22.60, CORE_YN - 0.05),
        (-28.60, CORE_YS + 0.30), (-12.40, CORE_YS + 0.30), (10.0, CORE_YS + 0.30), (28.60, CORE_YS + 0.30),
    ]:
        add_pinnacle(c, px, py, NAVE_H + 1.05, scale=1.0)

    # 6. FAUX-ASHLAR PILASTERS, TERRACOTTA DIAMOND FRIEZES & CANNON GARGOYLES
    north_pilasters = [
        (-28.25, CORE_YN + 0.08, 1.45, 2.77),
        (-20.05, BAY5_YN + 0.08, 1.25, 2.77),
        (-4.80,  BAY5_YN + 0.08, 1.25, 2.77),
        (2.25,   CORE_YN + 0.08, 1.42, 2.21),
        (8.65,   CORE_YN + 0.08, 1.42, 2.21),
        (17.55,  CORE_YN + 0.08, 1.42, 2.21),
        (22.90,  CORE_YN + 0.08, 1.15, 2.21),
    ]
    for px, py, pw, z_zoc in north_pilasters:
        # Solid rose-cantera plinth base under every pilaster down to atrium (zero floating gap!)
        c.box("SR_Cantera", (px, py, 0.5 * (ATRIUM_Z + z_zoc)), (pw + 0.08, 0.28, z_zoc - ATRIUM_Z), omit_bottom=True)
        # Faux-ashlar shaft seats directly into top of zócalo (0.04 m overlap)
        z_start = z_zoc - 0.04
        c.ashlar_strip("SR_FacadeArt", px, py, z_start, NAVE_H - 0.72, pw, 0.24, face_normal="N", uv_rect=UV_ASHLAR, repeat_z_m=2.8)
        # Vertical terracotta diamond band starts flush on top of zócalo!
        za = z_zoc + 0.02
        while za < NAVE_H - 1.15:
            zb = min(NAVE_H - 1.05, za + 2.4)
            c.quad_atlas("SR_FacadeArt", [(px - 0.24, py + 0.14, za), (px + 0.24, py + 0.14, za),
                                          (px + 0.24, py + 0.14, zb), (px - 0.24, py + 0.14, zb)], UV_DIAMOND, flip=True)
            za = zb
        # Projecting stone cannon gargoyle on upper pilaster (skip bay5 corners hidden by urns/buttresses)
        if px in (-28.25, 2.25, 8.65, 17.55, 22.90):
            c.box("SR_Cantera", (px, py + 0.78, NAVE_H - 1.70), (0.28, 1.65, 0.24), rot_x=-0.16)
            c.box("SR_Cantera", (px, py + 1.56, NAVE_H - 1.84), (0.34, 0.22, 0.30))

    # Corner faux-ashlar pilasters wrapping West, East & South walls! (West strictly >= CORE_X0 -29.10, proud of SR_Walls -29.05!)
    c.ashlar_strip("SR_FacadeArt", CORE_X0 + 0.10, CORE_YN - 0.80, 2.74, NAVE_H - 0.72, 0.20, 1.55, face_normal="W", uv_rect=UV_ASHLAR, repeat_z_m=2.8)
    c.ashlar_strip("SR_FacadeArt", CORE_X0 + 0.10, CORE_YS + 0.80, 2.74, NAVE_H - 0.72, 0.20, 1.55, face_normal="W", uv_rect=UV_ASHLAR, repeat_z_m=2.8)
    c.ashlar_strip("SR_FacadeArt", CORE_X1 - 0.08, CORE_YS + 0.80, 2.65, NAVE_H - 0.72, 0.20, 1.55, face_normal="E", uv_rect=UV_ASHLAR, repeat_z_m=2.8)
    for sx_p in (-20.0, -4.85, 8.65, 22.9):
        c.ashlar_strip("SR_FacadeArt", sx_p, CORE_YS - 0.08, 9.5, NAVE_H - 0.72, 1.30, 0.22, face_normal="S", uv_rect=UV_ASHLAR, repeat_z_m=2.8)

    # 7. BAYS 1, 2, 6 & SIDE/REAR WINDOWS
    # Bay 1 (+17.55..+22.90, center +20.225): 2 stacked rectangular grated windows
    add_grated_window(c, 20.225, CORE_YN, 5.45, 2.05, 3.00, normal="N")
    add_grated_window(c, 20.225, CORE_YN, 13.00, 1.95, 2.65, normal="N")
    # Bay 2 (+8.65..+17.55, center +13.10): 2 stacked rectangular grated windows
    add_grated_window(c, 13.10, CORE_YN, 5.45, 2.15, 3.05, normal="N")
    add_grated_window(c, 13.10, CORE_YN, 13.00, 2.05, 2.65, normal="N")
    # Bay 6 (-29.10..-20.00, center -24.55): 1 SINGLE upper window (drone 2023!)
    add_grated_window(c, -24.55, CORE_YN, 13.05, 2.25, 2.75, normal="N")
    # West end wall facing Ezequiel Montes (Calle_Ezequiel_Montes.jpg!)
    add_grated_window(c, 0.0, CORE_X0, 13.05, 2.25, 2.75, normal="W")
    # Upper South clerestory windows (visible above CEART roof z=9.4 m!)
    for swx in (-24.0, -12.4, -1.3, 5.45, 13.1, 20.2):
        add_grated_window(c, swx, CORE_YS, 13.30, 1.85, 2.25, normal="S")

    # 8. BAYS 3 & 4 — TWIN BAROQUE PORTALS (San Francisco + Santa Rosa) + scrolled upper windows!
    add_twin_portal(c, 5.45, CORE_YN, ATRIUM_Z)
    add_grated_window(c, 5.45, CORE_YN, 13.20, 1.95, 2.45, normal="N", with_scroll=True)
    add_twin_portal(c, -1.30, CORE_YN, ATRIUM_Z)
    add_grated_window(c, -1.30, CORE_YN, 13.20, 1.95, 2.45, normal="N", with_scroll=True)

    # 9. BAY 5 — GRAND RECESSED ARCH, PAINTED TYMPANUM, 2 BOTARELES INVERTIDOS & CROSSING DOME!
    # Square 9.85 x 9.85 m arch panel (true circular voussoirs!) + straight lower pier extension!
    c.quad_atlas("SR_ArchField", [(-17.35, BAY5_YN + 0.04, 6.60), (-7.50, BAY5_YN + 0.04, 6.60),
                                  (-7.50, BAY5_YN + 0.04, 16.45), (-17.35, BAY5_YN + 0.04, 16.45)],
                 UV_ARCH_SQ, flip=True)
    c.quad_atlas("SR_ArchField", [(-17.35, BAY5_YN + 0.04, 2.75), (-7.50, BAY5_YN + 0.04, 2.75),
                                  (-7.50, BAY5_YN + 0.04, 6.60), (-17.35, BAY5_YN + 0.04, 6.60)],
                 UV_ARCH_LEGS, flip=True)
    # 3D projecting semicircular arch molding rim hugging outer voussoirs EXACTLY (center z=11.525, r=4.35)!
    bm_m, uv_m = c.get("SR_CanteraLight")
    r_arch = 4.35
    for k in range(16):
        a0 = math.pi * (k / 16.0)
        a1 = math.pi * ((k + 1) / 16.0)
        p0 = (-12.425 + math.cos(a0) * r_arch, BAY5_YN + 0.06, 11.525 + math.sin(a0) * r_arch)
        p1 = (-12.425 + math.cos(a1) * r_arch, BAY5_YN + 0.06, 11.525 + math.sin(a1) * r_arch)
        p2 = (-12.425 + math.cos(a1) * (r_arch + 0.36), BAY5_YN + 0.24, 11.525 + math.sin(a1) * (r_arch + 0.36))
        p3 = (-12.425 + math.cos(a0) * (r_arch + 0.36), BAY5_YN + 0.24, 11.525 + math.sin(a0) * (r_arch + 0.36))
        f = bm_m.faces.new([bm_m.verts.new(p) for p in (p0, p1, p2, p3)])
        f.normal_update()
        if f.normal.y < 0.0:
            f.normal_flip()
        f.smooth = True
        box_uv(f, uv_m, scale=0.35)
    # High window centered inside the grand arch crown (sill clearly above wavy ribbon!)
    add_grated_window(c, -12.425, BAY5_YN + 0.04, 13.05, 2.05, 2.55, normal="N")

    # EXACTLY 2 monumental curled botareles invertidos at localX = -6.9 and -18.0!
    add_botarel(c, -6.90, BAY5_YN, ATRIUM_Z)
    add_botarel(c, -18.00, BAY5_YN, ATRIUM_Z)

    # Octagonal crossing dome rising directly behind Bay 5 (sits cleanly on crimson roof z=18.66)!
    build_crossing_dome(c, -12.425, 0.0, NAVE_H + 0.26)

    # 10. BAY 0 — BELL TOWER (bx=+22.90..+29.05, center +25.975, by=+5.20, 6.15 x 6.15 m)!
    tx, ty = 25.975, 5.20
    tw = 6.15
    # Solid lower tower shaft rising cleanly from atrium apron up to cornice (18.40 m)
    c.box("SR_Walls", (tx, ty, 0.5 * (TOWER_APRON_Z + NAVE_H)), (tw, tw + 0.45, NAVE_H - TOWER_APRON_Z), omit_bottom=True)
    # Corner faux-ashlar pilasters on tower shaft N & E faces + diamond trim
    c.ashlar_strip("SR_FacadeArt", tx - tw * 0.5 + 0.65, ty + tw * 0.5 + 0.28, TOWER_APRON_Z + 1.35, NAVE_H - 0.72, 1.15, 0.16, face_normal="N", uv_rect=UV_ASHLAR, repeat_z_m=2.6)
    c.ashlar_strip("SR_FacadeArt", tx + tw * 0.5 - 0.65, ty + tw * 0.5 + 0.28, TOWER_APRON_Z + 1.35, NAVE_H - 0.72, 1.15, 0.16, face_normal="N", uv_rect=UV_ASHLAR, repeat_z_m=2.6)
    c.ashlar_strip("SR_FacadeArt", tx + tw * 0.5 + 0.06, ty + tw * 0.5 - 0.45, TOWER_APRON_Z + 1.35, NAVE_H - 0.72, 0.16, 1.15, face_normal="E", uv_rect=UV_ASHLAR, repeat_z_m=2.6)
    # Rose zócalo around tower base
    c.box("SR_Cantera", (tx, ty, 0.5 * (TOWER_APRON_Z + 1.75)), (tw + 0.18, tw + 0.62, 1.75 - TOWER_APRON_Z), omit_bottom=True)
    # Quatrefoil oculus low on north face (Exterior_04.jpg!) + tiny high peep window
    c.box("SR_Cantera", (tx, ty + tw * 0.5 + 0.28, 5.20), (1.75, 0.22, 1.75))
    c.disc_faced("SR_WindowGlass", (tx, ty + tw * 0.5 + 0.36, 5.20), 0.62, normal="N", segs=8, thickness=0.06)
    c.box("SR_Iron", (tx, ty + tw * 0.5 + 0.44, 5.20), (1.18, 0.05, 0.06))
    c.box("SR_Iron", (tx, ty + tw * 0.5 + 0.44, 5.20), (0.06, 0.05, 1.18))
    add_grated_window(c, tx, ty + tw * 0.5 + 0.23, 12.60, 0.75, 1.05, normal="N")

    # Tower base cornice band
    c.box("SR_Cantera", (tx, ty, 18.65), (tw + 0.68, tw + 0.88, 0.58))
    c.box("SR_CanteraLight", (tx, ty, 19.04), (tw + 0.92, tw + 1.08, 0.22))

    # Tier 1 Clock Plinth (19.15 .. 20.65) + 3 monumental Roman clock dials (N, E, W!)
    c.box("SR_Cantera", (tx, ty, 19.90), (5.55, 5.55, 1.50))
    for dir_k, cp in [("N", (tx, ty + 2.78, 19.95)), ("E", (tx + 2.78, ty, 19.95)), ("W", (tx - 2.78, ty, 19.95))]:
        c.disc_faced("SR_ClockDial", cp, 0.88, normal=dir_k, segs=16, thickness=0.10)

    # Tier 1 hollow open belfry (20.65 .. 24.30)
    add_open_belfry_tier(c, tx, ty, 20.65, 24.30, width=5.45, pier_w=1.22, arch_w=2.45, arch_h=3.00, bell_scale=1.05)
    c.box("SR_Cantera", (tx, ty, 24.50), (6.05, 6.05, 0.46))
    c.box("SR_CanteraLight", (tx, ty, 24.82), (6.28, 6.28, 0.22))

    # Tier 2 hollow open belfry (24.90 .. 28.95)
    add_open_belfry_tier(c, tx, ty, 24.90, 28.95, width=4.45, pier_w=1.02, arch_w=1.95, arch_h=3.15, bell_scale=0.82)
    c.box("SR_Cantera", (tx, ty, 29.18), (5.05, 5.05, 0.46))
    c.box("SR_CanteraLight", (tx, ty, 29.48), (5.25, 5.25, 0.18))
    # 4 corner tiny belfry finials
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_pinnacle(c, tx + sx * 2.25, ty + sy * 2.25, 29.55, scale=0.34)

    # Iconic dark slate-grey bulbous Moorish ogee cupola (softer waist, Exterior_04.jpg!)
    bulb_prof = [
        (1.94, 29.55), (2.28, 30.05), (2.40, 30.65), (2.16, 31.30), (1.98, 31.82),
        (2.42, 32.55), (2.44, 33.15), (1.96, 33.72), (1.42, 34.15), (1.16, 34.45),
    ]
    c.lathe("SR_TowerBulb", bulb_prof, center=(tx, ty, 0.0), segs=16, lobe_count=8, lobe_amp=0.050, uv_scale=0.35, smooth=True)

    # Tall crocketed octagonal stone spire (34.40 .. 40.00, pale buff #c7c0b5!)
    spire_prof = [
        (1.42, 34.38), (1.28, 34.72), (1.36, 34.86), (1.12, 35.48), (1.20, 35.62),
        (0.92, 36.42), (1.00, 36.56), (0.72, 37.38), (0.80, 37.52), (0.48, 38.45),
        (0.56, 38.58), (0.28, 39.42), (0.14, 39.92), (0.24, 40.10), (0.0, 40.28),
    ]
    c.lathe("SR_CanteraLight", spire_prof, center=(tx, ty, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)

    # Wrought-iron tower cross (top = 42.0 m!)
    add_cross(c, tx, ty, 40.20, height=1.80, double_bar=False)

    objs = c.build(mats)
    return objs


def export_glb_and_footprint(objs: list[bpy.types.Object]) -> dict:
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
        mesh_stats.append({"name": o.name, "material": o.data.materials[0].name, "tris": tris, "verts": verts})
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
        export_image_quality=80,
    )

    # Compute exact glTF bounds from Blender vertices (x, z, -y)
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    xs = [p.x for p in pts]
    ys_gltf = [p.z for p in pts]
    zs_gltf = [-p.y for p in pts]

    # Exact local footprint rectangle of built geometry (clamped to actual vertex extents)
    local_rect = [
        [round(min(xs), 3), round(min(zs_gltf), 3)],
        [round(max(xs), 3), round(min(zs_gltf), 3)],
        [round(max(xs), 3), round(max(zs_gltf), 3)],
        [round(min(xs), 3), round(max(zs_gltf), 3)],
    ]

    survey = json.loads(SURVEY_PATH.read_text(encoding="utf-8"))
    ox, oz = survey["origin"]["x"], survey["origin"]["z"]
    rot = survey["rotationY"]
    cr, sr = math.cos(rot), math.sin(rot)
    world_rect = [
        [round(ox + lx * cr + lz * sr, 3), round(oz - lx * sr + lz * cr, 3)]
        for lx, lz in local_rect
    ]

    size_b = OUT_GLB.stat().st_size
    n_tex = len(list(bpy.data.images))
    stats = {
        "heroId": "santa_rosa_viterbo",
        "glbPath": "public/models/santa_rosa_viterbo.glb",
        "origin": {"x": ox, "z": oz},
        "rotationY": rot,
        "footprintLocalXZ": local_rect,
        "worldXZ": world_rect,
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
        "boundsGltf": {
            "x": [round(min(xs), 3), round(max(xs), 3)],
            "y": [round(min(ys_gltf), 3), round(max(ys_gltf), 3)],
            "z": [round(min(zs_gltf), 3), round(max(zs_gltf), 3)],
        },
    }
    OUT_FOOTPRINT.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(
        f"[SANTA_ROSA] {OUT_GLB.name}: {size_b:,d} B ({size_b/1024:.1f} KB) | "
        f"{total_tris:,d} tris | {total_verts:,d} verts | {len(objs)} meshes | {n_tex} textures"
    )
    print(
        f"[BOUNDS glTF] X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys_gltf):.2f},{max(ys_gltf):.2f}] Z[{min(zs_gltf):.2f},{max(zs_gltf):.2f}]"
    )
    return stats


def render_inspections() -> None:
    """Render 4+ inspection PNGs from distinct angles directly into BRAIN_DIR."""
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "Standard"

    # Bright warm daylight sky so colors, murals & stairs read cleanly
    world = bpy.data.worlds.new("SRInspectWorld")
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
    ramp.color_ramp.elements[0].color = (0.86, 0.80, 0.72, 1.0)
    ramp.color_ramp.elements[1].position = 0.48
    ramp.color_ramp.elements[1].color = (0.34, 0.56, 0.84, 1.0)
    wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Warm sun from NE illuminating main North facade (+Y) clearly!
    for name, rot, col, energy in (
        ("KeySun", (math.radians(-52), 0.0, math.radians(-148)), (1.0, 0.94, 0.85), 3.3),
        ("FillSun", (math.radians(-55), 0.0, math.radians(38)), (0.64, 0.74, 0.96), 0.9),
    ):
        ld = bpy.data.lights.new(name, type="SUN")
        ld.color = col
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    # Preview-only street ground plane at z=0.02 m
    bpy.ops.mesh.primitive_plane_add(size=180.0, location=(0.0, 0.0, 0.02))
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("PreviewStreet")
    gm.use_nodes = True
    bsdf = gm.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.32, 0.31, 0.30, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    gnd.data.materials.append(gm)

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 28.0
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    scene.camera = co

    shots = [
        ("sr_inspect_tower_closeup.png", (36.5, 22.0, 23.0), (26.0, 5.2, 26.2)),
        ("sr_inspect_tower_dome.png", (42.0, 52.0, 24.0), (6.0, 4.0, 21.5)),
    ]
    for fname, pos, tgt in shots:
        co.location = Vector(pos)
        co.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        out = RENDER_DIR / fname
        scene.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] {out} ({out.stat().st_size:,d} bytes)")


def main() -> None:
    objs = build_santa_rosa()
    export_glb_and_footprint(objs)
    if os.environ.get("SKIP_RENDERS") != "1":
        render_inspections()


if __name__ == "__main__":
    main()
