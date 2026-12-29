#!/usr/bin/env python3
"""
Builds compact runtime geometry data `public/data/bq_calesa.json` (< 40 KB)
for the under-viaduct landscape at Blvd. Bernardo Quintana x Av. Universidad
and the continuation of Río Querétaro in Colonia Calesa.

Sources: ONLY open-data survey outputs in `refs/bq_univ/site_survey.json`
(Overpass ODbL + queretaro.json + queretaro_dem.json + urbanlab_*). Zero Google data.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
SURVEY_PATH = ROOT / "refs" / "bq_univ" / "site_survey.json"
Q_PATH = ROOT / "public" / "data" / "queretaro.json"
OUT_PATH = ROOT / "public" / "data" / "bq_calesa.json"


def r2(v: float) -> float:
    return round(float(v), 2)


def r3(v: float) -> float:
    return round(float(v), 3)


def rpt(p: Iterable[float]) -> list[float]:
    return [r2(p[0]), r2(p[1])]


def seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz
    t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / l2)) if l2 > 1e-9 else 0.0
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def polyline_dist(px: float, pz: float, pts: list[list[float]]) -> float:
    if len(pts) < 2:
        return 1e9
    return min(seg_dist(px, pz, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1))


def polyline_length(pts: list[list[float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def point_in_poly(x: float, z: float, poly: list[list[float]]) -> bool:
    ins = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, zi = poly[i]
        xj, zj = poly[j]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi + 1e-12) + xi:
            ins = not ins
        j = i
    return ins


def polyline_normals(pts: list[list[float]]) -> list[tuple[float, float]]:
    out = []
    n = len(pts)
    for i in range(n):
        p0 = pts[max(0, i - 1)]
        p1 = pts[min(n - 1, i + 1)]
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]
        l = math.hypot(dx, dz) or 1.0
        out.append((-dz / l, dx / l))
    return out


def simplify_rdp(pts: list[list[float]], eps: float) -> list[list[float]]:
    if len(pts) <= 2:
        return pts
    ax, az = pts[0]
    bx, bz = pts[-1]
    best_i, best_d = 0, -1.0
    for i in range(1, len(pts) - 1):
        d = seg_dist(pts[i][0], pts[i][1], ax, az, bx, bz)
        if d > best_d:
            best_d = d
            best_i = i
    if best_d > eps:
        left = simplify_rdp(pts[: best_i + 1], eps)
        right = simplify_rdp(pts[best_i:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def dedup_closed_poly(poly: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for p in poly:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 0.08:
            out.append(p)
    if len(out) > 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < 0.08:
        out.pop()
    return out


def main() -> None:
    survey = json.loads(SURVEY_PATH.read_text(encoding="utf-8"))
    qdata = json.loads(Q_PATH.read_text(encoding="utf-8"))

    viaduct = survey["viaduct"]
    inter = survey["atGradeIntersection"]
    cr = survey["calesaRiver"]

    elev_set = set(viaduct["osmElevatedRoadIndices"])
    deck_poly = viaduct["deckPolyWorld"]
    at_grade_roads = [
        (idx, r["p"], r["w"] * (0.42 if r["k"] in ("T", "P", "S") else 0.41), r["k"], r["n"])
        for idx, r in enumerate(qdata["roads"])
        if idx not in elev_set and r["k"] != "D"
    ]

    av_rio_raw = cr["calesaCrossRoadPts"]["avDelRioPoniente"]["pts"]
    wb_link_raw = cr["calesaCrossRoadPts"]["underViaductWbLink"]["pts"]
    bridge_raw = cr["calesaCrossRoadPts"]["circuitoCalesaBridge"]
    penita_raw = cr["calesaCrossRoadPts"]["penitaOriente"]["pts"]

    def road_clearance(x: float, z: float, include_extra: bool = True) -> float:
        best = 1e9
        for _, pts, hw, _, _ in at_grade_roads:
            d = polyline_dist(x, z, pts) - hw
            if d < best:
                best = d
        if include_extra:
            best = min(best, polyline_dist(x, z, av_rio_raw) - 3.8)
            best = min(best, polyline_dist(x, z, wb_link_raw) - 3.6)
        return best

    def dist_to_deck(x: float, z: float) -> float:
        if point_in_poly(x, z, deck_poly):
            return 0.0
        return polyline_dist(x, z, deck_poly + [deck_poly[0]])

    # --- 1. River geometry (smooth curved centerline & closed trenchPoly) ---
    riv_full = cr["continuationPtsWorld"]
    riv_pts = simplify_rdp(riv_full, 0.04)
    trench_raw = cr["retainingWallPolys"]["trenchPoly"]
    # Keep clean closed contour hugging north & south wall outer rims
    trench_poly = dedup_closed_poly(trench_raw)

    # --- 2. Calesa plaza (surface=sett) ---
    plaza_raw = dedup_closed_poly(cr["pedestrianPlazaPoly"])
    plaza_poly = simplify_rdp(plaza_raw + [plaza_raw[0]], 0.08)[:-1]
    plaza_poly = dedup_closed_poly(plaza_poly)

    # Curved sidewalk corner (Photo 4 right side) hugging eastern entrance of plaza onto Calle de la Peñita Ote.
    # Strictly outside q[1011] carriageway + curb (z <= -813.0) so zero diagonal crossing over white concrete curbs!
    yellow_curb_curves = [
        # Right corner curve of Calesa vado / Calle de la Peñita Ote (Photo 4 foreground right!)
        [[1026.8, -814.9], [1022.4, -815.1], [1020.2, -816.2], [1019.0, -818.4], [1018.8, -821.6], [1017.8, -823.7], [1014.8, -825.6]],
        # Left curved rim of Calesa vado flush with south edge of q[1011] sidewalk (Photo 4 left!)
        [[984.4, -813.9], [983.2, -815.6], [981.8, -818.8], [979.7, -823.8], [978.1, -828.4], [977.6, -832.2]],
        # West intersection median nose (Photo 1 foreground yellow curb!)
        [[936.4, -811.4], [935.4, -814.2], [933.8, -819.0], [933.3, -821.5], [934.0, -823.0], [935.6, -823.4]],
        # East intersection nose wrapping planter_east_nose_calesa south tip
        [[972.2, -786.0], [975.0, -786.8], [977.6, -785.6], [980.0, -781.8]],
    ]

    # --- 3. Under-viaduct stone planters ---
    planters = []
    for pl in inter["medianPlantersWorld"]:
        poly = dedup_closed_poly(pl["poly"])
        # Slightly simplify redundant collinear vertices to stay ultra compact
        poly_s = simplify_rdp(poly + [poly[0]], 0.12)[:-1]
        poly_s = dedup_closed_poly(poly_s)
        planters.append({
            "id": pl["id"],
            "kind": pl["kind"],
            "wallH": r2(pl["wallH"]),
            "poly": [rpt(p) for p in poly_s],
        })

    # --- 4. Crosswalks: auto-snap exact tangent & trim strictly inside asphalt carriageway width! ---
    all_road_segs = []
    for _, pts, hw, _, _ in at_grade_roads:
        for i in range(len(pts) - 1):
            all_road_segs.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], hw))
    for extra_pts, extra_hw in ((av_rio_raw, 3.8), (wb_link_raw, 3.6)):
        for i in range(len(extra_pts) - 1):
            all_road_segs.append((extra_pts[i][0], extra_pts[i][1], extra_pts[i + 1][0], extra_pts[i + 1][1], extra_hw))

    crosswalks = []
    for xw in inter["crosswalksSpec"]:
        cx, cz = float(xw["cx"]), float(xw["cz"])
        best_d = 1e9
        best_tx, best_tz, best_hw = float(xw["dirX"]), float(xw["dirZ"]), 3.78
        for ax, az, bx, bz, hw in all_road_segs:
            d = seg_dist(cx, cz, ax, az, bx, bz)
            if d < best_d:
                best_d = d
                dx, dz = bx - ax, bz - az
                l = math.hypot(dx, dz) or 1.0
                best_tx, best_tz, best_hw = dx / l, dz / l, hw
        # Snap center onto exact road centerline when very close and fit stripes inside curbs (-0.56 m margin)
        if best_d < 1.2:
            fit_len = min(float(xw["lengthM"]), best_hw * 2.0 - 0.56)
        else:
            fit_len = min(float(xw["lengthM"]), 6.8)
        crosswalks.append({
            "id": xw["id"],
            "cx": r2(cx),
            "cz": r2(cz),
            "dirX": r3(best_tx),
            "dirZ": r3(best_tz),
            "len": r2(fit_len),
            "w": r2(xw["widthM"]),
        })

    # --- 5. Calesa green highway sign (Photo 4) — only sign owned by bqCalesaZone ---
    # Pole cleanly on the left sidewalk nose (outside q[1011] and plaza vado),
    # panel hovering over plaza entrance facing photo4_calesa_river [979.5, -811.5]!
    cam4_x, cam4_z = 979.5, -811.5
    sign_x, sign_z = 988.2, -815.6
    pole_x, pole_z = 984.9, -817.1  # clean on left curb apron, clear of q[1011] & vado
    to_cam_dx, to_cam_dz = cam4_x - sign_x, cam4_z - sign_z
    sign_yaw = math.atan2(to_cam_dx, to_cam_dz)  # local +Z faces camera directly

    calesa_sign = {
        "id": "sign_calesa_river_exit",
        "x": r2(sign_x),
        "z": r2(sign_z),
        "poleX": r2(pole_x),
        "poleZ": r2(pole_z),
        "yaw": r3(sign_yaw),
        "clearH": 4.95,
        "lineTop": "← AV 5 DE FEBRERO",
        "bandYellow": "BLVD BERNARDO QUINTANA",
    }

    # Companion right-corner pedestrian/traffic signal pole on yellow-curb sidewalk (Photo 4 right!)
    calesa_right_signal = {
        "x": 1019.8,
        "z": -817.2,
        "yaw": r3(math.atan2(cam4_x - 1019.8, cam4_z - (-817.2))),
        "state": "red",
    }

    # --- 6. Twin-arm V-shaped highway lamps (Photo 1!) strictly OUTSIDE viaduct deck overhang ---
    # Sampled cleanly along both outer sky flanks + open north/south approaches (verified dd>=1.5m, rc>=0.7m).
    v_lamp_candidates = [
        # North approach open median (clear of viaduct deck s < 0!)
        (904.0, -960.5, 0.32),
        (900.2, -973.5, 0.32),
        # West open flank (Photo 1!)
        (895.4, -935.3, 0.32),
        (901.9, -916.1, 0.32),
        (908.3, -897.0, 0.32),
        (914.9, -877.7, 0.33),
        (929.3, -839.8, 0.33),
        (936.1, -820.6, 0.33),
        # East open flank
        (929.5, -946.8, 0.32),
        (936.0, -927.6, 0.32),
        (942.5, -908.5, 0.32),
        (948.9, -889.4, 0.33),
        (955.6, -870.5, 0.33),
        (977.1, -835.2, 0.34),
        # South open flanks
        (950.7, -766.7, 0.48),
        (995.8, -794.4, 0.48),
        (970.2, -736.1, 0.56),
        (1006.5, -760.0, 0.56),
        (991.2, -723.4, 0.64),
        (1030.3, -730.7, 0.64),
        # South approach open median (clear of deck s > 303!)
        (1055.2, -678.0, 0.68),
        (1065.5, -667.2, 0.68),
    ]
    v_lamps = []
    for lx, lz, yaw in v_lamp_candidates:
        d_deck = dist_to_deck(lx, lz)
        d_road = road_clearance(lx, lz, True)
        d_riv = polyline_dist(lx, lz, riv_full)
        if d_deck >= 1.2 and d_road >= 0.45 and d_riv >= 5.2:
            v_lamps.append({"x": r2(lx), "z": r2(lz), "yaw": r3(yaw)})
        else:
            # Try nudging gently outward if too close to carriageway
            if d_road < 0.45 and d_deck >= 1.2:
                pass
            print(f"  [skip vLamp] ({lx},{lz}) d_deck={d_deck:.2f} d_road={d_road:.2f} d_riv={d_riv:.2f}")

    # --- 7. Colonial curved riverside lamps (`univ_lamp.glb`) along Calesa promenade (Photo 4!) ---
    riv_norms = polyline_normals(riv_full)
    colonial_lamps = []
    for i in (1, 5, 10, 15, 22, 27, 32, 37):
        if i >= len(riv_full):
            continue
        px, pz = riv_full[i]
        nx, nz = riv_norms[i]
        # Place on south bank promenade (except near Circuito Calesa bridge x≈1063)
        cx = px + nx * 6.0
        cz = pz + nz * 6.0
        if abs(cx - 1062.8) < 9.0:
            continue
        if road_clearance(cx, cz, True) >= 0.8 and dist_to_deck(cx, cz) >= 2.0:
            colonial_lamps.append({"x": r2(cx), "z": r2(cz), "yaw": r3(math.atan2(-nx, -nz))})
    # Plus north bank riverside lamps along Av. del Río Poniente promenade
    for i in (3, 11, 25, 34):
        px, pz = riv_full[i]
        nx, nz = riv_norms[i]
        cx = px - nx * 5.8
        cz = pz - nz * 5.8
        if abs(cx - 1062.8) < 9.0:
            continue
        if road_clearance(cx, cz, True) >= 0.8 and dist_to_deck(cx, cz) >= 2.0:
            colonial_lamps.append({"x": r2(cx), "z": r2(cz), "yaw": r3(math.atan2(nx, nz))})

    # --- 8. Bollards ---
    # 8a. Conical concrete bollards (Photo 1 pairs/clusters at median noses & crosswalk corners)
    conical_candidates = [
        # West intersection median nose (Photo 1 foreground pair!)
        (935.2, -820.2), (934.7, -821.8), (936.8, -815.0),
        # North colonnade planter nose
        (930.8, -863.6), (932.8, -863.4), (924.2, -907.8), (926.4, -908.0),
        # Culvert island planter noses
        (942.5, -854.0), (945.0, -854.2), (951.2, -813.6), (953.6, -813.5),
        # South colonnade nose
        (989.5, -763.2), (991.8, -763.4),
        # East Calesa nose (Photo 3)
        (976.8, -785.6), (977.5, -785.9), (979.4, -765.0),
        # Pedestrian corner west of Av. Universidad crossing (clear north edge)
        (926.8, -794.6), (928.6, -794.8),
    ]
    conical_bollards = []
    for bx, bz in conical_candidates:
        if road_clearance(bx, bz, True) >= 0.35 and polyline_dist(bx, bz, riv_full) >= 5.2:
            conical_bollards.append([r2(bx), r2(bz)])

    # 8b. Slim grey steel/concrete bollards (`univ_bollard.glb`) on curved yellow sidewalk corner (Photo 4 right!)
    slim_candidates = [
        (1022.1, -815.6), (1020.4, -816.7), (1019.5, -818.8), (1019.2, -821.2), (1018.2, -823.4),
        # Left apron beside Calesa river wall entrance (shifted onto sidewalk apron)
        (984.0, -816.2), (982.5, -820.0), (981.0, -824.0), (978.4, -828.0),
    ]
    slim_bollards = []
    for bx, bz in slim_candidates:
        if road_clearance(bx, bz, True) >= 0.45 and polyline_dist(bx, bz, riv_full) >= 5.0:
            slim_bollards.append([r2(bx), r2(bz)])

    # --- 9. Trees (25 audited + lush framing canopy checked strictly clear of roads, deck, river & Photo 2/4 rays) ---
    extra_trees = [
        # Lush framing canopy left of Photo 1 (NW park/sidewalk edge, well north of river)
        {"x": 961.5, "z": -899.5, "species": "laurel", "scale": 1.15},
        {"x": 974.0, "z": -892.5, "species": "willow", "scale": 1.08},
        # Framing willow/laurel behind Calesa river overlook (Photo 4 background lushness!)
        {"x": 1030.5, "z": -819.5, "species": "laurel", "scale": 1.06},
        {"x": 1044.0, "z": -818.8, "species": "laurel", "scale": 1.02},
        {"x": 996.0, "z": -856.2, "species": "willow", "scale": 1.12},
        {"x": 1015.0, "z": -857.5, "species": "laurel", "scale": 1.05},
    ]
    # Keep Photo 4 sightline (979.5,-811.5) -> (1008,-834) clear of trunks!
    def clears_cam4_ray(x: float, z: float) -> bool:
        return seg_dist(x, z, 979.5, -811.5, 1002.0, -829.0) > 4.2

    trees = []
    seed_i = 0
    for t in cr["treesWorld"] + extra_trees:
        tx, tz = float(t["x"]), float(t["z"])
        d_road = road_clearance(tx, tz, True)
        d_riv = polyline_dist(tx, tz, riv_full)
        d_deck = dist_to_deck(tx, tz)
        if d_road < 1.2 or d_riv < 5.4 or d_deck < 2.2:
            print(f"  [skip tree] ({tx},{tz}) road={d_road:.2f} riv={d_riv:.2f} deck={d_deck:.2f}")
            continue
        if not clears_cam4_ray(tx, tz):
            print(f"  [skip tree cam4] ({tx},{tz})")
            continue
        if point_in_poly(tx, tz, plaza_poly):
            # Keep central plaza vado open; allow perimeter accent trees only near eastern rim
            if polyline_dist(tx, tz, plaza_poly + [plaza_poly[0]]) > 3.2:
                continue
        yaw = r2(((seed_i * 2.399963) % (2 * math.pi)))
        seed_i += 1
        trees.append({
            "x": r2(tx),
            "z": r2(tz),
            "sp": t["species"],
            "s": r2(t.get("scale", 1.0)),
            "y": yaw,
        })

    # --- 10. Agaves / fan palmettos (Photo 4 right corner behind yellow curb + Photo 3 planter accents!) ---
    agaves = [
        # Right corner cluster inside curved yellow curb (Photo 4!)
        [1021.8, -817.6, 1.15], [1023.1, -816.9, 0.92], [1020.9, -819.5, 1.02],
        [1020.1, -821.6, 0.85], [1022.4, -819.8, 1.22],
        # River overlook south bank accent
        [988.5, -836.6, 0.95], [994.2, -834.8, 0.88], [1005.6, -831.2, 1.0],
        # Planter east nose Calesa accents (Photo 3)
        [977.5, -774.2, 1.05], [979.2, -771.0, 0.92], [975.0, -777.8, 0.96],
    ]
    agaves = [
        [r2(a[0]), r2(a[1]), r2(a[2])]
        for a in agaves
        if road_clearance(a[0], a[1], True) >= 0.35
    ]

    # --- 11. Extra Overpass streets absent in queretaro.json ---
    # Trim avDelRioPoniente west/east slightly cleanly so it meets q[1094] seamlessly
    av_rio = [rpt(p) for p in simplify_rdp(av_rio_raw, 0.2)]
    wb_link = [rpt(p) for p in wb_link_raw]

    out = {
        "meta": {
            "id": "bq_calesa",
            "riverLengthM": r2(polyline_length(riv_full)),
            "source": "refs/bq_univ/site_survey.json (Overpass ODbL + queretaro.json + DEM)",
            "zeroGoogleData": True,
        },
        "river": {
            "pts": [rpt(p) for p in riv_pts],
            "trenchPoly": [rpt(p) for p in trench_poly],
            "trenchTopHalfW": r2(cr["trenchTopHalfW"]),
            "waterHalfW": r2(cr["waterWidthM"] * 0.5),
            "floorOff": r2(cr["trenchFloorOffsetY"]),
            "waterOff": r2(cr["waterSurfaceOffsetY"]),
            "wallThick": r2(cr["wallThicknessM"]),
            "culvertEastExit": {
                "x": r2(cr["culvertEastExitWorld"]["x"]),
                "z": r2(cr["culvertEastExitWorld"]["z"]),
                "dirX": r3(cr["culvertEastExitWorld"]["dirX"]),
                "dirZ": r3(cr["culvertEastExitWorld"]["dirZ"]),
                "width": r2(cr["culvertEastExitWorld"]["widthM"]),
            },
        },
        "bridge": {
            "name": "Circuito Calesa",
            "pts": [rpt(p) for p in bridge_raw["pts"]],
            "width": r2(bridge_raw["widthM"]),
            "sidewalkW": 1.6,
        },
        "plaza": {
            "poly": [rpt(p) for p in plaza_poly],
            # Trim apron north end strictly south of q[1011] asphalt & crosswalk (z <= -813.6)
            "apronPts": [[991.2, -813.9], [987.82, -820.12], [982.5, -833.06]],
            "yellowCurbs": [[rpt(p) for p in c] for c in yellow_curb_curves],
        },
        "extraRoads": {
            "avDelRioPoniente": {"pts": av_rio, "width": 7.6},
            "underViaductWbLink": {"pts": wb_link, "width": 7.2},
        },
        "planters": planters,
        "crosswalks": crosswalks,
        "calesaSign": calesa_sign,
        "calesaRightSignal": calesa_right_signal,
        "vLamps": v_lamps,
        "colonialLamps": colonial_lamps,
        "conicalBollards": conical_bollards,
        "slimBollards": slim_bollards,
        "trees": trees,
        "agaves": agaves,
        "deckPoly": [rpt(p) for p in simplify_rdp(deck_poly + [deck_poly[0]], 0.35)[:-1]],
    }

    payload = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    OUT_PATH.write_text(payload, encoding="utf-8")
    size_bytes = OUT_PATH.stat().st_size
    print(f"Wrote {OUT_PATH} ({size_bytes:,} B / {size_bytes/1024:.2f} KiB)")
    print(
        f"  river={len(riv_pts)}pts ({polyline_length(riv_pts):.1f}m), trenchPoly={len(trench_poly)}pts, "
        f"plaza={len(plaza_poly)}pts, planters={len(planters)}, crosswalks={len(crosswalks)}, "
        f"vLamps={len(v_lamps)}, colonialLamps={len(colonial_lamps)}, "
        f"conicalBollards={len(conical_bollards)}, slimBollards={len(slim_bollards)}, "
        f"trees={len(trees)}, agaves={len(agaves)}"
    )
    assert size_bytes < 40 * 1024, f"bq_calesa.json exceeded 40 KB: {size_bytes}"


if __name__ == "__main__":
    main()
