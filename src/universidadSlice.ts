import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { SurfaceMode, TimeOfDay, Vec2 } from './types'
import {
  cloneDualTexture,
  registerDualTexture,
  type PbrMaterialLibrary
} from './pbrTextures'
import { loadPbrGlb } from './glbLoader'

export interface UniversidadBridge {
  id: string
  name: string
  kind: 'vehicular' | 'pedestrian'
  width: number
  sidewalkW: number
  pts: Vec2[]
}

export interface UniversidadTree {
  x: number
  z: number
  species: 'willow' | 'laurel' | 'jacaranda'
  scale: number
  yaw: number
  source?: string
  bank: 'north' | 'south'
}

export interface UniversidadCulvertAnchor {
  x: number
  z: number
  dirX: number
  dirZ: number
  width: number
}

export interface UniversidadEnamoradosAnchor {
  x: number
  z: number
  yaw: number
  length: number
}

export interface UniversidadSliceData {
  id: string
  label: string
  bounds: { xMin: number; xMax: number }
  zScaleFromOsm: number
  defaultView: { x: number; z: number; yaw: number }
  spots?: Record<string, { x: number; z: number; yaw: number }>
  bqCulvert?: UniversidadCulvertAnchor
  enamoradosAnchor?: UniversidadEnamoradosAnchor
  crossSection: {
    roadHalfW: number
    curbW: number
    planterW: number
    planterH: number
    cyclewayW: number
    waterHalfW: number
    trenchTopHalfW: number
    trenchFloorY: number
    waterSurfaceY: number
  }
  riverPts: Vec2[]
  riverPtsExtended: Vec2[]
  trenchPoly: Vec2[]
  skipTreePoly: Vec2[]
  northRoad: Vec2[]
  southRoad: Vec2[]
  bridges: UniversidadBridge[]
  cycleways: { side: 'north' | 'south'; width: number; pts: Vec2[] }[]
  planterCurbs: { side: 'north' | 'south'; width: number; height: number; pts: Vec2[] }[]
  parapets: { side: 'north' | 'south'; pts: Vec2[] }[]
  parkPolys: { side: 'north' | 'south'; pts: Vec2[] }[]
  footways: { source: string; side: string; width: number; pts: Vec2[] }[]
  trees: UniversidadTree[]
  lamps: { x: number; z: number; yaw: number; bank: 'north' | 'south' }[]
  benches: { x: number; z: number; yaw: number; bank: 'north' | 'south' }[]
  bollards: { x: number; z: number; bridge: string }[]
  grassTufts: [number, number, number, number][]
}

export interface UniversidadSliceHelpers {
  trenchPoly: Vec2[]
  skipTreePoly: Vec2[]
  shouldSkipLegacyTree: (x: number, z: number) => boolean
  isInsideTrench: (x: number, z: number) => boolean
  cutoutGroundGeometry: (
    geo: THREE.BufferGeometry,
    sampleY: (x: number, z: number) => number,
    groundSinkM?: number
  ) => void
}

export interface UniversidadSliceWorld {
  group: THREE.Group
  ready: Promise<void>
  update: (timeSec: number, timeOfDay: TimeOfDay, focusX?: number, focusZ?: number) => void
  setSurfaceMode: (mode: SurfaceMode) => void
  setWetness: (w: number) => void
}

function pointInPoly2D(px: number, pz: number, poly: Vec2[]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0]
    const zi = poly[i][1]
    const xj = poly[j][0]
    const zj = poly[j][1]
    const intersect = zi > pz !== zj > pz && px < ((xj - xi) * (pz - zi)) / (zj - zi + 1e-12) + xi
    if (intersect) inside = !inside
  }
  return inside
}

function polyBounds(poly: Vec2[]): { minX: number; maxX: number; minZ: number; maxZ: number } {
  let minX = Infinity
  let maxX = -Infinity
  let minZ = Infinity
  let maxZ = -Infinity
  for (const [x, z] of poly) {
    if (x < minX) minX = x
    if (x > maxX) maxX = x
    if (z < minZ) minZ = z
    if (z > maxZ) maxZ = z
  }
  return { minX, maxX, minZ, maxZ }
}

function pointToSegDist(px: number, pz: number, ax: number, az: number, bx: number, bz: number): number {
  const dx = bx - ax
  const dz = bz - az
  const l2 = dx * dx + dz * dz
  const t = l2 > 1e-6 ? Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / l2)) : 0
  return Math.hypot(px - (ax + t * dx), pz - (az + t * dz))
}

function distToPolyline(px: number, pz: number, pts: Vec2[]): number {
  let best = Infinity
  for (let i = 0; i < pts.length - 1; i++) {
    const d = pointToSegDist(px, pz, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
    if (d < best) best = d
  }
  return best
}

function clipPolylineByFn(
  pts: Vec2[],
  isSafe: (x: number, z: number) => boolean,
  minLen = 1.2
): Vec2[][] {
  if (pts.length < 2) return []
  const bisect = (ax: number, az: number, bx: number, bz: number, safeA: boolean): Vec2 => {
    let lo = 0
    let hi = 1
    for (let it = 0; it < 12; it++) {
      const m = 0.5 * (lo + hi)
      const mx = ax + (bx - ax) * m
      const mz = az + (bz - az) * m
      if (isSafe(mx, mz) === safeA) lo = m
      else hi = m
    }
    const t = safeA ? lo : hi
    return [ax + (bx - ax) * t, az + (bz - az) * t]
  }
  const cum = polylineCumLen(pts)
  const total = cum[cum.length - 1]
  if (total < 0.25) return []
  const step = 0.25
  const nSteps = Math.max(2, Math.ceil(total / step))
  const samples: { x: number; z: number; safe: boolean }[] = []
  for (let i = 0; i <= nSteps; i++) {
    const s = samplePolylineAt(pts, cum, (i / nSteps) * total)
    samples.push({ x: s.x, z: s.z, safe: isSafe(s.x, s.z) })
  }
  const runs: Vec2[][] = []
  let cur: Vec2[] | null = null
  for (let i = 0; i < samples.length; i++) {
    const s = samples[i]
    if (i === 0) {
      if (s.safe) cur = [[s.x, s.z]]
      continue
    }
    const prev = samples[i - 1]
    if (prev.safe && s.safe) {
      cur!.push([s.x, s.z])
    } else if (prev.safe && !s.safe) {
      cur!.push(bisect(prev.x, prev.z, s.x, s.z, true))
      runs.push(cur!)
      cur = null
    } else if (!prev.safe && s.safe) {
      cur = [bisect(prev.x, prev.z, s.x, s.z, false), [s.x, s.z]]
    }
  }
  if (cur) runs.push(cur)

  const out: Vec2[][] = []
  for (const run of runs) {
    if (run.length < 2) continue
    const rc = polylineCumLen(run)
    if (rc[rc.length - 1] < minLen) continue
    const compact: Vec2[] = [run[0]]
    for (let i = 1; i < run.length - 1; i++) {
      const a = compact[compact.length - 1]
      const b = run[i]
      const c = run[i + 1]
      const area = Math.abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
      const seg = Math.hypot(c[0] - a[0], c[1] - a[1])
      if (seg > 1e-4 && area / seg > 0.015) compact.push(b)
      else if (Math.hypot(b[0] - a[0], b[1] - a[1]) >= 2.2) compact.push(b)
    }
    compact.push(run[run.length - 1])
    out.push(compact)
  }
  return out
}

function extendPolylineEnds(pts: Vec2[], extM: number): Vec2[] {
  if (pts.length < 2) return pts
  const [x0, z0] = pts[0]
  const [x1, z1] = pts[1]
  const l0 = Math.hypot(x1 - x0, z1 - z0) || 1
  const [xa, za] = pts[pts.length - 2]
  const [xb, zb] = pts[pts.length - 1]
  const l1 = Math.hypot(xb - xa, zb - za) || 1
  return [
    [x0 - ((x1 - x0) / l0) * extM, z0 - ((z1 - z0) / l0) * extM],
    ...pts,
    [xb + ((xb - xa) / l1) * extM, zb + ((zb - za) / l1) * extM]
  ]
}

function clipPolylineOutsideRoads(
  pts: Vec2[],
  northRoad: Vec2[],
  southRoad: Vec2[],
  minClearDist: number,
  minLen = 1.2,
  skipPoly?: Vec2[]
): Vec2[][] {
  return clipPolylineByFn(pts, (x, z) => {
    if (distToPolyline(x, z, northRoad) < minClearDist) return false
    if (distToPolyline(x, z, southRoad) < minClearDist) return false
    if (skipPoly && pointInPoly2D(x, z, skipPoly)) return false
    return true
  }, minLen)
}

function closestDistOnPolylineToLine(pts: Vec2[], target: Vec2[]): number {
  const cum = polylineCumLen(pts)
  const total = cum[cum.length - 1]
  let bestD = Infinity
  let bestS = total * 0.5
  const steps = Math.max(16, Math.ceil(total / 0.5))
  for (let i = 0; i <= steps; i++) {
    const s = (i / steps) * total
    const p = samplePolylineAt(pts, cum, s)
    const d = distToPolyline(p.x, p.z, target)
    if (d < bestD) {
      bestD = d
      bestS = s
    }
  }
  return bestS
}

// Verified exact non-overlapping polygons (0.00 m^2 overlap vs queretaro.json, northRoad, southRoad, river)
const GLORIETA_ISLAND_POLY: Vec2[] = [
  [-928.0, -645.38], [-928.94, -642.48], [-928.85, -635.87], [-927.29, -624.79],
  [-926.35, -622.61], [-921.48, -617.96], [-916.92, -615.37], [-911.12, -613.85],
  [-908.46, -615.33], [-905.3, -624.87], [-904.67, -632.57], [-906.05, -643.79],
  [-908.92, -652.61], [-911.48, -656.03], [-923.7, -652.23], [-924.67, -651.78]
]
// Slightly expanded mask so inner-oval bridge parapets open cleanly onto the plaza ring
const GLORIETA_ISLAND_SKIP_POLY: Vec2[] = [
  [-929.4, -646.0], [-930.3, -642.6], [-930.2, -635.7], [-928.5, -624.3],
  [-927.4, -621.7], [-922.0, -616.8], [-917.2, -614.2], [-910.9, -612.8],
  [-907.4, -614.6], [-904.1, -624.6], [-903.4, -632.6], [-904.8, -644.1],
  [-907.9, -653.4], [-911.2, -657.2], [-924.1, -653.3], [-925.5, -652.6]
]
const GLORIETA_LAWN_POLY: Vec2[] = [
  [-926.29, -644.66], [-927.09, -642.2], [-927.01, -636.01], [-925.49, -625.29],
  [-924.8, -623.69], [-920.37, -619.45], [-916.21, -617.1], [-911.37, -615.83],
  [-909.99, -616.6], [-907.12, -625.24], [-906.53, -632.53], [-907.86, -643.38],
  [-910.59, -651.75], [-912.18, -653.88], [-923.03, -650.51]
]
// Exact OSM node 10777195069 ("Monumento Ignacio Pérez", public/data/monumentos_centro.json)
const MONUMENTO_IGNACIO_PEREZ_POS: Vec2 = [-917.3, -636.7]
const MONUMENTO_IGNACIO_PEREZ_YAW = -0.28 // facing NNE toward San Miguel de Allende / Dolores

const GLORIETA_MEDIANS: Vec2[][] = [
  // East of corregidora_link (north of river)
  [[-868.0, -657.33], [-874.05, -658.26], [-885.91, -658.71], [-886.53, -656.72], [-887.29, -647.71], [-886.97, -647.71], [-886.94, -646.35], [-878.13, -646.54], [-868.0, -645.21]],
  // East of corregidora_link (south of river)
  [[-868.0, -635.09], [-878.92, -636.62], [-885.93, -636.44], [-884.12, -628.41], [-879.83, -623.14], [-879.88, -623.73], [-868.0, -624.2]],
  // West of corregidora_w (south of river)
  [[-956.0, -596.0], [-940.58, -596.0], [-922.37, -607.48], [-927.08, -610.28], [-924.5, -614.06], [-927.54, -610.64], [-934.24, -617.2], [-936.55, -622.53], [-945.46, -618.81], [-956.0, -613.35]],
  // West of corregidora_w (north of river)
  [[-956.0, -624.55], [-949.6, -627.85], [-937.98, -632.55], [-938.35, -635.44], [-938.45, -643.14], [-933.7, -643.2], [-938.22, -644.67], [-937.86, -645.77], [-956.0, -635.54]],
  // Between corregidora_e and corregidora_link (south of river)
  [[-895.31, -634.55], [-895.17, -632.21], [-895.87, -623.61], [-900.18, -623.88], [-896.04, -622.67], [-896.79, -620.11], [-886.12, -622.81], [-888.78, -626.28], [-886.82, -627.78], [-889.61, -627.13], [-891.55, -635.44]],
  // Between corregidora_e and corregidora_link (north of river)
  [[-892.63, -645.35], [-892.67, -647.61], [-889.8, -647.7], [-892.29, -647.91], [-891.49, -657.41], [-889.0, -657.2], [-891.39, -657.95], [-891.21, -658.53], [-900.96, -657.83], [-904.7, -654.9], [-900.24, -656.53], [-898.23, -651.0], [-896.55, -644.53]]
]

// Exact non-overlapping BQ distributor transition medians (0.00 m^2 overlap vs all queretaro.json roads & river)
const BQ_TRANSITION_MEDIANS: Vec2[][] = [
  // River-end C-shaped apron hugging bqCulvert west of BQ lateral
  [[866.0, -797.1], [880.2, -798.91], [880.39, -798.03], [880.3, -798.92], [885.84, -799.51], [903.27, -807.88], [916.16, -816.41], [918.28, -818.76], [918.59, -820.38], [918.42, -823.84], [913.04, -839.96], [910.21, -843.98], [909.44, -844.16], [902.09, -839.2], [894.39, -835.41], [886.23, -832.79], [869.89, -830.34], [866.0, -830.14], [866.0, -815.15], [874.33, -815.98], [880.95, -818.13], [887.62, -821.32], [908.48, -832.94], [913.32, -824.26], [892.32, -812.56], [884.95, -809.02], [876.46, -806.24], [866.0, -805.21]],
  // South triangle between BQ lateral and Av. Universidad east
  [[924.0, -820.25], [923.56, -821.18], [922.84, -816.48], [919.35, -812.54], [905.88, -803.62], [900.62, -801.09], [924.0, -803.65]],
  // Highway median sliver between BQ lateral (S) and BQ west carriageway (T)
  [[912.0, -858.0], [912.0, -852.98], [912.54, -852.19], [920.44, -855.19], [930.47, -828.76], [940.97, -806.64], [942.94, -806.94], [924.21, -858.0]],
  // Central median strip between BQ west (T) and BQ east (T) carriageways
  [[937.04, -862.0], [956.5, -808.98], [959.82, -809.49], [941.93, -862.0]]
]

function buildPolygonSkirtGeometry(
  poly: Vec2[],
  yBot: number,
  yTop: number,
  sampleY: (x: number, z: number) => number,
  uvScale = 4.0
): THREE.BufferGeometry {
  const pos: number[] = []
  const uv: number[] = []
  const n = poly.length
  // Determine signed area so skirt faces point strictly outward
  let area2 = 0
  for (let i = 0; i < n; i++) {
    const a = poly[i]
    const b = poly[(i + 1) % n]
    area2 += a[0] * b[1] - b[0] * a[1]
  }
  const flip = area2 > 0
  let cumU = 0
  for (let i = 0; i < n; i++) {
    const a = poly[flip ? (n - i) % n : i]
    const b = poly[flip ? (n - i - 1 + n) % n : (i + 1) % n]
    const ya = sampleY(a[0], a[1])
    const yb = sampleY(b[0], b[1])
    const segLen = Math.hypot(b[0] - a[0], b[1] - a[1])
    const u0 = cumU / uvScale
    const u1 = (cumU + segLen) / uvScale
    cumU += segLen
    const v0 = 0
    const v1 = Math.max(0.1, (yTop - yBot) / uvScale)
    pos.push(
      a[0], ya + yBot, a[1],
      b[0], yb + yBot, b[1],
      b[0], yb + yTop, b[1],
      a[0], ya + yBot, a[1],
      b[0], yb + yTop, b[1],
      a[0], ya + yTop, a[1]
    )
    uv.push(u0, v0, u1, v0, u1, v1, u0, v0, u1, v1, u0, v1)
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geo.computeVertexNormals()
  return geo
}


function polylineNormals(pts: Vec2[]): Vec2[] {
  const norms: Vec2[] = []
  for (let i = 0; i < pts.length; i++) {
    const p0 = pts[Math.max(0, i - 1)]
    const p1 = pts[Math.min(pts.length - 1, i + 1)]
    const dx = p1[0] - p0[0]
    const dz = p1[1] - p0[1]
    const len = Math.hypot(dx, dz) || 1
    norms.push([-dz / len, dx / len])
  }
  return norms
}

function polylineCumLen(pts: Vec2[]): number[] {
  const cum = [0]
  for (let i = 1; i < pts.length; i++) {
    cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
  }
  return cum
}

function samplePolylineAt(pts: Vec2[], cum: number[], dist: number): { x: number; z: number; tx: number; tz: number } {
  const total = cum[cum.length - 1]
  const d = Math.max(0, Math.min(total, dist))
  let i = 0
  while (i < cum.length - 2 && cum[i + 1] < d) i++
  const seg = cum[i + 1] - cum[i]
  const t = seg > 1e-5 ? (d - cum[i]) / seg : 0
  const dx = pts[i + 1][0] - pts[i][0]
  const dz = pts[i + 1][1] - pts[i][1]
  const L = Math.hypot(dx, dz) || 1
  return {
    x: pts[i][0] + dx * t,
    z: pts[i][1] + dz * t,
    tx: dx / L,
    tz: dz / L
  }
}

/**
 * Watertight, hugging corridor cutout for the full 2.6 km river trench.
 * Removes ONLY the DEM grid cells immediately overlapping the river channel
 * (~183 cells instead of the 1,860-cell diagonal AABB!), fills any diagonal
 * pinch corner so the outer rim is a single simple closed manifold loop, keeps
 * exact perimeter vertex Y values (0 cracks!), and cuts `trenchPoly` with earcut.
 */
function cutoutPolygonFromGroundGeometry(
  geo: THREE.BufferGeometry,
  trenchPoly: Vec2[],
  riverPts: Vec2[],
  trenchTopHalfW: number,
  sampleY: (x: number, z: number) => number,
  groundSinkM = 0.22
): void {
  const posAttr = geo.getAttribute('position') as THREE.BufferAttribute | undefined
  const uvAttr = geo.getAttribute('uv') as THREE.BufferAttribute | undefined
  if (!posAttr || !uvAttr || trenchPoly.length < 3 || riverPts.length < 2) return

  const tb = polyBounds(trenchPoly)
  const bMinX = tb.minX - 4.0
  const bMaxX = tb.maxX + 4.0
  const bMinZ = tb.minZ - 4.0
  const bMaxZ = tb.maxZ + 4.0

  // Match createGroundGeometryWithBQHole's exact interior DEM grid (SUB=3 over 44x28)
  const xMin = -1600
  const xMax = 1920
  const zMin = -1000
  const zMax = 1120
  const subNx = 44 * 3 + 1
  const subNz = 28 * 3 + 1
  const sdx = (xMax - xMin) / (subNx - 1)
  const sdz = (zMax - zMin) / (subNz - 1)
  const halfDiag = Math.hypot(sdx, sdz) * 0.5
  const nearThresh = halfDiag + trenchTopHalfW + 5.5

  const cellKey = (ix: number, iz: number) => `${ix},${iz}`
  const cellMask = new Set<string>()
  const markedCells: [number, number][] = []

  const ix0 = Math.max(0, Math.floor((bMinX - xMin) / sdx))
  const ix1 = Math.min(subNx - 2, Math.floor((bMaxX - xMin) / sdx))
  const iz0 = Math.max(0, Math.floor((bMinZ - zMin) / sdz))
  const iz1 = Math.min(subNz - 2, Math.floor((bMaxZ - zMin) / sdz))

  for (let iz = iz0; iz <= iz1; iz++) {
    const cz = zMin + (iz + 0.5) * sdz
    for (let ix = ix0; ix <= ix1; ix++) {
      const cx = xMin + (ix + 0.5) * sdx
      let hit = false
      for (let k = 0; k < riverPts.length - 1; k++) {
        const [ax, az] = riverPts[k]
        const [bx, bz] = riverPts[k + 1]
        if (cx < Math.min(ax, bx) - nearThresh || cx > Math.max(ax, bx) + nearThresh) continue
        if (cz < Math.min(az, bz) - nearThresh || cz > Math.max(az, bz) + nearThresh) continue
        if (pointToSegDist(cx, cz, ax, az, bx, bz) <= nearThresh) {
          hit = true
          break
        }
      }
      if (hit) {
        const k = cellKey(ix, iz)
        cellMask.add(k)
        markedCells.push([ix, iz])
      }
    }
  }

  if (cellMask.size === 0) return

  // Eliminate diagonal checkerboard pinches so boundary vertices stay strictly degree-1
  for (let pass = 0; pass < 3; pass++) {
    const extra: [number, number][] = []
    for (const [ix, iz] of markedCells) {
      if (cellMask.has(cellKey(ix + 1, iz + 1)) && !cellMask.has(cellKey(ix + 1, iz)) && !cellMask.has(cellKey(ix, iz + 1))) {
        extra.push([ix + 1, iz])
      }
      if (cellMask.has(cellKey(ix - 1, iz + 1)) && !cellMask.has(cellKey(ix - 1, iz)) && !cellMask.has(cellKey(ix, iz + 1))) {
        extra.push([ix - 1, iz])
      }
    }
    for (const [nx, nz] of extra) {
      const k = cellKey(nx, nz)
      if (!cellMask.has(k)) {
        cellMask.add(k)
        markedCells.push([nx, nz])
      }
    }
  }

  const keptPos: number[] = []
  const keptUv: number[] = []
  const quant = (x: number, z: number) => `${Math.round(x * 100)}_${Math.round(z * 100)}`
  const edgeMap = new Map<string, { ax: number; ay: number; az: number; bx: number; by: number; bz: number }>()
  const addEdge = (ax: number, ay: number, az: number, bx: number, by: number, bz: number) => {
    const ka = quant(ax, az)
    const kb = quant(bx, bz)
    const rev = `${kb}|${ka}`
    if (edgeMap.has(rev)) {
      edgeMap.delete(rev)
      return
    }
    edgeMap.set(`${ka}|${kb}`, { ax, ay, az, bx, by, bz })
  }

  let removedCount = 0
  const triCount = Math.floor(posAttr.count / 3)
  for (let t = 0; t < triCount; t++) {
    const i0 = t * 3
    const x0 = posAttr.getX(i0), y0 = posAttr.getY(i0), z0 = posAttr.getZ(i0)
    const x1 = posAttr.getX(i0 + 1), y1 = posAttr.getY(i0 + 1), z1 = posAttr.getZ(i0 + 1)
    const x2 = posAttr.getX(i0 + 2), y2 = posAttr.getY(i0 + 2), z2 = posAttr.getZ(i0 + 2)
    const tMinX = Math.min(x0, x1, x2), tMaxX = Math.max(x0, x1, x2)
    const tMinZ = Math.min(z0, z1, z2), tMaxZ = Math.max(z0, z1, z2)
    const isInterior = tMaxX - tMinX < 60 && tMaxZ - tMinZ < 60
    let drop = false
    if (isInterior) {
      const cx = (x0 + x1 + x2) / 3
      const cz = (z0 + z1 + z2) / 3
      const cix = Math.floor((cx - xMin) / sdx)
      const ciz = Math.floor((cz - zMin) / sdz)
      drop = cellMask.has(cellKey(cix, ciz))
    }
    if (drop) {
      removedCount++
      addEdge(x0, y0, z0, x1, y1, z1)
      addEdge(x1, y1, z1, x2, y2, z2)
      addEdge(x2, y2, z2, x0, y0, z0)
    } else {
      for (let k = 0; k < 3; k++) {
        keptPos.push(posAttr.getX(i0 + k), posAttr.getY(i0 + k), posAttr.getZ(i0 + k))
        keptUv.push(uvAttr.getX(i0 + k), uvAttr.getY(i0 + k))
      }
    }
  }

  if (removedCount === 0 || edgeMap.size < 3) return

  const outByStart = new Map<string, { ax: number; ay: number; az: number; bx: number; by: number; bz: number }[]>()
  for (const e of edgeMap.values()) {
    const ka = quant(e.ax, e.az)
    let list = outByStart.get(ka)
    if (!list) {
      list = []
      outByStart.set(ka, list)
    }
    list.push(e)
  }

  const startKey = outByStart.keys().next().value as string | undefined
  if (!startKey) return
  const outerVerts: { x: number; y: number; z: number }[] = []
  const origYMap = new Map<string, number>()
  let curKey = startKey
  const used = new Set<object>()
  for (let step = 0; step < edgeMap.size + 4; step++) {
    const list = outByStart.get(curKey)
    if (!list) break
    const nextEdge = list.find((e) => !used.has(e))
    if (!nextEdge) break
    used.add(nextEdge)
    outerVerts.push({ x: nextEdge.ax, y: nextEdge.ay, z: nextEdge.az })
    origYMap.set(quant(nextEdge.ax, nextEdge.az), nextEdge.ay)
    curKey = quant(nextEdge.bx, nextEdge.bz)
    if (curKey === startKey) break
  }

  if (outerVerts.length < 3) return

  const outerPts2D = outerVerts.map((v) => new THREE.Vector2(v.x, -v.z))
  if (THREE.ShapeUtils.isClockWise(outerPts2D)) outerPts2D.reverse()

  const holePts2D = trenchPoly.map(([x, z]) => new THREE.Vector2(x, -z))
  if (!THREE.ShapeUtils.isClockWise(holePts2D)) holePts2D.reverse()

  const shape = new THREE.Shape(outerPts2D)
  shape.holes.push(new THREE.Path(holePts2D))

  const patchGeo = new THREE.ShapeGeometry(shape)
  patchGeo.rotateX(-Math.PI / 2)
  const pPos = patchGeo.getAttribute('position') as THREE.BufferAttribute
  const pIdx = patchGeo.index
  const S = 3800

  const emitTri = (a: number, b: number, c: number) => {
    const pts = [a, b, c].map((idx) => {
      const x = pPos.getX(idx)
      const z = pPos.getZ(idx)
      const key = quant(x, z)
      const y = origYMap.has(key) ? origYMap.get(key)! : sampleY(x, z) - groundSinkM
      return { x, y, z }
    })
    const e1x = pts[1].x - pts[0].x, e1z = pts[1].z - pts[0].z
    const e2x = pts[2].x - pts[0].x, e2z = pts[2].z - pts[0].z
    if (e1z * e2x - e1x * e2z < 0) {
      const tmp = pts[1]
      pts[1] = pts[2]
      pts[2] = tmp
    }
    for (const p of pts) {
      keptPos.push(p.x, p.y, p.z)
      keptUv.push((p.x + S) / (2 * S), (p.z + S) / (2 * S))
    }
  }

  if (pIdx) {
    for (let i = 0; i < pIdx.count; i += 3) emitTri(pIdx.getX(i), pIdx.getX(i + 1), pIdx.getX(i + 2))
  } else {
    for (let i = 0; i < pPos.count; i += 3) emitTri(i, i + 1, i + 2)
  }
  patchGeo.dispose()

  geo.setAttribute('position', new THREE.Float32BufferAttribute(keptPos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(keptUv, 2))
  geo.deleteAttribute('normal')
  geo.computeVertexNormals()
}

export function createUniversidadSliceHelpers(sliceData: UniversidadSliceData): UniversidadSliceHelpers {
  const trenchB = polyBounds(sliceData.trenchPoly)
  const skipB = polyBounds(sliceData.skipTreePoly)

  const isInsideTrench = (x: number, z: number) => {
    if (x < trenchB.minX || x > trenchB.maxX || z < trenchB.minZ || z > trenchB.maxZ) return false
    return pointInPoly2D(x, z, sliceData.trenchPoly)
  }

  const shouldSkipLegacyTree = (x: number, z: number) => {
    if (x < skipB.minX || x > skipB.maxX || z < skipB.minZ || z > skipB.maxZ) return false
    return pointInPoly2D(x, z, sliceData.skipTreePoly)
  }

  return {
    trenchPoly: sliceData.trenchPoly,
    skipTreePoly: sliceData.skipTreePoly,
    shouldSkipLegacyTree,
    isInsideTrench,
    cutoutGroundGeometry: (geo, sampleY, groundSinkM = 0.22) =>
      cutoutPolygonFromGroundGeometry(
        geo,
        sliceData.trenchPoly,
        sliceData.riverPts,
        sliceData.crossSection.trenchTopHalfW,
        sampleY,
        groundSinkM
      )
  }
}

// ---------------------------------------------------------------------------
// Procedural HD-first → PS1-derived CanvasTextures (registered with registerDualTexture)
// ---------------------------------------------------------------------------

function createCyclewayAlbedoTexture(): THREE.CanvasTexture {
  const w = 256
  const h = 512
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  const ctx = c.getContext('2d')!
  ctx.fillStyle = '#337a4f'
  ctx.fillRect(0, 0, w, h)

  let seed = 7731
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0
    return seed / 4294967296
  }
  for (let x = 0; x < w; x += 2) {
    const u = x / w
    const wear = (Math.exp(-Math.pow((u - 0.30) / 0.14, 2)) + Math.exp(-Math.pow((u - 0.70) / 0.14, 2))) * 14
    ctx.fillStyle = `rgb(${Math.round(51 + wear * 0.8 + (rand() - 0.5) * 6)},${Math.round(122 + wear * 0.4 + (rand() - 0.5) * 8)},${Math.round(79 + wear * 0.6 + (rand() - 0.5) * 6)})`
    ctx.fillRect(x, 0, 2, h)
  }
  for (let i = 0; i < 3600; i++) {
    ctx.fillStyle = rand() > 0.5 ? 'rgba(130,175,135,0.16)' : 'rgba(26,56,38,0.18)'
    ctx.fillRect(Math.floor(rand() * w), Math.floor(rand() * h), 2, 2)
  }
  ctx.fillStyle = 'rgba(244,242,235,0.92)'
  ctx.fillRect(10, 0, 10, h)
  ctx.fillRect(w - 20, 0, 10, h)
  ctx.fillStyle = 'rgba(242,240,232,0.86)'
  ctx.fillRect(w / 2 - 4, 24, 8, 92)
  ctx.fillRect(w / 2 - 4, 280, 8, 92)

  const drawBike = (cx: number, cy: number, flip: boolean) => {
    ctx.save()
    ctx.translate(cx, cy)
    if (flip) ctx.scale(1, -1)
    ctx.strokeStyle = 'rgba(245,244,238,0.88)'
    ctx.fillStyle = 'rgba(245,244,238,0.88)'
    ctx.lineWidth = 5
    ctx.beginPath(); ctx.arc(0, -34, 15, 0, Math.PI * 2); ctx.stroke()
    ctx.beginPath(); ctx.arc(0, 34, 15, 0, Math.PI * 2); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(0, -34); ctx.lineTo(0, 34); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(-18, -14); ctx.lineTo(18, -14); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(0, -78); ctx.lineTo(-14, -56); ctx.lineTo(14, -56); ctx.closePath(); ctx.fill()
    ctx.restore()
  }
  drawBike(w * 0.28, 195, false)
  drawBike(w * 0.72, 420, true)

  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = THREE.ClampToEdgeWrapping
  tex.wrapT = THREE.RepeatWrapping
  return registerDualTexture(tex)
}

function createRoadAlbedoTexture(): THREE.CanvasTexture {
  const w = 512
  const h = 512
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  const ctx = c.getContext('2d')!
  ctx.fillStyle = '#3f4247'
  ctx.fillRect(0, 0, w, h)

  let seed = 91827
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0
    return seed / 4294967296
  }
  for (let x = 0; x < w; x += 2) {
    const u = x / w
    const laneWear =
      Math.exp(-Math.pow((u - 0.18) / 0.08, 2)) +
      Math.exp(-Math.pow((u - 0.34) / 0.08, 2)) +
      Math.exp(-Math.pow((u - 0.66) / 0.08, 2)) +
      Math.exp(-Math.pow((u - 0.82) / 0.08, 2))
    const v = Math.round(64 - laneWear * 11 + (rand() - 0.5) * 6)
    ctx.fillStyle = `rgb(${v},${v + 2},${v + 5})`
    ctx.fillRect(x, 0, 2, h)
  }
  for (let i = 0; i < 6500; i++) {
    ctx.fillStyle = rand() > 0.45 ? 'rgba(110,114,120,0.12)' : 'rgba(20,22,26,0.15)'
    ctx.fillRect(Math.floor(rand() * w), Math.floor(rand() * h), 2, 2)
  }
  ctx.fillStyle = 'rgba(165,152,132,0.18)'
  ctx.fillRect(0, 0, 22, h)
  ctx.fillRect(w - 22, 0, 22, h)
  ctx.fillStyle = 'rgba(238,234,224,0.88)'
  ctx.fillRect(w / 2 - 6, 30, 12, 165)
  ctx.fillRect(w / 2 - 6, 285, 12, 165)
  ctx.fillStyle = 'rgba(235,230,218,0.68)'
  ctx.fillRect(18, 0, 8, h)
  ctx.fillRect(w - 26, 0, 8, h)

  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = THREE.ClampToEdgeWrapping
  tex.wrapT = THREE.RepeatWrapping
  return registerDualTexture(tex)
}

function createCrosswalkTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 256
  c.height = 128
  const ctx = c.getContext('2d')!
  ctx.clearRect(0, 0, 256, 128)
  ctx.fillStyle = 'rgba(242,238,228,0.88)'
  for (let x = 14; x < 244; x += 36) ctx.fillRect(x, 12, 20, 104)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = THREE.ClampToEdgeWrapping
  tex.wrapT = THREE.ClampToEdgeWrapping
  return registerDualTexture(tex)
}

function createGrassLawnTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 256
  c.height = 256
  const ctx = c.getContext('2d')!
  ctx.fillStyle = '#536e3b'
  ctx.fillRect(0, 0, 256, 256)
  let seed = 4421
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0
    return seed / 4294967296
  }
  for (let i = 0; i < 4200; i++) {
    const pick = rand()
    ctx.fillStyle = pick < 0.35 ? 'rgba(64,88,42,0.28)' : pick < 0.72 ? 'rgba(104,126,64,0.26)' : 'rgba(128,116,74,0.20)'
    const r = 1 + rand() * 4
    ctx.fillRect(rand() * 256, rand() * 256, r, r)
  }
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
  return registerDualTexture(tex)
}

function createLampGlowTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 64
  c.height = 64
  const ctx = c.getContext('2d')!
  const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 30)
  g.addColorStop(0.0, 'rgba(255,220,140,0.95)')
  g.addColorStop(0.32, 'rgba(255,180,72,0.48)')
  g.addColorStop(0.7, 'rgba(255,145,45,0.12)')
  g.addColorStop(1.0, 'rgba(255,120,25,0.0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 64, 64)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  return registerDualTexture(tex)
}

// ---------------------------------------------------------------------------
// Geometry builders (strictly outward / +Y winding verified!)
// ---------------------------------------------------------------------------

function buildPolylineRibbonGeometry(
  pts: Vec2[],
  leftOff: number,
  rightOff: number,
  leftYOff: number,
  rightYOff: number,
  sampleY: (x: number, z: number) => number,
  vScale: number,
  u0 = 0,
  u1 = 1,
  endTaper?: { lengthM: number; endYOff: number }
): THREE.BufferGeometry {
  const norms = polylineNormals(pts)
  const cum = polylineCumLen(pts)
  const totalLen = cum[cum.length - 1]
  const pos: number[] = []
  const uv: number[] = []

  const vAt = (i: number) => {
    const [x, z] = pts[i]
    const [nx, nz] = norms[i]
    const cy = sampleY(x, z)
    let lyOff = leftYOff
    let ryOff = rightYOff
    if (endTaper && endTaper.lengthM > 0.1) {
      const rem = totalLen - cum[i]
      if (rem < endTaper.lengthM) {
        const t = 1 - Math.max(0, rem) / endTaper.lengthM
        lyOff = leftYOff + (endTaper.endYOff - leftYOff) * t
        ryOff = rightYOff + (endTaper.endYOff - rightYOff) * t
      }
    }
    return {
      lx: x + nx * leftOff,
      ly: cy + lyOff,
      lz: z + nz * leftOff,
      rx: x + nx * rightOff,
      ry: cy + ryOff,
      rz: z + nz * rightOff,
      v: cum[i] / vScale
    }
  }

  for (let i = 0; i < pts.length - 1; i++) {
    const a = vAt(i)
    const b = vAt(i + 1)
    // Outward +Y winding: (a.r - a.l) x (b.r - a.l) = +Y
    pos.push(
      a.lx, a.ly, a.lz,
      a.rx, a.ry, a.rz,
      b.rx, b.ry, b.rz,
      a.lx, a.ly, a.lz,
      b.rx, b.ry, b.rz,
      b.lx, b.ly, b.lz
    )
    uv.push(
      u0, a.v,
      u1, a.v,
      u1, b.v,
      u0, a.v,
      u1, b.v,
      u0, b.v
    )
  }

  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geo.computeVertexNormals()
  return geo
}

function buildPolylineBoxGeometry(
  pts: Vec2[],
  halfW: number,
  yBot: number,
  yTop: number,
  sampleY: (x: number, z: number) => number,
  vScale: number,
  uScale = 1
): THREE.BufferGeometry {
  const norms = polylineNormals(pts)
  const cum = polylineCumLen(pts)
  const pos: number[] = []
  const uv: number[] = []

  const pushQuad = (
    ax: number, ay: number, az: number, au: number, av: number,
    bx: number, by: number, bz: number, bu: number, bv: number,
    cx: number, cy: number, cz: number, cu: number, cv: number,
    dx: number, dy: number, dz: number, du: number, dv: number
  ) => {
    pos.push(ax, ay, az, bx, by, bz, cx, cy, cz, ax, ay, az, cx, cy, cz, dx, dy, dz)
    uv.push(au, av, bu, bv, cu, cv, au, av, cu, cv, du, dv)
  }

  const ring = (i: number) => {
    const [x, z] = pts[i]
    const [nx, nz] = norms[i]
    const gy = sampleY(x, z)
    return {
      lx: x - nx * halfW,
      lz: z - nz * halfW,
      rx: x + nx * halfW,
      rz: z + nz * halfW,
      yb: gy + yBot,
      yt: gy + yTop,
      v: cum[i] / vScale
    }
  }

  const hNorm = Math.max(0.1, (yTop - yBot) / uScale)
  const wNorm = Math.max(0.1, (halfW * 2) / uScale)

  for (let i = 0; i < pts.length - 1; i++) {
    const a = ring(i)
    const b = ring(i + 1)
    pushQuad(a.lx, a.yt, a.lz, 0, a.v, a.rx, a.yt, a.rz, wNorm, a.v, b.rx, b.yt, b.rz, wNorm, b.v, b.lx, b.yt, b.lz, 0, b.v)
    pushQuad(b.lx, b.yb, b.lz, 0, b.v, a.lx, a.yb, a.lz, 0, a.v, a.lx, a.yt, a.lz, hNorm, a.v, b.lx, b.yt, b.lz, hNorm, b.v)
    pushQuad(a.rx, a.yb, a.rz, 0, a.v, b.rx, b.yb, b.rz, 0, b.v, b.rx, b.yt, b.rz, hNorm, b.v, a.rx, a.yt, a.rz, hNorm, a.v)
  }
  const s = ring(0)
  pushQuad(s.lx, s.yb, s.lz, 0, 0, s.rx, s.yb, s.rz, wNorm, 0, s.rx, s.yt, s.rz, wNorm, hNorm, s.lx, s.yt, s.lz, 0, hNorm)
  const e = ring(pts.length - 1)
  pushQuad(e.rx, e.yb, e.rz, 0, 0, e.lx, e.yb, e.lz, wNorm, 0, e.lx, e.yt, e.lz, wNorm, hNorm, e.rx, e.yt, e.rz, 0, hNorm)

  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geo.computeVertexNormals()
  return geo
}

function buildParkPolygonMesh(
  poly: Vec2[],
  yOff: number,
  sampleY: (x: number, z: number) => number,
  mat: THREE.Material,
  uvScale = 6.0
): THREE.Mesh | null {
  if (poly.length < 3) return null
  const pts2 = poly.map(([x, z]) => new THREE.Vector2(x, -z))
  if (THREE.ShapeUtils.isClockWise(pts2)) pts2.reverse()
  const shape = new THREE.Shape(pts2)
  const geo = new THREE.ShapeGeometry(shape)
  geo.rotateX(-Math.PI / 2)
  const pAttr = geo.getAttribute('position') as THREE.BufferAttribute
  const uvs = new Float32Array(pAttr.count * 2)
  for (let i = 0; i < pAttr.count; i++) {
    const x = pAttr.getX(i)
    const z = pAttr.getZ(i)
    pAttr.setY(i, sampleY(x, z) + yOff)
    uvs[i * 2] = x / uvScale
    uvs[i * 2 + 1] = z / uvScale
  }
  geo.setAttribute('uv', new THREE.BufferAttribute(uvs, 2))
  geo.computeVertexNormals()
  const m = new THREE.Mesh(geo, mat)
  m.receiveShadow = true
  m.userData.noPs1Snap = true
  return m
}

function createFountainGrassGeometry(): THREE.BufferGeometry {
  const pos: number[] = []
  const uv: number[] = []
  const blades = 7
  for (let b = 0; b < blades; b++) {
    const a = (b / blades) * Math.PI * 2 + ((b % 2) * 0.25)
    const dx = Math.cos(a)
    const dz = Math.sin(a)
    const px = -dz
    const pz = dx
    const h = 0.44 + ((b * 13) % 7) * 0.045
    const reach = 0.28 + ((b * 17) % 5) * 0.045
    const w0 = 0.044
    const w1 = 0.026
    const x0 = dx * 0.03, y0 = 0, z0 = dz * 0.03
    const x1 = dx * reach * 0.52, y1 = h * 0.72, z1 = dz * reach * 0.52
    const x2 = dx * reach, y2 = h * 0.92, z2 = dz * reach
    pos.push(
      x0 - px * w0, y0, z0 - pz * w0,
      x0 + px * w0, y0, z0 + pz * w0,
      x1 + px * w1, y1, z1 + pz * w1,
      x0 - px * w0, y0, z0 - pz * w0,
      x1 + px * w1, y1, z1 + pz * w1,
      x1 - px * w1, y1, z1 - pz * w1,
      x1 - px * w1, y1, z1 - pz * w1,
      x1 + px * w1, y1, z1 + pz * w1,
      x2, y2, z2
    )
    uv.push(0, 0, 1, 0, 1, 0.6, 0, 0, 1, 0.6, 0, 0.6, 0, 0.6, 1, 0.6, 0.5, 1)
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geo.computeVertexNormals()
  return geo
}

/**
 * Converts every mesh inside a loaded GLB prototype into ONE `THREE.InstancedMesh`
 * per sub-mesh/material, collapsing hundreds of trees/lamps/benches/bollards into
 * just ~10–14 draw calls total across the entire 2.6 km corridor!
 */
function buildInstancedFromGlb(
  protoScene: THREE.Group,
  matrices: THREE.Matrix4[],
  parent: THREE.Group
): THREE.InstancedMesh[] {
  if (matrices.length === 0) return []
  protoScene.updateMatrixWorld(true)
  const invRoot = new THREE.Matrix4().copy(protoScene.matrixWorld).invert()
  const subLocal = new THREE.Matrix4()
  const combined = new THREE.Matrix4()
  const created: THREE.InstancedMesh[] = []

  protoScene.traverse((obj) => {
    const mesh = obj as THREE.Mesh
    if (!mesh.isMesh) return
    subLocal.multiplyMatrices(invRoot, mesh.matrixWorld)
    const inst = new THREE.InstancedMesh(mesh.geometry, mesh.material, matrices.length)
    inst.castShadow = mesh.castShadow
    inst.receiveShadow = mesh.receiveShadow
    inst.frustumCulled = false
    for (let i = 0; i < matrices.length; i++) {
      combined.multiplyMatrices(matrices[i], subLocal)
      inst.setMatrixAt(i, combined)
    }
    inst.instanceMatrix.needsUpdate = true
    parent.add(inst)
    created.push(inst)
  })
  return created
}

// ---------------------------------------------------------------------------
// Main 2.6 km Corridor Builder
// ---------------------------------------------------------------------------

export function buildUniversidadSlice(
  data: UniversidadSliceData,
  sampleY: (x: number, z: number) => number,
  pbrLib: PbrMaterialLibrary
): UniversidadSliceWorld {
  const group = new THREE.Group()
  group.name = 'UniversidadVerticalSlice'
  const cs = data.crossSection

  // ---------------- PBR Materials ----------------
  const stoneWallMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.stone.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(1.25, 1.25),
    roughness: 0.92,
    metalness: 0.04,
    color: 0xd9cfc2,
    side: THREE.DoubleSide
  })

  const riverBedMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 1, 1),
    roughness: 0.96,
    metalness: 0.0,
    color: 0x313823
  })

  const riprapMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 0.6, 0.6),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 0.6, 0.6),
    roughness: 0.88,
    metalness: 0.05,
    color: 0x625a4f
  })

  const waterNormalA = cloneDualTexture(pbrLib.waterNormal, 2.2, 80)
  const waterMat = new THREE.MeshPhysicalMaterial({
    color: 0x2f4727,
    roughness: 0.30,
    metalness: 0.08,
    clearcoat: 0.25,
    clearcoatRoughness: 0.34,
    envMapIntensity: 0.52,
    normalMap: waterNormalA,
    normalScale: new THREE.Vector2(0.55, 0.55),
    transparent: true,
    opacity: 0.94,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1
  })

  const ochreCapMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.plaster.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.plaster.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.plaster.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.7, 0.7),
    color: 0xdba538,
    roughness: 0.76,
    metalness: 0.02
  })

  const yellowPlanterMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.plaster.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.plaster.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.plaster.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.65, 0.65),
    color: 0xe3b334,
    roughness: 0.74,
    metalness: 0.02
  })

  const soilMat = new THREE.MeshStandardMaterial({ color: 0x3a2e23, roughness: 0.98, metalness: 0.0 })
  const ironMat = new THREE.MeshStandardMaterial({ color: 0x1e2226, roughness: 0.42, metalness: 0.72 })

  const whiteCurbMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.plaster.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.plaster.normalMap, 1, 1),
    color: 0xe4e0d6,
    roughness: 0.85,
    metalness: 0.0
  })

  const paverMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.pavers.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.pavers.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.pavers.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.9, 0.9),
    color: 0xdad1c2,
    roughness: 0.86,
    metalness: 0.02,
    polygonOffset: true,
    polygonOffsetFactor: -3,
    polygonOffsetUnits: -3
  })

  const parkLawnMat = new THREE.MeshStandardMaterial({
    map: createGrassLawnTexture(),
    roughness: 0.94,
    metalness: 0.0,
    color: 0xdce2cc,
    polygonOffset: true,
    polygonOffsetFactor: -2,
    polygonOffsetUnits: -2
  })

  const cyclewayMat = new THREE.MeshStandardMaterial({
    map: createCyclewayAlbedoTexture(),
    normalMap: cloneDualTexture(pbrLib.asphalt.normalMap, 1, 4),
    roughnessMap: cloneDualTexture(pbrLib.asphalt.roughnessMap, 1, 4),
    normalScale: new THREE.Vector2(0.45, 0.45),
    roughness: 0.82,
    metalness: 0.03,
    color: 0xffffff,
    polygonOffset: true,
    polygonOffsetFactor: -6,
    polygonOffsetUnits: -6
  })

  const wetnessUniform = { value: 0 }
  const attachWetPuddleShader = (mat: THREE.MeshStandardMaterial) => {
    mat.customProgramCacheKey = () => 'univ-wet-puddle-v1'
    mat.onBeforeCompile = (shader) => {
      shader.uniforms.uWetness = wetnessUniform
      shader.vertexShader = `varying vec3 vPuddleWPos;\n` + shader.vertexShader
      shader.vertexShader = shader.vertexShader.replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
        vPuddleWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`
      )
      shader.fragmentShader = `uniform float uWetness;\nvarying vec3 vPuddleWPos;\n` + shader.fragmentShader
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <map_fragment>',
        `#include <map_fragment>
        if (uWetness > 0.01) {
          float pd1 = sin(vPuddleWPos.x * 0.17 + vPuddleWPos.z * 0.11);
          float pd2 = sin(vPuddleWPos.x * 0.09 - vPuddleWPos.z * 0.21 + 1.7);
          float pd3 = cos(vPuddleWPos.x * 0.31 + vPuddleWPos.z * 0.29 + 0.6);
          float pdMask = smoothstep(0.08, 0.58, (pd1 * 0.45 + pd2 * 0.35 + pd3 * 0.20) * 0.5 + 0.5);
          diffuseColor.rgb *= mix(1.0, 0.70, pdMask * uWetness * 0.68);
        }`
      )
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
        if (uWetness > 0.01) {
          float pr1 = sin(vPuddleWPos.x * 0.17 + vPuddleWPos.z * 0.11);
          float pr2 = sin(vPuddleWPos.x * 0.09 - vPuddleWPos.z * 0.21 + 1.7);
          float pr3 = cos(vPuddleWPos.x * 0.31 + vPuddleWPos.z * 0.29 + 0.6);
          float prMask = smoothstep(0.08, 0.58, (pr1 * 0.45 + pr2 * 0.35 + pr3 * 0.20) * 0.5 + 0.5);
          roughnessFactor = mix(roughnessFactor, 0.36, prMask * uWetness * 0.60);
        }`
      )
    }
  }

  const roadMat = new THREE.MeshStandardMaterial({
    map: createRoadAlbedoTexture(),
    normalMap: cloneDualTexture(pbrLib.asphalt.normalMap, 2, 4),
    roughnessMap: cloneDualTexture(pbrLib.asphalt.roughnessMap, 2, 4),
    normalScale: new THREE.Vector2(0.55, 0.55),
    roughness: 0.80,
    metalness: 0.05,
    color: 0xffffff,
    polygonOffset: true,
    polygonOffsetFactor: -5,
    polygonOffsetUnits: -5
  })
  attachWetPuddleShader(roadMat)

  const bridgeRoadMat = roadMat.clone()
  bridgeRoadMat.polygonOffsetFactor = -7
  bridgeRoadMat.polygonOffsetUnits = -7
  attachWetPuddleShader(bridgeRoadMat)

  const crosswalkMat = new THREE.MeshStandardMaterial({
    map: createCrosswalkTexture(),
    transparent: true,
    depthWrite: false,
    roughness: 0.85,
    polygonOffset: true,
    polygonOffsetFactor: -8,
    polygonOffsetUnits: -8
  })

  const archStoneMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.stone.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(1.15, 1.15),
    color: 0xcdbfa9,
    roughness: 0.90,
    side: THREE.DoubleSide
  })

  // GPU wind-sway uniform on ornamental fountain grass (zero per-frame CPU matrix updates!)
  const grassWindUniform = { value: 0 }
  const grassBladeMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    roughness: 0.78,
    metalness: 0.0,
    side: THREE.DoubleSide
  })
  grassBladeMat.customProgramCacheKey = () => 'univ-grass-wind-v1'
  grassBladeMat.onBeforeCompile = (shader) => {
    shader.uniforms.uGrassTime = grassWindUniform
    shader.vertexShader = `uniform float uGrassTime;\n` + shader.vertexShader
    shader.vertexShader = shader.vertexShader.replace(
      '#include <begin_vertex>',
      `#include <begin_vertex>
      float swayW = clamp(position.y * 2.0, 0.0, 1.0);
      float instPhase = 0.0;
      #ifdef USE_INSTANCING
        instPhase = instanceMatrix[3].x * 0.19 + instanceMatrix[3].z * 0.27;
      #endif
      transformed.x += sin(uGrassTime * 1.6 + instPhase) * 0.045 * swayW;`
    )
  }

  // Cheap additive soft glow halo material shared by all 196 colonial lamp bulbs
  const lampHaloMat = new THREE.MeshBasicMaterial({
    map: createLampGlowTexture(),
    color: 0xffcc70,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide
  })

  // Chunked static mesh batcher (~420 individual static meshes -> ~45 culled merged draw calls!)
  const CHUNK_M = 500
  interface BatchBucket {
    mat: THREE.Material
    castShadow: boolean
    receiveShadow: boolean
    noPs1Snap: boolean
    geos: THREE.BufferGeometry[]
  }
  const batchBuckets = new Map<string, BatchBucket>()
  const normalizeGeo = (src: THREE.BufferGeometry): THREE.BufferGeometry => {
    const g = src.index ? src.toNonIndexed() : src.clone()
    if (!g.getAttribute('normal')) g.computeVertexNormals()
    if (!g.getAttribute('uv')) {
      const cnt = g.getAttribute('position').count
      g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(cnt * 2), 2))
    }
    for (const k of Object.keys(g.attributes)) {
      if (k !== 'position' && k !== 'normal' && k !== 'uv') g.deleteAttribute(k)
    }
    return g
  }
  const addStaticGeo = (
    chunkX: number,
    matKey: string,
    mat: THREE.Material,
    srcGeo: THREE.BufferGeometry,
    opts?: { matrix?: THREE.Matrix4; castShadow?: boolean; receiveShadow?: boolean; noPs1Snap?: boolean }
  ) => {
    const cast = Boolean(opts?.castShadow)
    const recv = opts?.receiveShadow !== false
    const noSnap = opts?.noPs1Snap !== false
    const ch = Math.floor(chunkX / CHUNK_M)
    const key = `${ch}|${matKey}|${cast ? 1 : 0}|${recv ? 1 : 0}|${noSnap ? 1 : 0}`
    let bucket = batchBuckets.get(key)
    if (!bucket) {
      bucket = { mat, castShadow: cast, receiveShadow: recv, noPs1Snap: noSnap, geos: [] }
      batchBuckets.set(key, bucket)
    }
    const g = normalizeGeo(srcGeo)
    if (opts?.matrix) g.applyMatrix4(opts.matrix)
    bucket.geos.push(g)
  }
  const flushStaticBatch = () => {
    for (const b of batchBuckets.values()) {
      if (b.geos.length === 0) continue
      const merged = mergeGeometries(b.geos, false)
      for (const g of b.geos) g.dispose()
      if (!merged) continue
      merged.computeBoundingBox()
      merged.computeBoundingSphere()
      const m = new THREE.Mesh(merged, b.mat)
      m.castShadow = b.castShadow
      m.receiveShadow = b.receiveShadow
      if (b.noPs1Snap) m.userData.noPs1Snap = true
      group.add(m)
    }
    batchBuckets.clear()
  }
  const tmpM = new THREE.Matrix4()
  const tmpPos = new THREE.Vector3()
  const tmpQuat = new THREE.Quaternion()
  const tmpEuler = new THREE.Euler()
  const unitScale = new THREE.Vector3(1, 1, 1)

  // ---------------- 1. Sunken Stone-Walled Río Querétaro (2.6 km) ----------------
  const riv = data.riverPts
  const wHalf = cs.waterHalfW
  const tHalf = cs.trenchTopHalfW
  const floorY = cs.trenchFloorY
  const waterY = cs.waterSurfaceY

  const bedMesh = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, -(wHalf + 0.4), wHalf + 0.4, floorY, floorY, sampleY, 4.0, 0, 1.4),
    riverBedMat
  )
  bedMesh.receiveShadow = true
  bedMesh.userData.noPs1Snap = true
  group.add(bedMesh)

  const northSlopeWall = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, -tHalf, -wHalf, 0.08, floorY, sampleY, 4.5, 0, 1.6),
    stoneWallMat
  )
  const southSlopeWall = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, wHalf, tHalf, floorY, 0.08, sampleY, 4.5, 0, 1.6),
    stoneWallMat
  )
  northSlopeWall.receiveShadow = true
  southSlopeWall.receiveShadow = true
  northSlopeWall.userData.noPs1Snap = true
  southSlopeWall.userData.noPs1Snap = true
  group.add(northSlopeWall, southSlopeWall)

  const northLip = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, -(tHalf + 0.45), -(tHalf - 0.14), 0.08, 0.08, sampleY, 4.0, 0, 0.4),
    stoneWallMat
  )
  const southLip = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, tHalf - 0.14, tHalf + 0.45, 0.08, 0.08, sampleY, 4.0, 0, 0.4),
    stoneWallMat
  )
  northLip.userData.noPs1Snap = true
  southLip.userData.noPs1Snap = true
  group.add(northLip, southLip)

  // West end culvert headwall cap (x ≈ -1536.5)
  const headwallMat = new THREE.MeshStandardMaterial({ color: 0x161a14, roughness: 0.96, side: THREE.DoubleSide })
  {
    const p0 = riv[0]
    const p1 = riv[1]
    const dx = p1[0] - p0[0], dz = p1[1] - p0[1]
    const L = Math.hypot(dx, dz) || 1
    const cx = p0[0] + (dx / L) * 1.4
    const cz = p0[1] + (dz / L) * 1.4
    const capGeo = new THREE.PlaneGeometry(tHalf * 2.15, Math.abs(floorY) + 0.6)
    tmpEuler.set(0, Math.atan2(dx, dz), 0)
    tmpQuat.setFromEuler(tmpEuler)
    tmpPos.set(cx, sampleY(cx, cz) + floorY * 0.5, cz)
    tmpM.compose(tmpPos, tmpQuat, unitScale)
    addStaticGeo(cx, 'headwall', headwallMat, capGeo, { matrix: tmpM, receiveShadow: false, noPs1Snap: false })
    capGeo.dispose()
  }

  // East end: Blvd. Bernardo Quintana arched stone culvert portal, wing-walls & retaining abutments (`x ≈ +910.9`)
  if (data.bqCulvert) {
    const bc = data.bqCulvert
    const gy = sampleY(bc.x, bc.z)
    const portalMat4 = new THREE.Matrix4()
    tmpEuler.set(0, Math.atan2(bc.dirX, bc.dirZ), 0)
    tmpQuat.setFromEuler(tmpEuler)
    tmpPos.set(bc.x, gy, bc.z)
    portalMat4.compose(tmpPos, tmpQuat, unitScale)

    const addPortalPart = (
      matKey: string,
      mat: THREE.Material,
      geo: THREE.BufferGeometry,
      lx: number, ly: number, lz: number,
      castShadow = false,
      rotY = 0
    ) => {
      const lm = new THREE.Matrix4().makeTranslation(lx, ly, lz)
      if (rotY !== 0) lm.multiply(new THREE.Matrix4().makeRotationY(rotY))
      tmpM.multiplyMatrices(portalMat4, lm)
      addStaticGeo(bc.x, matKey, mat, geo, { matrix: tmpM, castShadow, receiveShadow: true, noPs1Snap: false })
      geo.dispose()
    }

    const outerW = bc.width + 2.6
    const floorDepth = Math.abs(floorY)
    const archR = 2.20
    const archSpringY = -2.35
    // Arch crown sits at y = -0.15 m (2.15 m clearance above water -2.30 m, strictly below road grade 0.00 m!)
    // Keep archHole STRICTLY INSIDE portalShape on every edge so earcut always carves the open vault!
    const portalShape = new THREE.Shape()
    portalShape.moveTo(-outerW * 0.5, -floorDepth - 0.35)
    portalShape.lineTo(outerW * 0.5, -floorDepth - 0.35)
    portalShape.lineTo(outerW * 0.5, 0.92)
    portalShape.lineTo(-outerW * 0.5, 0.92)
    portalShape.closePath()
    const archHole = new THREE.Path()
    archHole.moveTo(-archR, -floorDepth + 0.02)
    archHole.lineTo(-archR, archSpringY)
    archHole.absarc(0, archSpringY, archR, Math.PI, 0, true)
    archHole.lineTo(archR, -floorDepth + 0.02)
    archHole.closePath()
    portalShape.holes.push(archHole)

    // Main masonry headwall & dark deep culvert tunnel chamber (strictly west of BQ lateral!)
    addPortalPart('archStone', archStoneMat, new THREE.ExtrudeGeometry(portalShape, { depth: 1.85, bevelEnabled: false, curveSegments: 16 }), 0, 0, -1.05, true)
    addPortalPart('ochre', ochreCapMat, new THREE.BoxGeometry(outerW + 0.35, 0.20, 2.05), 0, 1.02, -0.12, false)
    // 4 concrete/stone abutment pilasters framing the culvert arch
    for (const px of [-outerW * 0.46, -archR - 0.52, archR + 0.52, outerW * 0.46]) {
      addPortalPart('whiteCurb', whiteCurbMat, new THREE.BoxGeometry(0.62, floorDepth + 1.15, 0.55), px, -floorDepth * 0.5 + 0.45, -1.18, true)
      addPortalPart('ochre', ochreCapMat, new THREE.BoxGeometry(0.76, 0.16, 0.72), px, 1.10, -1.18, false)
    }
    // Wrought-iron guardrail crowning the culvert portal (never crossing BQ lateral!)
    addPortalPart('iron', ironMat, new THREE.BoxGeometry(outerW, 0.07, 0.07), 0, 1.68, -0.82)
    addPortalPart('iron', ironMat, new THREE.BoxGeometry(outerW, 0.04, 0.04), 0, 1.38, -0.82)
    for (let px = -outerW * 0.45; px <= outerW * 0.46; px += 1.15) {
      addPortalPart('iron', ironMat, new THREE.CylinderGeometry(0.032, 0.032, 0.62, 6), px, 1.38, -0.82)
    }
    // Dark arched inner cavern plug strictly inside the masonry arch curve (top = -0.13 m, recessed 1.63 m!)
    // Zero box protruding above the road lateral surface!
    const darkArchShape = new THREE.Shape()
    darkArchShape.moveTo(-archR - 0.02, -floorDepth + 0.01)
    darkArchShape.lineTo(-archR - 0.02, archSpringY)
    darkArchShape.absarc(0, archSpringY, archR + 0.02, Math.PI, 0, true)
    darkArchShape.lineTo(archR + 0.02, -floorDepth + 0.01)
    darkArchShape.closePath()
    addPortalPart('headwall', headwallMat, new THREE.ShapeGeometry(darkArchShape, 16), 0, 0, 0.58, false)
    // Dark interior arch barrel liner between front bars and rear plug for 3D depth (strictly below road grade!)
    const archBarrelGeo = new THREE.CylinderGeometry(archR - 0.01, archR - 0.01, 1.60, 16, 1, true, 0, Math.PI)
    archBarrelGeo.rotateZ(Math.PI / 2)
    archBarrelGeo.rotateY(Math.PI / 2)
    addPortalPart('headwall', headwallMat, archBarrelGeo, 0, archSpringY, -0.22, false)
    for (let gx = -archR + 0.36; gx <= archR - 0.36; gx += 0.58) {
      const archTopAtX = archSpringY + Math.sqrt(Math.max(0.04, archR * archR - gx * gx)) - 0.04
      const barBot = -floorDepth + 0.02
      const barH = Math.max(0.35, archTopAtX - barBot)
      addPortalPart('iron', ironMat, new THREE.CylinderGeometry(0.036, 0.036, barH, 5), gx, barBot + barH * 0.5, -0.62)
    }
    addPortalPart('iron', ironMat, new THREE.BoxGeometry(archR * 1.94, 0.08, 0.08), 0, -1.92, -0.62)
    // Flared masonry retaining wing-walls sloping cleanly west along both riverbanks
    for (const sgn of [-1, 1]) {
      const wx = sgn * (outerW * 0.5 - 0.35)
      addPortalPart('stoneWall', stoneWallMat, new THREE.BoxGeometry(0.55, floorDepth + 0.90, 4.6), wx + sgn * 0.45, -floorDepth * 0.5 + 0.32, -2.95, true, sgn * -0.22)
      addPortalPart('ochre', ochreCapMat, new THREE.BoxGeometry(0.68, 0.16, 4.7), wx + sgn * 0.45, 0.84, -2.95, false, sgn * -0.22)
    }
  }

  // Animated olive-green Río Querétaro water surface
  const waterMesh = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, -(wHalf + 0.85), wHalf + 0.85, waterY, waterY, sampleY, 16.0, 0, 1.0),
    waterMat
  )
  waterMesh.receiveShadow = true
  waterMesh.userData.noPs1Snap = true
  group.add(waterMesh)

  // Instanced waterline volcanic riprap boulders across full 2.6 km
  const rockGeo = new THREE.DodecahedronGeometry(0.42, 0)
  rockGeo.scale(1.25, 0.62, 0.95)
  const rivCum = polylineCumLen(riv)
  const totalRivLen = rivCum[rivCum.length - 1]
  const dummy = new THREE.Object3D()
  const rockTransforms: THREE.Matrix4[] = []
  let rockSeed = 5150
  const rRand = () => {
    rockSeed = (rockSeed * 1664525 + 1013904223) >>> 0
    return rockSeed / 4294967296
  }
  for (const side of [-1, 1]) {
    let d = 3.0
    while (d < totalRivLen - 4.0) {
      const s = samplePolylineAt(riv, rivCum, d)
      const nx = -s.tz * side, nz = s.tx * side
      const off = wHalf + 0.55 + rRand() * 0.85
      dummy.position.set(s.x + nx * off, sampleY(s.x, s.z) + waterY + 0.05 + rRand() * 0.25, s.z + nz * off)
      dummy.rotation.set(rRand() * 0.4, rRand() * Math.PI * 2, rRand() * 0.4)
      const sc = 0.72 + rRand() * 0.95
      dummy.scale.set(sc, sc * (0.7 + rRand() * 0.4), sc)
      dummy.updateMatrix()
      rockTransforms.push(dummy.matrix.clone())
      d += 3.6 + rRand() * 2.8
    }
  }
  const riprapInst = new THREE.InstancedMesh(rockGeo, riprapMat, rockTransforms.length)
  rockTransforms.forEach((m, i) => riprapInst.setMatrixAt(i, m))
  riprapInst.receiveShadow = true
  group.add(riprapInst)

  // ---------------- 2. Linear Park Lawns & Concrete Paver Andadores (batched) ----------------
  // Precompute extended cycleway/footway corridors across bridge gaps so parapets,
  // raised bridge sidewalks, and bollards NEVER block continuous bike/pedestrian routes.
  const extCycleways = data.cycleways.map((cy) => ({
    side: cy.side,
    hw: cy.width * 0.5,
    pts: extendPolylineEnds(cy.pts, 12.0)
  }))
  const extFootways = data.footways.map((fw) => ({
    hw: fw.width * 0.5,
    pts: extendPolylineEnds(fw.pts, 6.0)
  }))
  const isNearAnyCycleway = (x: number, z: number, extra = 0.0): boolean => {
    for (let i = 0; i < extCycleways.length; i++) {
      if (distToPolyline(x, z, extCycleways[i].pts) < extCycleways[i].hw + extra) return true
    }
    return false
  }
  const isNearAnyPlanter = (x: number, z: number, extra = 0.0): boolean => {
    for (let i = 0; i < data.planterCurbs.length; i++) {
      const pl = data.planterCurbs[i]
      if (distToPolyline(x, z, pl.pts) < pl.width * 0.5 + extra) return true
    }
    return false
  }
  const isNearAnyFootway = (x: number, z: number, extra = 0.0): boolean => {
    for (let i = 0; i < extFootways.length; i++) {
      if (distToPolyline(x, z, extFootways[i].pts) < extFootways[i].hw + extra) return true
    }
    return false
  }

  // Continuous riverbank lawn underlay (y = +0.048 m, below parkPolys +0.060 / footways +0.105 / roads +0.142)
  // eliminates every pixelated Esri z16 gap between the river trench parapet and northRoad/southRoad!
  {
    const rCum = polylineCumLen(data.riverPts)
    const rTotal = rCum[rCum.length - 1]
    const step = 4.0
    const nS = Math.max(2, Math.ceil(rTotal / step))
    const halfRoadLim = cs.roadHalfW + 0.15
    const bankInner = cs.trenchTopHalfW - 0.15
    for (const sgn of [-1, 1] as const) {
      const roadLine = sgn < 0 ? data.northRoad : data.southRoad
      const pos: number[] = []
      const uv: number[] = []
      const samples: { ix: number; iz: number; ox: number; oz: number; v: number; ok: boolean }[] = []
      for (let i = 0; i <= nS; i++) {
        const d = (i / nS) * rTotal
        const s = samplePolylineAt(data.riverPts, rCum, d)
        const nx = -s.tz * sgn
        const nz = s.tx * sgn
        const ix = s.x + nx * bankInner
        const iz = s.z + nz * bankInner
        if (pointInPoly2D(ix, iz, GLORIETA_ISLAND_SKIP_POLY)) {
          samples.push({ ix, iz, ox: ix, oz: iz, v: d / 7.0, ok: false })
          continue
        }
        let reach = bankInner
        for (let r = bankInner + 1.0; r <= 28.0; r += 1.0) {
          const px = s.x + nx * r
          const pz = s.z + nz * r
          if (distToPolyline(px, pz, roadLine) <= halfRoadLim) break
          if (distToPolyline(px, pz, data.northRoad) <= halfRoadLim || distToPolyline(px, pz, data.southRoad) <= halfRoadLim) break
          if (pointInPoly2D(px, pz, GLORIETA_ISLAND_SKIP_POLY)) break
          reach = r
        }
        const ox = s.x + nx * reach
        const oz = s.z + nz * reach
        samples.push({ ix, iz, ox, oz, v: d / 7.0, ok: reach > bankInner + 0.5 })
      }
      for (let i = 0; i < samples.length - 1; i++) {
        const a = samples[i]
        const b = samples[i + 1]
        if (!a.ok || !b.ok) continue
        const ay0 = sampleY(a.ix, a.iz) + 0.048
        const ay1 = sampleY(a.ox, a.oz) + 0.048
        const by0 = sampleY(b.ix, b.iz) + 0.048
        const by1 = sampleY(b.ox, b.oz) + 0.048
        const wa = Math.hypot(a.ox - a.ix, a.oz - a.iz) / 7.0
        const wb = Math.hypot(b.ox - b.ix, b.oz - b.iz) / 7.0
        if (sgn > 0) {
          pos.push(a.ix, ay0, a.iz, a.ox, ay1, a.oz, b.ox, by1, b.oz, a.ix, ay0, a.iz, b.ox, by1, b.oz, b.ix, by0, b.iz)
          uv.push(0, a.v, wa, a.v, wb, b.v, 0, a.v, wb, b.v, 0, b.v)
        } else {
          pos.push(a.ox, ay1, a.oz, a.ix, ay0, a.iz, b.ix, by0, b.iz, a.ox, ay1, a.oz, b.ix, by0, b.iz, b.ox, by1, b.oz)
          uv.push(wa, a.v, 0, a.v, 0, b.v, wa, a.v, 0, b.v, wa, b.v)
        }
      }
      if (pos.length > 0) {
        const bankGeo = new THREE.BufferGeometry()
        bankGeo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
        bankGeo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
        bankGeo.computeVertexNormals()
        addStaticGeo(0, 'lawn', parkLawnMat, bankGeo)
        bankGeo.dispose()
      }
    }
  }

  for (const pk of data.parkPolys) {
    const lawn = buildParkPolygonMesh(pk.pts, 0.06, sampleY, parkLawnMat, 7.0)
    if (lawn) {
      const cx = pk.pts.reduce((s, p) => s + p[0], 0) / pk.pts.length
      addStaticGeo(cx, 'lawn', parkLawnMat, lawn.geometry)
      lawn.geometry.dispose()
    }
  }
  for (const fw of data.footways) {
    // Skip riverside andadores inside the solid Glorieta oval plaza so nothing pokes through
    const midPt = fw.pts[Math.floor(fw.pts.length / 2)]
    if (fw.source === 'andador' && pointInPoly2D(midPt[0], midPt[1], GLORIETA_ISLAND_SKIP_POLY)) continue
    const hw = fw.width * 0.5
    const g = buildPolylineRibbonGeometry(fw.pts, -hw, hw, 0.105, 0.105, sampleY, 3.6, 0, fw.width / 3.6)
    addStaticGeo(midPt[0], 'paver', paverMat, g)
    g.dispose()
  }

  // ---------------- 2b. Glorieta Corregidora × Universidad Island Plaza & Medians ----------------
  {
    const glCx = MONUMENTO_IGNACIO_PEREZ_POS[0]
    // Solid structural oval plaza slab bridging over the river (matches real Querétaro!)
    const plazaTop = buildParkPolygonMesh(GLORIETA_ISLAND_POLY, 0.20, sampleY, paverMat, 3.4)
    if (plazaTop) {
      addStaticGeo(glCx, 'paver', paverMat, plazaTop.geometry)
      plazaTop.geometry.dispose()
    }
    const plazaSkirt = buildPolygonSkirtGeometry(GLORIETA_ISLAND_POLY, -3.20, 0.20, sampleY, 3.6)
    addStaticGeo(glCx, 'stoneWall', stoneWallMat, plazaSkirt)
    plazaSkirt.dispose()

    // Raised carved ochre/cantera perimeter curb around the oval island
    const closedIsland: Vec2[] = [...GLORIETA_ISLAND_POLY, GLORIETA_ISLAND_POLY[0]]
    const glCurbG = buildPolylineBoxGeometry(closedIsland, 0.24, 0.16, 0.30, sampleY, 4.0, 1.0)
    addStaticGeo(glCx, 'ochre', ochreCapMat, glCurbG)
    glCurbG.dispose()

    // Inner manicured oval lawn
    const glLawn = buildParkPolygonMesh(GLORIETA_LAWN_POLY, 0.238, sampleY, parkLawnMat, 6.2)
    if (glLawn) {
      addStaticGeo(glCx, 'lawn', parkLawnMat, glLawn.geometry)
      glLawn.geometry.dispose()
    }

    // Two dark stone-arched river culvert mouths on the west & east faces beneath the oval
    for (const [cx, cz, dirX, dirZ] of [
      [-928.5, -630.6, -0.96, 0.28],
      [-905.3, -636.9, 0.96, -0.28]
    ] as [number, number, number, number][]) {
      const m4 = new THREE.Matrix4()
      tmpEuler.set(0, Math.atan2(dirX, dirZ), 0)
      tmpQuat.setFromEuler(tmpEuler)
      tmpPos.set(cx, sampleY(cx, cz), cz)
      m4.compose(tmpPos, tmpQuat, unitScale)
      const mouthGeo = new THREE.BoxGeometry(5.6, 2.85, 0.85)
      tmpM.multiplyMatrices(m4, new THREE.Matrix4().makeTranslation(0, -1.65, 0.0))
      addStaticGeo(cx, 'headwall', headwallMat, mouthGeo, { matrix: tmpM, receiveShadow: false, noPs1Snap: false })
      mouthGeo.dispose()
    }

    // 6 symmetric stone-rimmed geometric flowerbeds flanking Monumento Ignacio Pérez
    for (let k = 0; k < 6; k++) {
      const ang = (k / 6) * Math.PI * 2 + Math.PI / 6
      const fx = MONUMENTO_IGNACIO_PEREZ_POS[0] + Math.cos(ang) * 6.0
      const fz = MONUMENTO_IGNACIO_PEREZ_POS[1] + Math.sin(ang) * 7.8
      if (!pointInPoly2D(fx, fz, GLORIETA_LAWN_POLY)) continue
      const fgy = sampleY(fx, fz) + 0.24
      tmpEuler.set(0, -0.22, 0)
      tmpQuat.setFromEuler(tmpEuler)
      tmpPos.set(fx, fgy + 0.09, fz)
      tmpM.compose(tmpPos, tmpQuat, unitScale)
      const bedBorder = new THREE.BoxGeometry(1.75, 0.18, 1.75)
      const bedSoil = new THREE.BoxGeometry(1.42, 0.12, 1.42)
      addStaticGeo(glCx, 'whiteCurb', whiteCurbMat, bedBorder, { matrix: tmpM })
      tmpPos.set(fx, fgy + 0.145, fz)
      tmpM.compose(tmpPos, tmpQuat, unitScale)
      addStaticGeo(glCx, 'soil', soilMat, bedSoil, { matrix: tmpM })
      bedBorder.dispose(); bedSoil.dispose()
    }

    // Surrounding 6 interior medians (east/west of Corregidora oval & between corregidora_e/link)
    for (const poly of GLORIETA_MEDIANS) {
      const mCx = poly.reduce((s, p) => s + p[0], 0) / poly.length
      const mLawn = buildParkPolygonMesh(poly, 0.075, sampleY, parkLawnMat, 6.0)
      if (mLawn) {
        addStaticGeo(mCx, 'lawn', parkLawnMat, mLawn.geometry)
        mLawn.geometry.dispose()
      }
      const closedM: Vec2[] = [...poly, poly[0]]
      const curbG = buildPolylineBoxGeometry(closedM, 0.14, 0.0, 0.185, sampleY, 4.0, 1.0)
      addStaticGeo(mCx, 'whiteCurb', whiteCurbMat, curbG)
      curbG.dispose()
    }
  }

  // ---------------- 2c. BQ Distributor Transition Medians & Curbs (0 walls on BQ!) ----------------
  for (const poly of BQ_TRANSITION_MEDIANS) {
    const mCx = poly.reduce((s, p) => s + p[0], 0) / poly.length
    const mLawn = buildParkPolygonMesh(poly, 0.072, sampleY, parkLawnMat, 6.5)
    if (mLawn) {
      addStaticGeo(mCx, 'lawn', parkLawnMat, mLawn.geometry)
      mLawn.geometry.dispose()
    }
    const closedM: Vec2[] = [...poly, poly[0]]
    const curbG = buildPolylineBoxGeometry(closedM, 0.14, 0.0, 0.18, sampleY, 4.5, 1.0)
    addStaticGeo(mCx, 'whiteCurb', whiteCurbMat, curbG)
    curbG.dispose()
  }

  // ---------------- 3. Stone Parapet (pretil), Ochre Coping & Wrought-Iron Railings (batched) ----------------
  const railPostGeo = new THREE.CylinderGeometry(0.028, 0.032, 0.68, 5)
  railPostGeo.translate(0, 0.34, 0)
  const balusterGeo = new THREE.CylinderGeometry(0.011, 0.011, 0.52, 4)
  balusterGeo.translate(0, 0.34, 0)
  const railPosts: THREE.Matrix4[] = []
  const balusters: THREE.Matrix4[] = []

  // Riverbank parapets: clip strictly out of ALL vehicular/pedestrian bridge decks so nothing juts onto crossings
  const isClearOfAllBridges = (x: number, z: number): boolean => {
    for (let i = 0; i < data.bridges.length; i++) {
      const br = data.bridges[i]
      if (distToPolyline(x, z, br.pts) < br.width * 0.5 + 0.15) return false
    }
    return true
  }

  for (const pr of data.parapets) {
    if (pr.pts.length < 2) continue
    // Skip river parapets buried inside the solid Glorieta oval plaza
    const pMid = pr.pts[Math.floor(pr.pts.length / 2)]
    if (pointInPoly2D(pMid[0], pMid[1], GLORIETA_ISLAND_SKIP_POLY)) continue
    const safeParRuns = clipPolylineByFn(
      pr.pts,
      (x, z) =>
        !pointInPoly2D(x, z, GLORIETA_ISLAND_SKIP_POLY) &&
        isClearOfAllBridges(x, z) &&
        !isNearAnyCycleway(x, z, 0.25),
      1.0
    )
    const cx = pMid[0]
    for (const seg of safeParRuns) {
      const wG = buildPolylineBoxGeometry(seg, 0.21, -0.35, 0.62, sampleY, 3.4, 1.8)
      const cG = buildPolylineBoxGeometry(seg, 0.25, 0.62, 0.76, sampleY, 4.0, 1.0)
      const tG = buildPolylineBoxGeometry(seg, 0.025, 1.38, 1.43, sampleY, 4.0, 1.0)
      const bG = buildPolylineBoxGeometry(seg, 0.022, 0.86, 0.90, sampleY, 4.0, 1.0)
      addStaticGeo(cx, 'stoneWall', stoneWallMat, wG)
      addStaticGeo(cx, 'ochre', ochreCapMat, cG)
      addStaticGeo(cx, 'iron', ironMat, tG, { receiveShadow: false, noPs1Snap: false })
      addStaticGeo(cx, 'iron', ironMat, bG, { receiveShadow: false, noPs1Snap: false })
      wG.dispose(); cG.dispose(); tG.dispose(); bG.dispose()

      const pcum = polylineCumLen(seg)
      const plen = pcum[pcum.length - 1]
      for (let d = 0.4; d <= plen - 0.2; d += 3.2) {
        const s = samplePolylineAt(seg, pcum, d)
        dummy.position.set(s.x, sampleY(s.x, s.z) + 0.76, s.z)
        dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix()
        railPosts.push(dummy.matrix.clone())
      }
      for (let d = 0.5; d < plen - 0.3; d += 0.62) {
        const s = samplePolylineAt(seg, pcum, d)
        dummy.position.set(s.x, sampleY(s.x, s.z) + 0.76, s.z)
        dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix()
        balusters.push(dummy.matrix.clone())
      }
    }
  }

  // ---------------- 4. Crisp HD PBR Asphalt Carriageways & Flush BQ End Tapers ----------------
  const rHalf = cs.roadHalfW
  for (const rPts of [data.northRoad, data.southRoad]) {
    // Subdivide final east stretch internally so the road slopes down smoothly from +0.142 to +0.026 with ZERO overhang!
    const taperedPts: Vec2[] = [...rPts]
    if (taperedPts.length >= 2) {
      const pPrev = taperedPts[taperedPts.length - 2]
      const pEnd = taperedPts[taperedPts.length - 1]
      const segL = Math.hypot(pEnd[0] - pPrev[0], pEnd[1] - pPrev[1])
      if (segL > 10.0) {
        taperedPts.pop()
        for (const back of [9.0, 6.0, 3.0]) {
          const f = 1 - back / segL
          taperedPts.push([pPrev[0] + (pEnd[0] - pPrev[0]) * f, pPrev[1] + (pEnd[1] - pPrev[1]) * f])
        }
        taperedPts.push(pEnd)
      }
    }
    const roadMesh = new THREE.Mesh(
      buildPolylineRibbonGeometry(
        taperedPts, -rHalf, rHalf, 0.142, 0.142, sampleY, 14.0, 0, 1,
        { lengthM: 9.0, endYOff: 0.026 }
      ),
      roadMat
    )
    roadMesh.receiveShadow = true
    roadMesh.userData.noPs1Snap = true
    group.add(roadMesh)
  }

  // ---------------- 5. 2024–2026 Green Segregated Ciclovía & Yellow Planter Curb (batched) ----------------
  for (const cy of data.cycleways) {
    const hw = cy.width * 0.5
    const cx = cy.pts[Math.floor(cy.pts.length / 2)][0]
    const g = buildPolylineRibbonGeometry(cy.pts, -hw, hw, 0.148, 0.148, sampleY, 12.0, 0, 1)
    addStaticGeo(cx, 'cycleway', cyclewayMat, g)
    g.dispose()

    const norms = polylineNormals(cy.pts)
    const parkSide = cy.side === 'north' ? 1 : -1
    const edgePts: Vec2[] = cy.pts.map(([x, z], i) => [
      x + norms[i][0] * parkSide * (hw + 0.11),
      z + norms[i][1] * parkSide * (hw + 0.11)
    ])
    const cg = buildPolylineBoxGeometry(edgePts, 0.11, 0.0, 0.21, sampleY, 5.0, 1.0)
    addStaticGeo(cx, 'whiteCurb', whiteCurbMat, cg)
    cg.dispose()
  }

  // Sample ornamental grass tufts procedurally directly from planterCurbs (0 bytes in JSON!)
  const grassEntries: { x: number; y: number; z: number; s: number; yaw: number }[] = []
  let gSeed = 202608
  const gRand = () => {
    gSeed = (gSeed * 1664525 + 1013904223) >>> 0
    return gSeed / 4294967296
  }
  for (const pl of data.planterCurbs) {
    const hw = pl.width * 0.5
    const cx = pl.pts[Math.floor(pl.pts.length / 2)][0]
    const pG = buildPolylineBoxGeometry(pl.pts, hw, 0.0, pl.height, sampleY, 4.5, 1.5)
    const sG = buildPolylineRibbonGeometry(pl.pts, -(hw - 0.11), hw - 0.11, pl.height + 0.015, pl.height + 0.015, sampleY, 4.0, 0, 1)
    addStaticGeo(cx, 'yellowPlanter', yellowPlanterMat, pG)
    addStaticGeo(cx, 'soil', soilMat, sG)
    pG.dispose(); sG.dispose()

    const pcum = polylineCumLen(pl.pts)
    const plen = pcum[pcum.length - 1]
    let d = 0.75
    while (d < plen - 0.65) {
      const s = samplePolylineAt(pl.pts, pcum, d)
      const jitter = (gRand() - 0.5) * 0.22
      grassEntries.push({
        x: s.x + jitter,
        y: sampleY(s.x, s.z) + cs.planterH,
        z: s.z - jitter * 0.7,
        s: 0.78 + gRand() * 0.44,
        yaw: gRand() * Math.PI * 2
      })
      d += 0.88 + gRand() * 0.28
    }
  }

  // Add ornamental grass tufts inside the 6 Glorieta flowerbeds
  for (let k = 0; k < 6; k++) {
    const ang = (k / 6) * Math.PI * 2 + Math.PI / 6
    const fx = MONUMENTO_IGNACIO_PEREZ_POS[0] + Math.cos(ang) * 6.0
    const fz = MONUMENTO_IGNACIO_PEREZ_POS[1] + Math.sin(ang) * 7.8
    if (!pointInPoly2D(fx, fz, GLORIETA_LAWN_POLY)) continue
    const fgy = sampleY(fx, fz) + 0.38
    for (const [ox, oz] of [[-0.36, -0.36], [0.36, -0.36], [-0.36, 0.36], [0.36, 0.36], [0, 0]] as [number, number][]) {
      grassEntries.push({ x: fx + ox, y: fgy, z: fz + oz, s: 0.72 + gRand() * 0.25, yaw: gRand() * Math.PI * 2 })
    }
  }

  const tuftGeo = createFountainGrassGeometry()
  const tuftInst = new THREE.InstancedMesh(tuftGeo, grassBladeMat, grassEntries.length)
  const tuftColor = new THREE.Color()
  const grassPalette = ['#9aa454', '#b4ac5e', '#7e9146', '#c2b46b', '#87984b']
  for (let i = 0; i < grassEntries.length; i++) {
    const g = grassEntries[i]
    dummy.position.set(g.x, g.y, g.z)
    dummy.rotation.set(0, g.yaw, 0)
    dummy.scale.setScalar(g.s)
    dummy.updateMatrix()
    tuftInst.setMatrixAt(i, dummy.matrix)
    tuftColor.set(grassPalette[i % grassPalette.length])
    tuftInst.setColorAt(i, tuftColor)
  }
  tuftInst.instanceMatrix.needsUpdate = true
  if (tuftInst.instanceColor) tuftInst.instanceColor.needsUpdate = true
  tuftInst.receiveShadow = true
  group.add(tuftInst)

  // ---------------- 6. Arched Masonry Bridges (15 veh + 4 ped, batched per chunk!) ----------------
  const sharedArchShape = new THREE.Shape()
  {
    const archSpan = 9.0
    const halfS = archSpan * 0.5 + 1.4
    sharedArchShape.moveTo(-halfS, 0.25)
    sharedArchShape.lineTo(halfS, 0.25)
    sharedArchShape.lineTo(halfS, -2.85)
    sharedArchShape.lineTo(archSpan * 0.5, -2.85)
    sharedArchShape.absarc(0, -2.65, archSpan * 0.5, 0, Math.PI, false)
    sharedArchShape.lineTo(-halfS, -2.85)
    sharedArchShape.closePath()
  }
  const sharedArchGeo = new THREE.ExtrudeGeometry(sharedArchShape, { depth: 0.62, bevelEnabled: false, curveSegments: 12 })
  sharedArchGeo.translate(0, 0, -0.31)
  const cwPlaneGeo = new THREE.PlaneGeometry(1, 2.4)

  for (const br of data.bridges) {
    const hw = br.width * 0.5
    const sw = br.sidewalkW
    const isVeh = br.kind === 'vehicular'
    const deckY = isVeh ? 0.158 : 0.24
    const brPts = br.pts
    const bcum = polylineCumLen(brPts)
    const blen = bcum[bcum.length - 1]
    if (blen < 1.0) continue
    const brMidX = brPts[Math.floor(brPts.length / 2)][0]

    // Bridge road/pedestrian deck connects seamlessly right up to northRoad / southRoad edges
    const deckGeo = buildPolylineRibbonGeometry(brPts, -hw, hw, deckY, deckY, sampleY, isVeh ? 12.0 : 3.4, 0, isVeh ? 1 : br.width / 3.4)
    addStaticGeo(brMidX, isVeh ? 'bridgeRoad' : 'paver', isVeh ? bridgeRoadMat : paverMat, deckGeo)
    deckGeo.dispose()

    // Programmatic clipping: bridge parapets, coping, handrails, posts AND raised bridge sidewalks
    // appear ONLY over the actual river trench span (distToRiver <= trenchTopHalfW + 0.95), and
    // NEVER cut across northRoad, southRoad, green cycleways, yellow planters, or park footways!
    const parapetClearDist = rHalf + 0.42
    const sidewalkClearDist = rHalf + 0.12
    const trenchSpanParapet = cs.trenchTopHalfW + 0.95
    const trenchSpanSidewalk = cs.trenchTopHalfW + 1.35
    const isOvalRingBridge = br.id === 'corregidora_w' || br.id === 'corregidora_e'
    const riverCrossD = closestDistOnPolylineToLine(brPts, data.riverPts)
    const riverMid = samplePolylineAt(brPts, bcum, riverCrossD)

    const isSafeBridgeRail = (x: number, z: number): boolean => {
      if (isOvalRingBridge && pointInPoly2D(x, z, GLORIETA_ISLAND_SKIP_POLY)) return false
      if (distToPolyline(x, z, data.northRoad) < parapetClearDist) return false
      if (distToPolyline(x, z, data.southRoad) < parapetClearDist) return false
      if (isNearAnyCycleway(x, z, 0.45)) return false
      if (isNearAnyPlanter(x, z, 0.30)) return false
      if (isNearAnyFootway(x, z, 0.35)) return false
      return distToPolyline(x, z, data.riverPts) <= trenchSpanParapet
    }

    const isSafeBridgeSidewalk = (x: number, z: number): boolean => {
      if (isOvalRingBridge && pointInPoly2D(x, z, GLORIETA_ISLAND_SKIP_POLY)) return false
      if (distToPolyline(x, z, data.northRoad) < sidewalkClearDist) return false
      if (distToPolyline(x, z, data.southRoad) < sidewalkClearDist) return false
      if (isNearAnyCycleway(x, z, 0.25)) return false
      if (isNearAnyPlanter(x, z, 0.15)) return false
      if (isNearAnyFootway(x, z, 0.15)) return false
      return distToPolyline(x, z, data.riverPts) <= trenchSpanSidewalk
    }

    const norms = polylineNormals(brPts)
    for (const sgn of [-1, 1]) {
      if (sw > 0.1) {
        const swPts: Vec2[] = brPts.map(([x, z], i) => [x + norms[i][0] * sgn * (hw + sw * 0.5), z + norms[i][1] * sgn * (hw + sw * 0.5)])
        const safeSwRuns = clipPolylineByFn(swPts, isSafeBridgeSidewalk, 0.8)
        for (const seg of safeSwRuns) {
          const swG = buildPolylineBoxGeometry(seg, sw * 0.5, -0.55, deckY + 0.14, sampleY, 3.6, 1.8)
          addStaticGeo(brMidX, 'paver', paverMat, swG)
          swG.dispose()
        }
      }

      const sideOff = hw + Math.max(0, sw - 0.16)
      const sidePts: Vec2[] = brPts.map(([x, z], i) => [x + norms[i][0] * sgn * sideOff, z + norms[i][1] * sgn * sideOff])
      const safeRailRuns = clipPolylineByFn(sidePts, isSafeBridgeRail, 0.9)
      for (const seg of safeRailRuns) {
        const bpG = buildPolylineBoxGeometry(seg, 0.17, -0.45, deckY + 0.50, sampleY, 3.5, 1.6)
        const bcG = buildPolylineBoxGeometry(seg, 0.21, deckY + 0.50, deckY + 0.62, sampleY, 3.8, 1.0)
        const brG = buildPolylineBoxGeometry(seg, 0.026, deckY + 1.16, deckY + 1.22, sampleY, 3.8, 1.0)
        addStaticGeo(brMidX, 'stoneWall', stoneWallMat, bpG, { noPs1Snap: false })
        addStaticGeo(brMidX, 'ochre', ochreCapMat, bcG, { noPs1Snap: false })
        addStaticGeo(brMidX, 'iron', ironMat, brG, { receiveShadow: false, noPs1Snap: false })
        bpG.dispose(); bcG.dispose(); brG.dispose()

        const sCum = polylineCumLen(seg)
        const sLen = sCum[sCum.length - 1]
        for (let d = 0.6; d < sLen - 0.4; d += 2.6) {
          const s = samplePolylineAt(seg, sCum, d)
          dummy.position.set(s.x, sampleY(s.x, s.z) + deckY + 0.62, s.z)
          dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 0.85, 1); dummy.updateMatrix()
          railPosts.push(dummy.matrix.clone())
        }
      }

      // Place side masonry arch centered on the ACTUAL river crossing (skip if any corner hits a road, cycleway, or glorieta oval)
      const archCx = riverMid.x + (-riverMid.tz * sgn) * sideOff
      const archCz = riverMid.z + (riverMid.tx * sgn) * sideOff
      const archTx = riverMid.tx
      const archTz = riverMid.tz
      const archNx = -riverMid.tz
      const archNz = riverMid.tx
      const archSafe = (() => {
        if (isOvalRingBridge && pointInPoly2D(archCx, archCz, GLORIETA_ISLAND_SKIP_POLY)) return false
        for (const u of [-5.9, 0, 5.9]) {
          for (const v of [-0.31, 0.31]) {
            const px = archCx + archTx * u + archNx * v
            const pz = archCz + archTz * u + archNz * v
            if (distToPolyline(px, pz, data.northRoad) < rHalf + 0.15) return false
            if (distToPolyline(px, pz, data.southRoad) < rHalf + 0.15) return false
            if (isNearAnyCycleway(px, pz, 0.20)) return false
          }
        }
        return true
      })()
      if (archSafe) {
        tmpEuler.set(0, Math.atan2(-riverMid.tz, riverMid.tx), 0)
        tmpQuat.setFromEuler(tmpEuler)
        tmpPos.set(archCx, sampleY(riverMid.x, riverMid.z) + 0.05, archCz)
        tmpM.compose(tmpPos, tmpQuat, unitScale)
        addStaticGeo(brMidX, 'archStone', archStoneMat, sharedArchGeo, { matrix: tmpM, noPs1Snap: false })
      }
    }

    // Place crosswalks squarely across bridge lanes using exact orthonormal basis (no Euler tilt!)
    // anchored directly on the north and south cycleway/footway crossing lines outside northRoad/southRoad!
    if (isVeh && blen > 10.0) {
      const cwXVec = new THREE.Vector3()
      const cwYVec = new THREE.Vector3()
      const cwZVec = new THREE.Vector3(0, 1, 0)
      const cwScale = new THREE.Vector3(br.width - 0.5, 1, 1)
      const placedDs: number[] = []
      const nSample = Math.max(24, Math.ceil(blen / 0.5))

      for (const side of ['north', 'south'] as const) {
        let bestD = -1
        let bestDist = Infinity
        for (let k = 0; k <= nSample; k++) {
          const d = (k / nSample) * blen
          const sp = samplePolylineAt(brPts, bcum, d)
          if (distToPolyline(sp.x, sp.z, data.northRoad) < rHalf + 1.45) continue
          if (distToPolyline(sp.x, sp.z, data.southRoad) < rHalf + 1.45) continue
          if (distToPolyline(sp.x, sp.z, data.riverPts) < cs.trenchTopHalfW + 0.9) continue
          for (const cy of extCycleways) {
            if (cy.side !== side) continue
            const cd = distToPolyline(sp.x, sp.z, cy.pts)
            if (cd < bestDist) {
              bestDist = cd
              bestD = d
            }
          }
        }
        if (bestD >= 0 && bestDist < 2.8 && placedDs.every((pd) => Math.abs(pd - bestD) > 4.0)) {
          placedDs.push(bestD)
        }
      }

      // Fallback to safe bridge ends if no cycleway crossing was found on a side
      if (placedDs.length === 0) {
        const safeDeckRuns = clipPolylineOutsideRoads(brPts, data.northRoad, data.southRoad, rHalf + 1.9, 4.0)
        for (const srun of safeDeckRuns) {
          const scCum = polylineCumLen(srun)
          const scLen = scCum[scCum.length - 1]
          const endTargets = scLen > 12.0 ? [1.8, scLen - 1.8] : [scLen * 0.5]
          for (const endD of endTargets) {
            const s = samplePolylineAt(srun, scCum, endD)
            cwXVec.set(-s.tz, 0, s.tx)
            cwYVec.set(s.tx, 0, s.tz)
            tmpM.makeBasis(cwXVec, cwYVec, cwZVec)
            tmpM.scale(cwScale)
            tmpM.setPosition(s.x, sampleY(s.x, s.z) + deckY + 0.022, s.z)
            addStaticGeo(brMidX, 'crosswalk', crosswalkMat, cwPlaneGeo, { matrix: tmpM })
          }
        }
      } else {
        for (const cd of placedDs) {
          const s = samplePolylineAt(brPts, bcum, cd)
          cwXVec.set(-s.tz, 0, s.tx)
          cwYVec.set(s.tx, 0, s.tz)
          tmpM.makeBasis(cwXVec, cwYVec, cwZVec)
          tmpM.scale(cwScale)
          tmpM.setPosition(s.x, sampleY(s.x, s.z) + deckY + 0.022, s.z)
          addStaticGeo(brMidX, 'crosswalk', crosswalkMat, cwPlaneGeo, { matrix: tmpM })
        }
      }
    }
  }
  sharedArchGeo.dispose()
  cwPlaneGeo.dispose()
  flushStaticBatch()

  const postInst = new THREE.InstancedMesh(railPostGeo, ironMat, railPosts.length)
  railPosts.forEach((m, i) => postInst.setMatrixAt(i, m))
  const balInst = new THREE.InstancedMesh(balusterGeo, ironMat, balusters.length)
  balusters.forEach((m, i) => balInst.setMatrixAt(i, m))
  group.add(postInst, balInst)

  // ---------------- 7. Circular Stone Tree Planter Rings ----------------
  const ringGeo = new THREE.TorusGeometry(0.95, 0.14, 6, 10)
  ringGeo.rotateX(Math.PI / 2)
  const mulchGeo = new THREE.CircleGeometry(0.92, 10)
  mulchGeo.rotateX(-Math.PI / 2)
  const ringInst = new THREE.InstancedMesh(ringGeo, whiteCurbMat, data.trees.length)
  const mulchInst = new THREE.InstancedMesh(mulchGeo, soilMat, data.trees.length)
  data.trees.forEach((t, i) => {
    const gy = sampleY(t.x, t.z) + 0.11
    dummy.position.set(t.x, gy + 0.08, t.z)
    dummy.rotation.set(0, 0, 0)
    const rs = t.species === 'willow' ? 0.92 : 1.05
    dummy.scale.set(rs, 1, rs)
    dummy.updateMatrix()
    ringInst.setMatrixAt(i, dummy.matrix)
    dummy.position.set(t.x, gy + 0.02, t.z)
    dummy.updateMatrix()
    mulchInst.setMatrixAt(i, dummy.matrix)
  })
  ringInst.receiveShadow = true
  mulchInst.receiveShadow = true
  group.add(ringInst, mulchInst)

  // ---------------- 8. Soft Additive Glow Halos on ALL 98 Twin-Arm Lamps (1 draw call!) ----------------
  const haloGeo = new THREE.PlaneGeometry(2.6, 2.6)
  const haloMatrices: THREE.Matrix4[] = []
  for (const l of data.lamps) {
    const onIsland = pointInPoly2D(l.x, l.z, GLORIETA_ISLAND_POLY)
    const gy = sampleY(l.x, l.z) + (onIsland ? 5.26 : 5.10)
    const cx = Math.cos(l.yaw)
    const sz = Math.sin(l.yaw)
    // Lamp arms sit along local ±X
    for (const sgn of [-1.02, 1.02]) {
      const bx = l.x + cx * sgn
      const bz = l.z - sz * sgn
      dummy.position.set(bx, gy, bz)
      dummy.rotation.set(0, l.yaw, 0)
      dummy.scale.set(1, 1, 1)
      dummy.updateMatrix()
      haloMatrices.push(dummy.matrix.clone())
      // Crossed vertical quad so glow reads bright from every azimuth!
      dummy.rotation.set(0, l.yaw + Math.PI * 0.5, 0)
      dummy.updateMatrix()
      haloMatrices.push(dummy.matrix.clone())
    }
  }
  const haloInst = new THREE.InstancedMesh(haloGeo, lampHaloMat, haloMatrices.length)
  haloMatrices.forEach((m, i) => haloInst.setMatrixAt(i, m))
  haloInst.frustumCulled = false
  haloInst.userData.noPs1Snap = true
  group.add(haloInst)

  // ---------------- 9. Fixed 3-PointLight Pool (relocates toward nearest key landmarks!) ----------------
  const keyCoords: [number, number][] = [
    [-1482, -455], // Ezequiel Montes park
    [-1408, -514], // Melchor Ocampo bridge
    [-997, -588],  // Benito Juárez Norte
    [-914, -634],  // Corregidora oval roundabout
    [-464, -621],  // Puente de los Enamorados hero landmark
    [-191, -796],  // Gutiérrez Nájera
    [98, -905],    // Damián Carmona
    [427, -865],   // Mariano Arista
    [906, -826]    // Blvd. Bernardo Quintana culvert portal
  ]
  const keyAnchorYs = keyCoords.map(([lx, lz]) => sampleY(lx, lz) + 5.2)
  const lampLights: THREE.PointLight[] = []
  const defaultIdx = [0, 4, 8]
  for (const idx of defaultIdx) {
    const pt = new THREE.PointLight(0xffbe66, 0, 42, 1.6)
    pt.position.set(keyCoords[idx][0], keyAnchorYs[idx], keyCoords[idx][1])
    group.add(pt)
    lampLights.push(pt)
  }
  let lastLightFocusX = Infinity
  let lastLightFocusZ = Infinity
  const relocateLights = (fx: number, fz: number) => {
    if (Math.hypot(fx - lastLightFocusX, fz - lastLightFocusZ) < 12) return
    lastLightFocusX = fx
    lastLightFocusZ = fz
    let i0 = -1, i1 = -1, i2 = -1
    let d0 = Infinity, d1 = Infinity, d2 = Infinity
    for (let i = 0; i < keyCoords.length; i++) {
      const dx = keyCoords[i][0] - fx
      const dz = keyCoords[i][1] - fz
      const d = dx * dx + dz * dz
      if (d < d0) { d2 = d1; i2 = i1; d1 = d0; i1 = i0; d0 = d; i0 = i }
      else if (d < d1) { d2 = d1; i2 = i1; d1 = d; i1 = i }
      else if (d < d2) { d2 = d; i2 = i }
    }
    const chosen = [i0, i1, i2]
    for (let p = 0; p < lampLights.length; p++) {
      const ci = chosen[p]
      if (ci >= 0) lampLights[p].position.set(keyCoords[ci][0], keyAnchorYs[ci], keyCoords[ci][1])
    }
  }

  // ---------------- 10. Instanced GLB Prototypes + Puente de los Enamorados Hero ----------------
  const lampEmissiveMats: THREE.MeshStandardMaterial[] = []
  let lastMood: TimeOfDay | null = null

  const roadDryCol = new THREE.Color('#ffffff')
  const roadWetCol = new THREE.Color('#5a626e')
  const cycleDryCol = new THREE.Color('#ffffff')
  const cycleWetCol = new THREE.Color('#7a9e82')
  const paverDryCol = new THREE.Color('#dad1c2')
  const paverWetCol = new THREE.Color('#8f887c')
  const lawnDryCol = new THREE.Color('#dce2cc')
  const lawnWetCol = new THREE.Color('#97ab84')

  const setWetness = (rawW: number) => {
    const w = Math.max(0, Math.min(1, rawW))
    wetnessUniform.value = w

    // Dark wet charcoal asphalt + stronger aggregate normal relief breaks up glare into silky grain
    roadMat.color.copy(roadDryCol).lerp(roadWetCol, w)
    roadMat.roughness = 0.82 + (0.60 - 0.82) * w
    roadMat.metalness = 0.05 + (0.04 - 0.05) * w
    roadMat.envMapIntensity = 0.65 + (0.86 - 0.65) * w
    const nScale = 0.55 + (0.98 - 0.55) * w
    roadMat.normalScale.set(nScale, nScale)

    bridgeRoadMat.color.copy(roadMat.color)
    bridgeRoadMat.roughness = roadMat.roughness
    bridgeRoadMat.metalness = roadMat.metalness
    bridgeRoadMat.envMapIntensity = roadMat.envMapIntensity
    bridgeRoadMat.normalScale.set(nScale, nScale)

    cyclewayMat.color.copy(cycleDryCol).lerp(cycleWetCol, w)
    cyclewayMat.roughness = 0.82 + (0.52 - 0.82) * w
    cyclewayMat.metalness = 0.03 + (0.05 - 0.03) * w
    cyclewayMat.envMapIntensity = 0.60 + (1.05 - 0.60) * w

    paverMat.color.copy(paverDryCol).lerp(paverWetCol, w)
    paverMat.roughness = 0.86 + (0.56 - 0.86) * w
    paverMat.metalness = 0.02 + (0.04 - 0.02) * w
    paverMat.envMapIntensity = 0.55 + (1.02 - 0.55) * w

    parkLawnMat.color.copy(lawnDryCol).lerp(lawnWetCol, w)
    parkLawnMat.roughness = 0.94 + (0.68 - 0.94) * w
  }
  const setSurfaceMode = (mode: SurfaceMode) => {
    setWetness(mode === 'damp' ? 0.55 : 0.0)
  }
  setWetness(0)

  const applyMood = (timeOfDay: TimeOfDay) => {
    if (timeOfDay === 'day') {
      waterMat.color.set('#2f4727')
      waterMat.envMapIntensity = 0.52
      lampHaloMat.opacity = 0.0
      for (const m of lampEmissiveMats) m.emissiveIntensity = 0.08
      for (const p of lampLights) p.intensity = 0
    } else if (timeOfDay === 'golden') {
      waterMat.color.set('#395232')
      waterMat.envMapIntensity = 0.92
      lampHaloMat.opacity = 0.28
      for (const m of lampEmissiveMats) m.emissiveIntensity = 1.05
      for (const p of lampLights) p.intensity = 5.5
    } else if (timeOfDay === 'sunset') {
      waterMat.color.set('#303627')
      waterMat.envMapIntensity = 0.72
      lampHaloMat.opacity = 0.48
      for (const m of lampEmissiveMats) m.emissiveIntensity = 1.65
      for (const p of lampLights) p.intensity = 10.0
    } else {
      waterMat.color.set('#182419')
      waterMat.envMapIntensity = 0.85
      lampHaloMat.opacity = 0.82
      for (const m of lampEmissiveMats) m.emissiveIntensity = 2.95
      for (const p of lampLights) p.intensity = 18.0
    }
  }

  const ready = (async () => {
    const tryLoad = async (url: string) => {
      try {
        return await loadPbrGlb(url, { cloneMaterials: false, applySnap: true })
      } catch (err) {
        console.warn(`[universidadSlice] optional GLB failed (${url}):`, err)
        return null
      }
    }

    const [willowG, laurelG, jacG, lampG, benchG, bollardG, enamG, monIgnacioG] = await Promise.all([
      tryLoad('./models/univ_tree_willow.glb'),
      tryLoad('./models/univ_tree_laurel.glb'),
      tryLoad('./models/univ_tree_jacaranda.glb'),
      tryLoad('./models/univ_lamp.glb'),
      tryLoad('./models/univ_bench.glb'),
      tryLoad('./models/univ_bollard.glb'),
      tryLoad('./models/univ_puente_enamorados.glb'),
      tryLoad('./models/monumento_ignacio_perez.glb')
    ])

    const willowM: THREE.Matrix4[] = []
    const laurelM: THREE.Matrix4[] = []
    const jacM: THREE.Matrix4[] = []
    for (const t of data.trees) {
      dummy.position.set(t.x, sampleY(t.x, t.z) + 0.08, t.z)
      dummy.rotation.set(0, t.yaw, 0)
      dummy.scale.setScalar(t.scale)
      dummy.updateMatrix()
      if (t.species === 'willow') willowM.push(dummy.matrix.clone())
      else if (t.species === 'jacaranda') jacM.push(dummy.matrix.clone())
      else laurelM.push(dummy.matrix.clone())
    }

    if (willowG) buildInstancedFromGlb(willowG.scene, willowM, group)
    if (laurelG) buildInstancedFromGlb(laurelG.scene, laurelM, group)
    if (jacG) {
      buildInstancedFromGlb(jacG.scene, jacM, group)
    } else if (laurelG && jacM.length > 0) {
      const cloned = laurelG.scene.clone(true)
      cloned.traverse((obj) => {
        const m = (obj as THREE.Mesh).material
        if (m instanceof THREE.MeshStandardMaterial && /(leaf|foliage|laurel)/i.test(m.name)) {
          const tinted = m.clone()
          tinted.color = new THREE.Color('#9a7ae6')
          ;(obj as THREE.Mesh).material = tinted
        }
      })
      buildInstancedFromGlb(cloned, jacM, group)
    }

    if (lampG) {
      for (const mat of lampG.findMaterials((name) => /emissive|glass|bulb|glow/i.test(name))) {
        mat.emissive = new THREE.Color('#ffbe55')
        mat.emissiveIntensity = 0.15
        lampEmissiveMats.push(mat)
      }
      const lampMats = data.lamps.map((l) => {
        const onIsland = pointInPoly2D(l.x, l.z, GLORIETA_ISLAND_POLY)
        dummy.position.set(l.x, sampleY(l.x, l.z) + (onIsland ? 0.24 : 0.08), l.z)
        dummy.rotation.set(0, l.yaw, 0)
        dummy.scale.setScalar(1.0)
        dummy.updateMatrix()
        return dummy.matrix.clone()
      })
      buildInstancedFromGlb(lampG.scene, lampMats, group)
    }

    if (benchG) {
      const benchMats = data.benches.map((b) => {
        dummy.position.set(b.x, sampleY(b.x, b.z) + 0.09, b.z)
        dummy.rotation.set(0, b.yaw, 0)
        dummy.scale.setScalar(1.0)
        dummy.updateMatrix()
        return dummy.matrix.clone()
      })
      buildInstancedFromGlb(benchG.scene, benchMats, group)
    }

    if (bollardG) {
      const safeBollards = data.bollards.filter((bl) => {
        if (isNearAnyCycleway(bl.x, bl.z, 0.55)) return false
        if (isNearAnyFootway(bl.x, bl.z, 0.35)) return false
        if (distToPolyline(bl.x, bl.z, data.northRoad) < rHalf + 0.35) return false
        if (distToPolyline(bl.x, bl.z, data.southRoad) < rHalf + 0.35) return false
        for (const br of data.bridges) {
          if (br.kind === 'vehicular' && distToPolyline(bl.x, bl.z, br.pts) < br.width * 0.5 + 0.25) return false
        }
        return true
      })
      const bollMats = safeBollards.map((bl) => {
        dummy.position.set(bl.x, sampleY(bl.x, bl.z) + 0.08, bl.z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.setScalar(1.0)
        dummy.updateMatrix()
        return dummy.matrix.clone()
      })
      buildInstancedFromGlb(bollardG.scene, bollMats, group)
    }

    // Hero Landmark: Puente de los Enamorados (span along local Z: [-7.80, +7.80], deckY=0.000)
    if (enamG && data.enamoradosAnchor) {
      const ea = data.enamoradosAnchor
      for (const mat of enamG.findMaterials((name) => /emissive|glass|bulb|glow/i.test(name))) {
        mat.emissive = new THREE.Color('#ffbe55')
        mat.emissiveIntensity = 0.2
        lampEmissiveMats.push(mat)
      }
      const bridgeGroup = new THREE.Group()
      bridgeGroup.position.set(ea.x, sampleY(ea.x, ea.z) + 0.13, ea.z)
      bridgeGroup.rotation.y = ea.yaw
      bridgeGroup.add(enamG.scene)

      // Connect bank paver aprons seamlessly from bridge approaches (±7.6 m) onto the riverside andadores
      const apronGeo = new THREE.BoxGeometry(3.4, 0.20, 5.4)
      for (const sgn of [-1, 1]) {
        const apron = new THREE.Mesh(apronGeo, paverMat)
        apron.position.set(0, -0.09, sgn * 10.3)
        apron.receiveShadow = true
        apron.userData.noPs1Snap = true
        bridgeGroup.add(apron)
      }
      group.add(bridgeGroup)
    }

    // Hero Landmark: Monumento a Ignacio Pérez ("El jinete del destino") in Glorieta Corregidora × Universidad
    if (monIgnacioG) {
      const [mx, mz] = MONUMENTO_IGNACIO_PEREZ_POS
      const monGroup = new THREE.Group()
      monGroup.name = 'MonumentoIgnacioPerez'
      monGroup.position.set(mx, sampleY(mx, mz) + 0.23, mz)
      monGroup.rotation.y = MONUMENTO_IGNACIO_PEREZ_YAW
      monIgnacioG.scene.traverse((obj) => {
        const m = obj as THREE.Mesh
        if (!m.isMesh) return
        m.castShadow = m.name !== 'MonFountainWater'
        m.receiveShadow = true
      })
      monGroup.add(monIgnacioG.scene)
      group.add(monGroup)
    }

    if (lastMood) applyMood(lastMood)
  })()

  // ---------------- 11. Animated update(timeSec, timeOfDay, focusX?, focusZ?) ----------------
  const update = (timeSec: number, timeOfDay: TimeOfDay, focusX?: number, focusZ?: number) => {
    waterNormalA.offset.set(timeSec * 0.025, -timeSec * 0.055)
    grassWindUniform.value = timeSec
    if (timeOfDay !== lastMood) {
      lastMood = timeOfDay
      applyMood(timeOfDay)
    }
    if (focusX !== undefined && focusZ !== undefined) {
      relocateLights(focusX, focusZ)
    }
  }

  return { group, ready, update, setSurfaceMode, setWetness }
}
