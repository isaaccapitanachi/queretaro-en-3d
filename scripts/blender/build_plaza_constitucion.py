#!/usr/bin/env python3
"""Build the Plaza Constitución hero landmark GLB (post-2000 remodel).

HD-first PBR -> PS1 derived (Etapa 8+), Santa Rosa/Zenea pattern: merged
per-material collectors, packed 256px JPEG diffuse maps. Documentation,
palette, layout and footprint audit: PLAZA_CONSTITUCION_FUENTES.md.

Local frame (Blender, export_yup): origin = fountain centre game (-675, 152),
X = game +x, Y = game -z, Z = up. Contents: elevated cantera slab over the
plaza block (convex hull of parks pk[0..4] + 4 m, audited zero-overlap),
edge steps, circular "ojo de agua" fountain mound with dancing jets, the
golden globe pilasters, cube planters with shrubs, Nierman sculpture.

Run headless: Blender --background --python scripts/blender/build_plaza_constitucion.py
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
OUT_GLB = ROOT / "public" / "models" / "plaza_constitucion.glb"
TEX_DIR = ROOT / "refs" / "plaza_constitucion" / "tex_256"

ORIGIN_X, ORIGIN_Z = -675.0, 152.0  # game fountain centre
# Plaza slab polygon (game coords): convex hull of parks pk[0..4] buffered 4 m,
# simplified (see PLAZA_CONSTITUCION_FUENTES.md §4; audited 0 overlaps).
SLAB_PTS = [[-638.4, 157.9], [-658.2, 115.1], [-661.3, 114.9], [-699.2, 128.3],
            [-712.2, 134.5], [-712.5, 138.2], [-693.0, 180.8], [-673.3, 183.4],
            [-649.6, 173.2], [-638.7, 161.6]]
SLAB_TOP = 0.55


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


def flat_mat(name, color, roughness=0.9, metallic=0.0, emissive=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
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
    ccx = sum(p[0] for p in ring) / len(ring)
    ccy = sum(p[1] for p in ring) / len(ring)

    # Elevated cantera slab: retaining walls + paved top + edge steps
    c.ring_walls("CanteraDark", ring, -0.45, SLAB_TOP)
    c.triangulated("PavingDark", [ring], SLAB_TOP)
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 20:
            continue
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        # outward normal (away from centroid)
        ex, ey = (x2 - x1) / length, (y2 - y1) / length
        nx, ny = -ey, ex
        if nx * (mx - ccx) + ny * (my - ccy) < 0:
            nx, ny = -nx, -ny
        yaw = math.atan2(ey, ex)
        c.box("CanteraLight", (mx + nx * 0.5, my + ny * 0.5, 0.18), (length, 1.0, 0.75), rot_z=yaw)
        c.box("CanteraLight", (mx + nx * 1.45, my + ny * 1.45, 0.02), (length, 0.95, 0.42), rot_z=yaw)

    # Fountain: annular basin + paved mound with water sheet + dancing jets
    c.cyl("CanteraDark", (0, 0, 0.98), 9.6, 0.9, segments=24)
    c.cyl("CanteraLight", (0, 0, 1.48), 9.9, 0.3, segments=24)
    c.cyl("Water", (0, 0, 1.34), 9.05, 0.14, segments=24)
    c.cyl("PavingDark", (0, 0, 2.24), 8.4, 1.75, segments=24, radius_top=2.3)   # mound
    c.cyl("Water", (0, 0, 2.20), 8.62, 1.62, segments=24, radius_top=2.48)      # water sheet
    c.cyl("WhiteStone", (0, 0, 3.28), 1.5, 0.5, segments=12)                    # crown drum
    c.cyl("JetWhite", (0, 0, 5.20), 0.52, 3.4, segments=10, radius_top=0.07)    # centre jet
    for k in range(8):  # angled ring jets on the mound slope
        a = math.radians(k * 45 + 22)
        tilt = 0.45
        dirx, diry, dirz = math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)
        bx, by, bz = dirx * 5.2, diry * 5.2, 2.75
        c.cyl("JetWhite", (bx + dirx * 0.9, by + diry * 0.9, bz + dirz * 0.9), 0.10, 2.0,
              segments=6, radius_top=0.03, rot_y=tilt, rot_z=a)
    for k in range(12):  # small vertical jets near the basin rim
        a = math.radians(k * 30)
        c.cyl("JetWhite", (math.cos(a) * 7.9, math.sin(a) * 7.9, 1.95), 0.07, 1.15,
              segments=6, radius_top=0.02, rot_y=0.22, rot_z=a)

    # Golden globe pilasters along the slab edges (inset toward centroid)
    def edge_points(inset_m, step=13.0):
        pts = []
        for i in range(n):
            x1, y1 = ring[i]
            x2, y2 = ring[(i + 1) % n]
            length = math.hypot(x2 - x1, y2 - y1)
            if length < 4:
                continue
            ex, ey = (x2 - x1) / length, (y2 - y1) / length
            nx, ny = -ey, ex
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            if nx * (mx - ccx) + ny * (my - ccy) > 0:
                nx, ny = -nx, -ny  # inward
            cnt = int(length // step)
            for s in range(cnt + 1):
                t = (s + 0.5) / (cnt + 1)
                pts.append((x1 + (x2 - x1) * t + nx * inset_m, y1 + (y2 - y1) * t + ny * inset_m))
        return pts

    pillar_pts = edge_points(2.4)
    for idx, (px, py) in enumerate(pillar_pts):
        if math.hypot(px, py) < 13:
            continue  # keep the fountain ring clear
        c.box("GoldStone", (px, py, SLAB_TOP + 2.15), (0.55, 0.55, 4.3))
        c.box("GoldStone", (px, py, SLAB_TOP + 4.42), (0.82, 0.82, 0.28))
        c.cyl("GoldStone", (px, py, SLAB_TOP + 4.62), 0.12, 0.18, segments=8)
        c.sphere("GlobeWhite", (px, py, SLAB_TOP + 4.95), (0.32, 0.32, 0.32))
        if idx % 2 == 0:  # cube planter with shrub, offset inward
            ix = px + (ccx - px) * 0.06
            iy = py + (ccy - py) * 0.06
            c.box("CanteraLight", (ix, iy, SLAB_TOP + 0.55), (1.9, 1.9, 1.1))
            c.sphere("Hedge", (ix, iy, SLAB_TOP + 1.55), (1.0, 1.0, 0.78))

    # Leonardo Nierman sculpture (NE quadrant, abstract white forms)
    nx_, ny_, _ = B(-658, 134)
    c.cyl("CanteraDark", (nx_, ny_, SLAB_TOP + 0.25), 1.7, 0.5, segments=12)
    c.cyl("WhiteStone", (nx_, ny_, SLAB_TOP + 2.3), 0.48, 3.6, segments=10, radius_top=0.07,
          rot_y=0.35, rot_z=0.4)
    c.cyl("WhiteStone", (nx_ + 0.8, ny_ + 0.35, SLAB_TOP + 1.9), 0.4, 2.8, segments=10, radius_top=0.06,
          rot_y=-0.3, rot_z=2.2)
    c.sphere("WhiteStone", (nx_ - 0.5, ny_ - 0.3, SLAB_TOP + 2.9), (0.85, 0.28, 1.55), rot_z=0.5)

    # ---- Detail pass: medallion ring, walkway bands, flower beds, benches,
    # info booth, Qrobici docks, entry bollards (all on the slab top)
    def yaw_facing(fx, fy):
        return math.atan2(-fx, fy)

    # concentric medallion around the fountain (dark ring + rosa band)
    c.cyl("CanteraDark", (0, 0, SLAB_TOP + 0.03), 12.7, 0.06, segments=28)
    c.cyl("CanteraRosa", (0, 0, SLAB_TOP + 0.045), 11.5, 0.06, segments=28)

    # longest slab edges -> walkway entries + steps midlines
    edge_mid = []
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        length = math.hypot(x2 - x1, y2 - y1)
        if length >= 24:
            edge_mid.append(((x1 + x2) / 2, (y1 + y2) / 2, math.atan2(y2 - y1, x2 - x1), length))
    edge_mid.sort(key=lambda e: -e[3])
    for (mx, my, eyaw, _ln) in edge_mid[:4]:
        # walkway band from medallion to this edge
        dx, dy = mx, my
        dist = math.hypot(dx, dy)
        ux, uy = dx / dist, dy / dist
        start_r = 12.4
        end_r = dist - 1.2
        if end_r - start_r < 3:
            continue
        cxm = ux * (start_r + end_r) / 2
        cym = uy * (start_r + end_r) / 2
        c.box("CanteraLight", (cxm, cym, SLAB_TOP + 0.045), ((end_r - start_r), 3.6, 0.09),
              rot_z=math.atan2(uy, ux))
        # entry bollards flanking the walkway mouth
        px_, py_ = -uy, ux
        for sgn in (-1, 1):
            c.cyl("GoldStone", (mx + px_ * sgn * 2.1, my + py_ * sgn * 2.1, SLAB_TOP + 0.35), 0.09, 0.7, segments=8)
        # long flower beds inset from this edge at 1/3 and 2/3 points
        ex, ey = math.cos(eyaw), math.sin(eyaw)
        nx2, ny2 = -ey, ex
        if nx2 * (mx - ccx) + ny2 * (my - ccy) > 0:
            nx2, ny2 = -nx2, -ny2  # inward
        for t in (0.32, 0.68):
            bx = ex * (t - 0.5) * _ln * 0.62 + mx + nx2 * 4.6
            by = ey * (t - 0.5) * _ln * 0.62 + my + ny2 * 4.6
            if math.hypot(bx, by) < 16:
                continue
            c.box("CanteraDark", (bx, by, SLAB_TOP + 0.26), (10.5, 2.3, 0.52), rot_z=eyaw)
            c.box("CanteraRosa", (bx, by, SLAB_TOP + 0.55), (10.7, 2.5, 0.14), rot_z=eyaw)
            c.box("Flowers", (bx, by, SLAB_TOP + 0.62), (9.9, 1.8, 0.16), rot_z=eyaw)

    # benches: ring of 8 facing the fountain + edge benches facing inward
    def bench(cx_, cy_, yaw):
        # local: seat length along X, backrest at -Y, sitter faces +Y
        for si, soy in enumerate((-0.16, 0.0, 0.16)):
            ox = math.cos(yaw) * 0 + (-math.sin(yaw)) * soy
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

    for k in range(8):
        a = math.radians(k * 45 + 22)
        bx, by = math.cos(a) * 14.6, math.sin(a) * 14.6
        bench(bx, by, yaw_facing(-math.cos(a), -math.sin(a)))
    for (mx, my, eyaw, _ln) in edge_mid[:4]:
        fx, fy = -mx, -my
        fl = math.hypot(fx, fy)
        fx, fy = fx / fl, fy / fl
        for t in (-0.28, 0.28):
            bx = mx + math.cos(eyaw) * t * _ln - fx * 3.4
            by = my + math.sin(eyaw) * t * _ln - fy * 3.4
            if math.hypot(bx, by) < 15:
                continue
            bench(bx, by, yaw_facing(fx, fy))

    # tourist info booth (SE quadrant) + Qrobici dock row (south edge)
    bx_, by_, _ = B(-648, 168)
    c.box("CanteraDark", (bx_, by_, SLAB_TOP + 0.15), (3.6, 3.0, 0.3))
    c.box("CanteraLight", (bx_, by_, SLAB_TOP + 1.5), (3.2, 2.6, 2.1))
    c.box("GoldStone", (bx_, by_, SLAB_TOP + 2.68), (3.9, 3.3, 0.18))
    c.box("CanteraDark", (bx_, by_ - 1.32, SLAB_TOP + 1.9), (2.2, 0.1, 0.75))  # south window band
    c.box("CanteraDark", (bx_ - 1.62, by_, SLAB_TOP + 1.35), (0.1, 1.1, 1.9))  # west door
    qx_, qy_, _ = B(-668, 176)
    for qi in range(6):
        c.cyl("CanteraDark", (qx_ + qi * 1.1 - 2.75, qy_, SLAB_TOP + 0.5), 0.09, 1.0, segments=8)
    c.box("GoldStone", (qx_ - 2.75, qy_, SLAB_TOP + 1.15), (0.18, 0.5, 1.4))
    c.box("CanteraLight", (qx_ - 2.75, qy_, SLAB_TOP + 1.9), (0.5, 0.16, 0.7))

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
    mesh_objs = [o for o in objs if o.type == "MESH"]
    faces = sum(len(o.data.polygons) for o in mesh_objs)
    print(f"[CONST] exported {OUT_GLB} ({size:,} bytes, {len(mesh_objs)} meshes, ~{faces} faces, {len(pillar_pts)} pilasters)")


build()
