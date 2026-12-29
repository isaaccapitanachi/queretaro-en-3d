#!/usr/bin/env python3
"""Build optimized HD-first PBR hero GLB for Templo y Ex Convento de Santo Domingo.

Follows PINO_SUAREZ_FUENTES.md, refs/pino_suarez/site_survey.json, user visual refs
and Wikimedia Commons CC BY-SA photos (Iglesia_de_Santo_Domingo, Tercera Orden, Cruz Atrial):
  - World-centered frame at origin (-1056.904, 343.632), baseY = -15.952, rotationY = 0
    (Blender X = game +x, Y = game -z, Z = up; glTF export_yup=True maps to game (x, y, z))
  - Buried foundation skirt: minY <= -2.20 m
  - East facade onto Vicente Guerrero:
      * Templo de Santo Domingo (south bay): sinuous gable, Virgin of the Rosary niche, arched portal
      * Capilla de la Tercera Orden (north bay): floral cartouche, dove stained-glass oculus,
        2 sculpted estípites, carved urns, radiating sun/star wooden double door
  - Tall central 3-tier double-arch bell tower (cream + crimson pilasters/cornices, curved iron
    balconies on Tier 1, bells, ribbed cupulino, mini-lantern, ornate double-bar cross)
  - North single-arch belfry (NE corner on Pino Suárez, bell, cap, cross)
  - 3 terracotta-red ribbed domes on octagonal drums with pointed cream/red lanterns
  - North wall (Pino Suárez): deep wine-red dado, large red-trimmed oculus, baroque gable trim
  - West apse (first seen from Pino Suárez): stepped buttresses, crimson cornice, gable crest
  - South convent wing (4 watertight semicircular arches, crimson frames, 3 upper windows, frescos)
  - Open flagstone atrium (gentle DEM+0.18 slope), carved Arma Christi Cruz Atrial, black bollards

Optimization standards (Santa Rosa r3 parity):
  - use_backface_culling = True -> doubleSided: false on ALL materials
  - Watertight solid arch spandrel wedges with explicit outward normals (0 dangling tris)
  - Merged 1 mesh per material (13 meshes / 13 materials)
  - Compact 256-512 px embedded JPEGs (~164 KB total textures)
  - Target: ~500-750 KB GLB (cap < 1.2 MB), ~11k-18k tris

Run headless:
  /opt/anaconda3/bin/python3 scripts/blender/build_santo_domingo_textures.py
  /Applications/Blender.app/Contents/MacOS/Blender --background --python-exit-code 1 \
      --python scripts/blender/build_santo_domingo.py
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

ROOT = Path(__file__).resolve().parents[2]
SURVEY_PATH = ROOT / "refs" / "pino_suarez" / "site_survey.json"
DEM_PATH = ROOT / "public" / "data" / "queretaro_dem.json"
TEX_DIR = ROOT / "refs" / "pino_suarez" / "tex_sd"
OUT_GLB = ROOT / "public" / "models" / "santo_domingo.glb"
OUT_FOOTPRINT = ROOT / "refs" / "pino_suarez" / "santo_domingo_footprint.json"
RENDER_DIR = Path(os.environ.get("SD_RENDER_DIR", str(ROOT / "refs" / "pino_suarez" / "renders_sd")))

ORIGIN_X, ORIGIN_Z = -1056.904, 343.632
BASE_Y = -15.952
SKIRT_Z = -2.20
WALL_H = 11.40

# Exact UV sub-rects inside sd_art_atlas_512.jpg (padded against mip bleeding)
UV_ARMA = (0.015, 0.515, 0.485, 0.985)
UV_CARTOUCHE = (0.515, 0.515, 0.985, 0.985)
UV_DOVE_BOX = (0.004, 0.254, 0.246, 0.496)   # center (0.125, 0.375), r=0.118
UV_VIRGIN = (0.256, 0.256, 0.494, 0.494)
UV_FRESCO = (0.515, 0.015, 0.985, 0.485)


# ---------------------------------------------------------------- DEM & coord helpers

def load_dem_sampler():
    dem = json.loads(DEM_PATH.read_text(encoding="utf-8"))
    nx, nz = dem["nx"], dem["nz"]
    x0, x1 = dem["xMin"], dem["xMax"]
    z0, z1 = dem["zMin"], dem["zMax"]
    heights = dem["heights"]

    def sample_rel(gx: float, gz: float) -> float:
        u = max(0.0, min(nx - 1.0001, (gx - x0) / (x1 - x0) * (nx - 1)))
        v = max(0.0, min(nz - 1.0001, (gz - z0) / (z1 - z0) * (nz - 1)))
        i, j = int(u), int(v)
        fu, fv = u - i, v - j
        h = (
            heights[j * nx + i] * (1.0 - fu) + heights[j * nx + i + 1] * fu
        ) * (1.0 - fv) + (
            heights[(j + 1) * nx + i] * (1.0 - fu) + heights[(j + 1) * nx + i + 1] * fu
        ) * fv
        return h - BASE_Y

    return sample_rel


def to_b(gx: float, gz: float, z: float = 0.0) -> tuple[float, float, float]:
    return (gx - ORIGIN_X, -(gz - ORIGIN_Z), z)


def ring_to_b_ccw(pts_game: list[list[float]]) -> list[tuple[float, float]]:
    pts = [(gx - ORIGIN_X, -(gz - ORIGIN_Z)) for gx, gz in pts_game]
    # Signed area in Blender XY; enforce CCW so outward edge normals are (dy, -dx)
    area = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    if area < 0.0:
        pts.reverse()
    return pts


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
    roughness: float = 0.86,
    metallic: float = 0.0,
    nor_strength: float = 0.55,
    repeat: bool = True,
    specular_ior: float = 0.28,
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

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ---------------------------------------------------------------- collector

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

    def _local_xf(self, origin: tuple[float, float, float], rot_z: float = 0.0, rot_x: float = 0.0, rot_y: float = 0.0) -> Matrix:
        xf = Matrix.Translation(Vector(origin))
        if rot_z:
            xf = xf @ Matrix.Rotation(rot_z, 4, "Z")
        if rot_y:
            xf = xf @ Matrix.Rotation(rot_y, 4, "Y")
        if rot_x:
            xf = xf @ Matrix.Rotation(rot_x, 4, "X")
        return xf

    def box(
        self,
        key: str,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        rot_z: float = 0.0,
        rot_x: float = 0.0,
        rot_y: float = 0.0,
        uv_scale: float = 0.22,
        omit_bottom: bool = False,
        omit_top: bool = False,
        smooth: bool = False,
    ) -> None:
        bm, uv = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        xf = self._local_xf(center, rot_z=rot_z, rot_x=rot_x, rot_y=rot_y)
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

    def bar(
        self,
        key: str,
        center: tuple[float, float, float],
        size: tuple[float, float, float],
        rot_z: float = 0.0,
        rot_x: float = 0.0,
        omit_caps: bool = False,
    ) -> None:
        bm, uv = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
        xf = self._local_xf(center, rot_z=rot_z, rot_x=rot_x)
        vmap = {v: bm.verts.new(xf @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            f.normal_update()
            if omit_caps and abs(f.normal.z) > 0.9:
                continue
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = True
            for lp in nf.loops:
                lp[uv].uv = (0.5, 0.5)
        tmp.free()

    def quad_uv(
        self,
        key: str,
        corners: list[tuple[float, float, float]],
        uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        expected_n: tuple[float, float, float] | None = None,
    ) -> None:
        """Corners in BL, BR, TR, TL order when viewed from outside (front facing viewer)."""
        bm, uv = self.get(key)
        vs = [bm.verts.new(p) for p in corners]
        u0, v0, u1, v1 = uv_rect
        coords = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        f = bm.faces.new(vs)
        f.smooth = False
        f.normal_update()
        if expected_n is not None and f.normal.dot(Vector(expected_n)) < 0.0:
            bm.faces.remove(f)
            f = bm.faces.new(list(reversed(vs)))
            coords = list(reversed(coords))
        for lp, uvc in zip(f.loops, coords):
            lp[uv].uv = uvc

    def disc_uv(
        self,
        key: str,
        center: tuple[float, float, float],
        normal_xy: tuple[float, float],
        radius: float,
        segs: int = 16,
        uv_center: tuple[float, float] = (0.5, 0.5),
        uv_radius: float = 0.48,
        thickness: float = 0.08,
    ) -> None:
        """Oriented circular medallion/oculus disk facing normal_xy with clean upright UVs."""
        bm, uv = self.get(key)
        nx, ny = normal_xy
        # Right axis when standing outside looking toward (-nx, -ny): (-ny, nx) Wait: cross((0,0,1), (nx,ny,0))?
        # Viewer facing (-nx, -ny): viewer's RIGHT = forward x up = (-nx,-ny,0) x (0,0,1) = (-ny, nx, 0)
        rx, ry = -ny, nx
        cx, cy, cz = center
        f_vs = []
        b_vs = []
        uvs = []
        uc, vc = uv_center
        for j in range(segs):
            ang = 2.0 * math.pi * (j / segs)
            ca, sa = math.cos(ang), math.sin(ang)
            px = cx + rx * (ca * radius)
            py = cy + ry * (ca * radius)
            pz = cz + sa * radius
            f_vs.append(bm.verts.new((px + nx * thickness, py + ny * thickness, pz)))
            b_vs.append(bm.verts.new((px, py, pz)))
            uvs.append((uc + ca * uv_radius, vc + sa * uv_radius))
        f = bm.faces.new(f_vs)
        f.normal_update()
        exp = Vector((nx, ny, 0.0))
        if f.normal.dot(exp) < 0.0:
            bm.faces.remove(f)
            f = bm.faces.new(list(reversed(f_vs)))
            f_uvs = list(reversed(uvs))
        else:
            f_uvs = uvs
        f.smooth = False
        for lp, uvc in zip(f.loops, f_uvs):
            lp[uv].uv = uvc
        for j in range(segs):
            jn = (j + 1) % segs
            sf = bm.faces.new((f_vs[j], b_vs[j], b_vs[jn], f_vs[jn]))
            sf.normal_update()
            rad_n = Vector((f_vs[j].co.x - cx - nx * thickness, f_vs[j].co.y - cy - ny * thickness, f_vs[j].co.z - cz))
            if sf.normal.dot(rad_n) < 0.0:
                sf.normal_flip()
            sf.smooth = True
            for lp in sf.loops:
                lp[uv].uv = (uc, vc)

    def lathe(
        self,
        key: str,
        profile: list[tuple[float, float]],
        center: tuple[float, float, float] = (0.0, 0.0, 0.0),
        segs: int = 12,
        rot_offset: float = 0.0,
        uv_scale: float = 0.25,
        u_tile: float = 2.0,
        smooth: bool = True,
        cap_bottom: bool = False,
        cap_top: bool = False,
        normalize_v: bool = False,
    ) -> None:
        bm, uv = self.get(key)
        cx, cy, cz = center
        rings = []
        for r_base, pz in profile:
            ring = []
            for j in range(segs):
                ang = rot_offset + 2.0 * math.pi * (j / segs)
                ring.append(bm.verts.new((cx + math.cos(ang) * r_base, cy + math.sin(ang) * r_base, cz + pz)))
            rings.append(ring)
        z_min = profile[0][1]
        z_span = max(1e-4, profile[-1][1] - z_min)
        for i in range(len(rings) - 1):
            if normalize_v:
                v0 = (profile[i][1] - z_min) / z_span
                v1 = (profile[i + 1][1] - z_min) / z_span
            else:
                v0 = profile[i][1] * uv_scale
                v1 = profile[i + 1][1] * uv_scale
            r0, r1 = rings[i], rings[i + 1]
            for j in range(segs):
                jn = (j + 1) % segs
                u0, u1 = (j / segs) * u_tile, ((j + 1) / segs) * u_tile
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

    def ring_walls(
        self,
        key: str,
        ring_ccw: list[tuple[float, float]],
        z_bot: float,
        z_top: float,
        uv_scale: float = 0.16,
    ) -> None:
        bm, uv = self.get(key)
        n = len(ring_ccw)
        bot = [bm.verts.new((x, y, z_bot)) for x, y in ring_ccw]
        top = [bm.verts.new((x, y, z_top)) for x, y in ring_ccw]
        cum = [0.0]
        for i in range(n):
            cum.append(cum[-1] + math.dist(ring_ccw[i], ring_ccw[(i + 1) % n]))
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((bot[i], bot[j], top[j], top[i]))
            f.smooth = False
            for lp in f.loops:
                u = cum[i] * uv_scale if lp.vert in (bot[i], top[i]) else cum[j] * uv_scale
                lp[uv].uv = (u, lp.vert.co.z * uv_scale)

    def poly_cap(
        self,
        key: str,
        ring_ccw: list[tuple[float, float]],
        z_fn,
        uv_scale: float = 0.24,
        facing_up: bool = True,
    ) -> None:
        bm, uv = self.get(key)
        tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring_ccw]])
        vmap = {i: bm.verts.new((x, y, z_fn(x, y))) for i, (x, y) in enumerate(ring_ccw)}
        for tri in tris:
            idx = list(tri)
            f = bm.faces.new([vmap[i] for i in idx])
            f.normal_update()
            if (f.normal.z < 0.0) == facing_up:
                f.normal_flip()
            f.smooth = False
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)

    def solid_arch_panel(
        self,
        key: str,
        center: tuple[float, float, float],
        yaw: float,
        arch_w: float,
        arch_r: float,
        thickness: float,
        top_extra: float = 0.14,
        n_seg: int = 8,
    ) -> None:
        """Watertight solid semicircular arch spandrel wedge along local X axis (normal along local ±Y).

        center = (cx, cy, z_spring). Outer wall width = arch_w (equals 2*arch_r), thickness along local Y.
        """
        bm, uv = self.get(key)
        ex, ey = math.cos(yaw), math.sin(yaw)
        nx, ny = -ey, ex
        cx, cy, z_sp = center
        hd = thickness * 0.5
        wt = arch_r + top_extra

        def pt(lu: float, lv: float, lz: float) -> Vector:
            return Vector((cx + ex * lu + nx * lv, cy + ey * lu + ny * lv, z_sp + lz))

        for k in range(n_seg):
            a0 = math.pi * (k / n_seg)
            a1 = math.pi * ((k + 1) / n_seg)
            u0, w0 = math.cos(a0) * arch_r, math.sin(a0) * arch_r
            u1, w1 = math.cos(a1) * arch_r, math.sin(a1) * arch_r
            am = 0.5 * (a0 + a1)
            va = [
                bm.verts.new(pt(u0, -hd, w0)),
                bm.verts.new(pt(u1, -hd, w1)),
                bm.verts.new(pt(u1, -hd, wt)),
                bm.verts.new(pt(u0, -hd, wt)),
            ]
            vb = [
                bm.verts.new(pt(u0, hd, w0)),
                bm.verts.new(pt(u1, hd, w1)),
                bm.verts.new(pt(u1, hd, wt)),
                bm.verts.new(pt(u0, hd, wt)),
            ]
            soff_n = Vector((ex * -math.cos(am), ey * -math.cos(am), -math.sin(am)))
            face_defs = [
                (va[0], va[3], va[2], va[1], Vector((-nx, -ny, 0.0)), False),
                (vb[0], vb[1], vb[2], vb[3], Vector((nx, ny, 0.0)), False),
                (va[0], va[1], vb[1], vb[0], soff_n, True),
                (va[3], vb[3], vb[2], va[2], Vector((0.0, 0.0, 1.0)), False),
                (va[0], vb[0], vb[3], va[3], Vector((ex, ey, 0.0)), False),
                (va[1], va[2], vb[2], vb[1], Vector((-ex, -ey, 0.0)), False),
            ]
            for q0, q1, q2, q3, exp_n, sm in face_defs:
                f = bm.faces.new((q0, q1, q2, q3))
                f.normal_update()
                if f.normal.dot(exp_n) < 0.0:
                    f.normal_flip()
                f.smooth = sm
                box_uv(f, uv, scale=0.35)

    def solid_gable_strip(
        self,
        key: str,
        origin_xy: tuple[float, float],
        axis_u: tuple[float, float],
        axis_out: tuple[float, float],
        u_vals: list[float],
        z_top_vals: list[float],
        z_base: float,
        thickness: float,
    ) -> None:
        """Watertight curved baroque gable wall (frontón ondulado) extruded inward by thickness."""
        bm, uv = self.get(key)
        ox, oy = origin_xy
        ux, uy = axis_u
        nx, ny = axis_out
        m = len(u_vals)
        fb = [bm.verts.new((ox + ux * u_vals[i], oy + uy * u_vals[i], z_base)) for i in range(m)]
        ft = [bm.verts.new((ox + ux * u_vals[i], oy + uy * u_vals[i], z_top_vals[i])) for i in range(m)]
        bb = [bm.verts.new((ox + ux * u_vals[i] - nx * thickness, oy + uy * u_vals[i] - ny * thickness, z_base)) for i in range(m)]
        bt = [bm.verts.new((ox + ux * u_vals[i] - nx * thickness, oy + uy * u_vals[i] - ny * thickness, z_top_vals[i])) for i in range(m)]
        n_out = Vector((nx, ny, 0.0))
        n_in = -n_out
        for i in range(m - 1):
            for q, en in (
                ((fb[i], fb[i + 1], ft[i + 1], ft[i]), n_out),
                ((bb[i + 1], bb[i], bt[i], bt[i + 1]), n_in),
                ((ft[i], ft[i + 1], bt[i + 1], bt[i]), Vector((0.0, 0.0, 1.0))),
            ):
                f = bm.faces.new(q)
                f.normal_update()
                if f.normal.dot(en) < 0.0:
                    f.normal_flip()
                f.smooth = False
                box_uv(f, uv, scale=0.20)
        # End caps
        for q, en in (
            ((fb[0], ft[0], bt[0], bb[0]), Vector((-ux, -uy, 0.0))),
            ((fb[-1], bb[-1], bt[-1], ft[-1]), Vector((ux, uy, 0.0))),
        ):
            f = bm.faces.new(q)
            f.normal_update()
            if f.normal.dot(en) < 0.0:
                f.normal_flip()
            box_uv(f, uv, scale=0.20)

    def bar_dir(
        self,
        key: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        thickness: float = 0.045,
    ) -> None:
        """Compact 8-vert oriented bar connecting exact 3D points p0 -> p1 (true radial spokes!)."""
        v0, v1 = Vector(p0), Vector(p1)
        d = v1 - v0
        ln = d.length
        if ln < 1e-4:
            return
        mid = (v0 + v1) * 0.5
        quat = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
        bm, uv = self.get(key)
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((thickness, thickness, ln, 1.0)))
        xf = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
        vmap = {v: bm.verts.new(xf @ v.co) for v in tmp.verts}
        for f in tmp.faces:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.smooth = True
            for lp in nf.loops:
                lp[uv].uv = (0.5, 0.5)
        tmp.free()

    def curved_archivolt(
        self,
        key: str,
        center: tuple[float, float, float],
        yaw: float,
        r_in: float,
        r_out: float,
        thickness: float,
        n_seg: int = 10,
    ) -> None:
        """Watertight curved semicircular stone/crimson archivolt band (zero square top corners!)."""
        bm, uv = self.get(key)
        ex, ey = math.cos(yaw), math.sin(yaw)
        nx, ny = -ey, ex
        cx, cy, z_sp = center
        hd = thickness * 0.5

        def pt(lu: float, lv: float, lz: float) -> Vector:
            return Vector((cx + ex * lu + nx * lv, cy + ey * lu + ny * lv, z_sp + lz))

        for k in range(n_seg):
            a0 = math.pi * (k / n_seg)
            a1 = math.pi * ((k + 1) / n_seg)
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            am = 0.5 * (a0 + a1)
            va = [
                bm.verts.new(pt(c0 * r_in, -hd, s0 * r_in)),
                bm.verts.new(pt(c1 * r_in, -hd, s1 * r_in)),
                bm.verts.new(pt(c1 * r_out, -hd, s1 * r_out)),
                bm.verts.new(pt(c0 * r_out, -hd, s0 * r_out)),
            ]
            vb = [
                bm.verts.new(pt(c0 * r_in, hd, s0 * r_in)),
                bm.verts.new(pt(c1 * r_in, hd, s1 * r_in)),
                bm.verts.new(pt(c1 * r_out, hd, s1 * r_out)),
                bm.verts.new(pt(c0 * r_out, hd, s0 * r_out)),
            ]
            in_n = Vector((ex * -math.cos(am), ey * -math.cos(am), -math.sin(am)))
            out_n = -in_n
            for q0, q1, q2, q3, exp_n, sm in (
                (va[0], va[3], va[2], va[1], Vector((-nx, -ny, 0.0)), False),
                (vb[0], vb[1], vb[2], vb[3], Vector((nx, ny, 0.0)), False),
                (va[0], va[1], vb[1], vb[0], in_n, True),
                (va[3], vb[3], vb[2], va[2], out_n, True),
            ):
                f = bm.faces.new((q0, q1, q2, q3))
                f.normal_update()
                if f.normal.dot(exp_n) < 0.0:
                    f.normal_flip()
                f.smooth = sm
                box_uv(f, uv, scale=0.35)
            # End caps only on spring lines k==0 and k==n_seg-1
            if k == 0:
                f = bm.faces.new((va[0], vb[0], vb[3], va[3]))
                f.normal_update()
                if f.normal.z > 0.0:
                    f.normal_flip()
                box_uv(f, uv, scale=0.35)
            if k == n_seg - 1:
                f = bm.faces.new((va[1], va[2], vb[2], vb[1]))
                f.normal_update()
                if f.normal.z > 0.0:
                    f.normal_flip()
                box_uv(f, uv, scale=0.35)

    def dome_ribs(
        self,
        key: str,
        cx: float,
        cy: float,
        profile: list[tuple[float, float]],
        n_ribs: int = 8,
        rot_offset: float = 0.0,
        half_w: float = 0.13,
        proj: float = 0.14,
    ) -> None:
        """Curved watertight meridian ribs hugging any dome/cupulino profile cleanly."""
        bm_r, uv_r = self.get(key)
        for i in range(n_ribs):
            ang = rot_offset + 2.0 * math.pi * i / n_ribs
            tx, ty = -math.sin(ang), math.cos(ang)
            rx_n, ry_n = math.cos(ang), math.sin(ang)
            l_in, r_in, l_out, r_out = [], [], [], []
            for rr, zz in profile:
                l_in.append(bm_r.verts.new((cx + rx_n * (rr - 0.07) - tx * half_w, cy + ry_n * (rr - 0.07) - ty * half_w, zz)))
                r_in.append(bm_r.verts.new((cx + rx_n * (rr - 0.07) + tx * half_w, cy + ry_n * (rr - 0.07) + ty * half_w, zz)))
                l_out.append(bm_r.verts.new((cx + rx_n * (rr + proj) - tx * (half_w * 0.65), cy + ry_n * (rr + proj) - ty * (half_w * 0.65), zz)))
                r_out.append(bm_r.verts.new((cx + rx_n * (rr + proj) + tx * (half_w * 0.65), cy + ry_n * (rr + proj) + ty * (half_w * 0.65), zz)))
            for k in range(len(profile) - 1):
                for q in (
                    (l_out[k], r_out[k], r_out[k + 1], l_out[k + 1]),
                    (l_in[k], l_out[k], l_out[k + 1], l_in[k + 1]),
                    (r_out[k], r_in[k], r_in[k + 1], r_out[k + 1]),
                ):
                    rf = bm_r.faces.new(q)
                    rf.smooth = True
                    box_uv(rf, uv_r, scale=0.35)

    def build(self, mats: dict[str, bpy.types.Material]) -> list[bpy.types.Object]:
        objs = []
        skip_recalc = {"SD_ArtAtlas", "SD_WoodDoor", "SD_Glass"}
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


# ---------------------------------------------------------------- architectural helpers

def add_iron_cross(c: Collector, cx: float, cy: float, z_base: float, height: float = 1.9, double_bar: bool = False) -> None:
    c.bar("SD_Iron", (cx, cy, z_base + height * 0.5), (0.09, 0.09, height))
    c.bar("SD_Iron", (cx, cy, z_base + height * 0.68), (height * 0.58, 0.08, 0.08))
    c.bar("SD_Iron", (cx, cy, z_base + height * 0.68), (0.08, height * 0.58, 0.08))
    if double_bar:
        c.bar("SD_Iron", (cx, cy, z_base + height * 0.85), (height * 0.36, 0.07, 0.07))
    c.lathe("SD_Iron", [(0.0, 0.0), (0.14, 0.12), (0.0, 0.28)], center=(cx, cy, z_base - 0.04), segs=4, smooth=False)


def add_bell(c: Collector, cx: float, cy: float, z_yoke: float, scale: float = 1.0, yaw: float = 0.0) -> None:
    s = scale
    prof = [
        (0.54 * s, -1.10 * s),
        (0.40 * s, -0.78 * s),
        (0.29 * s, -0.22 * s),
        (0.18 * s, 0.08 * s),
        (0.0, 0.18 * s),
    ]
    c.lathe("SD_Bronze", prof, center=(cx, cy, z_yoke), segs=8, smooth=True, cap_bottom=False)
    c.bar("SD_Iron", (cx, cy, z_yoke + 0.12 * s), (1.30 * s, 0.10, 0.12), rot_z=yaw)


def add_belfry_wall_open(
    c: Collector,
    cx: float,
    cy: float,
    z0: float,
    z1: float,
    size: float,
    yaw: float,
    n_arches: int,
    arch_w: float,
    arch_h: float,
    pier_thick: float,
    crimson_trim: bool = True,
) -> None:
    """Hollow 4-sided belfry tier supporting 1 OR 2 watertight semicircular arches per face!

    Optimized low-tri solid wedges (n_seg=6) with bold crimson-terracotta pilasters & clean arches!
    """
    hs = size * 0.5
    ex, ey = math.cos(yaw), math.sin(yaw)
    nx, ny = -ey, ex
    z_sp = z0 + arch_h - arch_w * 0.5
    lintel_h = max(0.22, z1 - (z0 + arch_h))

    def lp(u: float, v: float, z: float) -> tuple[float, float, float]:
        return (cx + ex * u + nx * v, cy + ey * u + ny * v, z)

    # 4 corner piers wrapping outer corners cleanly in crimson-red (single box per corner, zero extra sliver boxes!)
    corner_w = pier_thick
    off = hs - corner_w * 0.5
    for su in (-1.0, 1.0):
        for sv in (-1.0, 1.0):
            c.box("SD_Crimson" if crimson_trim else "SD_Stucco",
                  lp(su * (off + 0.03), sv * (off + 0.03), 0.5 * (z0 + z1)),
                  (corner_w + 0.06, corner_w + 0.06, z1 - z0), rot_z=yaw)

    inner_span = size - 2.0 * corner_w
    wall_t = corner_w * 0.78
    for side in range(4):
        sa = yaw + side * math.pi * 0.5
        sex, sey = math.cos(sa), math.sin(sa)
        snx, sny = -sey, sex
        w_cx = cx + snx * (hs - wall_t * 0.5)
        w_cy = cy + sny * (hs - wall_t * 0.5)

        if n_arches == 1:
            c.box("SD_Stucco", (w_cx, w_cy, z1 - lintel_h * 0.5), (inner_span + 0.12, wall_t, lintel_h), rot_z=sa)
            gap = (inner_span - arch_w) * 0.5
            if gap > 0.04:
                for sg in (-1.0, 1.0):
                    px = w_cx + sex * sg * (arch_w * 0.5 + gap * 0.5)
                    py = w_cy + sey * sg * (arch_w * 0.5 + gap * 0.5)
                    c.box("SD_Stucco", (px, py, 0.5 * (z0 + z0 + arch_h)), (gap + 0.04, wall_t, arch_h), rot_z=sa)
            c.solid_arch_panel("SD_Stucco", (w_cx, w_cy, z_sp), sa, arch_w, arch_w * 0.5, wall_t, top_extra=0.06, n_seg=6)
            # Clean curved crimson eyebrow molding on larger single arches (skip tiny top lantern)
            if arch_w > 0.9:
                c.curved_archivolt("SD_Crimson", (w_cx + snx * (wall_t * 0.5 + 0.02), w_cy + sny * (wall_t * 0.5 + 0.02), z_sp),
                                   sa, arch_w * 0.5, arch_w * 0.5 + 0.14, 0.06, n_seg=6)
        else:
            mull_w = inner_span - 2.0 * arch_w
            assert mull_w > 0.18, f"mull_w too narrow: {mull_w} (size={size}, arch_w={arch_w})"
            c.box("SD_Stucco", (w_cx, w_cy, z1 - lintel_h * 0.5), (inner_span + 0.12, wall_t, lintel_h), rot_z=sa)
            c.box("SD_Stucco", (w_cx, w_cy, 0.5 * (z0 + z0 + arch_h)), (mull_w + 0.04, wall_t, arch_h), rot_z=sa)
            c.box("SD_Crimson", (w_cx + snx * (wall_t * 0.5 + 0.04), w_cy + sny * (wall_t * 0.5 + 0.04), 0.5 * (z0 + z1 - 0.10)),
                  (mull_w * 0.62, 0.08, z1 - z0 - 0.10), rot_z=sa)
            for sg in (-1.0, 1.0):
                u_off = sg * (mull_w * 0.5 + arch_w * 0.5)
                acx = w_cx + sex * u_off
                acy = w_cy + sey * u_off
                c.solid_arch_panel("SD_Stucco", (acx, acy, z_sp), sa, arch_w, arch_w * 0.5, wall_t, top_extra=0.06, n_seg=6)
                c.box("SD_Crimson", (acx + snx * (wall_t * 0.5 + 0.03), acy + sny * (wall_t * 0.5 + 0.03), z0 + arch_h + 0.06),
                      (arch_w + 0.08, 0.07, 0.11), rot_z=sa)

    c.box("SD_CanteraGrey", (cx, cy, z0 + 0.12), (size - 0.4, size - 0.4, 0.24), rot_z=yaw)


def add_curved_balcony(c: Collector, cx: float, cy: float, z_floor: float, normal_xy: tuple[float, float], radius: float = 0.68, height: float = 0.92) -> None:
    """Semircular wrought-iron bell balcony projecting from Tier 1 of Santo Domingo's central tower."""
    nx, ny = normal_xy
    rx, ry = -ny, nx
    n_arc = 4
    pts = []
    for k in range(n_arc + 1):
        ang = -math.pi * 0.5 + math.pi * (k / n_arc)
        pts.append((cx + rx * math.sin(ang) * radius + nx * math.cos(ang) * radius,
                    cy + ry * math.sin(ang) * radius + ny * math.cos(ang) * radius))
    for k in range(n_arc):
        p0, p1 = pts[k], pts[k + 1]
        c.bar_dir("SD_Iron", (p0[0], p0[1], z_floor + 0.04), (p1[0], p1[1], z_floor + 0.04), thickness=0.05)
        c.bar_dir("SD_Iron", (p0[0], p0[1], z_floor + height), (p1[0], p1[1], z_floor + height), thickness=0.05)
    for px, py in pts:
        c.bar_dir("SD_Iron", (px, py, z_floor + 0.04), (px, py, z_floor + height), thickness=0.036)


def build_red_dome(
    c: Collector,
    cx: float,
    cy: float,
    r_drum: float,
    z_base: float,
    z_drum_top: float,
    z_dome_top: float,
    z_lantern_top: float,
    z_cross_top: float,
    pointed_lantern: bool = True,
) -> None:
    """Octagonal peach-cream drum + red pilasters + terracotta ribbed dome + pointed cream/red lantern!"""
    # Octagonal stepped drum base & wall
    c.lathe("SD_Cantera", [(r_drum + 0.35, z_base), (r_drum + 0.35, z_base + 0.65), (r_drum + 0.12, z_base + 0.90)],
            center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)
    c.lathe("SD_Stucco", [(r_drum, z_base + 0.85), (r_drum, z_drum_top - 0.55)],
            center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False, uv_scale=0.18)

    # Crimson drum corner pilasters + arched windows on alternate/all faces
    ap = r_drum * math.cos(math.pi / 8.0)
    z_win = 0.5 * (z_base + 0.95 + z_drum_top - 0.55)
    win_h = max(1.1, (z_drum_top - z_base) * 0.48)
    for i in range(8):
        ang_c = (2.0 * math.pi * i / 8.0) + math.pi / 8.0
        c.box("SD_Crimson", (cx + math.cos(ang_c) * (r_drum + 0.06), cy + math.sin(ang_c) * (r_drum + 0.06), 0.5 * (z_base + 0.85 + z_drum_top - 0.45)),
              (0.46, 0.46, (z_drum_top - z_base) - 1.25), rot_z=ang_c)
        # Window on face midpoint
        ang_f = 2.0 * math.pi * i / 8.0
        nx, ny = math.cos(ang_f), math.sin(ang_f)
        fx, fy = cx + nx * (ap + 0.05), cy + ny * (ap + 0.05)
        rz = ang_f - math.pi * 0.5
        c.box("SD_Crimson", (fx, fy, z_win), (1.35, 0.18, win_h + 0.30), rot_z=rz)
        c.box("SD_Glass", (fx + nx * 0.10, fy + ny * 0.10, z_win), (0.85, 0.08, win_h - 0.10), rot_z=rz)

    # Heavy projecting drum cornice (cream + crimson!)
    c.lathe("SD_Crimson", [(r_drum + 0.08, z_drum_top - 0.58), (r_drum + 0.46, z_drum_top - 0.28), (r_drum + 0.50, z_drum_top)],
            center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)

    # Terracotta-red media naranja dome shell ending TIGHTLY inside lantern plinth (ang 0..pi/2 -> r=r_lan!)
    h_dome = z_dome_top - z_drum_top
    r_lan = r_drum * 0.29
    shell_prof = []
    n_steps = 5
    for k in range(n_steps + 1):
        t = k / n_steps
        ang = t * (math.pi * 0.5)
        rr = (r_lan - 0.10) + (r_drum - (r_lan - 0.10)) * math.cos(ang)
        zz = z_drum_top + h_dome * math.sin(ang)
        shell_prof.append((rr, zz))
    c.lathe("SD_Dome", shell_prof, center=(cx, cy, 0.0), segs=14, smooth=True, normalize_v=True, u_tile=4.0)

    # 8 subtle carved crimson/terracotta meridian ribs hugging dome cleanly!
    c.dome_ribs("SD_Crimson", cx, cy, shell_prof, n_ribs=8, rot_offset=0.0, half_w=0.12, proj=0.11)

    # Octagonal cream + crimson pointed lantern (iconic Photo 2 silhouette!)
    z_l0 = z_dome_top - 0.15
    h_lan = z_lantern_top - z_l0
    lan_body_top = z_l0 + h_lan * (0.58 if pointed_lantern else 0.66)
    c.lathe("SD_Crimson", [(r_lan + 0.24, z_l0), (r_lan + 0.24, z_l0 + 0.36)], center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)
    c.lathe("SD_Stucco", [(r_lan - 0.04, z_l0 + 0.34), (r_lan - 0.04, lan_body_top - 0.18)], center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)
    for i in range(8):
        ang_c = (2.0 * math.pi * i / 8.0) + math.pi / 8.0
        c.box("SD_Crimson", (cx + math.cos(ang_c) * (r_lan + 0.02), cy + math.sin(ang_c) * (r_lan + 0.02), 0.5 * (z_l0 + 0.34 + lan_body_top - 0.18)),
              (0.24, 0.24, (lan_body_top - 0.18) - (z_l0 + 0.34)), rot_z=ang_c)
        if i % 2 == 0:
            ang_f = 2.0 * math.pi * i / 8.0
            nx, ny = math.cos(ang_f), math.sin(ang_f)
            c.box("SD_Glass", (cx + nx * (r_lan * 0.96), cy + ny * (r_lan * 0.96), 0.5 * (z_l0 + 0.55 + lan_body_top - 0.35)),
                  (r_lan * 0.52, 0.10, (lan_body_top - z_l0) * 0.42), rot_z=ang_f - math.pi * 0.5)
    c.lathe("SD_Crimson", [(r_lan + 0.18, lan_body_top - 0.22), (r_lan + 0.30, lan_body_top), (r_lan + 0.12, lan_body_top + 0.12)],
            center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)
    if pointed_lantern:
        c.lathe("SD_Dome", [(r_lan + 0.10, lan_body_top + 0.10), (r_lan * 0.52, z_lantern_top - 0.60), (0.0, z_lantern_top)],
                center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=False)
    else:
        c.lathe("SD_Dome", [(r_lan + 0.06, lan_body_top + 0.10), (r_lan * 0.78, z_lantern_top - 0.45), (0.0, z_lantern_top)],
                center=(cx, cy, 0.0), segs=8, rot_offset=math.pi / 8.0, smooth=True)
    add_iron_cross(c, cx, cy, z_lantern_top - 0.05, height=max(1.1, z_cross_top - z_lantern_top + 0.05))


def add_wall_lantern(c: Collector, x: float, y: float, z: float, nx: float, ny: float) -> None:
    """Small colonial wrought-iron bracket lantern."""
    c.bar("SD_Iron", (x + nx * 0.24, y + ny * 0.24, z), (0.05, 0.05, 0.05))
    c.bar("SD_Iron", (x + nx * 0.40, y + ny * 0.40, z - 0.18), (0.24, 0.24, 0.32))
    c.lathe("SD_Iron", [(0.19, 0.0), (0.0, 0.18)], center=(x + nx * 0.40, y + ny * 0.40, z - 0.02), segs=4, smooth=False)


# ---------------------------------------------------------------- main builder

def build_santo_domingo() -> tuple[list[bpy.types.Object], dict]:
    reset_scene()
    survey = json.loads(SURVEY_PATH.read_text(encoding="utf-8"))
    sd = survey["santoDomingo"]
    sample_rel = load_dem_sampler()

    mats = {
        "SD_Stucco": make_pbr_mat("SDStuccoMat", diff="sd_stucco_512.jpg", nor="sd_stucco_nor_256.jpg", roughness=0.90, nor_strength=0.45),
        "SD_ConventStucco": make_pbr_mat("SDConventMat", diff="sd_convent_256.jpg", roughness=0.90),
        "SD_Crimson": make_pbr_mat("SDCrimsonMat", diff="sd_crimson_256.jpg", roughness=0.86),
        "SD_Dome": make_pbr_mat("SDDomeMat", diff="sd_dome_256.jpg", nor="sd_dome_nor_256.jpg", roughness=0.82, nor_strength=0.45),
        "SD_Cantera": make_pbr_mat("SDCanteraMat", diff="sd_cantera_512.jpg", nor="sd_cantera_nor_256.jpg", roughness=0.84, nor_strength=0.68),
        "SD_CanteraGrey": make_pbr_mat("SDCanteraGreyMat", diff="sd_cantera_grey_256.jpg", roughness=0.86),
        "SD_WineDado": make_pbr_mat("SDWineDadoMat", diff="sd_dado_256.jpg", roughness=0.88),
        "SD_Atrium": make_pbr_mat("SDAtriumMat", diff="sd_atrium_512.jpg", nor="sd_atrium_nor_256.jpg", roughness=0.85, nor_strength=0.70),
        "SD_ArtAtlas": make_pbr_mat("SDArtAtlasMat", diff="sd_art_atlas_512.jpg", roughness=0.84, repeat=False),
        "SD_WoodDoor": make_pbr_mat("SDWoodDoorMat", diff="sd_door_256.jpg", roughness=0.76, repeat=False),
        "SD_Glass": make_pbr_mat("SDGlassMat", color=(0.022, 0.028, 0.042), roughness=0.14, metallic=0.18, specular_ior=0.70),
        "SD_Iron": make_pbr_mat("SDIronMat", color=(0.04, 0.042, 0.046), roughness=0.38, metallic=0.85),
        "SD_Bronze": make_pbr_mat("SDBronzeMat", color=(0.30, 0.22, 0.14), roughness=0.38, metallic=0.82),
    }

    c = Collector()

    # 1. Main temple body from exact verified templePolyWorld (1,293.97 m²)
    temple_ccw = ring_to_b_ccw(sd["templePolyWorld"])
    c.ring_walls("SD_Stucco", temple_ccw, SKIRT_Z, WALL_H, uv_scale=0.14)
    c.poly_cap("SD_Crimson", temple_ccw, lambda _x, _y: WALL_H - 0.35, uv_scale=0.16, facing_up=True)

    # Compute exact centroid for outward normal checking on edges
    tcx = sum(p[0] for p in temple_ccw) / len(temple_ccw)
    tcy = sum(p[1] for p in temple_ccw) / len(temple_ccw)
    nt = len(temple_ccw)

    def edge_info(ring, i):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy)
        ex, ey = dx / ln, dy / ln
        # CCW ring -> outward normal is (ey, -ex)
        nx, ny = ey, -ex
        yaw = math.atan2(ey, ex)
        return (x1, y1), (x2, y2), (ex, ey), (nx, ny), yaw, ln

    # Perimeter cornice, rose-cantera base plinth & deep wine-red dado along flanks/apse
    for i in range(nt):
        (x1, y1), (x2, y2), (ex, ey), (nx, ny), yaw, ln = edge_info(temple_ccw, i)
        mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        # Main cornice cream + crimson accent band (subtle overhang so 0 street encroachment)
        c.box("SD_Cantera", (mx + nx * 0.08, my + ny * 0.08, WALL_H - 0.32), (ln + 0.16, 0.20, 0.42), rot_z=yaw)
        c.box("SD_Crimson", (mx + nx * 0.11, my + ny * 0.11, WALL_H - 0.04), (ln + 0.20, 0.24, 0.18), rot_z=yaw)
        # Wine-red dado on long flanks & west apse (skip east facade length ~23.35 m)
        if ln > 40.0 or (mx < -15.0 and ln > 20.0):
            c.box("SD_WineDado", (mx + nx * 0.04, my + ny * 0.04, 0.5 * (SKIRT_Z + 2.25)), (ln + 0.06, 0.10, 2.25 - SKIRT_Z), rot_z=yaw, omit_bottom=True)
            # Subtle cornice cap atop dado
            c.box("SD_CanteraGrey", (mx + nx * 0.07, my + ny * 0.07, 2.28), (ln + 0.08, 0.12, 0.14), rot_z=yaw)
        else:
            # Rose-grey carved plinth on east facade and transepts
            c.box("SD_CanteraGrey", (mx + nx * 0.05, my + ny * 0.05, 0.5 * (SKIRT_Z + 1.30)), (ln + 0.08, 0.12, 1.30 - SKIRT_Z), rot_z=yaw, omit_bottom=True)
            c.box("SD_Cantera", (mx + nx * 0.09, my + ny * 0.09, 1.36), (ln + 0.10, 0.16, 0.16), rot_z=yaw)

    # Identify exact north (Pino Suárez, longest edge ~46.89 m), west apse (~25.97 m), east facade (~23.35 m)
    north_idx = max(range(nt), key=lambda i: edge_info(temple_ccw, i)[5])
    # West apse: edge with smallest midpoint X and length > 20 m
    west_idx = min([i for i in range(nt) if edge_info(temple_ccw, i)[5] > 20.0],
                   key=lambda i: 0.5 * (temple_ccw[i][0] + temple_ccw[(i + 1) % nt][0]))
    # East main facade: edge with largest midpoint X and length > 20 m
    east_idx = max([i for i in range(nt) if edge_info(temple_ccw, i)[5] > 20.0],
                   key=lambda i: 0.5 * (temple_ccw[i][0] + temple_ccw[(i + 1) % nt][0]))

    # 2. North wall facing Pino Suárez (wine-red dado, large red-rimmed oculus, baroque parapet, buttresses)
    (nx1, ny1), (nx2, ny2), (nex, ney), (nnx, nny), nyaw, nln = edge_info(temple_ccw, north_idx)
    # Note: on Pino Suárez, travel W->E along north wall (check sign of nex)
    def north_pt(t_frac: float, out_d: float = 0.0) -> tuple[float, float]:
        return (nx1 + (nx2 - nx1) * t_frac + nnx * out_d, ny1 + (ny2 - ny1) * t_frac + nny * out_d)

    for tf in (0.18, 0.36, 0.56, 0.78):
        bx, by = north_pt(tf, 0.10)
        c.box("SD_Stucco", (bx, by, 5.55), (1.35, 0.24, 10.90), rot_z=nyaw)
        c.box("SD_WineDado", (bx + nnx * 0.06, by + nny * 0.06, 0.5 * (SKIRT_Z + 2.25)), (1.42, 0.26, 2.25 - SKIRT_Z), rot_z=nyaw, omit_bottom=True)

    # Large crimson-rimmed oval/circular oculus window (visible in Iglesia_de_Santo_Domingo!)
    oc_t = 0.20 if nex > 0 else 0.80  # near the NE / belfry corner
    ocx, ocy = north_pt(oc_t, 0.06)
    c.disc_uv("SD_Crimson", (ocx, ocy, 7.65), (nnx, nny), 1.48, segs=14, thickness=0.14)
    c.disc_uv("SD_Glass", (ocx + nnx * 0.08, ocy + nny * 0.08, 7.65), (nnx, nny), 1.05, segs=14, thickness=0.10)
    c.bar("SD_Iron", (ocx + nnx * 0.20, ocy + nny * 0.20, 7.65), (2.05, 0.05, 0.06), rot_z=nyaw)
    c.bar("SD_Iron", (ocx + nnx * 0.20, ocy + nny * 0.20, 7.65), (0.06, 0.05, 2.05), rot_z=nyaw)

    # Two additional red-framed rectangular windows further west along Pino Suárez
    for wf in (0.46, 0.68):
        wt = wf if nex > 0 else (1.0 - wf)
        wx, wy = north_pt(wt, 0.06)
        c.box("SD_Crimson", (wx, wy, 7.60), (1.75, 0.16, 2.75), rot_z=nyaw)
        c.box("SD_Glass", (wx + nnx * 0.08, wy + nny * 0.08, 7.60), (1.20, 0.08, 2.15), rot_z=nyaw)

    # Small curvilinear red-trimmed baroque gable parapet over east-north nave bay (Iglesia photo!)
    gt_vals = [0.0, 1.2, 2.6, 4.0, 5.4, 6.8, 8.0]
    gz_vals = [WALL_H, WALL_H + 0.55, WALL_H + 1.45, WALL_H + 1.85, WALL_H + 1.45, WALL_H + 0.55, WALL_H]
    g_start_t = 0.22 if nex > 0 else 0.78
    gx0, gy0 = north_pt(g_start_t, 0.0)
    # Direction along north wall centered at gx0,gy0
    c.solid_gable_strip("SD_Stucco", (gx0 - nex * 4.0, gy0 - ney * 4.0), (nex, ney), (nnx, nny), gt_vals, gz_vals, WALL_H - 0.1, 0.55)
    c.solid_gable_strip("SD_Crimson", (gx0 - nex * 4.0 + nnx * 0.05, gy0 - ney * 4.0 + nny * 0.05), (nex, ney), (nnx, nny),
                        gt_vals, [z + 0.26 for z in gz_vals], WALL_H + 0.15, 0.62)

    # 3. West apse facing Melchor Ocampo (first wall seen driving down Pino Suárez!)
    (wx1, wy1), (wx2, wy2), (wex, wey), (wnx, wny), wyaw, wln = edge_info(temple_ccw, west_idx)
    for wf in (0.12, 0.42, 0.68, 0.90):
        px = wx1 + (wx2 - wx1) * wf + wnx * 0.30
        py = wy1 + (wy2 - wy1) * wf + wny * 0.30
        c.box("SD_Stucco", (px, py, 5.20), (1.45, 0.66, 10.60), rot_z=wyaw)
        c.box("SD_Cantera", (px, py, 10.60), (1.60, 0.76, 0.30), rot_z=wyaw)
    # High scalloped baroque apse gable crest + oculus + 2 flanking arched apse windows
    w_mx, w_my = 0.5 * (wx1 + wx2), 0.5 * (wy1 + wy2)
    wg_u = [0.0, 1.4, 2.8, 4.2, 5.2, 6.2, 7.2, 8.6, 10.0, 11.4]
    wg_z = [WALL_H, WALL_H + 0.65, WALL_H + 0.90, WALL_H + 1.55, WALL_H + 1.95, WALL_H + 2.08,
            WALL_H + 1.95, WALL_H + 1.55, WALL_H + 0.90, WALL_H]
    c.solid_gable_strip("SD_Stucco", (w_mx - wex * 5.7, w_my - wey * 5.7), (wex, wey), (wnx, wny), wg_u, wg_z, WALL_H - 0.1, 0.62)
    c.solid_gable_strip("SD_Crimson", (w_mx - wex * 5.7 + wnx * 0.05, w_my - wey * 5.7 + wny * 0.05), (wex, wey), (wnx, wny),
                        wg_u, [z + 0.24 for z in wg_z], WALL_H + 0.12, 0.68)
    add_iron_cross(c, w_mx - wnx * 0.22, w_my - wny * 0.22, WALL_H + 2.28, height=1.25)
    c.disc_uv("SD_Crimson", (w_mx + wnx * 0.06, w_my + wny * 0.06, 8.0), (wnx, wny), 1.15, segs=12, thickness=0.14)
    c.disc_uv("SD_Glass", (w_mx + wnx * 0.14, w_my + wny * 0.14, 8.0), (wnx, wny), 0.78, segs=12, thickness=0.10)
    for soff in (-7.2, 6.8):
        awx, awy = w_mx + wex * soff + wnx * 0.05, w_my + wey * soff + wny * 0.05
        c.box("SD_Crimson", (awx, awy, 7.6), (1.65, 0.18, 2.75), rot_z=wyaw)
        c.box("SD_Glass", (awx + wnx * 0.09, awy + wny * 0.09, 7.6), (1.10, 0.08, 2.15), rot_z=wyaw)

    # 4. EAST MAIN FACADE (facing Vicente Guerrero across the open atrium!)
    # Explicitly orient u = 0 (south convent corner) -> u = 23.35 (north Pino Suárez corner)
    p_south = Vector(to_b(-1031.69, 346.46)[:2])
    p_north = Vector(to_b(-1037.44, 323.83)[:2])
    f_vec = p_north - p_south
    f_len = f_vec.length
    fu = f_vec.normalized()                 # south -> north axis along east facade
    fn = Vector((fu.y, -fu.x))              # outward east normal into atrium (+X, slightly +Y)
    f_yaw = math.atan2(fu.y, fu.x)          # local X = south->north, local Y = inward west

    def fp(u: float, w_out: float, z: float) -> tuple[float, float, float]:
        xy = p_south + fu * u + fn * w_out
        return (xy.x, xy.y, z)

    def f_quad(key: str, u0: float, u1: float, z0: float, z1: float, w_out: float, uv_rect=(0.0, 0.0, 1.0, 1.0)) -> None:
        # Standing in atrium looking west: RIGHT = south->north (fu)! So BL = u0, BR = u1!
        c.quad_uv(key, [fp(u0, w_out, z0), fp(u1, w_out, z0), fp(u1, w_out, z1), fp(u0, w_out, z1)],
                  uv_rect=uv_rect, expected_n=(fn.x, fn.y, 0.0))

    # --- 4A. South Bay (u = 0.0 .. 8.8): Templo de Santo Domingo (curved gable + Virgin niche + portal!) ---
    # Sinuous baroque curved gable above cornice (11.40 -> 14.35 m peak at u = 4.3!)
    g_u = [0.2, 1.2, 2.3, 3.4, 4.3, 5.2, 6.3, 7.4, 8.6]
    g_z = [WALL_H, WALL_H + 0.55, WALL_H + 1.15, WALL_H + 2.15, WALL_H + 2.75, WALL_H + 2.15, WALL_H + 1.15, WALL_H + 0.55, WALL_H]
    c.solid_gable_strip("SD_Stucco", (p_south.x, p_south.y), (fu.x, fu.y), (fn.x, fn.y), g_u, g_z, WALL_H - 0.1, 0.58)
    c.solid_gable_strip("SD_Cantera", (p_south.x + fn.x * 0.05, p_south.y + fn.y * 0.05), (fu.x, fu.y), (fn.x, fn.y),
                        g_u, [z + 0.24 for z in g_z], WALL_H + 0.12, 0.64)
    # Central stone crest & cross above Santo Domingo gable
    c.box("SD_CanteraGrey", fp(4.3, 0.16, WALL_H + 2.85), (1.05, 0.42, 0.85), rot_z=f_yaw)
    add_iron_cross(c, *fp(4.3, 0.0, WALL_H + 3.25)[:2], WALL_H + 3.25, height=1.25)

    # Santo Domingo lower portal (centered at u = 4.3)
    sd_u = 4.3
    c.box("SD_CanteraGrey", fp(sd_u, 0.22, 3.25), (4.55, 0.44, 6.30), rot_z=f_yaw, omit_bottom=True)
    for sg in (-1.0, 1.0):
        c.box("SD_CanteraGrey", fp(sd_u + sg * 1.62, 0.42, 3.05), (0.95, 0.34, 5.80), rot_z=f_yaw, omit_bottom=True)
        c.box("SD_Cantera", fp(sd_u + sg * 1.62, 0.54, 0.55), (1.08, 0.38, 1.10), rot_z=f_yaw, omit_bottom=True)
    # Entablature & upper register frame
    c.box("SD_CanteraGrey", fp(sd_u, 0.44, 6.20), (5.05, 0.56, 0.42), rot_z=f_yaw)
    c.box("SD_Cantera", fp(sd_u, 0.48, 6.52), (5.25, 0.62, 0.22), rot_z=f_yaw)
    # Carved wood double door proud of wall (0.50 m -> +0.06 m clearance over cantera slab 0.44 m!)
    f_quad("SD_WoodDoor", sd_u - 1.16, sd_u + 1.16, 0.25, 4.75, 0.50, uv_rect=(0.0, 0.0, 1.0, 1.0))
    c.solid_arch_panel("SD_CanteraGrey", fp(sd_u, 0.44, 3.65), f_yaw, 2.38, 1.18, 0.24, top_extra=0.45, n_seg=10)
    # Upper Virgin of the Rosary polychrome niche (u = 4.3, z = 6.9..9.6)
    c.box("SD_Cantera", fp(sd_u, 0.24, 8.35), (3.85, 0.38, 3.45), rot_z=f_yaw)
    c.box("SD_CanteraGrey", fp(sd_u, 0.36, 8.35), (2.75, 0.28, 2.95), rot_z=f_yaw)
    f_quad("SD_ArtAtlas", sd_u - 0.96, sd_u + 0.96, 7.12, 9.52, 0.52, uv_rect=UV_VIRGIN)
    c.box("SD_CanteraGrey", fp(sd_u, 0.44, 10.20), (4.25, 0.50, 0.36), rot_z=f_yaw)
    # Small stone crest above Virgin panel rising cleanly into gable
    c.box("SD_CanteraGrey", fp(sd_u, 0.30, 11.15), (1.35, 0.36, 1.55), rot_z=f_yaw)
    # Two wall lanterns flanking Santo Domingo portal + corner terracotta planters
    add_wall_lantern(c, *fp(sd_u - 2.75, 0.02, 3.85), fn.x, fn.y)
    add_wall_lantern(c, *fp(sd_u + 2.75, 0.02, 3.85), fn.x, fn.y)
    for pu_off in (-2.55, 2.55):
        px, py, _ = fp(sd_u + pu_off, 0.62, 0.0)
        pz = sample_rel(px + ORIGIN_X, ORIGIN_Z - py) + 0.18
        c.lathe("SD_Cantera", [(0.24, 0.0), (0.34, 0.45), (0.38, 0.56), (0.28, 0.56)], center=(px, py, pz), segs=7, smooth=True)

    # --- 4B. Mid Bay (u = 8.4 .. 10.8): grated lower window + tiny high red vent ---
    c.box("SD_Cantera", fp(9.5, 0.14, 3.95), (1.75, 0.22, 2.15), rot_z=f_yaw)
    c.box("SD_Glass", fp(9.5, 0.24, 3.95), (1.12, 0.08, 1.52), rot_z=f_yaw)
    for bo in (-0.28, 0.0, 0.28):
        c.bar("SD_Iron", fp(9.5 + bo, 0.30, 3.95), (0.04, 0.04, 1.50), rot_z=f_yaw)
    c.box("SD_Crimson", fp(9.5, 0.12, 8.20), (0.62, 0.18, 0.88), rot_z=f_yaw)
    c.box("SD_Glass", fp(9.5, 0.20, 8.20), (0.34, 0.06, 0.60), rot_z=f_yaw)

    # --- 4C. North Bay (u = 10.8 .. 18.4): Capilla de la Tercera Orden (estípites, urns, dove oculus!) ---
    to_u = 14.4
    # Tall baroque frontispiece slab projecting subtly (+0.18 m)
    c.box("SD_Stucco", fp(to_u, 0.10, 6.20), (6.45, 0.24, 12.10), rot_z=f_yaw, omit_bottom=True)
    # Ornate stepped crowning cornice + center scalloped shell + corner scroll volutes
    c.box("SD_Cantera", fp(to_u, 0.26, 12.05), (4.65, 0.48, 0.46), rot_z=f_yaw)
    c.box("SD_CanteraGrey", fp(to_u, 0.32, 12.42), (3.10, 0.56, 0.38), rot_z=f_yaw)
    c.box("SD_Cantera", fp(to_u, 0.38, 12.78), (1.20, 0.42, 0.42), rot_z=f_yaw)
    for sg in (-1.0, 1.0):
        c.lathe("SD_Cantera", [(0.42, 0.0), (0.42, 0.34)], center=fp(to_u + sg * 2.55, 0.32, 12.0), segs=8, smooth=True)
    # Doorway with sun/star carved double wood doors + grey-rose archivolt!
    f_quad("SD_WoodDoor", to_u - 1.28, to_u + 1.28, 0.25, 4.35, 0.26, uv_rect=(0.0, 0.0, 1.0, 1.0))
    c.solid_arch_panel("SD_CanteraGrey", fp(to_u, 0.24, 3.12), f_yaw, 2.66, 1.32, 0.28, top_extra=0.42, n_seg=10)
    for sg in (-1.0, 1.0):
        # Door jambs & plinths
        c.box("SD_CanteraGrey", fp(to_u + sg * 1.56, 0.28, 1.85), (0.56, 0.30, 3.40), rot_z=f_yaw, omit_bottom=True)
        # Flanking baroque sculpted urns perched on lower plinths!
        ux, uy, uz = fp(to_u + sg * 2.48, 0.40, 1.60)
        c.box("SD_CanteraGrey", (ux, uy, 0.90), (0.98, 0.62, 1.60), rot_z=f_yaw, omit_bottom=True)
        c.lathe("SD_Cantera", [(0.24, 0.0), (0.18, 0.30), (0.36, 0.68), (0.34, 0.96), (0.16, 1.22), (0.24, 1.34), (0.0, 1.46)],
                center=(ux, uy, uz), segs=8, smooth=True)
        # Vine/pilaster framing band up to shelf
        c.box("SD_Cantera", fp(to_u + sg * 2.48, 0.30, 4.55), (0.64, 0.24, 3.45), rot_z=f_yaw)
        # Projecting carved stone shelf supporting estípite statue!
        c.box("SD_CanteraGrey", fp(to_u + sg * 2.48, 0.50, 6.42), (1.36, 0.68, 0.34), rot_z=f_yaw)
        # Tapered sculpted estípite / atlante caryatid statue (6.58 .. 10.65 m)
        c.lathe("SD_Cantera", [(0.26, 0.0), (0.36, 0.85), (0.42, 1.85), (0.28, 2.35), (0.44, 2.95),
                               (0.32, 3.35), (0.20, 3.55), (0.24, 3.85), (0.14, 4.05), (0.0, 4.12)],
                center=fp(to_u + sg * 2.48, 0.46, 6.58), segs=8, smooth=True)

    # Middle ornate floral cartouche & oval Dominican shield (Q2 UV!)
    c.box("SD_Cantera", fp(to_u, 0.24, 5.58), (3.45, 0.20, 1.72), rot_z=f_yaw)
    f_quad("SD_ArtAtlas", to_u - 1.66, to_u + 1.66, 4.76, 6.40, 0.36, uv_rect=UV_CARTOUCHE)

    # Upper ashlar frame + circular Holy Spirit Dove stained-glass oculus (Q3A disc UV!)
    c.box("SD_Cantera", fp(to_u, 0.24, 8.68), (2.75, 0.24, 2.95), rot_z=f_yaw)
    c.disc_uv("SD_ArtAtlas", fp(to_u, 0.32, 8.68), (fn.x, fn.y), 0.90, segs=16,
              uv_center=(0.125, 0.375), uv_radius=0.116, thickness=0.08)
    # Stone oculus hood/shell crest
    c.box("SD_CanteraGrey", fp(to_u, 0.38, 10.35), (1.35, 0.36, 0.42), rot_z=f_yaw)

    # --- 4D. NE North Belfry corner slit window (red recessed) + corner pilaster + high louver ---
    c.box("SD_Crimson", fp(18.0, 0.08, 6.20), (0.22, 0.14, 11.40), rot_z=f_yaw, omit_bottom=True)
    c.box("SD_Crimson", fp(20.6, 0.14, 3.65), (0.68, 0.20, 1.45), rot_z=f_yaw)
    c.box("SD_Glass", fp(20.6, 0.24, 3.65), (0.34, 0.08, 1.05), rot_z=f_yaw)
    c.box("SD_Crimson", fp(20.6, 0.12, 9.65), (0.85, 0.16, 1.15), rot_z=f_yaw)
    c.box("SD_Glass", fp(20.6, 0.20, 9.65), (0.48, 0.06, 0.80), rot_z=f_yaw)

    # 5. TALL CENTRAL BELL TOWER (3 double-arch crimson+cream tiers + cupulino + mini-lantern + cross!)
    tx, ty = fp(8.2, -3.9, 0.0)[:2]  # setback 3.9 m west of east facade, centered cleanly between both portals!
    # Lower square base shaft rising through roof to cornice (z = 9.5 .. 12.2)
    c.box("SD_Stucco", (tx, ty, 10.90), (5.55, 5.55, 2.80), rot_z=f_yaw)
    c.box("SD_Crimson", (tx, ty, 12.20), (5.92, 5.92, 0.38), rot_z=f_yaw)
    c.box("SD_Cantera", (tx, ty, 12.48), (6.08, 6.08, 0.22), rot_z=f_yaw)

    # Tier 1: 2 wide arches per side + curved wrought-iron balconies on East face!
    add_belfry_wall_open(c, tx, ty, 12.55, 17.55, size=5.20, yaw=f_yaw, n_arches=2, arch_w=1.35, arch_h=3.65, pier_thick=0.82)
    add_bell(c, tx + fu.x * 1.15 + fn.x * 1.45, ty + fu.y * 1.15 + fn.y * 1.45, 15.10, scale=0.72, yaw=f_yaw)
    add_bell(c, tx - fu.x * 1.15 + fn.x * 1.45, ty - fu.y * 1.15 + fn.y * 1.45, 15.10, scale=0.72, yaw=f_yaw)
    for sg in (-1.0, 1.0):
        b_pt = Vector((tx, ty)) + fu * (sg * 1.16) + fn * 2.52
        add_curved_balcony(c, b_pt.x, b_pt.y, 12.78, (fn.x, fn.y), radius=0.66, height=1.02)
    c.box("SD_Crimson", (tx, ty, 17.75), (5.68, 5.68, 0.42), rot_z=f_yaw)
    c.box("SD_Cantera", (tx, ty, 18.04), (5.84, 5.84, 0.18), rot_z=f_yaw)

    # Tier 2: 2 tall arches per side
    add_belfry_wall_open(c, tx, ty, 18.12, 22.42, size=4.38, yaw=f_yaw, n_arches=2, arch_w=1.12, arch_h=3.15, pier_thick=0.72)
    add_bell(c, tx, ty, 20.55, scale=0.68, yaw=f_yaw)
    c.box("SD_Crimson", (tx, ty, 22.60), (4.82, 4.82, 0.36), rot_z=f_yaw)
    c.box("SD_Cantera", (tx, ty, 22.86), (4.98, 4.98, 0.16), rot_z=f_yaw)

    # Tier 3: 2 narrower tall arches per side
    add_belfry_wall_open(c, tx, ty, 22.94, 26.42, size=3.56, yaw=f_yaw, n_arches=2, arch_w=0.88, arch_h=2.55, pier_thick=0.60)
    c.box("SD_Crimson", (tx, ty, 26.58), (3.92, 3.92, 0.32), rot_z=f_yaw)
    c.box("SD_Cantera", (tx, ty, 26.82), (4.06, 4.06, 0.14), rot_z=f_yaw)

    # Ribbed cream + crimson cupulino transition (curved tapering ribs!) + hollow square lantern + ornate cross!
    cup_prof = [(1.72, 26.88), (1.66, 27.38), (1.46, 27.92), (1.16, 28.36), (0.96, 28.58)]
    c.lathe("SD_Stucco", cup_prof, center=(tx, ty, 0.0), segs=8, rot_offset=f_yaw + math.pi / 8.0, smooth=True)
    c.dome_ribs("SD_Crimson", tx, ty, cup_prof, n_ribs=8, rot_offset=f_yaw + math.pi / 8.0, half_w=0.09, proj=0.09)
    # Tiny top single-arch lantern
    add_belfry_wall_open(c, tx, ty, 28.52, 29.95, size=1.68, yaw=f_yaw, n_arches=1, arch_w=0.58, arch_h=0.95, pier_thick=0.38)
    c.lathe("SD_Crimson", [(0.98, 29.95), (0.68, 30.38), (0.24, 30.68), (0.0, 30.80)],
            center=(tx, ty, 0.0), segs=4, rot_offset=f_yaw + math.pi * 0.25, smooth=False)
    add_iron_cross(c, tx, ty, 30.72, height=1.95, double_bar=True)

    # 6. NORTH BELFRY (NE corner flush beside Pino Suárez!)
    nbx, nby = fp(20.6, -2.55, 0.0)[:2]  # inside NE corner of templePolyWorld
    c.box("SD_Stucco", (nbx, nby, 11.45), (4.20, 4.20, 2.20), rot_z=f_yaw)
    c.box("SD_Crimson", (nbx, nby, 12.50), (4.48, 4.48, 0.30), rot_z=f_yaw)
    add_belfry_wall_open(c, nbx, nby, 12.64, 16.75, size=4.00, yaw=f_yaw, n_arches=1, arch_w=1.82, arch_h=3.10, pier_thick=0.82)
    add_bell(c, nbx, nby, 14.95, scale=0.86, yaw=f_yaw)
    c.box("SD_Crimson", (nbx, nby, 16.92), (4.44, 4.44, 0.34), rot_z=f_yaw)
    c.lathe("SD_Dome", [(1.98, 17.08), (1.72, 17.65), (0.98, 18.22), (0.28, 18.58), (0.0, 18.70)],
            center=(nbx, nby, 0.0), segs=4, rot_offset=f_yaw + math.pi * 0.25, smooth=False)
    c.lathe("SD_CanteraGrey", [(0.0, 18.60), (0.22, 18.80), (0.22, 19.04), (0.0, 19.24)], center=(nbx, nby, 0.0), segs=8, smooth=True)
    add_iron_cross(c, nbx, nby, 19.16, height=1.15)

    # 7. THREE RED TERRACOTTA DOMES (exact verified site_survey.json positions!)
    d_spec = sd["towersAndDomesSpec"]
    for key, pointed in (
        ("terceraOrdenEastDome", True),
        ("mainCrossingDome", True),
        ("rosarioWestDome", False),
    ):
        sp = d_spec[key]
        dx, dy = to_b(sp["centerWorld"][0], sp["centerWorld"][1])[:2]
        build_red_dome(
            c, dx, dy,
            r_drum=sp["radiusM"],
            z_base=sp["drumBaseY"] - 0.6,
            z_drum_top=sp["drumBaseY"] + 3.4,
            z_dome_top=sp["domeTopY"],
            z_lantern_top=sp["lanternTopY"],
            z_cross_top=sp["crossTopY"],
            pointed_lantern=pointed,
        )

    # 8. ATRIUM PAVING (DEM + 0.18 m gentle slope, buried skirt down to -2.20 m!)
    atrium_ccw = ring_to_b_ccw(sd["atriumPolyWorld"])

    def atrium_z_fn(bx: float, by: float) -> float:
        gx = bx + ORIGIN_X
        gz = ORIGIN_Z - by
        return sample_rel(gx, gz) + 0.18

    c.poly_cap("SD_Atrium", atrium_ccw, atrium_z_fn, uv_scale=0.22, facing_up=True)
    # Perimeter stone riser walls down to SKIRT_Z (buried so slope never floats!)
    bm_a, uv_a = c.get("SD_CanteraGrey")
    na = len(atrium_ccw)
    for i in range(na):
        x1, y1 = atrium_ccw[i]
        x2, y2 = atrium_ccw[(i + 1) % na]
        zt1, zt2 = atrium_z_fn(x1, y1), atrium_z_fn(x2, y2)
        v0 = bm_a.verts.new((x1, y1, SKIRT_Z))
        v1 = bm_a.verts.new((x2, y2, SKIRT_Z))
        v2 = bm_a.verts.new((x2, y2, zt2))
        v3 = bm_a.verts.new((x1, y1, zt1))
        f = bm_a.faces.new((v0, v1, v2, v3))
        f.smooth = False
        box_uv(f, uv_a, scale=0.25)

    # 9. CONVENT WING — 4 WATERTIGHT SEMICIRCULAR ARCHES (south side of atrium!)
    c_p0 = Vector(to_b(*sd["conventWing4ArchSegmentWorld"][0])[:2])
    c_p1 = Vector(to_b(*sd["conventWing4ArchSegmentWorld"][1])[:2])
    c_vec = c_p1 - c_p0
    c_len = c_vec.length
    cu = c_vec.normalized()                 # west -> east along convent wing
    # North normal pointing INTO the atrium (toward -Z game = +Y Blender!)
    cn = Vector((-cu.y, cu.x))
    if cn.y < 0.0:
        cn = -cn
    c_yaw = math.atan2(cu.y, cu.x)
    c_depth = 0.44  # solid wall veneer projecting cleanly northward into atrium (0 z-fighting vs cp[911]!)
    c_h = 8.45

    def cp(u: float, out_d: float, z: float) -> tuple[float, float, float]:
        xy = c_p0 + cu * u + cn * out_d
        return (xy.x, xy.y, z)

    # Solid backing wall + south end return cap so aerial views look thick and monolithic!
    c.box("SD_ConventStucco", cp(c_len * 0.5, 0.06, 0.5 * (SKIRT_Z + c_h)), (c_len, 0.14, c_h - SKIRT_Z), rot_z=c_yaw, omit_bottom=True)
    c.box("SD_ConventStucco", cp(c_len - 0.18, c_depth * 0.5, 0.5 * (SKIRT_Z + c_h)), (0.36, c_depth + 0.04, c_h - SKIRT_Z), rot_z=c_yaw, omit_bottom=True)
    # Upper floor wall solid above arches (z = 3.85 .. 8.45)
    c.box("SD_ConventStucco", cp(c_len * 0.5, c_depth * 0.5, 0.5 * (3.70 + c_h)), (c_len, c_depth, c_h - 3.70), rot_z=c_yaw)
    # Crimson top cornice band + roof cap
    c.box("SD_Crimson", cp(c_len * 0.5, c_depth * 0.5 + 0.05, c_h + 0.16), (c_len + 0.18, c_depth + 0.22, 0.34), rot_z=c_yaw)

    # 4 ground-floor semicircular arches with TRUE curved crimson archivolts & radial iron fanlights!
    n_arch = 4
    bay_w = (c_len - 1.40) / n_arch
    arch_w = 2.86
    arch_r = arch_w * 0.5
    pier_w = bay_w - arch_w
    z_a0 = 0.10
    z_sp = z_a0 + 2.25
    c.box("SD_ConventStucco", cp(0.35, c_depth * 0.5, 0.5 * (SKIRT_Z + 3.75)), (0.72, c_depth, 3.75 - SKIRT_Z), rot_z=c_yaw, omit_bottom=True)
    c.box("SD_ConventStucco", cp(c_len - 0.35, c_depth * 0.5, 0.5 * (SKIRT_Z + 3.75)), (0.72, c_depth, 3.75 - SKIRT_Z), rot_z=c_yaw, omit_bottom=True)
    for k in range(n_arch):
        u_mid = 0.70 + (k + 0.5) * bay_w
        if k < n_arch - 1:
            u_pier = 0.70 + (k + 1) * bay_w
            c.box("SD_ConventStucco", cp(u_pier, c_depth * 0.5, 0.5 * (SKIRT_Z + 3.75)), (pier_w + 0.04, c_depth, 3.75 - SKIRT_Z), rot_z=c_yaw, omit_bottom=True)
            c.box("SD_Crimson", cp(u_pier, c_depth + 0.02, 1.30), (pier_w * 0.42, 0.07, 2.20), rot_z=c_yaw)
        # Watertight semicircular arch spandrel wedge + curved crimson archivolt + side jamb trims!
        c.solid_arch_panel("SD_ConventStucco", cp(u_mid, c_depth * 0.5, z_sp), c_yaw, arch_w, arch_r, c_depth, top_extra=0.05, n_seg=7)
        c.curved_archivolt("SD_Crimson", cp(u_mid, c_depth + 0.03, z_sp), c_yaw, arch_r, arch_r + 0.22, 0.08, n_seg=7)
        for sg in (-1.0, 1.0):
            c.box("SD_Crimson", cp(u_mid + sg * (arch_r + 0.11), c_depth + 0.03, 0.5 * (z_a0 + z_sp)), (0.22, 0.08, z_sp - z_a0), rot_z=c_yaw)
        # Dark recessed interior glazing + true RADIAL wrought-iron fanlight spokes!
        c.box("SD_Glass", cp(u_mid, 0.16, 0.5 * (z_a0 + z_sp + arch_r)), (arch_w, 0.08, z_sp + arch_r - z_a0), rot_z=c_yaw)
        c.bar_dir("SD_Iron", cp(u_mid - arch_r, 0.24, z_sp), cp(u_mid + arch_r, 0.24, z_sp), thickness=0.055)
        c.bar_dir("SD_Iron", cp(u_mid, 0.24, z_a0), cp(u_mid, 0.24, z_sp), thickness=0.055)
        for ray_a in (35, 72, 108, 145):
            ra = math.radians(ray_a)
            p_end = cp(u_mid + math.cos(ra) * (arch_r - 0.02), 0.24, z_sp + math.sin(ra) * (arch_r - 0.02))
            c.bar_dir("SD_Iron", cp(u_mid, 0.24, z_sp), p_end, thickness=0.038)

        # Upper floor: 3 dark red-framed windows over arches 0, 1, 2 (from west near church -> east, matching Photo 1!)
        if k in (0, 1, 2):
            wz = 6.20
            ww = 1.25 if k > 0 else 1.05
            wh = 1.65 if k > 0 else 1.35
            c.box("SD_Crimson", cp(u_mid, c_depth + 0.06, wz), (ww + 0.44, 0.12, wh + 0.44), rot_z=c_yaw)
            c.box("SD_Glass", cp(u_mid, c_depth + 0.11, wz), (ww, 0.06, wh), rot_z=c_yaw)
            c.bar("SD_Iron", cp(u_mid, c_depth + 0.15, wz), (0.04, 0.04, wh), rot_z=c_yaw)
            c.bar("SD_Iron", cp(u_mid, c_depth + 0.15, wz), (ww, 0.04, 0.04), rot_z=c_yaw)
            # Faded colonial fresco mural strip centered cleanly between window sill and curved archivolt!
            if k in (1, 2):
                c.quad_uv("SD_ArtAtlas",
                          [cp(u_mid - 0.56, c_depth + 0.04, 3.96), cp(u_mid + 0.56, c_depth + 0.04, 3.96),
                           cp(u_mid + 0.56, c_depth + 0.04, 5.14), cp(u_mid - 0.56, c_depth + 0.04, 5.14)],
                          uv_rect=UV_FRESCO, expected_n=(cn.x, cn.y, 0.0))

    # Convent wall colonial lantern
    add_wall_lantern(c, *cp(0.70 + bay_w * 1.0, c_depth, 3.15), cn.x, cn.y)

    # 10. CRUZ ATRIAL (monolithic carved rose-cantera cross w/ Arma Christi reliefs!)
    cgx, cgz = sd["crossWorldPos"]
    cbx, cby = to_b(cgx, cgz)[:2]
    cz0 = atrium_z_fn(cbx, cby)
    # Stepped base + paneled pedestal + flared cornice + 3-step molded socket
    c.box("SD_CanteraGrey", (cbx, cby, cz0 + 0.12), (2.02, 2.02, 0.24), rot_z=f_yaw, omit_bottom=True)
    c.box("SD_Cantera", (cbx, cby, cz0 + 1.02), (1.42, 1.42, 1.62), rot_z=f_yaw, omit_bottom=True)
    c.box("SD_CanteraGrey", (cbx, cby, cz0 + 1.94), (1.84, 1.84, 0.24), rot_z=f_yaw)
    c.box("SD_CanteraGrey", (cbx, cby, cz0 + 2.18), (1.12, 1.12, 0.26), rot_z=f_yaw)
    c.box("SD_Cantera", (cbx, cby, cz0 + 2.42), (0.86, 0.86, 0.22), rot_z=f_yaw)
    c.box("SD_CanteraGrey", (cbx, cby, cz0 + 2.62), (0.64, 0.64, 0.18), rot_z=f_yaw)
    # Monolithic vertical shaft & horizontal arms (f_yaw puts local X along fu = S->N, local Y along fn = E->W!)
    c.box("SD_CanteraGrey", (cbx, cby, cz0 + 4.48), (0.44, 0.40, 3.60), rot_z=f_yaw)
    c.box("SD_CanteraGrey", (cbx, cby, cz0 + 5.18), (2.56, 0.38, 0.42), rot_z=f_yaw)
    # Sculpted Arma Christi relief plaques proudly facing East (atrium) & West (church)!
    cx_off = fn.x * 0.22
    cy_off = fn.y * 0.22
    c.quad_uv("SD_ArtAtlas",
              [(cbx + cx_off - fu.x * 0.20, cby + cy_off - fu.y * 0.20, cz0 + 2.86),
               (cbx + cx_off + fu.x * 0.20, cby + cy_off + fu.y * 0.20, cz0 + 2.86),
               (cbx + cx_off + fu.x * 0.20, cby + cy_off + fu.y * 0.20, cz0 + 5.02),
               (cbx + cx_off - fu.x * 0.20, cby + cy_off - fu.y * 0.20, cz0 + 5.02)],
              uv_rect=UV_ARMA, expected_n=(fn.x, fn.y, 0.0))
    c.quad_uv("SD_ArtAtlas",
              [(cbx - cx_off + fu.x * 0.20, cby - cy_off + fu.y * 0.20, cz0 + 2.86),
               (cbx - cx_off - fu.x * 0.20, cby - cy_off - fu.y * 0.20, cz0 + 2.86),
               (cbx - cx_off - fu.x * 0.20, cby - cy_off - fu.y * 0.20, cz0 + 5.02),
               (cbx - cx_off + fu.x * 0.20, cby - cy_off + fu.y * 0.20, cz0 + 5.02)],
              uv_rect=UV_ARMA, expected_n=(-fn.x, -fn.y, 0.0))
    # Rounded end finials attached flush to the South/North arm tips!
    for sg in (-1.0, 1.0):
        c.lathe("SD_CanteraGrey", [(0.0, -0.14), (0.14, -0.07), (0.14, 0.07), (0.0, 0.14)],
                center=(cbx + fu.x * sg * 1.29, cby + fu.y * sg * 1.29, cz0 + 5.18), segs=6, smooth=True)

    # 11. Black wrought-iron bollards strictly inside atrium perimeter (Vicente Guerrero & NE corner!)
    a_ne = Vector(to_b(-1019.77, 314.87)[:2])
    a_se = Vector(to_b(-1011.82, 348.14)[:2])
    a_nw = Vector(to_b(-1042.66, 322.66)[:2])
    # Along east curb (inset 0.65 m west into atrium!)
    for k in range(6):
        t = 0.08 + k * 0.14
        p = a_ne.lerp(a_se, t) - fn * 0.65
        pz = atrium_z_fn(p.x, p.y)
        c.lathe("SD_Iron", [(0.092, 0.0), (0.080, 0.72), (0.092, 0.85), (0.0, 0.94)],
                center=(p.x, p.y, pz - 0.02), segs=6, smooth=True)
    # Along north-east curb corner on Pino Suárez (inset 0.65 m south into atrium!)
    for t in (0.14, 0.30, 0.46):
        p = a_ne.lerp(a_nw, t) + Vector((0.18, -0.62))
        pz = atrium_z_fn(p.x, p.y)
        c.lathe("SD_Iron", [(0.092, 0.0), (0.080, 0.72), (0.092, 0.85), (0.0, 0.94)],
                center=(p.x, p.y, pz - 0.02), segs=6, smooth=True)

    objs = c.build(mats)
    return objs, sd


def export_glb_and_footprint(objs: list[bpy.types.Object], sd: dict) -> dict:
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
        export_image_quality=80,
    )

    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    xs = [p.x for p in pts]
    ys_gltf = [p.z for p in pts]
    zs_gltf = [-p.y for p in pts]

    size_b = OUT_GLB.stat().st_size
    n_tex = len(list(bpy.data.images))
    stats = {
        "heroId": "santo_domingo",
        "glbPath": "public/models/santo_domingo.glb",
        "origin": {"x": ORIGIN_X, "z": ORIGIN_Z},
        "baseY": BASE_Y,
        "rotationY": 0.0,
        "templeAxisYawRad": sd["rotationY"],
        "worldXZ": sd["templePolyWorld"],
        "atriumWorldXZ": sd["atriumPolyWorld"],
        "conventWingWorldSeg": sd["conventWing4ArchSegmentWorld"],
        "crossWorldXZ": sd["crossWorldPos"],
        "suppressOsmIndices": sd["suppressOsmIndices"],
        "castShadowGuide": {
            "castTrue": [
                "SD_Stucco", "SD_ConventStucco", "SD_Crimson", "SD_Dome",
                "SD_Cantera", "SD_CanteraGrey", "SD_WineDado", "SD_Iron", "SD_Bronze",
            ],
            "castFalse": ["SD_Atrium", "SD_Glass", "SD_ArtAtlas", "SD_WoodDoor"],
            "receiveTrue": "ALL_EXCEPT_GLASS",
        },
        "noPs1SnapMeshes": ["SD_Glass"],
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
    OUT_FOOTPRINT.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(
        f"[SANTO_DOMINGO] {OUT_GLB.name}: {size_b:,d} B ({size_b/1024:.1f} KB) | "
        f"{total_tris:,d} tris | {total_verts:,d} verts | {len(objs)} meshes | {n_tex} textures"
    )
    print(
        f"[BOUNDS glTF] X[{min(xs):.2f},{max(xs):.2f}] Y[{min(ys_gltf):.2f},{max(ys_gltf):.2f}] Z[{min(zs_gltf):.2f},{max(zs_gltf):.2f}]"
    )
    return stats


def render_inspections(sd: dict) -> None:
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("SDInspectWorld")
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
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.30, 0.54, 0.84, 1.0)
    wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Warm sunlight from ENE illuminating main East facade, atrium & domes!
    for name, rot, col, energy in (
        ("KeySun", (math.radians(-48), 0.0, math.radians(-115)), (1.0, 0.94, 0.84), 3.3),
        ("FillSun", (math.radians(-50), 0.0, math.radians(65)), (0.64, 0.74, 0.96), 0.95),
    ):
        ld = bpy.data.lights.new(name, type="SUN")
        ld.color = col
        ld.energy = energy
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = rot
        bpy.context.collection.objects.link(lo)

    # Preview-only street plane at z = 0.02
    bpy.ops.mesh.primitive_plane_add(size=220.0, location=(0.0, 0.0, 0.02))
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("PreviewStreet")
    gm.use_nodes = True
    bsdf = gm.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.34, 0.32, 0.30, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    gnd.data.materials.append(gm)

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 24.0
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    scene.camera = co

    def bt(gx: float, gz: float, z: float) -> tuple[float, float, float]:
        return to_b(gx, gz, z)

    shots = [
        # 1. East main facade + atrium + Cruz Atrial + convent wing + FULL tower cross (matches Photo 1!)
        ("sd_01_east_facade.png", bt(-1007.5, 319.5, 2.5), bt(-1036.0, 340.0, 12.2), 19.5),
        # 2. True Pino Suárez postcard angle (Melchor Ocampo looking ENE toward domes + towers!)
        ("sd_02_from_pino_suarez.png", bt(-1149.37, 355.19, 2.3), bt(-1049.0, 340.0, 12.5), 36.0),
        # 3. Convent wing 4-arch close-up + radial fanlights + Santo Domingo portal
        ("sd_03_convent_portals.png", bt(-1019.0, 331.5, 2.8), bt(-1028.0, 344.5, 4.4), 24.0),
        # 4. Towers & 3 domes close-up elevated NE (check curved cupulino ribs!)
        ("sd_04_domes_towers.png", bt(-1015.0, 303.0, 26.5), bt(-1050.0, 341.0, 15.8), 30.0),
        # 5. Aerial overview checking exact polygon footprint + solid walls
        ("sd_05_aerial.png", bt(-1045.0, 398.0, 62.0), bt(-1046.0, 340.0, 8.0), 28.0),
        # 6. Close-up Cruz Atrial Arma Christi + Tercera Orden portal
        ("sd_06_cruz_tercera_orden.png", bt(-1018.8, 327.0, 2.5), bt(-1031.5, 333.2, 6.2), 26.0),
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
    objs, sd = build_santo_domingo()
    export_glb_and_footprint(objs, sd)
    if os.environ.get("SKIP_RENDERS") != "1":
        render_inspections(sd)


if __name__ == "__main__":
    main()
