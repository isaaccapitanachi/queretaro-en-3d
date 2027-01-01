#!/usr/bin/env python3
"""Build public/data/qrobus_routes.json: real QroBus route geometry + frequencies.

The AMEQ GTFS feed (refs/gtfs-ameq/v25/, not committed) ships NO shapes
(shapes.txt empty, trips have no shape_id) and an empty frequencies.txt, so
both route geometry and headways are derived here:

  1. Per (route_id, direction_id) weekday trips, take the most common
     stop_sequence pattern and clip it to its longest run inside the playable
     perimeter (x[-1775,1860], z[-1020,1160] game metres).
  2. Snap consecutive stops onto the OSM road graph already in the game
     (queretaro.json) and join them with A* shortest paths; path vertices are
     offset to the right-hand lane by clamp(0.22*w, 1.2, 2.6) m so buses run
     on their side of the street. Stops whose snap fails (>80 m or a path
     >2.6x the straight distance) fall back to a straight segment.
  3. Frequencies: median gap between weekday departures at the pattern's
     first in-perimeter stop (service window ~04:00-23:00). Travel time is the
     median stop_times duration between the run's first and last stops.

The feed calendar ends 2026-10-17, so schedules are treated as a pattern
(headway + travel time), not a live clock. Output keeps the top patterns by
weekday trips touching the perimeter.
"""
import csv
import heapq
import json
import math
import os
import statistics
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = os.path.join(ROOT, 'refs', 'gtfs-ameq', 'v25')
OUT = os.path.join(ROOT, 'public', 'data', 'qrobus_routes.json')

PLAYABLE = (-1775.0, 1860.0, -1020.0, 1160.0)
WEEKDAY_SERVICE = '1'
MAX_PATTERNS = 36
MIN_RUN_STOPS = 4
MAIN_TAKE = 90  # candidate patterns by trips/day before geometric derivation

# --- road graph ------------------------------------------------------------
city = json.load(open(os.path.join(ROOT, 'public', 'data', 'queretaro.json')))
lat0, lon0 = city['origin']['lat'], city['origin']['lon']
cos0 = math.cos(math.radians(lat0))


def to_game(lat, lon):
    return (lon - lon0) * 111320.0 * cos0, -(lat - lat0) * 111320.0


nodes = []          # (x, z)
node_cells = defaultdict(list)
adj = []            # per node: [(nb, weight, road_w)]
segs = []           # (x1, z1, x2, z2, w, n1, n2)


def node_idx(x, z):
    # Merge endpoints within 1.5 m: OSM ways meeting at a junction do not
    # always share the exact same rounded coordinate in queretaro.json, and
    # exact-key nodes would leave the graph disconnected at those junctions.
    cx, cz = int(x // 3), int(z // 3)
    for gx in (cx - 1, cx, cx + 1):
        for gz in (cz - 1, cz, cz + 1):
            for i in node_cells.get((gx, gz), ()):
                if math.hypot(nodes[i][0] - x, nodes[i][1] - z) <= 1.5:
                    return i
    i = len(nodes)
    node_cells[(cx, cz)].append(i)
    nodes.append((x, z))
    adj.append([])
    return i


for road in city['roads']:
    pts = road['p']
    w = road.get('w', 6.0)
    idxs = [node_idx(p[0], p[1]) for p in pts]
    for a, b, ia, ib in zip(pts, pts[1:], idxs, idxs[1:]):
        ln = math.hypot(b[0] - a[0], b[1] - a[1])
        if ln < 0.01:
            continue
        segs.append((a[0], a[1], b[0], b[1], w, ia, ib))
        adj[ia].append((ib, ln, w))
        adj[ib].append((ia, ln, w))

print(f'graph: {len(nodes)} nodes, {len(segs)} subsegments')

CELL = 100.0
grid = defaultdict(list)
for si, s in enumerate(segs):
    mx, mz = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    grid[(int(mx // CELL), int(mz // CELL))].append(si)


def seg_point_dist(s, x, z):
    x1, z1, x2, z2 = s[0], s[1], s[2], s[3]
    dx, dz = x2 - x1, z2 - z1
    ln2 = dx * dx + dz * dz
    t = 0.0 if ln2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (z - z1) * dz) / ln2))
    px, pz = x1 + dx * t, z1 + dz * t
    return math.hypot(x - px, z - pz), px, pz, t


def snap(x, z):
    """Nearest point on any road subsegment -> (dist, px, pz, seg_idx)."""
    best = (1e18, 0.0, 0.0, -1)
    cx, cz = int(x // CELL), int(z // CELL)
    for gx in range(cx - 1, cx + 2):
        for gz in range(cz - 1, cz + 2):
            for si in grid.get((gx, gz), ()):
                d, px, pz, _ = seg_point_dist(segs[si], x, z)
                if d < best[0]:
                    best = (d, px, pz, si)
    if best[0] > 100.0 or best[3] < 0:
        for si, s in enumerate(segs):
            d, px, pz, _ = seg_point_dist(s, x, z)
            if d < best[0]:
                best = (d, px, pz, si)
    return best


def astar_path(a, b):
    """Shortest road path between snapped points a=(x,z,seg_i), b=(x,z,seg_j).

    Returns [(x, z, road_w), ...] from a to b inclusive, or None.
    """
    sa, sb = segs[a[2]], segs[b[2]]
    targets = {sa[5]: math.hypot(a[0] - sa[0], a[1] - sa[1]),
               sa[6]: math.hypot(a[0] - sa[2], a[1] - sa[3])}
    goal_w = {sb[5]: math.hypot(b[0] - sb[0], b[1] - sb[1]),
              sb[6]: math.hypot(b[0] - sb[2], b[1] - sb[3])}

    def heur(n):
        x, z = nodes[n]
        return min(math.hypot(x - b[0], z - b[1]), 1e9)

    dist = {}
    prev = {}
    heap = []
    for n, d in targets.items():
        dist[n] = d
        heapq.heappush(heap, (d + heur(n), d, n))
    found = None
    while heap:
        _, d, n = heapq.heappop(heap)
        if d > dist.get(n, 1e18) + 1e-9:
            continue
        if n in goal_w:
            found = n
            break
        for nb, wgt, _w in adj[n]:
            nd = d + wgt
            if nd < dist.get(nb, 1e18):
                dist[nb] = nd
                prev[nb] = n
                heapq.heappush(heap, (nd + heur(nb), nd, nb))
    if found is None:
        return None
    chain = [found]
    while chain[-1] in prev:
        chain.append(prev[chain[-1]])
    chain.reverse()
    pts = [(a[0], a[1], sa[4])]
    for n in chain:
        pts.append((nodes[n][0], nodes[n][1], sa[4]))
    pts.append((b[0], b[1], sb[4]))
    return pts


def offset_right(pts):
    """Offset vertices to the right-hand lane (travel direction aware)."""
    out = []
    n = len(pts)
    for i, (x, z, w) in enumerate(pts):
        if n == 1:
            out.append((x, z))
            continue
        if i == 0:
            dx, dz = pts[1][0] - x, pts[1][1] - z
        elif i == n - 1:
            dx, dz = x - pts[i - 1][0], z - pts[i - 1][1]
        else:
            dx, dz = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dz)
        if ln < 1e-6:
            out.append((x, z))
            continue
        dx, dz = dx / ln, dz / ln
        off = max(1.2, min(2.6, 0.22 * w))
        out.append((x - dz * off, z + dx * off))  # right of travel dir (dx,dz) is (-dz, dx)
    return out


def simplify(pts, min_step=3.0):
    if len(pts) <= 2:
        return pts
    out = [pts[0]]
    for p in pts[1:-1]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= min_step:
            out.append(p)
    out.append(pts[-1])
    return out


# --- GTFS ------------------------------------------------------------------
def read_csv(name):
    with open(os.path.join(FEED, name), newline='', encoding='utf-8-sig') as fh:
        return list(csv.DictReader(fh))


def secs(hms):
    h, m, s = hms.split(':')
    return int(h) * 3600 + int(m) * 60 + int(s)


print('loading feed...')
stops_gtfs = {}
for r in read_csv('stops.txt'):
    try:
        stops_gtfs[r['stop_id']] = to_game(float(r['stop_lat']), float(r['stop_lon']))
    except (ValueError, KeyError):
        pass
routes_gtfs = {r['route_id']: r for r in read_csv('routes.txt')}
trips = [t for t in read_csv('trips.txt') if t['service_id'] == WEEKDAY_SERVICE]
trip_group = {t['trip_id']: (t['route_id'], t.get('direction_id', ''), t.get('trip_headsign', '')) for t in trips}

stop_times = defaultdict(list)   # trip_id -> [(seq, stop_id, arr, dep)]
for r in read_csv('stop_times.txt'):
    if r['trip_id'] in trip_group:
        stop_times[r['trip_id']].append((int(r['stop_sequence']), r['stop_id'], secs(r['arrival_time']), secs(r['departure_time'])))
for v in stop_times.values():
    v.sort()

groups = defaultdict(list)       # (route_id, dir) -> [trip_id]
for t in trips:
    groups[(t['route_id'], t.get('direction_id', ''))].append(t['trip_id'])
print(f'weekday trips: {len(trips)}, route groups: {len(groups)}')


def longest_inside_run(stop_ids):
    """Longest contiguous run of stops inside the playable perimeter."""
    x0, x1, z0, z1 = PLAYABLE
    best, cur = [], []
    for sid in stop_ids:
        xy = stops_gtfs.get(sid)
        if xy and x0 <= xy[0] <= x1 and z0 <= xy[1] <= z1:
            cur.append(sid)
        else:
            if len(cur) > len(best):
                best = cur
            cur = []
    if len(cur) > len(best):
        best = cur
    return best


candidates = []
for (route_id, direction), tids in groups.items():
    if len(tids) < 8:
        continue
    patterns = Counter(tuple(s for _, s, _, _ in stop_times[t]) for t in tids if t in stop_times)
    if not patterns:
        continue
    top_pattern = patterns.most_common(1)[0][0]
    run = longest_inside_run(list(top_pattern))
    if len(run) < MIN_RUN_STOPS:
        continue
    # departures at the run's first stop across all weekday trips of the group
    first_stop, last_stop = run[0], run[-1]
    deps = sorted({dep for t in tids for _, s, _, dep in stop_times.get(t, ()) if s == first_stop})
    gaps = [b - a for a, b in zip(deps, deps[1:]) if 0 < b - a < 7200 and 4 * 3600 <= a <= 23 * 3600]
    if len(gaps) < 3:
        continue
    headway = statistics.median(gaps)
    travels = []
    for t in tids:
        seq = stop_times.get(t, ())
        d0 = next((dep for _, s, _, dep in seq if s == first_stop), None)
        a1 = next((arr for _, s, arr, _ in seq if s == last_stop), None)
        if d0 is not None and a1 is not None and a1 > d0:
            travels.append(a1 - d0)
    if not travels:
        continue
    trips_touching = sum(1 for t in tids if first_stop in {s for _, s, _, _ in stop_times.get(t, ())})
    route = routes_gtfs.get(route_id, {})
    headsign = next((trip_group[t][2] for t in tids if t in trip_group), '')
    candidates.append({
        'route_id': route_id, 'direction': direction, 'run': run, 'tids': tids,
        'headway_sec': round(headway), 'travel_sec': round(statistics.median(travels)),
        'trips_per_day': trips_touching, 'first_dep': deps[0], 'last_dep': deps[-1],
        'short': route.get('route_short_name', ''), 'long': route.get('route_long_name', ''),
        'color': '#' + route.get('route_color', '18b780'), 'headsign': headsign,
    })

candidates.sort(key=lambda c: -c['trips_per_day'])
candidates = candidates[:MAIN_TAKE]
print(f'candidate patterns: {len(candidates)}')

patterns_out = []
fallbacks = 0
for c in candidates:
    run_xy = [stops_gtfs[s] for s in c['run']]
    snapped = []
    ok = True
    for (x, z) in run_xy:
        d, px, pz, si = snap(x, z)
        snapped.append((px, pz, si))
        if d > 80.0:
            ok = False
    path, stop_dists = [], []
    if ok:
        for i in range(len(snapped) - 1):
            a, b = snapped[i], snapped[i + 1]
            sub = astar_path((a[0], a[1], a[2]), (b[0], b[1], b[2])) if a[2] != b[2] else [(a[0], a[1], segs[a[2]][4]), (b[0], b[1], segs[b[2]][4])]
            straight = math.hypot(run_xy[i + 1][0] - run_xy[i][0], run_xy[i + 1][1] - run_xy[i][1])
            if sub is None:
                ok = False
                break
            sub_off = offset_right(sub)
            sub_len = sum(math.hypot(sub_off[j + 1][0] - sub_off[j][0], sub_off[j + 1][1] - sub_off[j][1]) for j in range(len(sub_off) - 1))
            if straight > 1 and sub_len > straight * 3.2:
                ok = False
                break
            if not path:
                path.extend(sub_off)
                stop_dists.append(0.0)
            else:
                path.extend(sub_off[1:])
            acc = sum(math.hypot(path[j + 1][0] - path[j][0], path[j + 1][1] - path[j][1]) for j in range(len(path) - 1))
            stop_dists.append(round(acc, 1))
    if not ok:
        fallbacks += 1
        path = [(round(x, 1), round(z, 1)) for x, z in run_xy]
        stop_dists = [0.0]
        acc = 0.0
        for i in range(1, len(path)):
            acc += math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])
            stop_dists.append(round(acc, 1))
    path = simplify([(round(x, 1), round(z, 1)) for x, z in path])
    total = sum(math.hypot(path[j + 1][0] - path[j][0], path[j + 1][1] - path[j][1]) for j in range(len(path) - 1))
    patterns_out.append({
        'routeId': c['route_id'], 'short': c['short'], 'long': c['long'], 'color': c['color'],
        'direction': c['direction'], 'headsign': c['headsign'],
        'stops': [{'id': s, 'x': round(stops_gtfs[s][0], 1), 'z': round(stops_gtfs[s][1], 1)} for s in c['run']],
        'stopDists': stop_dists, 'path': [[x, z] for x, z in path], 'lengthM': round(total, 1),
        'travelSec': c['travel_sec'], 'headwaySec': c['headway_sec'], 'tripsPerDay': c['trips_per_day'],
        'firstDepSec': c['first_dep'], 'lastDepSec': c['last_dep'], 'snapped': ok,
    })
    print(f"  {c['short']} dir={c['direction']} stops={len(c['run'])} len={total:.0f}m headway={c['headway_sec']}s trips/day={c['trips_per_day']} {'SNAP' if ok else 'STRAIGHT'}")

# Ship only fully road-snapped patterns (straight fallbacks would cut through
# blocks); fill with straight ones only if the snapped pool were ever too small.
snapped_only = [p for p in patterns_out if p['snapped']]
patterns_out = (snapped_only if len(snapped_only) >= 18 else patterns_out)[:MAX_PATTERNS]
out = {
    'source': 'AMEQ GTFS v25 (refs/gtfs-ameq/v25, not committed) via scripts/build_qrobus_routes.py',
    'note': 'shapes.txt/frequencies.txt empty in feed: geometry snapped to OSM road graph, headways from stop_times spacing. Calendar ends 2026-10-17: schedules are patterns, not a live clock.',
    'patterns': patterns_out, 'fallbacks': fallbacks,
}
with open(OUT, 'w', encoding='utf-8') as fh:
    json.dump(out, fh, ensure_ascii=False, separators=(',', ':'))
print(f'wrote {len(patterns_out)} patterns ({fallbacks} straight fallbacks) -> {OUT}')
