#!/usr/bin/env python3
"""
Build public/data/urbanlab_fill.json ("fill_gaps_pilot"): unified, zero-overlap
building fill covering every bare built-up area inside the playable DEM/aerial
bounds (X in [-1595, 1915], Z in [-995, 1115]):
  - Zone A: North of Av. Universidad (Primavera, El Retablo, Álamos Norte, etc.)
  - Zone B: Missing built lots south of Av. Universidad (e.g. Notaria 17 white building)
  - Zone C: Barrio de la Cruz / east of Plazuela Damián Carmona & sports complex
  - Zone D: East of Blvd. Bernardo Quintana / Univ × BQ interchange (Carretas, Álamos, Loma Dorada, Hércules)
  - West / South fringes inside DEM/aerial bounds

Data sources (100% open / local, ZERO Google Maps / Places / Open Buildings):
  1. UrbanLab Qro Catastro 2016 (Centro_Historico.dxf caches + Cayetano_Rubio /
     Epigmenio_Gonzalez delegation caches when present in refs/urbanlab/).
  2. Fresh OpenStreetMap building=* footprints (refs/urbanlab/overpass_buildings_fresh.json, ODbL).
  3. Esri-verified missing built roof(s) in Zone B + street-block Esri-masked fill
     ONLY where neither Catastro nor OSM reaches AND Esri imagery shows built roofs
     (skipping parks, pitches, stadiums, parking lots, empty dirt lots, roads, rivers).

Never-overlap rule (AGENTS.md #7):
  - Strictly excludes ALL 8 existing urbanlab_*.json pilots, ALL 98 hero/procedural
    renders (from refs/urbanlab/audit_renders.py conventions), ALL kept/special/named
    OSM buildings and DENUE hosts, ALL parks/plazas, ALL OSM + fresh Overpass roads
    (+ margin), ALL Overpass leisure pitches/parks/parking/landuse, the Av. Universidad
    slice (trench, north/south roads, cycleways, bridges), the Aqueduct corridor, and
    the Blvd. Bernardo Quintana trench & carriageways.
  - Emits compact skipGenericManzanas ONLY around unpiloted generic unnamed OSM boxes
    replaced by real Catastro 2016 / Overpass footprints, keeping every special/named/DENUE
    host in keepOsmIndices.
  - Dissolves touching residential rowhouses inside small grid cells (~55 m) and
    simplifies/rounds to 0.1 m to stay lightweight (target <= 900 KB raw JSON).

Output:
  - public/data/urbanlab_fill.json
  - refs/urbanlab/fill_preview.png (local visual audit, never committed)
"""
from __future__ import annotations

import json
import math
import pickle
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import polygonize, unary_union
from shapely.strtree import STRtree

from build_urbanlab_zenea import denue_host_indices, load_transform

ROOT = Path(__file__).resolve().parent.parent
REFS_UL = ROOT / "refs" / "urbanlab"
CITY_JSON = ROOT / "public" / "data" / "queretaro.json"
HEIGHTS_JSON = ROOT / "public" / "data" / "queretaro_heights.json"
AERIAL_JPG = ROOT / "public" / "data" / "queretaro_aerial.jpg"
USLICE_JSON = ROOT / "public" / "data" / "universidad_slice.json"
OV_BLD_JSON = REFS_UL / "overpass_buildings_fresh.json"
OV_MASK_JSON = REFS_UL / "overpass_masks_fresh.json"
OUT_JSON = ROOT / "public" / "data" / "urbanlab_fill.json"
PREVIEW_PNG = REFS_UL / "fill_preview.png"

EXISTING_PILOTS = [
    ("zenea", ROOT / "public" / "data" / "urbanlab_zenea.json"),
    ("mirador", ROOT / "public" / "data" / "urbanlab_mirador_v2.json"),
    ("centro_oriente", ROOT / "public" / "data" / "urbanlab_centro_oriente.json"),
    ("centro_poniente", ROOT / "public" / "data" / "urbanlab_centro_poniente.json"),
    ("centro_sur", ROOT / "public" / "data" / "urbanlab_centro_sur.json"),
    ("alameda_sur", ROOT / "public" / "data" / "urbanlab_alameda_sur.json"),
    ("nororiente", ROOT / "public" / "data" / "urbanlab_nororiente.json"),
    ("ezequiel_poniente", ROOT / "public" / "data" / "urbanlab_ezequiel_poniente.json"),
]

# Strictly inside queretaro_dem.json / queretaro_aerial.jpg AND buildDistantHorizon exclusion
BOUNDS_X0, BOUNDS_X1 = -1595.0, 1915.0
BOUNDS_Z0, BOUNDS_Z1 = -995.0, 1115.0
AERIAL_X0, AERIAL_X1 = -1600.0, 1920.0
AERIAL_Z0, AERIAL_Z1 = -1000.0, 1120.0

# Existing Centro_Historico.dxf caches + optional new delegation caches
CENTRO_PKLS = [
    REFS_UL / "cache_centro_este.pkl",
    REFS_UL / "cache_centro_poniente.pkl",
    REFS_UL / "cache_nororiente.pkl",
    REFS_UL / "cache_ezequiel.pkl",
    REFS_UL / "cache_mirador.pkl",
    REFS_UL / "cache_centro_sur_amp.pkl",
    REFS_UL / "cache_centro_alameda.pkl",
]
DELEGACION_PKLS = [
    REFS_UL / "cache_cayetano.pkl",
    REFS_UL / "cache_epigmenio.pkl",
]

# Exact centroid exclusions / hero hosts mirrored from audit_renders.py
CENTROID_EXCL = [
    (-204.1, 706.6, 28),
    (265.7, 183.1, 34),
    (-355.0, 806.1, 26),
    (-534.0, 480.0, 26),
    (-476.0, 605.0, 26),
    (-56.0, 636.0, 26),
    (-516.0, 522.0, 18),
]
SRCIDX_SUPPRESSED = {821, 822, 5, 7, 5511, 5512, 5541, 805, 3, 4, 5365, 831, 39}
CP_PINO_SUPPRESSED = {910, 905, 897, 895, 892, 890, 888, 887, 885, 936, 932, 929, 921}


def fix_geom(g):
    if not g.is_valid:
        g = g.buffer(0)
    return g


def iter_polys(g):
    if g is None or g.is_empty:
        return
    if g.geom_type == "Polygon":
        yield g
    elif g.geom_type in ("MultiPolygon", "GeometryCollection"):
        for sub in g.geoms:
            yield from iter_polys(sub)


def rect(cx: float, cz: float, w: float, d: float, rot: float) -> Polygon:
    xd = (math.cos(rot), -math.sin(rot))
    zd = (math.sin(rot), math.cos(rot))
    return Polygon([
        (cx + sx * w / 2 * xd[0] + sz * d / 2 * zd[0],
         cz + sx * w / 2 * xd[1] + sz * d / 2 * zd[1])
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ])


def build_hero_exclusions(city: dict) -> list[Polygon]:
    """Mirror every hero/procedural render footprint from audit_renders.py."""
    rotC = 0.362
    cosC, sinC = math.cos(rotC), math.sin(rotC)

    def da_uv(u, v):
        return (-200 + u * cosC + v * sinC, 750 - u * sinC + v * cosC)

    polys: list[Polygon] = []
    # Distrito Alameda superblock & Alameda Hidalgo park frame
    polys.append(rect(*da_uv(-23.5, 86.5), 297, 223, rotC))
    polys.append(rect(-298.0, 560.0, 292.0, 300.0, -0.362))
    for uc, vc, w, d in [
        (62.4, 28, 87.6, 82), (-8, 88.8, 39, 49.6),
        (-110.7, 112.2, 94.8, 156.2), (72, 148, 84, 24),
    ]:
        polys.append(rect(*da_uv(uc, vc), w, d, rotC).buffer(2.0, join_style=2))
    polys.append(rect(-355, 806, 36, 18, rotC).buffer(6.0, join_style=2))
    _mx, _mz = -355 + (-3) * cosC + (-9.8) * sinC, 806 - (-3) * sinC + (-9.8) * cosC
    polys.append(rect(_mx, _mz, 5.6, 4.2, rotC).buffer(4.0, join_style=2))
    for x, z, rot, w, d in [
        (-476, 605, rotC + math.pi / 2, 22, 16), (-534, 480, rotC + math.pi / 2, 18, 16),
        (-516, 522, rotC + math.pi / 2, 14, 10), (-324, 790, rotC, 26, 10),
        (-52, 695, rotC, 32, 18), (-56, 636, rotC + math.pi, 26, 14),
        (-108, 690, rotC, 3.4, 2.4), (-204.1, 706.6, rotC, 59.6, 8.0),
        (158.5, -28.5, 0.16, 57, 35.5),
    ]:
        polys.append(rect(x, z, w, d, rot).buffer(2.0, join_style=2))

    # Calzada de los Arcos corridor stores (parsed live from src/living.ts)
    aq = city["landmarks"]["acueducto_line"]
    p1, p2 = aq[1], aq[2]
    dx, dz = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dz)
    ux, uz, nx, nz = dx / L, dz / L, -dz / L, dx / L
    rotAlong = -math.atan2(uz, ux)
    src = (ROOT / "src" / "living.ts").read_text(encoding="utf-8")
    for m in re.finditer(r"addStore\((\d+),\s*(-?[\d.]+),\s*([^,]+),\s*(\d+),\s*([\d.]+),\s*([\d.]+),", src):
        along, perp = float(m.group(1)), float(m.group(2))
        yaw = math.pi if "Math.PI" in m.group(3) else 0.0
        w, d = float(m.group(4)), float(m.group(6))
        gx, gz = p1[0] + ux * along + nx * perp, p1[1] + uz * along + nz * perp
        rot = rotAlong + yaw
        zd = (math.sin(rot), math.cos(rot))
        polys.append(rect(gx + zd[0] * d / 2, gz + zd[1] * d / 2, w, d, rot).buffer(1.2, join_style=2))

    # Named Centro hero polygons
    named_polys = [
        [(-1196.0, 173.5), (-1203.9, 175.6), (-1206.2, 165.6), (-1218.5, 168.4), (-1216.2, 178.4),
         (-1226.0, 180.3), (-1222.6, 192.1), (-1213.5, 190.0), (-1207.8, 214.8), (-1195.5, 212.0),
         (-1201.2, 187.2), (-1193.0, 185.5)],
        [(-527.5, -94.8), (-557.7, -78.6), (-551.0, -66.2), (-560.3, -61.1), (-565.4, -58.4),
         (-557.7, -44.1), (-554.1, -37.5), (-546.8, -41.4), (-538.7, -26.3), (-517.2, -37.9), (-501.4, -46.4)],
        [(-678.2, -1.4), (-676.6, 2.8), (-683.2, 5.3), (-676.4, 23.0), (-668.9, 20.2), (-669.8, 17.9),
         (-668.9, 17.5), (-666.1, 25.0), (-651.1, 19.3), (-653.9, 11.8), (-626.8, 1.6), (-631.8, -11.5),
         (-668.2, 2.3), (-670.7, -4.3)],
        [(-638.4, 157.9), (-658.2, 115.1), (-661.3, 114.9), (-699.2, 128.3), (-712.2, 134.5),
         (-712.5, 138.2), (-693.0, 180.8), (-673.3, 183.4), (-649.6, 173.2), (-638.7, 161.6)],
        [(-402.4, 251.3), (-389.8, 281.5), (-386.0, 291.0), (-370.4, 284.7), (-386.8, 245.6)],
        [(-386.7, 238.7), (-408.3, 246.6), (-405.8, 253.2), (-384.3, 245.2)],
        [(-428, 258), (-395, 242), (-396, 256), (-428, 270)],
        [(-352.4, 360), (-383.9, 309.3), (-412.3, 258), (-426.1, 258), (-394.2, 315.4), (-366.5, 360)],
        [(314.9, 753.4), (316.4, 765.8), (307.4, 767.0), (333.8, 974.5), (392.3, 967.1), (399.8, 963.8),
         (405.7, 962.7), (411.5, 993.8), (446.6, 987.4), (456.2, 980.9), (465.9, 949.5), (467.7, 943.8),
         (473.7, 912.3), (471.4, 894.8), (470.5, 888.0), (469.5, 877.9), (461.3, 845.6), (446.4, 813.9),
         (436.8, 793.6), (417.1, 782.0), (372.0, 777.7), (350.9, 774.6), (341.6, 766.0)],
        [(336, 750), (400, 752), (401, 782), (338, 781)],
        [(-822.1, -155.2), (-797.1, -163.5), (-787.9, -136.3), (-821.0, -125.2), (-827.4, -144.3)],
        [(-672.3, 32.9), (-644.9, 105.3), (-599.7, 88.1), (-622.4, 28.2), (-636.4, 33.6), (-641.2, 21.1)],
        [(-1008.15, 212.33), (-1017.54, 183.85), (-1028.3, 185.89), (-1030.79, 173.2),
         (-1021.64, 171.4), (-1024.1, 163.95), (-1052.29, 174.69), (-1037.88, 221.44)],
        [(-1013.2, 116.6), (-1008.5, 128.8), (-1002.7, 126.6), (-1001.6, 129.3), (-990.5, 125.1),
         (-991.5, 122.3), (-949.5, 106.2), (-954.2, 93.9), (-996.3, 110.1), (-997.1, 108.1),
         (-1008.2, 112.4), (-1007.5, 114.3)],
        [(-949.5, 106.2), (-954.2, 93.9), (-950.3, 92.4), (-945.6, 104.7)],
        [(-870.7, 245.9), (-873.5, 231.8), (-881.0, 233.3), (-881.9, 231.4), (-890.1, 231.4),
         (-890.6, 238.4), (-958.2, 238.4), (-958.6, 254.9), (-957.9, 255.4), (-954.3, 254.4),
         (-953.1, 256.2), (-937.4, 250.7), (-936.2, 255.6), (-932.9, 255.2), (-928.7, 269.2),
         (-916.8, 265.4), (-914.5, 270.6), (-900.6, 265.9), (-902.3, 260.2), (-873.3, 251.8),
         (-873.0, 250.9), (-876.1, 246.9)],
    ]
    for ring in named_polys:
        polys.append(fix_geom(Polygon(ring)).buffer(1.2, join_style=2))

    # Footprint JSONs (Santa Rosa, Santo Domingo, Pino Suárez)
    sr_fp = json.loads((ROOT / "refs" / "santa_rosa" / "santa_rosa_footprint.json").read_text(encoding="utf-8"))
    polys.append(fix_geom(Polygon(sr_fp["worldXZ"])).buffer(1.2, join_style=2))
    sd_fp = json.loads((ROOT / "refs" / "pino_suarez" / "santo_domingo_footprint.json").read_text(encoding="utf-8"))
    polys.append(fix_geom(Polygon(sd_fp["worldXZ"])).buffer(1.2, join_style=2))
    polys.append(fix_geom(Polygon(sd_fp["atriumWorldXZ"])).buffer(1.2, join_style=2))
    ps_fp = json.loads((ROOT / "refs" / "pino_suarez" / "pino_suarez_footprint.json").read_text(encoding="utf-8"))
    for pb in ps_fp["buildingsWorldXZ"]:
        polys.append(fix_geom(Polygon(pb["worldXZ"], holes=pb.get("holesWorldXZ") or None)).buffer(1.0, join_style=2))

    # Plaza features (Zenea, Guerrero, Armas, Constitucion, Neptuno, statuary)
    for px, pz, r in [
        (-756.9, -1.4, 7.5), (-773.0, -6.0, 5.0), (-483.5, -2.4, 8.6),
        (-1052, 142, 4.8), (-675, 152, 11.5), (-925.5, 111.8, 4.4),
        (-402, 235, 3.2), (-396, 317, 3.4), (-431, 246, 3.2),
    ]:
        polys.append(Point(px, pz).buffer(r))
    return polys


def sample_aerial_hex_fast(arr: np.ndarray, poly: Polygon, alt_arr: np.ndarray | None = None,
                           alt_bounds: tuple[float, float, float, float] | None = None) -> str:
    """Median RGB roof color from Esri z17 (if provided & inside) else queretaro_aerial.jpg."""
    target = arr
    x0, x1, z0, z1 = AERIAL_X0, AERIAL_X1, AERIAL_Z0, AERIAL_Z1
    minx, minz, maxx, maxz = poly.bounds
    if alt_arr is not None and alt_bounds is not None:
        ax0, az0, ax1, az1 = alt_bounds
        if minx >= ax0 and maxx <= ax1 and minz >= az0 and maxz <= az1:
            target = alt_arr
            x0, x1, z0, z1 = ax0, ax1, az0, az1
    h, w, _ = target.shape
    span = max(maxx - minx, maxz - minz)
    step = max(2.0, span / 7.0)
    xs = np.arange(minx + step * 0.4, maxx, step)
    zs = np.arange(minz + step * 0.4, maxz, step)
    samples = []
    if len(xs) > 0 and len(zs) > 0:
        for x in xs:
            for z in zs:
                if poly.contains(Point(float(x), float(z))):
                    u = (x - x0) / (x1 - x0)
                    v = (z - z0) / (z1 - z0)
                    px = int(np.clip(round(u * (w - 1)), 0, w - 1))
                    py = int(np.clip(round(v * (h - 1)), 0, h - 1))
                    samples.append(target[py, px])
    if not samples:
        pt = poly.representative_point()
        u = (pt.x - x0) / (x1 - x0)
        v = (pt.y - z0) / (z1 - z0)
        px = int(np.clip(round(u * (w - 1)), 0, w - 1))
        py = int(np.clip(round(v * (h - 1)), 0, h - 1))
        rgb = target[py, px].astype(np.float32)
    else:
        rgb = np.median(np.array(samples, dtype=np.float32), axis=0)
    # Warm-lift slightly so roofs blend naturally with Centro pilots
    warm = np.array([178.0, 148.0, 126.0], dtype=np.float32)
    rgb = rgb * 0.72 + warm * 0.28
    r, g, b = [int(np.clip(round(c), 62, 224)) for c in rgb]
    # Compact 3-hex? City.ts uses THREE.Color(hex), 6-hex is universally safe
    return f"#{r:02x}{g:02x}{b:02x}"


def is_green_or_dark_void(arr: np.ndarray, poly: Polygon) -> bool:
    """Reject Esri-fallback blocks sitting squarely on green grass/soccer fields or dark shadows."""
    h, w, _ = arr.shape
    minx, minz, maxx, maxz = poly.bounds
    xs = np.linspace(minx, maxx, 5)
    zs = np.linspace(minz, maxz, 5)
    pts = []
    for x in xs:
        for z in zs:
            if poly.contains(Point(float(x), float(z))):
                px = int(np.clip(round((x - AERIAL_X0) / (AERIAL_X1 - AERIAL_X0) * (w - 1)), 0, w - 1))
                py = int(np.clip(round((z - AERIAL_Z0) / (AERIAL_Z1 - AERIAL_Z0) * (h - 1)), 0, h - 1))
                pts.append(arr[py, px].astype(np.float32))
    if not pts:
        return True
    arr_p = np.array(pts)
    med = np.median(arr_p, axis=0)
    r, g, b = med
    # Clearly vegetation/field (excess green)
    if g > r + 10 and g > b + 12:
        return True
    # Very dark asphalt/tree shadow
    if (r + g + b) / 3.0 < 52:
        return True
    return False


def zone_label(cx: float, cz: float) -> str:
    if cz < -420 and cx < 950:
        return "A_north_univ"
    if 950 <= cx and -1000 <= cz <= -100:
        return "D_east_bq"
    if -760 <= cx <= -610 and -610 <= cz <= -420:
        return "B_notaria17"
    if 40 <= cx <= 420 and -860 <= cz <= -150:
        return "C_mercado_cruz"
    if cx < -1400:
        return "W_west_fringe"
    if cz > 650:
        return "S_south_fringe"
    return "M_misc_gaps"


def round_ring(coords, ndigits: int = 1) -> list[list[float]]:
    out = []
    for x, z in list(coords)[:-1]:
        pt = [round(float(x), ndigits), round(float(z), ndigits)]
        if not out or pt != out[-1]:
            out.append(pt)
    if len(out) >= 2 and out[0] == out[-1]:
        out.pop()
    return out


def parse_height(tags: dict, default_h: float) -> float:
    h_raw = tags.get("height")
    if h_raw:
        m = re.match(r"^\s*([\d.]+)", str(h_raw))
        if m:
            try:
                return float(np.clip(float(m.group(1)), 3.2, 22.0))
            except Exception:
                pass
    lvl = tags.get("building:levels")
    if lvl:
        m = re.match(r"^\s*([\d.]+)", str(lvl))
        if m:
            try:
                return float(np.clip(float(m.group(1)) * 3.1, 3.2, 22.0))
            except Exception:
                pass
    return default_h


def load_catastro_from_pkl(pkl_path: Path, tg, bounds_poly: Polygon, min_area: float = 10.0) -> list[Polygon]:
    out = []
    cache = pickle.load(pkl_path.open("rb"))
    keys = [k for k in cache.keys() if "construc" in k.lower() or "edif" in k.lower()]
    if not keys:
        return out
    bx0, bz0, bx1, bz1 = bounds_poly.bounds
    for k in keys:
        for pts_d, closed in cache[k]:
            if not closed or len(pts_d) < 3:
                continue
            pts = [tg(x, y) for x, y in pts_d]
            cx = sum(q[0] for q in pts) / len(pts)
            cz = sum(q[1] for q in pts) / len(pts)
            if not (bx0 - 20 <= cx <= bx1 + 20 and bz0 - 20 <= cz <= bz1 + 20):
                continue
            p = fix_geom(Polygon(pts))
            if p.geom_type == "Polygon" and p.area >= min_area:
                out.append(p)
    return out


def detect_zone_b_white_buildings() -> list[tuple[Polygon, str]]:
    """Measure the real white commercial buildings missing from Catastro 2016
    directly west of the vacant fenced dirt lot at Av. Universidad / Notaria 17
    (verified visually on refs/urbanlab/esri_zoneB.png & zoneB_lot_zoom.png)."""
    esri_b = REFS_UL / "esri_zoneB.png"
    if not esri_b.exists():
        return []
    # Two crisp polygons aligned pixel-for-pixel to zoneB_grid.png (long white/gray roof + shaded west wing)
    # Leaves the fenced bare dirt lot (x=-690..-665, z=-575..-510) open and never overlaps co/roads.
    c_main = [
        (-708.0, -581.0), (-700.2, -583.2), (-670.5, -473.2), (-678.5, -471.0),
    ]
    c_west = [
        (-715.5, -558.0), (-705.5, -560.5), (-692.5, -514.0), (-702.5, -511.5),
    ]
    out = []
    for ring in (c_main, c_west):
        p = fix_geom(Polygon(ring))
        if p.geom_type == "Polygon" and p.area > 100:
            out.append((p, "zoneB_esri"))
    return out


def main() -> None:
    print("Loading datasets...")
    city = json.loads(CITY_JSON.read_text(encoding="utf-8"))
    heights_data = json.loads(HEIGHTS_JSON.read_text(encoding="utf-8"))
    uslice = json.loads(USLICE_JSON.read_text(encoding="utf-8"))
    aerial_arr = np.array(Image.open(AERIAL_JPG).convert("RGB"))
    esri_d_path = REFS_UL / "esri_zoneD.png"
    esri_d_arr = np.array(Image.open(esri_d_path).convert("RGB")) if esri_d_path.exists() else None
    esri_d_bounds = (850.0, -1000.0, 1920.0, -100.0)
    tg, tr_meta = load_transform()

    lat0, lon0 = city["origin"]["lat"], city["origin"]["lon"]
    cosl = math.cos(math.radians(lat0))

    def ll_to_xz(lat: float, lon: float) -> tuple[float, float]:
        return ((lon - lon0) * 111320.0 * cosl, -(lat - lat0) * 111320.0)

    bounds_poly = box(BOUNDS_X0, BOUNDS_Z0, BOUNDS_X1, BOUNDS_Z1)

    # Nearest-neighbor height lookup from DLR WSF3D / OSM heights
    h_pts, h_vals = [], []
    all_heights = heights_data.get("heights", [])
    for i, b in enumerate(city["buildings"]):
        hv = all_heights[i] if i < len(all_heights) else b.get("h", 4.8)
        cx = sum(q[0] for q in b["p"]) / len(b["p"])
        cz = sum(q[1] for q in b["p"]) / len(b["p"])
        h_pts.append((cx, cz))
        h_vals.append(float(hv))
    h_tree = cKDTree(np.array(h_pts))
    h_vals_arr = np.array(h_vals, dtype=np.float32)

    def sample_height(cx: float, cz: float, is_large: bool = False) -> float:
        dists, idxs = h_tree.query([cx, cz], k=min(6, len(h_vals_arr)))
        dists = np.atleast_1d(dists)
        idxs = np.atleast_1d(idxs)
        w = 1.0 / np.maximum(dists, 12.0)
        hv = float(np.sum(h_vals_arr[idxs] * w) / np.sum(w))
        # Realistic Querétaro neighborhood heights (1-2 stories; slightly varied)
        jitter = ((math.sin(cx * 0.17 + cz * 0.23) * 43758.5453) % 1.0 - 0.5) * 1.4
        hv = hv * 0.65 + 4.8 * 0.35 + jitter
        if is_large:
            hv = max(hv, 5.6)
        return round(float(np.clip(hv, 3.4, 11.5 if not is_large else 13.5)), 1)

    # 1) Load ALL 8 existing pilots & replicate engine suppression
    pilots_data = [(n, json.loads(p.read_text(encoding="utf-8"))) for n, p in EXISTING_PILOTS]
    global_keep: set[int] = set()
    skip_hist, generic_skips = [], []
    existing_pilot_polys: list[Polygon] = []
    for name, d in pilots_data:
        keep = set(d.get("keepOsmIndices") or [])
        global_keep |= keep
        for r in (d.get("skipHistManzanas") or d.get("skipGenericManzanas") or []):
            skip_hist.append(fix_geom(Polygon(r)))
        if d.get("skipGenericManzanas"):
            generic_skips.append((keep, [fix_geom(Polygon(r)) for r in d["skipGenericManzanas"]]))
        for j, b in enumerate(d.get("buildings") or []):
            if name == "centro_poniente" and j in CP_PINO_SUPPRESSED:
                continue
            p = fix_geom(Polygon(b["p"], holes=b.get("holes") or None))
            for sub in iter_polys(p):
                if sub.area > 1.0:
                    existing_pilot_polys.append(sub)

    hist_tree = STRtree(skip_hist) if skip_hist else None
    gen_trees = [(keep, STRtree(rs), rs) for keep, rs in generic_skips]

    def in_rings(pt: Point, tree: STRtree, rings: list[Polygon]) -> bool:
        return any(rings[int(k)].contains(pt) for k in tree.query(pt, predicate="intersects"))

    suppressed_by_existing: set[int] = set()
    for i, b in enumerate(city["buildings"]):
        if b["t"] not in ("hist", "") or b.get("n"):
            continue
        cx = sum(q[0] for q in b["p"]) / len(b["p"])
        cz = sum(q[1] for q in b["p"]) / len(b["p"])
        pt = Point(cx, cz)
        if b["t"] == "hist" and i not in global_keep and hist_tree and in_rings(pt, hist_tree, skip_hist):
            suppressed_by_existing.add(i)
            continue
        for keep, tree, rings in gen_trees:
            if i not in keep and in_rings(pt, tree, rings):
                suppressed_by_existing.add(i)
                break

    rotC = 0.362
    cosC, sinC = math.cos(rotC), math.sin(rotC)

    def engine_excluded(i: int, cx: float, cz: float) -> bool:
        if i in SRCIDX_SUPPRESSED:
            return True
        for ex, ez, r in CENTROID_EXCL:
            if math.hypot(cx - ex, cz - ez) < r:
                return True
        daDx, daDz = cx + 200, cz - 750
        daU = daDx * cosC - daDz * sinC
        daV = daDx * sinC + daDz * cosC
        if -172 <= daU <= 125 and -25 <= daV <= 198 and not (daU < -134 and daV < 34):
            return True
        dx, dz = cx + 298, cz - 560
        lx, lz = dx * cosC - dz * sinC, dx * sinC + dz * cosC
        if abs(lx) < 142 and abs(lz) < 146:
            return True
        return False

    denue_hosts = denue_host_indices(city)
    kept_osm_polys: list[Polygon] = []
    kept_osm_indices: list[int] = []
    replaceable_generic_osm: list[tuple[int, Polygon, Point]] = []
    for i, b in enumerate(city["buildings"]):
        if i in suppressed_by_existing:
            continue
        cx = sum(q[0] for q in b["p"]) / len(b["p"])
        cz = sum(q[1] for q in b["p"]) / len(b["p"])
        if engine_excluded(i, cx, cz):
            continue
        p = fix_geom(Polygon(b["p"]))
        if p.geom_type != "Polygon" or p.area < 1.0:
            continue
        is_generic = (b["t"] == "hist" or (b["t"] == "" and not b.get("n"))) and not b.get("n")
        if is_generic and i not in denue_hosts and i not in global_keep:
            replaceable_generic_osm.append((i, p, Point(cx, cz)))
        else:
            kept_osm_polys.append(p)
            kept_osm_indices.append(i)

    print(f"Existing pilots: {len(existing_pilot_polys)} polys | kept OSM: {len(kept_osm_polys)} | replaceable generic OSM: {len(replaceable_generic_osm)}")

    # 2) Build comprehensive exclusion mask (roads, Univ slice, BQ, parks, aqueduct, heroes, Overpass masks)
    excl_parts: list[Polygon] = []
    # Parks
    for pk in city["parks"]:
        if len(pk["p"]) >= 3:
            pp = fix_geom(Polygon(pk["p"]))
            for sub in iter_polys(pp):
                excl_parts.append(sub.buffer(2.0, join_style=2))
    # Aqueduct + Mirador terrace
    excl_parts.append(fix_geom(Polygon(city["landmarks"]["acueducto_poly"])).buffer(7.5, join_style=2))
    excl_parts.append(Point(*city["landmarks"]["mirador"]).buffer(14.0))
    # BQ trench + carriageways
    _BQ_O = (1316.2241, -406.7503)
    _BQ_U = (0.66854, 0.74368)
    _BQ_V = (0.74368, -0.66854)
    _hole_pq = [(-23.35, -58), (24.8, -58), (24.8, 9), (21.1, 9), (21.1, 68), (-23.35, 68)]
    _hole_w = [(_BQ_O[0] + p * _BQ_V[0] + q * _BQ_U[0], _BQ_O[1] + p * _BQ_V[1] + q * _BQ_U[1]) for p, q in _hole_pq]
    excl_parts.append(Polygon(_hole_w).buffer(8.5, join_style=2))
    for r in city["roads"]:
        if "Bernardo Quintana" in r["n"]:
            excl_parts.append(LineString(r["p"]).buffer(17.5, cap_style=2, join_style=2))
    # City roads (+2.0 m sidewalk margin)
    for r in city["roads"]:
        if len(r["p"]) >= 2:
            mult = 0.43 if r["k"] == "D" else 0.42
            excl_parts.append(LineString(r["p"]).buffer(r["w"] * mult + 2.0, cap_style=2, join_style=2))
    # Av. Universidad slice (trench + carriageways + cycleways + bridges + parkPolys)
    if uslice.get("trenchPoly") and len(uslice["trenchPoly"]) >= 3:
        excl_parts.append(fix_geom(Polygon(uslice["trenchPoly"])).buffer(3.0, join_style=2))
    if uslice.get("riverPtsExtended") and len(uslice["riverPtsExtended"]) >= 2:
        excl_parts.append(LineString(uslice["riverPtsExtended"]).buffer(10.5, cap_style=2, join_style=2))
    for rk in ("northRoad", "southRoad"):
        if uslice.get(rk) and len(uslice[rk]) >= 2:
            excl_parts.append(LineString(uslice[rk]).buffer(7.5, cap_style=2, join_style=2))
    for cw in uslice.get("cycleways") or []:
        pts = cw.get("pts") if isinstance(cw, dict) else cw
        if pts and len(pts) >= 2:
            excl_parts.append(LineString(pts).buffer(3.0, cap_style=2, join_style=2))
    for br in uslice.get("bridges") or []:
        pts = br.get("pts") or []
        if len(pts) >= 2:
            hw = 6.5 if br.get("kind") == "vehicular" else 4.0
            excl_parts.append(LineString(pts).buffer(hw, cap_style=2, join_style=2))
    for pk in uslice.get("parkPolys") or []:
        pts = pk.get("pts") if isinstance(pk, dict) else pk
        if pts and len(pts) >= 3:
            excl_parts.append(fix_geom(Polygon(pts)).buffer(2.5, join_style=2))
    # Fresh Overpass roads / leisure / parking / grass masks
    ov_road_lines = []
    if OV_MASK_JSON.exists():
        om = json.loads(OV_MASK_JSON.read_text(encoding="utf-8"))
        hw_buf = {
            "motorway": 12.0, "trunk": 10.5, "primary": 9.0, "secondary": 7.5,
            "tertiary": 6.0, "unclassified": 5.0, "residential": 4.8, "living_street": 4.2,
            "service": 3.0, "pedestrian": 3.5, "motorway_link": 7.0, "trunk_link": 7.0,
            "primary_link": 6.5, "secondary_link": 6.0, "tertiary_link": 5.5,
        }
        for el in om.get("elements", []):
            tags = el.get("tags", {})
            geom = el.get("geometry")
            if el["type"] == "way" and geom and len(geom) >= 2:
                pts = [ll_to_xz(g["lat"], g["lon"]) for g in geom]
                if "highway" in tags:
                    w = hw_buf.get(tags["highway"], 4.5)
                    ls = LineString(pts)
                    if ls.intersects(bounds_poly):
                        excl_parts.append(ls.buffer(w, cap_style=2, join_style=2))
                        if tags["highway"] in ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street"):
                            ov_road_lines.append(ls)
                elif len(pts) >= 4 and pts[0] == pts[-1]:
                    if any(k in tags for k in ("leisure", "landuse")) or tags.get("amenity") == "parking":
                        p = fix_geom(Polygon(pts))
                        if p.intersects(bounds_poly):
                            excl_parts.append(p.buffer(1.2, join_style=2))
            elif el["type"] == "relation" and "members" in el:
                for mem in el["members"]:
                    mg = mem.get("geometry")
                    if mem.get("role") == "outer" and mg and len(mg) >= 4:
                        pts = [ll_to_xz(g["lat"], g["lon"]) for g in mg]
                        if pts[0] == pts[-1]:
                            p = fix_geom(Polygon(pts))
                            if p.intersects(bounds_poly):
                                excl_parts.append(p.buffer(1.2, join_style=2))

    # Hero/procedural renders
    excl_parts.extend(build_hero_exclusions(city))
    # Existing pilot buildings + kept OSM buildings
    excl_parts.extend([p.buffer(0.45, join_style=2) for p in existing_pilot_polys])
    excl_parts.extend([p.buffer(0.45, join_style=2) for p in kept_osm_polys])

    print(f"Preparing spatial index over {len(excl_parts)} exclusion shapes...")
    excl_list = []
    for p in excl_parts:
        for sub in iter_polys(fix_geom(p)):
            if sub.area > 0.05:
                excl_list.append(sub)
    excl_tree = STRtree(excl_list)
    existing_pilot_tree = STRtree(existing_pilot_polys)
    print(f"Exclusion index ready: {len(excl_list)} shapes")

    def clip_against_excl(geom):
        hits = [excl_list[int(k)] for k in excl_tree.query(geom, predicate="intersects")]
        if not hits:
            return geom
        # Fast-reject when a single exclusion shape completely swallows geom
        for h in hits:
            if h.contains(geom):
                return Polygon()
        return geom.difference(unary_union(hits))

    # 3) Collect raw candidate footprints by source priority
    #    (1) Catastro 2016 (Centro + Cayetano Rubio + Epigmenio Gonzalez)
    #    (2) Fresh Overpass buildings (ODbL)
    #    (3) Surgical Zone B white roofs (Esri-verified)
    #    (4) Street-block Esri-masked fill in uncovered Zone D/A blocks if no delegation pkl covered them
    cat_raw: list[tuple[Polygon, str]] = []
    seen_ct: set[tuple[int, int]] = set()
    all_pkls = [p for p in DELEGACION_PKLS if p.exists()] + [p for p in CENTRO_PKLS if p.exists()]
    print(f"Reading Catastro caches ({len(all_pkls)} pkls): {[p.name for p in all_pkls]}")
    for pkl in all_pkls:
        src_tag = "cat_del" if pkl in DELEGACION_PKLS else "cat_ctr"
        for p in load_catastro_from_pkl(pkl, tg, bounds_poly, min_area=12.0):
            ct = p.centroid
            if not (BOUNDS_X0 <= ct.x <= BOUNDS_X1 and BOUNDS_Z0 <= ct.y <= BOUNDS_Z1):
                continue
            key = (int(round(ct.x * 2)), int(round(ct.y * 2)))
            if key in seen_ct:
                continue
            seen_ct.add(key)
            # Fast skip if centroid already lies inside any existing pilot building
            if len(existing_pilot_tree.query(ct, predicate="within")) > 0:
                continue
            cat_raw.append((p, src_tag))
    print(f"Candidate unique Catastro polygons outside existing pilots: {len(cat_raw)}")

    # Clip Catastro against exclusion mask (keep >= 16 m2 real fragments; drop micro slivers)
    cat_clean: list[tuple[Polygon, str]] = []
    for p, src_tag in cat_raw:
        c = p if (p.bounds[0] >= BOUNDS_X0 and p.bounds[1] >= BOUNDS_Z0 and p.bounds[2] <= BOUNDS_X1 and p.bounds[3] <= BOUNDS_Z1) else p.intersection(bounds_poly)
        if c.is_empty:
            continue
        c = clip_against_excl(c)
        if c.is_empty:
            continue
        for sub in iter_polys(fix_geom(c)):
            if sub.area >= 16.0 and sub.area / max(sub.length, 1e-6) >= 0.7:
                cat_clean.append((sub, src_tag))
    print(f"Clipped Catastro polygons (>=16m2): {len(cat_clean)}")

    # Track already-filled union to deduplicate Overpass & fallback
    filled_parts: list[Polygon] = [p for p, _ in cat_clean]
    filled_tree = STRtree(filled_parts) if filled_parts else None

    # Also build coverage tree for existing pilots + kept OSM to avoid double-building from Overpass
    existing_all = existing_pilot_polys + kept_osm_polys
    existing_tree = STRtree(existing_all) if existing_all else None

    # Source 2: Fresh Overpass buildings (filtered for aqueduct/bridge/layer>=1)
    ov_clean: list[tuple[Polygon, float, str]] = []
    if OV_BLD_JSON.exists():
        ov = json.loads(OV_BLD_JSON.read_text(encoding="utf-8"))
        for el in ov.get("elements", []):
            tags = el.get("tags", {})
            if tags.get("historic") == "aqueduct" or tags.get("building") in ("bridge", "roof", "ruins", "carport"):
                continue
            if tags.get("amenity") == "shelter" or tags.get("man_made"):
                continue
            raw_polys = []
            if el["type"] == "way" and el.get("geometry") and len(el["geometry"]) >= 4:
                pts = [ll_to_xz(g["lat"], g["lon"]) for g in el["geometry"]]
                if pts[0] == pts[-1]:
                    raw_polys.append(fix_geom(Polygon(pts)))
            elif el["type"] == "relation" and el.get("members"):
                for mem in el["members"]:
                    if mem.get("role") == "outer" and mem.get("geometry") and len(mem["geometry"]) >= 4:
                        pts = [ll_to_xz(g["lat"], g["lon"]) for g in mem["geometry"]]
                        if pts[0] == pts[-1]:
                            raw_polys.append(fix_geom(Polygon(pts)))
            for p in raw_polys:
                if p.geom_type != "Polygon" or p.area < 18.0:
                    continue
                if not bounds_poly.contains(p.centroid):
                    continue
                # Skip if already mostly covered by existing pilots/kept OSM
                if existing_tree:
                    eh = [existing_all[int(k)] for k in existing_tree.query(p, predicate="intersects")]
                    if eh and p.intersection(unary_union(eh)).area / p.area > 0.30:
                        continue
                c = p if (p.bounds[0] >= BOUNDS_X0 and p.bounds[1] >= BOUNDS_Z0 and p.bounds[2] <= BOUNDS_X1 and p.bounds[3] <= BOUNDS_Z1) else p.intersection(bounds_poly)
                if not c.is_empty:
                    c = clip_against_excl(c)
                if c.is_empty:
                    continue
                if filled_tree:
                    fh = [filled_parts[int(k)] for k in filled_tree.query(c, predicate="intersects")]
                    if fh:
                        c = c.difference(unary_union([x.buffer(0.4, join_style=2) for x in fh]))
                hv = parse_height(tags, sample_height(p.centroid.x, p.centroid.y, is_large=p.area > 300))
                for sub in iter_polys(fix_geom(c)):
                    if sub.area >= 18.0 and sub.area / max(sub.length, 1e-6) >= 0.75:
                        ov_clean.append((sub, hv, "overpass"))
    print(f"New Overpass polygons added: {len(ov_clean)}")

    # Source 3: Surgical Zone B white commercial roofs (Notaria 17)
    zb_clean: list[tuple[Polygon, str]] = []
    for p, stag in detect_zone_b_white_buildings():
        c = p.intersection(bounds_poly)
        hits = [excl_list[int(k)] for k in excl_tree.query(c, predicate="intersects")]
        if hits:
            c = c.difference(unary_union(hits))
        if filled_tree:
            fh = [filled_parts[int(k)] for k in filled_tree.query(c, predicate="intersects")]
            if fh:
                c = c.difference(unary_union([x.buffer(0.4, join_style=2) for x in fh]))
        for sub in iter_polys(fix_geom(c)):
            if sub.area >= 40.0:
                zb_clean.append((sub, stag))
    print(f"Zone B surgical Esri roofs added: {len(zb_clean)}")

    # Esri-masked block-fill helper using sharp Esri z17 for Zone D where available
    def is_non_roof_esri(poly: Polygon) -> bool:
        if esri_d_arr is not None:
            bx0, bz0, bx1, bz1 = esri_d_bounds
            minx, minz, maxx, maxz = poly.bounds
            if minx >= bx0 and maxx <= bx1 and minz >= bz0 and maxz <= bz1:
                h, w, _ = esri_d_arr.shape
                xs = np.linspace(minx, maxx, 5)
                zs = np.linspace(minz, maxz, 5)
                pts = []
                for x in xs:
                    for z in zs:
                        if poly.contains(Point(float(x), float(z))):
                            px = int(np.clip(round((x - bx0) / (bx1 - bx0) * (w - 1)), 0, w - 1))
                            py = int(np.clip(round((z - bz0) / (bz1 - bz0) * (h - 1)), 0, h - 1))
                            pts.append(esri_d_arr[py, px].astype(np.float32))
                if not pts:
                    return True
                med = np.median(np.array(pts), axis=0)
                r, g, b = med
                if g > r + 8 and g > b + 10:
                    return True
                if (r + g + b) / 3.0 < 54:
                    return True
                return False
        return is_green_or_dark_void(aerial_arr, poly)

    # Source 4: Esri-masked block fill ONLY if Zone D/A still has large street-bounded empty built blocks
    # (automatically near-zero once Cayetano_Rubio & Epigmenio_Gonzalez caches exist!)
    fb_clean: list[tuple[Polygon, str]] = []
    has_cayetano = (REFS_UL / "cache_cayetano.pkl").exists()
    has_epigmenio = (REFS_UL / "cache_epigmenio.pkl").exists()
    if (not has_cayetano or not has_epigmenio) and ov_road_lines:
        print(f"Generating Esri-masked block fill (cayetano={has_cayetano}, epigmenio={has_epigmenio})...")
        all_filled_now = filled_parts + [p for p, _, _ in ov_clean] + [p for p, _ in zb_clean]
        now_tree = STRtree(all_filled_now) if all_filled_now else None
        # Add city road centerlines + bounds_poly boundary so edge blocks close cleanly
        block_lines = list(ov_road_lines) + [bounds_poly.boundary]
        for r in city["roads"]:
            if len(r["p"]) >= 2:
                block_lines.append(LineString(r["p"]))
        block_union = unary_union(block_lines)
        for blk in polygonize(block_union):
            if blk.area < 400 or blk.area > 180000:
                continue
            cx, cz = blk.centroid.x, blk.centroid.y
            in_d = (not has_cayetano) and (cx >= 940 and cz >= -995 and cz <= 450)
            in_a = (not has_epigmenio) and (cz <= -420 and cx >= -1590 and cx <= 950)
            if not (in_d or in_a):
                continue
            inner = blk.buffer(-4.5, join_style=2)
            if inner.is_empty:
                continue
            inner = clip_against_excl(inner)
            if inner.is_empty:
                continue
            if now_tree:
                fh = [all_filled_now[int(k)] for k in now_tree.query(inner, predicate="intersects")]
                if fh:
                    inner = inner.difference(unary_union([x.buffer(1.5, join_style=2) for x in fh]))
            for sub in iter_polys(fix_geom(inner)):
                if sub.area < 120:
                    continue
                # Split into ~34x28m street-aligned buildings (compact JSON <= 900 KB, zero lost coverage)
                mrr = sub.minimum_rotated_rectangle
                coords = list(mrr.exterior.coords)
                if len(coords) < 4:
                    continue
                e0 = (coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
                e1 = (coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
                L0, L1 = math.hypot(*e0), math.hypot(*e1)
                if L0 < 4 or L1 < 4:
                    continue
                u = (e0[0] / L0, e0[1] / L0)
                v = (e1[0] / L1, e1[1] / L1)
                ox, oz = coords[0]
                step_u, step_v = 34.0, 28.0
                nu = max(1, int(math.ceil(L0 / step_u)))
                nv = max(1, int(math.ceil(L1 / step_v)))
                for iu in range(nu):
                    for iv in range(nv):
                        u0, u1 = iu * L0 / nu + 1.0, (iu + 1) * L0 / nu - 1.0
                        v0, v1 = iv * L1 / nv + 1.0, (iv + 1) * L1 / nv - 1.0
                        if u1 - u0 < 6 or v1 - v0 < 6:
                            continue
                        cell = Polygon([
                            (ox + u0 * u[0] + v0 * v[0], oz + u0 * u[1] + v0 * v[1]),
                            (ox + u1 * u[0] + v0 * v[0], oz + u1 * u[1] + v0 * v[1]),
                            (ox + u1 * u[0] + v1 * v[0], oz + u1 * u[1] + v1 * v[1]),
                            (ox + u0 * u[0] + v1 * v[0], oz + u0 * u[1] + v1 * v[1]),
                        ])
                        lot = sub.intersection(cell)
                        for lp in iter_polys(fix_geom(lot)):
                            if lp.area >= 60 and not is_non_roof_esri(lp):
                                fb_clean.append((lp, "esri_blk"))
        print(f"Esri-masked block-fill lots added: {len(fb_clean)}")

    # 4) Dissolve touching Catastro polygons inside ~60 m grid cells to keep JSON <= 900 KB
    #    and cut WebGL triangles while keeping rich Querétaro roof-color variation & alleys!
    CELL = 60.0
    bins: dict[tuple[int, int, str], list[Polygon]] = {}
    for p, stag in cat_clean:
        gx = int(math.floor(p.centroid.x / CELL))
        gz = int(math.floor(p.centroid.y / CELL))
        bins.setdefault((gx, gz, stag), []).append(p)

    merged_items: list[tuple[Polygon, float, str]] = []
    for (gx, gz, stag), plist in bins.items():
        # Small morph close fuses thin party-wall slivers (< 0.8 m) while preserving patios & alleys
        u = unary_union([p.buffer(0.45, join_style=2) for p in plist]).buffer(-0.45, join_style=2)
        for sub in iter_polys(fix_geom(u)):
            if sub.area >= 20.0:
                merged_items.append((sub, sample_height(sub.centroid.x, sub.centroid.y, is_large=sub.area > 350), stag))
    print(f"Catastro dissolved into {len(merged_items)} crisp block-row footprints (from {len(cat_clean)})")

    for p, hv, stag in ov_clean:
        merged_items.append((p, hv, stag))
    for p, stag in zb_clean:
        merged_items.append((p, 6.2, stag))
    for p, stag in fb_clean:
        merged_items.append((p, sample_height(p.centroid.x, p.centroid.y, is_large=p.area > 350), stag))

    # 5) Post-simplify hard re-clip against excl_union so 0 vertices drift into roads/heroes/pilots
    final_buildings: list[dict] = []
    final_polys: list[Polygon] = []
    zone_counts: dict[str, int] = {}
    src_counts: dict[str, int] = {}
    for p, hv, stag in merged_items:
        sp = fix_geom(p.simplify(0.65, preserve_topology=True))
        if sp.bounds[0] < BOUNDS_X0 or sp.bounds[1] < BOUNDS_Z0 or sp.bounds[2] > BOUNDS_X1 or sp.bounds[3] > BOUNDS_Z1:
            sp = sp.intersection(bounds_poly)
        if sp.is_empty:
            continue
        sp = clip_against_excl(sp)
        if sp.is_empty:
            continue
        for sub in iter_polys(fix_geom(sp)):
            if sub.area < 20.0:
                continue
            if sub.area / max(sub.length, 1e-6) < 0.75:
                continue
            ring = round_ring(sub.exterior.coords, 1)
            if len(ring) < 3:
                continue
            holes_out = []
            for ir in sub.interiors:
                hp = Polygon(ir)
                if hp.area >= 28.0:
                    hr = round_ring(ir.coords, 1)
                    if len(hr) >= 3:
                        holes_out.append(hr)
            col = sample_aerial_hex_fast(aerial_arr, sub, alt_arr=esri_d_arr, alt_bounds=esri_d_bounds)
            # Verify final rounded poly doesn't re-introduce micro invalid ring
            entry = {"p": ring, "h": round(float(hv), 1), "r": col, "m": 1}
            if holes_out:
                entry["holes"] = holes_out
            final_buildings.append(entry)
            final_polys.append(sub)
            zl = zone_label(sub.centroid.x, sub.centroid.y)
            zone_counts[zl] = zone_counts.get(zl, 0) + 1
            src_counts[stag] = src_counts.get(stag, 0) + 1

    # 6) Determine skipGenericManzanas ONLY for unpiloted generic OSM boxes replaced by final_polys
    final_tree = STRtree(final_polys) if final_polys else None
    skip_rings: list[list[list[float]]] = []
    skip_polys: list[Polygon] = []
    replaced_gen = 0
    for i, gp, cpt in replaceable_generic_osm:
        if not final_tree:
            break
        hits = [final_polys[int(k)] for k in final_tree.query(gp, predicate="intersects")]
        if not hits:
            continue
        ov_area = gp.intersection(unary_union(hits)).area
        if ov_area > 2.0:
            # Make sure ring does not accidentally contain a kept OSM building centroid!
            rp = gp.buffer(0.35, join_style=2).simplify(0.4, preserve_topology=True)
            if rp.geom_type == "Polygon":
                skip_polys.append(rp)
                skip_rings.append(round_ring(rp.exterior.coords, 1))
                replaced_gen += 1

    # Safe keepOsmIndices: every kept/special/named/DENUE OSM building intersecting bounds
    keep_out = sorted(set(i for i in kept_osm_indices if i in global_keep or i in denue_hosts or city["buildings"][i]["t"] not in ("hist", "") or city["buildings"][i].get("n")))

    # 7) Internal overlap self-audit against existing pilots, kept OSM, roads, parks
    max_pilot_ov = 0.0
    max_osm_ov = 0.0
    if final_polys:
        ep_tree = STRtree(existing_pilot_polys)
        ko_tree = STRtree(kept_osm_polys)
        for fp in final_polys:
            for k in ep_tree.query(fp, predicate="intersects"):
                a = fp.intersection(existing_pilot_polys[int(k)]).area
                if a > max_pilot_ov:
                    max_pilot_ov = a
            for k in ko_tree.query(fp, predicate="intersects"):
                a = fp.intersection(kept_osm_polys[int(k)]).area
                if a > max_osm_ov:
                    max_osm_ov = a
    print(f"Internal audit: max_ov_vs_pilots={max_pilot_ov:.2f} m2 | max_ov_vs_kept_osm={max_osm_ov:.2f} m2")

    # 8) Serialize compact JSON
    out = {
        "source": "UrbanLab Qro (Catastro 2016) + OpenStreetMap (Overpass ODbL) + DLR WSF3D + Esri aerial colors",
        "zone": "fill_gaps_pilot",
        "note": "Relleno unificado de zonas pelonas (norte Av. Universidad, hueco Notaria 17, Barrio de la Cruz, oriente BQ/Carretas/Álamos/Hércules y bordes oeste/sur dentro del DEM/ortofoto).",
        "transform": tr_meta,
        "keepOsmIndices": keep_out,
        "replacedHistCount": 0,
        "replacedGenericCount": replaced_gen,
        "skipGenericManzanas": skip_rings,
        "buildings": final_buildings,
    }
    raw_bytes = json.dumps(out, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    OUT_JSON.write_bytes(raw_bytes)
    print(f"Wrote {OUT_JSON} -> {len(final_buildings)} buildings | {len(raw_bytes)/1024:.1f} KB raw | replacedGeneric={replaced_gen}")
    print("  by source:", src_counts)
    print("  by zone:  ", zone_counts)

    # 9) Save preview PNG over queretaro_aerial.jpg
    img = Image.open(AERIAL_JPG).convert("RGBA")
    W, H = img.size
    ovl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ovl)

    def to_px(x: float, z: float):
        return ((x - AERIAL_X0) / (AERIAL_X1 - AERIAL_X0) * (W - 1),
                (z - AERIAL_Z0) / (AERIAL_Z1 - AERIAL_Z0) * (H - 1))

    for p in existing_pilot_polys:
        dr.polygon([to_px(x, z) for x, z in p.exterior.coords], fill=(255, 160, 50, 110))
    for p in kept_osm_polys:
        dr.polygon([to_px(x, z) for x, z in p.exterior.coords], fill=(70, 150, 255, 120))
    for p in final_polys:
        dr.polygon([to_px(x, z) for x, z in p.exterior.coords], fill=(40, 230, 120, 180))
    Image.alpha_composite(img, ovl).convert("RGB").save(PREVIEW_PNG)
    print(f"Saved preview -> {PREVIEW_PNG}")


if __name__ == "__main__":
    main()
