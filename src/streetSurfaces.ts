import * as THREE from 'three'
import type { CityData, CityPark, CityRoad, SurfaceMode, Vec2 } from './types'
import { bqLoc, shouldSkipParkForBQ, shouldSkipRoadForBQ } from './arcosCrossing'
import {
  getPs1AdoquinTexture,
  getPs1AsphaltTexture,
  getPs1SidewalkTexture
} from './ps1Textures'
import type { StreetMaterialLibrary, StreetPbrTextureSet } from './pbrTextures'
import type { UniversidadSliceData } from './universidadSlice'
import type { BqCalesaData } from './bqCalesaZone'

// ---------------------------------------------------------------------------
// Single source of truth: elevations, curb geometry & road width contracts
// ---------------------------------------------------------------------------

/** Vehicular carriageway top surface offset above `sampleY(x, z)` (terrain mesh sits at `-0.22 m` outside BQ). */
export const ROAD_SURFACE_Y_OFFSET = 0.02

/** Physical vertical curb height (m) between vehicular carriageway and raised sidewalk. */
export const CURB_HEIGHT = 0.16

/** Raised sidewalk top surface offset above `sampleY(x, z)`. */
export const SIDEWALK_TOP_Y_OFFSET = ROAD_SURFACE_Y_OFFSET + CURB_HEIGHT // 0.18 m

/** Pedestrian-only walkway (`k === 'D'`) top surface offset above `sampleY(x, z)`. */
export const ANDADOR_TOP_Y_OFFSET = 0.18

/** Horizontal width of the bright beveled curb cap strip flanking the vertical curb face. */
export const CURB_CAP_WIDTH = 0.22

/** Spatial chunk dimension (m) for frustum culling and draw-call batching. */
const CHUNK_SIZE = 400

/** Dominant Centro Histórico street azimuth (-20 deg, matching colonial grid & Alameda). */
const CENTRO_GRID_ANGLE = -0.34906585 // -20 deg
const GRID_COS = Math.cos(CENTRO_GRID_ANGLE)
const GRID_SIN = Math.sin(CENTRO_GRID_ANGLE)

/** Alameda Hidalgo rotated frame (mirrors ALAMEDA_FRAME in city.ts). */
const ALAMEDA_FRAME = {
  cx: -298.0,
  cz: 560.0,
  angle: -0.362,
  halfW: 146.0,
  halfD: 150.0
}

/** Santa Rosa de Viterbo local frame (mirrors buildHistoricLandmarks in city.ts). */
const SR_ORIGIN_X = -1207.225
const SR_ORIGIN_Z = 547.95
const SR_ROT_Y = 0.327739
const SR_COS = Math.cos(SR_ROT_Y)
const SR_SIN = Math.sin(SR_ROT_Y)

/**
 * Exact Centro Histórico polygon from `refs/streets/street_audit.json` (1.809 km²):
 * union of `urbanlab_centro_oriente` + `urbanlab_centro_poniente` (incl. `urbanlab_zenea`),
 * bounded by Av. Universidad (N), Damián Carmona (E), Av. Zaragoza (S), Ezequiel Montes (W).
 */
export const CENTRO_HISTORICO_POLY: Vec2[] = [
  [-837.9, -630.8], [-904.0, -674.7], [-918.2, -673.4], [-941.4, -619.3],
  [-1003.5, -579.4], [-1100.0, -589.0], [-1242.9, -573.7], [-1413.3, -518.6],
  [-1503.6, -503.5], [-1513.5, -493.5], [-1473.4, -178.1], [-1208.6, 698.7],
  [-1045.3, 664.2], [-978.1, 624.4], [-879.0, 607.1], [-754.5, 544.9],
  [-574.8, 481.7], [-503.8, 473.3], [-232.2, 376.1], [-88.2, 323.1],
  [32.0, 266.1], [170.7, 225.8], [219.0, 204.1], [271.5, 166.0],
  [281.0, 147.4], [271.6, 79.5], [82.9, -459.0], [78.1, -623.3],
  [102.8, -710.4], [103.0, -766.2], [124.9, -883.5], [119.2, -896.4],
  [13.1, -875.4], [-59.6, -844.3], [-171.4, -814.5], [-201.6, -794.1],
  [-214.6, -768.2], [-271.3, -749.0], [-329.3, -704.1], [-454.0, -631.8],
  [-517.3, -612.6], [-596.3, -598.0], [-655.0, -598.0]
]

const CENTRO_BOUNDS = computePolyBounds(CENTRO_HISTORICO_POLY)

/** Single source of truth for carriageway half-width (shared between curb geometry & `drivableGrid`). */
export function getRoadCarriagewayHalfWidth(r: Pick<CityRoad, 'k' | 'w'>): number {
  if (r.k === 'T' || r.k === 'P' || r.k === 'S') return r.w * 0.42
  if (r.k === 'D') return r.w * 0.43
  return r.w * 0.41
}

/**
 * Segment-level override for historic Centro streets where OSM surface/width
 * differs from generic `k`/`w` defaults (keeps curbs and `drivableGrid` 1:1).
 */
export function getRoadSegmentOverride(
  r: Pick<CityRoad, 'k' | 'w' | 'n'>,
  x1: number,
  z1: number,
  x2: number,
  z2: number
): { hw?: number; forceAdoquin?: boolean } | null {
  if (r.n === 'Calle José María Pino Suárez') {
    const mx = 0.5 * (x1 + x2)
    const mz = 0.5 * (z1 + z2)
    if (!isInsideCentroHistorico(mx, mz)) return null
    // Match hero block width across Melchor Ocampo & Vicente Guerrero flanks
    // (seg 3..5 all have UrbanLab facades at ±3.78 m) so curbs and sidewalks
    // align seamlessly across both intersections with zero corner notches.
    if (mx > -1180 && mx < -960 && mz > 285 && mz < 375) {
      return { hw: 2.7, forceAdoquin: true }
    }
    return { forceAdoquin: true }
  }
  return null
}

/** Highway/arterial links and BQ ramp segments that render bare asphalt with no raised curb/sidewalk. */
export function isRoadLinkOrRamp(r: Pick<CityRoad, 'k' | 'w'>): boolean {
  return r.k === 'U' || ((r.k === 'T' || r.k === 'P' || r.k === 'S') && r.w <= 4.5)
}

/**
 * Elevated Blvd. Bernardo Quintana viaduct carriageways (`q.roads[805]` SB, `q.roads[1100]` NB)
 * replaced by the HD-first PBR Blender hero `public/models/bq_viaduct.glb`.
 * At-grade laterals `k='S'`, Av. Universidad `q[804/759/814]`, and south approaches `q[1097/1098/1133/1134]` stay untouched.
 */
export const BQ_VIADUCT_ELEVATED_ROAD_INDICES = new Set<number>([805, 1100])

export function isBqViaductElevatedRoad(roadIdx: number, r: Pick<CityRoad, 'k' | 'n'>): boolean {
  return (
    BQ_VIADUCT_ELEVATED_ROAD_INDICES.has(roadIdx) &&
    r.k === 'T' &&
    /Bernardo Quintana/i.test(r.n)
  )
}

/** Exact ray-cast point-in-polygon test against the Centro Histórico boundary. */
export function isInsideCentroHistorico(x: number, z: number): boolean {
  if (
    x < CENTRO_BOUNDS.minX || x > CENTRO_BOUNDS.maxX ||
    z < CENTRO_BOUNDS.minZ || z > CENTRO_BOUNDS.maxZ
  ) {
    return false
  }
  return pointInPoly2D(x, z, CENTRO_HISTORICO_POLY)
}

/** Exact sidewalk/andador top surface Y at `(x, z)` for seating street props (QroBus stops, pedestrians). */
export function getSidewalkSurfaceY(
  x: number,
  z: number,
  sampleY: (x: number, z: number) => number,
  roadKind?: CityRoad['k']
): number {
  return sampleY(x, z) + (roadKind === 'D' ? ANDADOR_TOP_Y_OFFSET : SIDEWALK_TOP_Y_OFFSET)
}

/**
 * Builds a fast spatial lookup testing whether `(x, z)` lies inside any active vehicular carriageway
 * (`r.k !== 'D'`, skipping BQ trench roads) using the exact same `getRoadCarriagewayHalfWidth` as curbs.
 * Used by `buildParksMesh` so plaza/grass polygons (e.g. Jardín Zenea `pk[65]`) never bury paved streets.
 */
export function createCarriagewayTester(data: CityData): {
  isInCarriageway: (x: number, z: number, margin?: number) => boolean
  bboxTouchesRoad: (minX: number, maxX: number, minZ: number, maxZ: number, pad?: number) => boolean
} {
  const CELL = 24
  interface Seg { x1: number; z1: number; x2: number; z2: number; hw: number }
  const grid = new Map<string, Seg[]>()
  for (let ri = 0; ri < data.roads.length; ri++) {
    const r = data.roads[ri]
    if (r.k === 'D') continue
    if (shouldSkipRoadForBQ(r)) continue
    if (isBqViaductElevatedRoad(ri, r)) continue
    const baseHw = getRoadCarriagewayHalfWidth(r)
    for (let si = 0; si < r.p.length - 1; si++) {
      const [x1, z1] = r.p[si]
      const [x2, z2] = r.p[si + 1]
      if (Math.hypot(x2 - x1, z2 - z1) < 0.2) continue
      const ov = getRoadSegmentOverride(r, x1, z1, x2, z2)
      const hw = ov?.hw ?? baseHw
      const seg: Seg = { x1, z1, x2, z2, hw }
      const gx0 = Math.floor((Math.min(x1, x2) - hw - 1) / CELL)
      const gx1 = Math.floor((Math.max(x1, x2) + hw + 1) / CELL)
      const gz0 = Math.floor((Math.min(z1, z2) - hw - 1) / CELL)
      const gz1 = Math.floor((Math.max(z1, z2) + hw + 1) / CELL)
      for (let gx = gx0; gx <= gx1; gx++) {
        for (let gz = gz0; gz <= gz1; gz++) {
          const key = `${gx},${gz}`
          let arr = grid.get(key)
          if (!arr) { arr = []; grid.set(key, arr) }
          arr.push(seg)
        }
      }
    }
  }
  const isInCarriageway = (x: number, z: number, margin = 0.04): boolean => {
    const cx = Math.floor(x / CELL)
    const cz = Math.floor(z / CELL)
    const r = margin > 1 ? Math.min(3, Math.ceil(margin / CELL)) : 0
    for (let gx = cx - r; gx <= cx + r; gx++) {
      for (let gz = cz - r; gz <= cz + r; gz++) {
        const list = grid.get(`${gx},${gz}`)
        if (!list) continue
        for (let i = 0; i < list.length; i++) {
          const s = list[i]
          if (distToSeg(x, z, s.x1, s.z1, s.x2, s.z2) < s.hw + margin) return true
        }
      }
    }
    return false
  }
  const bboxTouchesRoad = (minX: number, maxX: number, minZ: number, maxZ: number, pad = 0.5): boolean => {
    const gx0 = Math.floor((minX - pad) / CELL)
    const gx1 = Math.floor((maxX + pad) / CELL)
    const gz0 = Math.floor((minZ - pad) / CELL)
    const gz1 = Math.floor((maxZ + pad) / CELL)
    for (let gx = gx0; gx <= gx1; gx++) {
      for (let gz = gz0; gz <= gz1; gz++) {
        if (grid.has(`${gx},${gz}`)) return true
      }
    }
    return false
  }
  return { isInCarriageway, bboxTouchesRoad }
}

/**
 * Exact road surface Y offset above `sampleY(x, z)`.
 * Raises Calzada de los Arcos smoothly from `0.02` -> `0.114` across the BQ bridge deck (`0.11`).
 */
export function getRoadSurfaceYOffset(x: number, z: number): number {
  const [p, q] = bqLoc(x, z)
  if (q >= -26 && q <= 18 && Math.abs(p) < 42) {
    if (Math.abs(p) <= 26.5) return 0.114
    const t = 1 - (Math.abs(p) - 26.5) / (42 - 26.5)
    return ROAD_SURFACE_Y_OFFSET + (0.114 - ROAD_SURFACE_Y_OFFSET) * t
  }
  return ROAD_SURFACE_Y_OFFSET
}

// ---------------------------------------------------------------------------
// Geometry & spatial hash helpers
// ---------------------------------------------------------------------------

interface BBox {
  minX: number
  maxX: number
  minZ: number
  maxZ: number
}

interface IndexedPoly {
  pts: Vec2[]
  box: BBox
}

interface VehSeg {
  roadIdx: number
  segIdx: number
  x1: number
  z1: number
  x2: number
  z2: number
  ux: number
  uz: number
  len: number
  hw: number
  isLink: boolean
  isMajor: boolean
  forceAdoquin: boolean
  isVirtual: boolean // Universidad slice carriageways / bridges
}

interface PolylineSeg {
  x1: number
  z1: number
  x2: number
  z2: number
  hw: number
}

function computePolyBounds(pts: Vec2[]): BBox {
  let minX = Infinity
  let maxX = -Infinity
  let minZ = Infinity
  let maxZ = -Infinity
  for (let i = 0; i < pts.length; i++) {
    const x = pts[i][0]
    const z = pts[i][1]
    if (x < minX) minX = x
    if (x > maxX) maxX = x
    if (z < minZ) minZ = z
    if (z > maxZ) maxZ = z
  }
  return { minX, maxX, minZ, maxZ }
}

function pointInPoly2D(px: number, pz: number, poly: Vec2[]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0]
    const zi = poly[i][1]
    const xj = poly[j][0]
    const zj = poly[j][1]
    if ((zi > pz) !== (zj > pz) && px < ((xj - xi) * (pz - zi)) / (zj - zi + 1e-12) + xi) {
      inside = !inside
    }
  }
  return inside
}

function distToSeg(px: number, pz: number, x1: number, z1: number, x2: number, z2: number): number {
  const dx = x2 - x1
  const dz = z2 - z1
  const l2 = dx * dx + dz * dz
  const t = l2 > 1e-6 ? Math.max(0, Math.min(1, ((px - x1) * dx + (pz - z1) * dz) / l2)) : 0
  return Math.hypot(px - (x1 + t * dx), pz - (z1 + t * dz))
}

function isInAlamedaExclusion(x: number, z: number, pad = 0): boolean {
  const dx = x - ALAMEDA_FRAME.cx
  const dz = z - ALAMEDA_FRAME.cz
  const c = Math.cos(-ALAMEDA_FRAME.angle)
  const s = Math.sin(-ALAMEDA_FRAME.angle)
  const lx = dx * c - dz * s
  const lz = dx * s + dz * c
  return Math.abs(lx) <= ALAMEDA_FRAME.halfW + pad && Math.abs(lz) <= ALAMEDA_FRAME.halfD + pad
}

function worldToSantaRosaLocal(x: number, z: number): [number, number] {
  const dx = x - SR_ORIGIN_X
  const dz = z - SR_ORIGIN_Z
  return [dx * SR_COS - dz * SR_SIN, dx * SR_SIN + dz * SR_COS]
}

/** True inside the Santa Rosa de Viterbo walls/atrium/steps footprint (no sidewalk slab allowed inside). */
function isInsideSantaRosaFootprint(x: number, z: number): boolean {
  if (x < -1246 || x > -1172 || z < 522 || z > 570) return false
  const [lx, lz] = worldToSantaRosaLocal(x, z)
  return lx >= -29.25 && lx <= 29.2 && lz >= -11.95 && lz <= 8.35
}

/**
 * In the 2.24 m strip between Calle José María Arteaga's south curb (`lz ≈ -14.14`)
 * and Santa Rosa's north steps (`lz = -11.90`, east bottom step top `+0.14`, west `+0.17`),
 * gently lower the sidewalk/apron so ALL steps stay crisp and unburied with zero terrain hole.
 */
function adjustSidewalkYForSantaRosa(x: number, z: number, defaultY: number): number {
  if (x < -1246 || x > -1172 || z < 520 || z > 560) return defaultY
  const [lx, lz] = worldToSantaRosaLocal(x, z)
  if (lx >= -30.5 && lx <= 30.2 && lz >= -14.55 && lz <= -11.75) {
    // Smooth taper across the Arteaga front edge from 0.12 (at curb) down to 0.05 (at step toe)
    const t = THREE.MathUtils.clamp((lz - -14.15) / (-11.9 - -14.15), 0, 1)
    const target = 0.12 + (0.05 - 0.12) * t
    // Softly blend at east/west ends over 2.5 m so the curb joins surrounding Arteaga sidewalks smoothly
    const edgeX = Math.min(lx - -30.5, 30.2 - lx)
    const blendX = THREE.MathUtils.clamp(edgeX / 2.5, 0, 1)
    return defaultY + (target - defaultY) * blendX
  }
  return defaultY
}

function isInBQCurbExclusion(x: number, z: number): boolean {
  const [p, q] = bqLoc(x, z)
  // Stop Calzada curbs cleanly BEFORE BQ lateral intersections (p ≈ ±30.2, edge ±34.0)
  if (Math.abs(p) < 34.4 && q >= -26 && q <= 18) return true
  if (Math.abs(p) < 32 && q >= -70 && q <= 80) return true
  // Tunnel ramp corridor approaches (north/south)
  if (Math.abs(p) < 27 && q >= -126 && q <= 220) return true
  return false
}

/** Smoothly taper sidewalk height down to BQ bridge asphalt (0.114) across Calzada approaches to avoid floating tabs. */
function adjustSidewalkYForBQ(x: number, z: number, defaultY: number): number {
  const [p, q] = bqLoc(x, z)
  const ap = Math.abs(p)
  if (q >= -28 && q <= 20 && ap >= 34.0 && ap <= 45.0) {
    const t = THREE.MathUtils.clamp((ap - 34.0) / (45.0 - 34.0), 0, 1)
    return 0.114 + (defaultY - 0.114) * t
  }
  return defaultY
}

// ---------------------------------------------------------------------------
// Geometry buffers bucketed by (chunk, material)
// ---------------------------------------------------------------------------

type BucketKey =
  | 'adoquin'
  | 'asphalt'
  | 'centroSw'
  | 'urbanSw'
  | 'pedCantera'
  | 'curbCantera'
  | 'curbConcrete'
  | 'dashes'

interface GeoBuf {
  pos: number[]
  uv: number[]
  norm: number[]
}

function makeGeoBuf(): GeoBuf {
  return { pos: [], uv: [], norm: [] }
}

/**
 * Push a CCW triangle. If `explicitNormal` is omitted, computes flat geometric normal
 * (we overwrite smooth upward normals on flat horizontal slabs or pass exact outward normals on curbs).
 */
function pushTri(
  buf: GeoBuf,
  ax: number, ay: number, az: number, au: number, av: number,
  bx: number, by: number, bz: number, bu: number, bv: number,
  cx: number, cy: number, cz: number, cu: number, cv: number,
  nx: number, ny: number, nz: number
): void {
  buf.pos.push(ax, ay, az, bx, by, bz, cx, cy, cz)
  buf.uv.push(au, av, bu, bv, cu, cv)
  buf.norm.push(nx, ny, nz, nx, ny, nz, nx, ny, nz)
}

/** Push a CCW quad facing +Y upward: L0 -> R1 -> L1 and L0 -> R0 -> R1 (verified RHS cross = +Y). */
function pushUpQuad(
  buf: GeoBuf,
  lx0: number, ly0: number, lz0: number, lu0: number, lv0: number,
  rx0: number, ry0: number, rz0: number, ru0: number, rv0: number,
  lx1: number, ly1: number, lz1: number, lu1: number, lv1: number,
  rx1: number, ry1: number, rz1: number, ru1: number, rv1: number
): void {
  // Compute accurate slope normal from diagonal vectors (R1-L0) x (L1-L0)
  const ux = rx1 - lx0
  const uy = ry1 - ly0
  const uz = rz1 - lz0
  const vx = lx1 - lx0
  const vy = ly1 - ly0
  const vz = lz1 - lz0
  let nx = uy * vz - uz * vy
  let ny = uz * vx - ux * vz
  let nz = ux * vy - uy * vx
  const len = Math.hypot(nx, ny, nz)
  if (len > 1e-6) {
    nx /= len; ny /= len; nz /= len
    if (ny < 0) { nx = -nx; ny = -ny; nz = -nz }
  } else {
    nx = 0; ny = 1; nz = 0
  }
  pushTri(buf, lx0, ly0, lz0, lu0, lv0, rx1, ry1, rz1, ru1, rv1, lx1, ly1, lz1, lu1, lv1, nx, ny, nz)
  pushTri(buf, lx0, ly0, lz0, lu0, lv0, rx0, ry0, rz0, ru0, rv0, rx1, ry1, rz1, ru1, rv1, nx, ny, nz)
}

/** Push a vertical quad with explicit outward normal `(nx, 0, nz)`. */
function pushVerticalQuad(
  buf: GeoBuf,
  x0: number, yBot0: number, yTop0: number, z0: number, u0: number,
  x1: number, yBot1: number, yTop1: number, z1: number, u1: number,
  nx: number, nz: number,
  vBot = 0,
  vTop = 1
): void {
  // Orient winding so (v1-v0) x (v2-v0) matches (nx, 0, nz)
  const dx = x1 - x0
  const dz = z1 - z0
  // Candidate A: [B0, B1, T1] => cross = (dx,0,dz) x (dx,h,dz) = (-dz*h, 0, dx*h)
  const dotA = -dz * nx + dx * nz
  if (dotA >= 0) {
    pushTri(
      buf,
      x0, yBot0, z0, u0, vBot,
      x1, yBot1, z1, u1, vBot,
      x1, yTop1, z1, u1, vTop,
      nx, 0, nz
    )
    pushTri(
      buf,
      x0, yBot0, z0, u0, vBot,
      x1, yTop1, z1, u1, vTop,
      x0, yTop0, z0, u0, vTop,
      nx, 0, nz
    )
  } else {
    pushTri(
      buf,
      x0, yBot0, z0, u0, vBot,
      x1, yTop1, z1, u1, vTop,
      x1, yBot1, z1, u1, vBot,
      nx, 0, nz
    )
    pushTri(
      buf,
      x0, yBot0, z0, u0, vBot,
      x0, yTop0, z0, u0, vTop,
      x1, yTop1, z1, u1, vTop,
      nx, 0, nz
    )
  }
}

export interface StreetSurfacesOptions {
  streetPbrLib?: StreetMaterialLibrary | null
  universidadSlice?: UniversidadSliceData
  bqCalesa?: BqCalesaData
  /** Additional polygons (open hero patios, forecourts, temple footprints) excluded from raised sidewalks. */
  extraSidewalkExclusions?: Vec2[][]
}

export interface StreetSurfacesResult {
  group: THREE.Group
  setSurfaceMode: (mode: SurfaceMode) => void
  setWetness: (w: number) => void
  stats: {
    chunks: number
    meshes: number
    triangles: number
    pbrActive: boolean
  }
}

interface WettableEntry {
  mat: THREE.MeshStandardMaterial
  dryCol: THREE.Color
  wetCol: THREE.Color
  dryRough: number
  wetRough: number
  dryEnv: number
  wetEnv: number
}

function createPbrStreetMat(
  set: StreetPbrTextureSet | null,
  fallbackMap: THREE.CanvasTexture | null,
  opts: {
    dryHex: string
    wetHex: string
    dryRough: number
    wetRough: number
    dryEnv: number
    wetEnv: number
    normalScale: number
    polyOffset: number
    doubleSide?: boolean
  }
): WettableEntry {
  const mat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(opts.dryHex),
    map: set ? set.map : fallbackMap ?? undefined,
    normalMap: set ? set.normalMap : undefined,
    normalScale: set ? new THREE.Vector2(opts.normalScale, opts.normalScale) : undefined,
    roughnessMap: set ? set.roughnessMap : undefined,
    roughness: opts.dryRough,
    metalness: 0.0,
    envMapIntensity: opts.dryEnv,
    side: opts.doubleSide ? THREE.DoubleSide : THREE.FrontSide,
    polygonOffset: true,
    polygonOffsetFactor: opts.polyOffset,
    polygonOffsetUnits: opts.polyOffset
  })
  return {
    mat,
    dryCol: new THREE.Color(opts.dryHex),
    wetCol: new THREE.Color(opts.wetHex),
    dryRough: opts.dryRough,
    wetRough: opts.wetRough,
    dryEnv: opts.dryEnv,
    wetEnv: opts.wetEnv
  }
}

export function buildStreetSurfaces(
  data: CityData,
  sampleY: (x: number, z: number) => number,
  opts?: StreetSurfacesOptions
): StreetSurfacesResult {
  const group = new THREE.Group()
  group.name = 'street-surfaces-pbr'
  group.userData.noPs1Snap = true

  const pbr = opts?.streetPbrLib ?? null

  // Physical world-space UV tiling scales (meters per UV repeat) from curb-pbr handoff
  const adoquinScaleU = pbr?.centroAdoquin.metersPerRepeatU ?? 2.5
  const adoquinScaleV = pbr?.centroAdoquin.metersPerRepeatV ?? 2.5
  const asphaltScaleU = pbr?.urbanAsphalt.metersPerRepeatU ?? 3.2
  const asphaltScaleV = pbr?.urbanAsphalt.metersPerRepeatV ?? 3.2
  const centroSwScaleU = pbr?.centroSidewalk.metersPerRepeatU ?? 2.4
  const centroSwScaleV = pbr?.centroSidewalk.metersPerRepeatV ?? 3.0
  const urbanSwScaleU = pbr?.urbanSidewalk.metersPerRepeatU ?? 2.1
  const urbanSwScaleV = pbr?.urbanSidewalk.metersPerRepeatV ?? 1.4
  const pedScaleU = pbr?.pedestrianCantera.metersPerRepeatU ?? 3.0
  const pedScaleV = pbr?.pedestrianCantera.metersPerRepeatV ?? 3.0
  const curbCanteraU = pbr?.curbCantera.metersPerRepeatU ?? 2.4
  const curbConcreteU = pbr?.curbConcrete.metersPerRepeatU ?? 2.4

  // Shared materials (1 per surface type -> ZERO duplicated textures!)
  const entries: Record<Exclude<BucketKey, 'dashes'>, WettableEntry> = {
    adoquin: createPbrStreetMat(pbr?.centroAdoquin ?? null, pbr ? null : getPs1AdoquinTexture(), {
      dryHex: '#f0e7dc',
      wetHex: '#8d7f72',
      dryRough: 0.96,
      wetRough: 0.48,
      dryEnv: 0.42,
      wetEnv: 0.86,
      normalScale: 1.15,
      polyOffset: -2
    }),
    asphalt: createPbrStreetMat(pbr?.urbanAsphalt ?? null, pbr ? null : getPs1AsphaltTexture(), {
      dryHex: '#d8dce2',
      wetHex: '#6c727c',
      dryRough: 0.98,
      wetRough: 0.46,
      dryEnv: 0.36,
      wetEnv: 0.82,
      normalScale: 0.95,
      polyOffset: -3
    }),
    centroSw: createPbrStreetMat(pbr?.centroSidewalk ?? null, pbr ? null : getPs1SidewalkTexture(), {
      dryHex: '#f3e9db',
      wetHex: '#a99e8e',
      dryRough: 0.98,
      wetRough: 0.60,
      dryEnv: 0.34,
      wetEnv: 0.66,
      normalScale: 0.88,
      polyOffset: -1
    }),
    urbanSw: createPbrStreetMat(pbr?.urbanSidewalk ?? null, pbr ? null : getPs1SidewalkTexture(), {
      dryHex: '#eae7e1',
      wetHex: '#a29f99',
      dryRough: 0.98,
      wetRough: 0.60,
      dryEnv: 0.32,
      wetEnv: 0.64,
      normalScale: 0.78,
      polyOffset: -1
    }),
    pedCantera: createPbrStreetMat(pbr?.pedestrianCantera ?? null, pbr ? null : getPs1SidewalkTexture(), {
      dryHex: '#f5e7d3',
      wetHex: '#ae9b84',
      dryRough: 0.96,
      wetRough: 0.56,
      dryEnv: 0.38,
      wetEnv: 0.70,
      normalScale: 1.05,
      polyOffset: -2
    }),
    curbCantera: createPbrStreetMat(pbr?.curbCantera ?? null, pbr ? null : getPs1SidewalkTexture(), {
      dryHex: '#f6eee1',
      wetHex: '#a69a8c',
      dryRough: 0.95,
      wetRough: 0.58,
      dryEnv: 0.36,
      wetEnv: 0.66,
      normalScale: 1.15,
      polyOffset: -2
    }),
    curbConcrete: createPbrStreetMat(pbr?.curbConcrete ?? null, pbr ? null : getPs1SidewalkTexture(), {
      dryHex: '#e9e6e0',
      wetHex: '#9a9791',
      dryRough: 0.95,
      wetRough: 0.58,
      dryEnv: 0.34,
      wetEnv: 0.64,
      normalScale: 1.05,
      polyOffset: -2
    })
  }

  const dashMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color('#ece0bc'),
    roughness: 0.92,
    metalness: 0.0,
    envMapIntensity: 0.25,
    side: THREE.FrontSide,
    polygonOffset: true,
    polygonOffsetFactor: -4,
    polygonOffsetUnits: -4
  })
  const dashDryCol = new THREE.Color('#ece0bc')
  const dashWetCol = new THREE.Color('#b6aa8c')

  // -------------------------------------------------------------------------
  // Spatial index of all vehicular carriageways (for intersection curb trims,
  // Voronoi sidewalk corners & keeping `k === 'D'` off vehicular streets)
  // -------------------------------------------------------------------------
  const VCELL = 24
  const vehGrid = new Map<string, VehSeg[]>()
  const allVehSegs: VehSeg[] = []

  const addVehToGrid = (seg: VehSeg) => {
    const pad = seg.hw + 13.0 // generous pad so wide Centro sidewalk Voronoi checks hit nearby streets in 1 cell lookup
    const gx0 = Math.floor((Math.min(seg.x1, seg.x2) - pad) / VCELL)
    const gx1 = Math.floor((Math.max(seg.x1, seg.x2) + pad) / VCELL)
    const gz0 = Math.floor((Math.min(seg.z1, seg.z2) - pad) / VCELL)
    const gz1 = Math.floor((Math.max(seg.z1, seg.z2) + pad) / VCELL)
    for (let gx = gx0; gx <= gx1; gx++) {
      for (let gz = gz0; gz <= gz1; gz++) {
        const key = `${gx},${gz}`
        let arr = vehGrid.get(key)
        if (!arr) {
          arr = []
          vehGrid.set(key, arr)
        }
        arr.push(seg)
      }
    }
  }

  for (let ri = 0; ri < data.roads.length; ri++) {
    const r = data.roads[ri]
    if (r.k === 'D') continue
    if (shouldSkipRoadForBQ(r)) continue
    if (isBqViaductElevatedRoad(ri, r)) continue
    const baseHw = getRoadCarriagewayHalfWidth(r)
    const isLink = isRoadLinkOrRamp(r)
    const baseIsMajor = (r.k === 'T' || r.k === 'P' || r.k === 'S') && !isLink
    for (let si = 0; si < r.p.length - 1; si++) {
      const [x1, z1] = r.p[si]
      const [x2, z2] = r.p[si + 1]
      const dx = x2 - x1
      const dz = z2 - z1
      const len = Math.hypot(dx, dz)
      if (len < 0.2) continue
      const ov = getRoadSegmentOverride(r, x1, z1, x2, z2)
      const hw = ov?.hw ?? baseHw
      const forceAdoquin = Boolean(ov?.forceAdoquin)
      const isMajor = forceAdoquin ? false : baseIsMajor
      const seg: VehSeg = {
        roadIdx: ri,
        segIdx: si,
        x1, z1, x2, z2,
        ux: dx / len,
        uz: dz / len,
        len,
        hw,
        isLink,
        isMajor,
        forceAdoquin,
        isVirtual: false
      }
      allVehSegs.push(seg)
      addVehToGrid(seg)
    }
  }

  // Register Av. Universidad slice roads & bridges so OSM side-street curbs/sidewalks trim cleanly at the slice
  const slice = opts?.universidadSlice
  const sliceExclusionPolys: IndexedPoly[] = []
  const sliceExclusionSegs: PolylineSeg[] = []
  const SLICE_CELL = 36
  const sliceSegGrid = new Map<string, PolylineSeg[]>()

  const addSliceSegs = (pts: Vec2[], hw: number, addAsVeh: boolean, isMajor = true) => {
    for (let i = 0; i < pts.length - 1; i++) {
      const [x1, z1] = pts[i]
      const [x2, z2] = pts[i + 1]
      const dx = x2 - x1
      const dz = z2 - z1
      const len = Math.hypot(dx, dz)
      if (len < 0.2) continue
      const pseg: PolylineSeg = { x1, z1, x2, z2, hw }
      sliceExclusionSegs.push(pseg)
      const gx0 = Math.floor((Math.min(x1, x2) - hw - 1) / SLICE_CELL)
      const gx1 = Math.floor((Math.max(x1, x2) + hw + 1) / SLICE_CELL)
      const gz0 = Math.floor((Math.min(z1, z2) - hw - 1) / SLICE_CELL)
      const gz1 = Math.floor((Math.max(z1, z2) + hw + 1) / SLICE_CELL)
      for (let gx = gx0; gx <= gx1; gx++) {
        for (let gz = gz0; gz <= gz1; gz++) {
          const key = `${gx},${gz}`
          let arr = sliceSegGrid.get(key)
          if (!arr) {
            arr = []
            sliceSegGrid.set(key, arr)
          }
          arr.push(pseg)
        }
      }
      if (addAsVeh) {
        const vseg: VehSeg = {
          roadIdx: -1,
          segIdx: -1,
          x1, z1, x2, z2,
          ux: dx / len,
          uz: dz / len,
          len,
          hw,
          isLink: true,
          isMajor,
          forceAdoquin: false,
          isVirtual: true
        }
        addVehToGrid(vseg)
      }
    }
  }

  if (slice) {
    const cs = slice.crossSection
    if (slice.trenchPoly.length >= 3) {
      sliceExclusionPolys.push({ pts: slice.trenchPoly, box: computePolyBounds(slice.trenchPoly) })
    }
    for (const pk of slice.parkPolys) {
      if (pk.pts.length >= 3) {
        sliceExclusionPolys.push({ pts: pk.pts, box: computePolyBounds(pk.pts) })
      }
    }
    addSliceSegs(slice.riverPts, cs.trenchTopHalfW + 2.4, false)
    addSliceSegs(slice.northRoad, cs.roadHalfW + 1.5, true, true)
    addSliceSegs(slice.southRoad, cs.roadHalfW + 1.5, true, true)
    for (const cy of slice.cycleways) addSliceSegs(cy.pts, cy.width * 0.5 + 0.9, false)
    for (const pl of slice.planterCurbs) addSliceSegs(pl.pts, pl.width * 0.5 + 0.6, false)
    for (const br of slice.bridges) {
      addSliceSegs(br.pts, br.width * 0.5 + 1.1, br.kind === 'vehicular', br.kind === 'vehicular')
    }
  }

  // Register BQ viaduct median planters & Colonia Calesa river/plaza/extra roads so
  // OSM sidewalks/curbs (e.g. Circuito Calesa q[1033], q[1094], q[1011], q[802]) never
  // cap the sunken river, bury the cobble plaza, cover stone planters, or block extraRoads.
  const bqCalesa = opts?.bqCalesa
  if (bqCalesa) {
    if (bqCalesa.river.trenchPoly.length >= 3) {
      sliceExclusionPolys.push({ pts: bqCalesa.river.trenchPoly, box: computePolyBounds(bqCalesa.river.trenchPoly) })
    }
    if (bqCalesa.plaza.poly.length >= 3) {
      sliceExclusionPolys.push({ pts: bqCalesa.plaza.poly, box: computePolyBounds(bqCalesa.plaza.poly) })
    }
    for (const pl of bqCalesa.planters) {
      if (pl.poly.length >= 3) {
        sliceExclusionPolys.push({ pts: pl.poly, box: computePolyBounds(pl.poly) })
      }
    }
    addSliceSegs(bqCalesa.river.pts, bqCalesa.river.trenchTopHalfW + 1.0, false)
    for (const er of Object.values(bqCalesa.extraRoads)) {
      addSliceSegs(er.pts, er.width * 0.5 + 0.6, true, true)
    }
  }

  const isInUniversidadExclusion = (x: number, z: number): boolean => {
    if (sliceExclusionPolys.length === 0 && sliceExclusionSegs.length === 0) return false
    for (let i = 0; i < sliceExclusionPolys.length; i++) {
      const p = sliceExclusionPolys[i]
      if (x < p.box.minX - 1 || x > p.box.maxX + 1 || z < p.box.minZ - 1 || z > p.box.maxZ + 1) continue
      if (pointInPoly2D(x, z, p.pts)) return true
    }
    const list = sliceSegGrid.get(`${Math.floor(x / SLICE_CELL)},${Math.floor(z / SLICE_CELL)}`)
    if (list) {
      for (let i = 0; i < list.length; i++) {
        const s = list[i]
        if (distToSeg(x, z, s.x1, s.z1, s.x2, s.z2) <= s.hw) return true
      }
    }
    return false
  }

  // -------------------------------------------------------------------------
  // Spatial index of parks/plazas and hero courtyards excluded from sidewalks
  // -------------------------------------------------------------------------
  const ECELL = 64
  const swExcludeGrid = new Map<string, IndexedPoly[]>()
  const addSidewalkExclusionPoly = (pts: Vec2[]) => {
    if (pts.length < 3) return
    const ip: IndexedPoly = { pts, box: computePolyBounds(pts) }
    const gx0 = Math.floor(ip.box.minX / ECELL)
    const gx1 = Math.floor(ip.box.maxX / ECELL)
    const gz0 = Math.floor(ip.box.minZ / ECELL)
    const gz1 = Math.floor(ip.box.maxZ / ECELL)
    for (let gx = gx0; gx <= gx1; gx++) {
      for (let gz = gz0; gz <= gz1; gz++) {
        const key = `${gx},${gz}`
        let arr = swExcludeGrid.get(key)
        if (!arr) {
          arr = []
          swExcludeGrid.set(key, arr)
        }
        arr.push(ip)
      }
    }
  }

  for (const pk of data.parks as CityPark[]) {
    if (pk.p.length < 3) continue
    if (pk.n === 'Alameda Hidalgo') continue // handled by exact rotated ALAMEDA_FRAME
    if (shouldSkipParkForBQ(pk)) continue
    addSidewalkExclusionPoly(pk.p)
  }
  if (opts?.extraSidewalkExclusions) {
    for (const poly of opts.extraSidewalkExclusions) addSidewalkExclusionPoly(poly)
  }

  const isInSidewalkPolygonExclusion = (x: number, z: number): boolean => {
    if (isInAlamedaExclusion(x, z, 0.2)) return true
    if (isInsideSantaRosaFootprint(x, z)) return true
    if (isInBQCurbExclusion(x, z)) return true
    if (isInUniversidadExclusion(x, z)) return true
    const list = swExcludeGrid.get(`${Math.floor(x / ECELL)},${Math.floor(z / ECELL)}`)
    if (list) {
      for (let i = 0; i < list.length; i++) {
        const ip = list[i]
        if (x < ip.box.minX || x > ip.box.maxX || z < ip.box.minZ || z > ip.box.maxZ) continue
        if (pointInPoly2D(x, z, ip.pts)) return true
      }
    }
    return false
  }

  const isInsideOtherCarriageway = (
    x: number,
    z: number,
    self: VehSeg | null,
    shrinkM = 0.04,
    allowCollinearSameRoad = true
  ): boolean => {
    const gx = Math.floor(x / VCELL)
    const gz = Math.floor(z / VCELL)
    const list = vehGrid.get(`${gx},${gz}`)
    if (!list) return false
    for (let i = 0; i < list.length; i++) {
      const other = list[i]
      if (self) {
        if (other.roadIdx === self.roadIdx && other.segIdx === self.segIdx) continue
        if (
          allowCollinearSameRoad &&
          !other.isVirtual &&
          other.roadIdx === self.roadIdx &&
          Math.abs(other.segIdx - self.segIdx) === 1
        ) {
          const dot = other.ux * self.ux + other.uz * self.uz
          if (dot > 0.85) continue
        }
      }
      if (distToSeg(x, z, other.x1, other.z1, other.x2, other.z2) < other.hw - shrinkM) {
        return true
      }
    }
    return false
  }

  /**
   * Returns true if `(x, z)` lies strictly inside another vehicular road's carriageway
   * OR closer to another curbed vehicular road's edge than `myEdgeDist` (clean Voronoi miter corners!).
   */
  const isBlockedForSidewalk = (
    x: number,
    z: number,
    self: VehSeg,
    myEdgeDist: number
  ): boolean => {
    if (isInSidewalkPolygonExclusion(x, z)) return true
    const list = vehGrid.get(`${Math.floor(x / VCELL)},${Math.floor(z / VCELL)}`)
    if (!list) return false
    for (let i = 0; i < list.length; i++) {
      const other = list[i]
      if (other.roadIdx === self.roadIdx && other.segIdx === self.segIdx) continue
      const d = distToSeg(x, z, other.x1, other.z1, other.x2, other.z2)
      const edgeD = d - other.hw
      // Stop immediately at any other vehicular carriageway edge
      if (edgeD < 0.03) {
        // Ignore collinear joint of the very same road
        if (!other.isVirtual && other.roadIdx === self.roadIdx && Math.abs(other.segIdx - self.segIdx) === 1) {
          const dot = other.ux * self.ux + other.uz * self.uz
          if (dot > 0.85) continue
        }
        return true
      }
      // Clean Voronoi miter between adjacent curbed sidewalks to prevent coplanar corner overlap/z-fighting
      if (!other.isLink && !other.isVirtual) {
        if (other.roadIdx === self.roadIdx && Math.abs(other.segIdx - self.segIdx) === 1) {
          const dot = other.ux * self.ux + other.uz * self.uz
          if (dot > 0.88) continue
        }
        const tieBreak = other.isMajor !== self.isMajor ? (other.isMajor ? 0.08 : -0.08) : (other.roadIdx < self.roadIdx ? 0.02 : -0.02)
        if (edgeD < myEdgeDist - tieBreak) return true
      }
    }
    return false
  }

  // -------------------------------------------------------------------------
  // Spatial chunking (`400 m` buckets)
  // -------------------------------------------------------------------------
  const chunks = new Map<string, Record<BucketKey, GeoBuf>>()
  const getBuf = (x: number, z: number, key: BucketKey): GeoBuf => {
    const ck = `${Math.floor(x / CHUNK_SIZE)},${Math.floor(z / CHUNK_SIZE)}`
    let c = chunks.get(ck)
    if (!c) {
      c = {
        adoquin: makeGeoBuf(),
        asphalt: makeGeoBuf(),
        centroSw: makeGeoBuf(),
        urbanSw: makeGeoBuf(),
        pedCantera: makeGeoBuf(),
        curbCantera: makeGeoBuf(),
        curbConcrete: makeGeoBuf(),
        dashes: makeGeoBuf()
      }
      chunks.set(ck, c)
    }
    return c[key]
  }

  const swWorldUv = (x: number, z: number, su: number, sv: number): [number, number] => {
    const rx = x * GRID_COS - z * GRID_SIN
    const rz = x * GRID_SIN + z * GRID_COS
    return [rx / su, rz / sv]
  }

  // Precompute cumulative road polyline lengths so longitudinal V coordinates flow continuously
  const roadCumLens: number[][] = data.roads.map((r) => {
    const cum = [0]
    for (let i = 1; i < r.p.length; i++) {
      cum.push(cum[i - 1] + Math.hypot(r.p[i][0] - r.p[i - 1][0], r.p[i][1] - r.p[i - 1][1]))
    }
    return cum
  })

  // Track cumulative lengths along roads (already computed in `roadCumLens` above)

  // -------------------------------------------------------------------------
  // 1. Vehicular carriageways, lane dashes, curbs & elevated sidewalk aprons
  // -------------------------------------------------------------------------
  for (let i = 0; i < allVehSegs.length; i++) {
    const seg = allVehSegs[i]
    const r = data.roads[seg.roadIdx]
    const cumArr = roadCumLens[seg.roadIdx]
    const vBase = cumArr[seg.segIdx]
    const { x1, z1, x2, z2, ux, uz, len, hw } = seg
    const rx = -uz
    const rz = ux

    const midX = 0.5 * (x1 + x2)
    const midZ = 0.5 * (z1 + z2)
    const inCentro = isInsideCentroHistorico(midX, midZ)

    const useAdoquin = inCentro && (seg.forceAdoquin || (!seg.isMajor && !seg.isLink))
    const cwBucket: BucketKey = useAdoquin ? 'adoquin' : 'asphalt'
    const cwScaleU = useAdoquin ? adoquinScaleU : asphaltScaleU
    const cwScaleV = useAdoquin ? adoquinScaleV : asphaltScaleV
    const cwYBias = useAdoquin ? 0.0 : 0.002 // Major asphalt sits +2 mm above cross-street adoquín

    const bufCw = getBuf(midX, midZ, cwBucket)
    const ext = hw * 0.48
    const ax0 = x1 - ux * ext
    const az0 = z1 - uz * ext
    const bx0 = x2 + ux * ext
    const bz0 = z2 + uz * ext
    const totalLen = len + ext * 2
    const steps = Math.max(1, Math.ceil(totalLen / 18))

    for (let s = 0; s < steps; s++) {
      const t0 = s / steps
      const t1 = (s + 1) / steps
      const sx = ax0 + (bx0 - ax0) * t0
      const sz = az0 + (bz0 - az0) * t0
      const ex = ax0 + (bx0 - ax0) * t1
      const ez = az0 + (bz0 - az0) * t1

      const lx0 = sx - rx * hw, lz0 = sz - rz * hw
      const rx0 = sx + rx * hw, rz0 = sz + rz * hw
      const lx1 = ex - rx * hw, lz1 = ez - rz * hw
      const rx1 = ex + rx * hw, rz1 = ez + rz * hw

      const ly0 = sampleY(lx0, lz0) + getRoadSurfaceYOffset(lx0, lz0) + cwYBias
      const ry0 = sampleY(rx0, rz0) + getRoadSurfaceYOffset(rx0, rz0) + cwYBias
      const ly1 = sampleY(lx1, lz1) + getRoadSurfaceYOffset(lx1, lz1) + cwYBias
      const ry1 = sampleY(rx1, rz1) + getRoadSurfaceYOffset(rx1, rz1) + cwYBias

      // U runs across road width (so adoquín transverse courses run across U), V runs along road direction
      const uL = -hw / cwScaleU
      const uR = hw / cwScaleU
      const v0 = (vBase - ext + totalLen * t0) / cwScaleV
      const v1 = (vBase - ext + totalLen * t1) / cwScaleV

      pushUpQuad(bufCw, lx0, ly0, lz0, uL, v0, rx0, ry0, rz0, uR, v0, lx1, ly1, lz1, uL, v1, rx1, ry1, rz1, uR, v1)
    }

    // Dashed centerline markings on major avenues (T/P/S, w > 4.5), suppressed inside BQ bridge & cross-streets
    if (seg.isMajor && len > 8) {
      const bufDash = getBuf(midX, midZ, 'dashes')
      const dhw = 0.105
      for (let d = 2.0; d < len - 3.0; d += 9.5) {
        const dEnd = Math.min(d + 3.6, len - 1.2)
        const dMid = 0.5 * (d + dEnd)
        const mx = x1 + ux * dMid
        const mz = z1 + uz * dMid
        const [bp, bq] = bqLoc(mx, mz)
        if (Math.abs(bp) < 28 && bq >= -24 && bq <= 16) continue
        if (isInsideOtherCarriageway(mx, mz, seg, 0.0, true)) continue
        const sx = x1 + ux * d
        const sz = z1 + uz * d
        const ex = x1 + ux * dEnd
        const ez = z1 + uz * dEnd
        const lx0 = sx - rx * dhw, lz0 = sz - rz * dhw
        const rx0 = sx + rx * dhw, rz0 = sz + rz * dhw
        const lx1 = ex - rx * dhw, lz1 = ez - rz * dhw
        const rx1 = ex + rx * dhw, rz1 = ez + rz * dhw
        const dyOff = cwYBias + 0.015
        pushUpQuad(
          bufDash,
          lx0, sampleY(lx0, lz0) + getRoadSurfaceYOffset(lx0, lz0) + dyOff, lz0, 0, 0,
          rx0, sampleY(rx0, rz0) + getRoadSurfaceYOffset(rx0, rz0) + dyOff, rz0, 1, 0,
          lx1, sampleY(lx1, lz1) + getRoadSurfaceYOffset(lx1, lz1) + dyOff, lz1, 0, 1,
          rx1, sampleY(rx1, rz1) + getRoadSurfaceYOffset(rx1, rz1) + dyOff, rz1, 1, 1
        )
      }
    }

    // Links/ramps (`U` or `T/P/S` with `w <= 4.5`) have NO raised curb or sidewalk blocking merges
    if (seg.isLink) continue

    // -----------------------------------------------------------------------
    // Vertical curb face, top beveled cap & elevated sidewalk slab (Left + Right)
    // -----------------------------------------------------------------------
    const curbBucket: BucketKey = inCentro ? 'curbCantera' : 'curbConcrete'
    const swBucket: BucketKey = inCentro ? 'centroSw' : 'urbanSw'
    const curbU = inCentro ? curbCanteraU : curbConcreteU
    const swScaleU = inCentro ? centroSwScaleU : urbanSwScaleU
    const swScaleV = inCentro ? centroSwScaleV : urbanSwScaleV
    const maxSwOuter = inCentro ? 12.5 : 4.0
    const [midBp, midBq] = bqLoc(midX, midZ)
    const nearBQ = Math.abs(midBp) < 68 && midBq >= -135 && midBq <= 225
    const stepLen = seg.forceAdoquin ? 0.55 : nearBQ ? 1.5 : inCentro ? 2.2 : 3.4
    const nSub = Math.max(1, Math.ceil(len / stepLen))
    const batter = 0.02

    const bufCurb = getBuf(midX, midZ, curbBucket)
    const bufSw = getBuf(midX, midZ, swBucket)

    const isCurbPointBlocked = (px: number, pz: number): boolean =>
      isInBQCurbExclusion(px, pz) ||
      isInAlamedaExclusion(px, pz, 0.2) ||
      isInUniversidadExclusion(px, pz) ||
      isInsideOtherCarriageway(px, pz, seg, 0.04, true)

    for (const side of [-1, 1] as const) {
      const outX = rx * side
      const outZ = rz * side
      const inX = -outX
      const inZ = -outZ

      const curbActive = new Uint8Array(nSub)
      const capEdgeD = new Float32Array(nSub + 1)

      for (let s = 0; s < nSub; s++) {
        const d0 = (s / nSub) * len
        const dMid = ((s + 0.5) / nSub) * len
        const d1 = ((s + 1) / nSub) * len
        const blocked =
          isCurbPointBlocked(x1 + ux * d0 + outX * hw, z1 + uz * d0 + outZ * hw) ||
          isCurbPointBlocked(x1 + ux * dMid + outX * hw, z1 + uz * dMid + outZ * hw) ||
          isCurbPointBlocked(x1 + ux * d1 + outX * hw, z1 + uz * d1 + outZ * hw)
        curbActive[s] = blocked ? 0 : 1
      }

      // Compute clipped outer sidewalk width at each sub-vertex (Voronoi corners + parks + hero exclusions)
      for (let s = 0; s <= nSub; s++) {
        const d = (s / nSub) * len
        const bx = x1 + ux * d + outX * hw
        const bz = z1 + uz * d + outZ * hw
        let outer = CURB_CAP_WIDTH
        const marchStep = 0.45
        for (let test = CURB_CAP_WIDTH + marchStep; test <= maxSwOuter + 0.001; test += marchStep) {
          const px = bx + outX * test
          const pz = bz + outZ * test
          if (isBlockedForSidewalk(px, pz, seg, test)) {
            // Refine once at half-step so sidewalks hug parks/hero walls/miters tightly
            const half = test - marchStep * 0.5
            if (!isBlockedForSidewalk(bx + outX * half, bz + outZ * half, seg, half)) {
              outer = half
            }
            break
          }
          outer = test
        }
        capEdgeD[s] = outer
      }

      for (let s = 0; s < nSub; s++) {
        if (!curbActive[s]) continue

        const d0 = (s / nSub) * len
        const d1 = ((s + 1) / nSub) * len
        const ax = x1 + ux * d0 + outX * hw
        const az = z1 + uz * d0 + outZ * hw
        const bx = x1 + ux * d1 + outX * hw
        const bz = z1 + uz * d1 + outZ * hw

        const g0 = sampleY(ax, az)
        const g1 = sampleY(bx, bz)
        const rY0 = g0 + getRoadSurfaceYOffset(ax, az) - 0.02
        const rY1 = g1 + getRoadSurfaceYOffset(bx, bz) - 0.02
        const sOff0 = adjustSidewalkYForBQ(ax, az, adjustSidewalkYForSantaRosa(ax, az, SIDEWALK_TOP_Y_OFFSET))
        const sOff1 = adjustSidewalkYForBQ(bx, bz, adjustSidewalkYForSantaRosa(bx, bz, SIDEWALK_TOP_Y_OFFSET))
        const sY0 = g0 + sOff0
        const sY1 = g1 + sOff1

        const u0 = (vBase + d0) / curbU
        const u1 = (vBase + d1) / curbU

        // Vertical curb face (v=0 gutter grime -> v=1 top sunlit lip), slight inward batter
        pushVerticalQuad(
          bufCurb,
          ax, rY0, sY0, az, u0,
          bx, rY1, sY1, bz, u1,
          inX, inZ,
          0.0,
          1.0
        )

        // Bright beveled curb cap strip (`0.22 m` wide) — unmistakable street-to-sidewalk border!
        const cx0 = ax + outX * batter, cz0 = az + outZ * batter
        const cx1 = bx + outX * batter, cz1 = bz + outZ * batter
        const cap0x = ax + outX * CURB_CAP_WIDTH, cap0z = az + outZ * CURB_CAP_WIDTH
        const cap1x = bx + outX * CURB_CAP_WIDTH, cap1z = bz + outZ * CURB_CAP_WIDTH
        const capY0 = sY0 + 0.003
        const capY1 = sY1 + 0.003

        // Order L/R so normal always points +Y
        if (side > 0) {
          pushUpQuad(
            bufCurb,
            cx0, capY0, cz0, u0, 0.87,
            cap0x, capY0, cap0z, u0, 0.99,
            cx1, capY1, cz1, u1, 0.87,
            cap1x, capY1, cap1z, u1, 0.99
          )
        } else {
          pushUpQuad(
            bufCurb,
            cap0x, capY0, cap0z, u0, 0.99,
            cx0, capY0, cz0, u0, 0.87,
            cap1x, capY1, cap1z, u1, 0.99,
            cx1, capY1, cz1, u1, 0.87
          )
        }

        // Solid vertical end-caps where a curb opens into an intersection (omit inside BQ approach ramps)
        const [abp, abq] = bqLoc(ax, az)
        const [bbp, bbq] = bqLoc(bx, bz)
        const skipCap0 = Math.abs(abp) < 42 && abq >= -30 && abq <= 22
        const skipCap1 = Math.abs(bbp) < 42 && bbq >= -30 && bbq <= 22
        if (!skipCap0 && (s === 0 || !curbActive[s - 1])) {
          pushVerticalQuad(
            bufCurb,
            ax, rY0, sY0, az, 0.0,
            cap0x, rY0, sY0, cap0z, CURB_CAP_WIDTH / curbU,
            -ux, -uz,
            0.0,
            1.0
          )
        }
        if (!skipCap1 && (s === nSub - 1 || !curbActive[s + 1])) {
          pushVerticalQuad(
            bufCurb,
            bx, rY1, sY1, bz, 0.0,
            cap1x, rY1, sY1, cap1z, CURB_CAP_WIDTH / curbU,
            ux, uz,
            0.0,
            1.0
          )
        }

        // Raised sidewalk apron behind curb cap (`CURB_CAP_WIDTH` -> `capEdgeD`)
        // Skip only if the immediate curb-cap boundary itself sits inside a park/excluded courtyard
        const ox0 = Math.max(CURB_CAP_WIDTH, capEdgeD[s])
        const ox1 = Math.max(CURB_CAP_WIDTH, capEdgeD[s + 1])
        if (ox0 > CURB_CAP_WIDTH + 0.04 || ox1 > CURB_CAP_WIDTH + 0.04) {
          const sx0in = cap0x, sz0in = cap0z
          const sx1in = cap1x, sz1in = cap1z
          const sx0out = ax + outX * ox0, sz0out = az + outZ * ox0
          const sx1out = bx + outX * ox1, sz1out = bz + outZ * ox1

          const sy0in = sampleY(sx0in, sz0in) + adjustSidewalkYForBQ(sx0in, sz0in, adjustSidewalkYForSantaRosa(sx0in, sz0in, SIDEWALK_TOP_Y_OFFSET))
          const sy1in = sampleY(sx1in, sz1in) + adjustSidewalkYForBQ(sx1in, sz1in, adjustSidewalkYForSantaRosa(sx1in, sz1in, SIDEWALK_TOP_Y_OFFSET))
          const sy0out = sampleY(sx0out, sz0out) + adjustSidewalkYForBQ(sx0out, sz0out, adjustSidewalkYForSantaRosa(sx0out, sz0out, SIDEWALK_TOP_Y_OFFSET))
          const sy1out = sampleY(sx1out, sz1out) + adjustSidewalkYForBQ(sx1out, sz1out, adjustSidewalkYForSantaRosa(sx1out, sz1out, SIDEWALK_TOP_Y_OFFSET))

          const [ui0, vi0] = swWorldUv(sx0in, sz0in, swScaleU, swScaleV)
          const [ui1, vi1] = swWorldUv(sx1in, sz1in, swScaleU, swScaleV)
          const [uo0, vo0] = swWorldUv(sx0out, sz0out, swScaleU, swScaleV)
          const [uo1, vo1] = swWorldUv(sx1out, sz1out, swScaleU, swScaleV)

          if (side > 0) {
            pushUpQuad(
              bufSw,
              sx0in, sy0in, sz0in, ui0, vi0,
              sx0out, sy0out, sz0out, uo0, vo0,
              sx1in, sy1in, sz1in, ui1, vi1,
              sx1out, sy1out, sz1out, uo1, vo1
            )
          } else {
            pushUpQuad(
              bufSw,
              sx0out, sy0out, sz0out, uo0, vo0,
              sx0in, sy0in, sz0in, ui0, vi0,
              sx1out, sy1out, sz1out, uo1, vo1,
              sx1in, sy1in, sz1in, ui1, vi1
            )
          }
        }
      }
    }
  }

  // (Corner/curve fill is handled cleanly by the `hw * 0.48` ribbon endpoint overlap above,
  // avoiding any circular UV-mismatch z-fighting discs at intersections.)

  // -------------------------------------------------------------------------
  // 2. Pedestrian-only andadores (`k === 'D'`) — light warm cantera, non-drivable
  // -------------------------------------------------------------------------
  for (let ri = 0; ri < data.roads.length; ri++) {
    const r = data.roads[ri]
    if (r.k !== 'D') continue
    if (shouldSkipRoadForBQ(r)) continue
    const hw = getRoadCarriagewayHalfWidth(r)
    const cumArr = roadCumLens[ri]

    for (let si = 0; si < r.p.length - 1; si++) {
      const [x1, z1] = r.p[si]
      const [x2, z2] = r.p[si + 1]
      const dx = x2 - x1
      const dz = z2 - z1
      const len = Math.hypot(dx, dz)
      if (len < 0.2) continue
      const ux = dx / len
      const uz = dz / len
      const rx = -uz
      const rz = ux
      const midX = 0.5 * (x1 + x2)
      const midZ = 0.5 * (z1 + z2)
      const inCentroD = isInsideCentroHistorico(midX, midZ)
      const bufPed = getBuf(midX, midZ, 'pedCantera')
      const bufApron = getBuf(midX, midZ, inCentroD ? 'centroSw' : 'urbanSw')
      const bufSkirt = getBuf(midX, midZ, inCentroD ? 'curbCantera' : 'curbConcrete')
      const apronScaleU = inCentroD ? centroSwScaleU : urbanSwScaleU
      const apronScaleV = inCentroD ? centroSwScaleV : urbanSwScaleV
      const apronCurbU = inCentroD ? curbCanteraU : curbConcreteU
      const maxDApron = inCentroD ? 11.0 : 3.2
      const vBase = cumArr[si]
      const steps = Math.max(1, Math.ceil(len / 3.0))

      const isBlockedDApron = (px: number, pz: number): boolean => {
        if (isInSidewalkPolygonExclusion(px, pz)) return true
        return isInsideOtherCarriageway(px, pz, null, -0.04, false)
      }

      for (let s = 0; s < steps; s++) {
        const d0 = (s / steps) * len
        const d1 = ((s + 1) / steps) * len
        const dMid = 0.5 * (d0 + d1)
        const mx = x1 + ux * dMid
        const mz = z1 + uz * dMid

        // Never place a raised pedestrian slab across an active vehicular carriageway or excluded zone
        if (
          isInsideOtherCarriageway(mx, mz, null, 0.05, false) ||
          isInBQCurbExclusion(mx, mz) ||
          isInAlamedaExclusion(mx, mz, 0.2) ||
          isInUniversidadExclusion(mx, mz)
        ) {
          continue
        }

        const sx = x1 + ux * d0, sz = z1 + uz * d0
        const ex = x1 + ux * d1, ez = z1 + uz * d1
        const lx0 = sx - rx * hw, lz0 = sz - rz * hw
        const rx0 = sx + rx * hw, rz0 = sz + rz * hw
        const lx1 = ex - rx * hw, lz1 = ez - rz * hw
        const rx1 = ex + rx * hw, rz1 = ez + rz * hw

        const ly0 = sampleY(lx0, lz0) + ANDADOR_TOP_Y_OFFSET
        const ry0 = sampleY(rx0, rz0) + ANDADOR_TOP_Y_OFFSET
        const ly1 = sampleY(lx1, lz1) + ANDADOR_TOP_Y_OFFSET
        const ry1 = sampleY(rx1, rz1) + ANDADOR_TOP_Y_OFFSET

        const uL = -hw / pedScaleU
        const uR = hw / pedScaleU
        const v0 = (vBase + d0) / pedScaleV
        const v1 = (vBase + d1) / pedScaleV

        pushUpQuad(bufPed, lx0, ly0, lz0, uL, v0, rx0, ry0, rz0, uR, v0, lx1, ly1, lz1, uL, v1, rx1, ry1, rz1, uR, v1)

        // Extend flush cantera/concrete aprons from andador edges to building facades (eliminates Esri z16 strips)
        const cu0 = (vBase + d0) / apronCurbU
        const cu1 = (vBase + d1) / apronCurbU
        for (const side of [-1, 1] as const) {
          const outX = rx * side
          const outZ = rz * side
          const ax0 = side < 0 ? lx0 : rx0
          const az0 = side < 0 ? lz0 : rz0
          const ax1 = side < 0 ? lx1 : rx1
          const az1 = side < 0 ? lz1 : rz1

          const march = (bx: number, bz: number): number => {
            let reach = 0
            const st = 0.55
            for (let test = st; test <= maxDApron + 0.001; test += st) {
              if (isBlockedDApron(bx + outX * test, bz + outZ * test)) {
                const half = test - st * 0.5
                if (half > 0.1 && !isBlockedDApron(bx + outX * half, bz + outZ * half)) reach = half
                break
              }
              reach = test
            }
            return reach
          }

          const w0 = march(ax0, az0)
          const w1 = march(ax1, az1)
          if (w0 > 0.15 || w1 > 0.15) {
            const ox0 = ax0 + outX * w0, oz0 = az0 + outZ * w0
            const ox1 = ax1 + outX * w1, oz1 = az1 + outZ * w1
            const [ui0, vi0] = swWorldUv(ax0, az0, apronScaleU, apronScaleV)
            const [ui1, vi1] = swWorldUv(ax1, az1, apronScaleU, apronScaleV)
            const [uo0, vo0] = swWorldUv(ox0, oz0, apronScaleU, apronScaleV)
            const [uo1, vo1] = swWorldUv(ox1, oz1, apronScaleU, apronScaleV)
            const ay0 = side < 0 ? ly0 : ry0
            const ay1 = side < 0 ? ly1 : ry1
            const oy0 = sampleY(ox0, oz0) + ANDADOR_TOP_Y_OFFSET
            const oy1 = sampleY(ox1, oz1) + ANDADOR_TOP_Y_OFFSET
            if (side > 0) {
              pushUpQuad(bufApron, ax0, ay0, az0, ui0, vi0, ox0, oy0, oz0, uo0, vo0, ax1, ay1, az1, ui1, vi1, ox1, oy1, oz1, uo1, vo1)
            } else {
              pushUpQuad(bufApron, ox0, oy0, oz0, uo0, vo0, ax0, ay0, az0, ui0, vi0, ox1, oy1, oz1, uo1, vo1, ax1, ay1, az1, ui1, vi1)
            }
          } else {
            // Keep stone edge skirt only where no flush apron extends beside the andador
            const ay0 = side < 0 ? ly0 : ry0
            const ay1 = side < 0 ? ly1 : ry1
            pushVerticalQuad(
              bufSkirt,
              ax0, sampleY(ax0, az0) + ROAD_SURFACE_Y_OFFSET - 0.02, ay0, az0, cu0,
              ax1, sampleY(ax1, az1) + ROAD_SURFACE_Y_OFFSET - 0.02, ay1, az1, cu1,
              outX, outZ,
              0.0,
              1.0
            )
          }
        }
      }
    }
  }

  // -------------------------------------------------------------------------
  // 2b. Av. Universidad slice outer curbs & raised sidewalks (south + north banks)
  // Closes the bare Esri z16 margin between `southRoad`/`northRoad` (+0.142 m)
  // and adjacent building facades while staying flush beneath bridge pavers (+0.298 m)
  // and opening cleanly at every vehicular bridge and non-Universidad OSM cross street.
  // -------------------------------------------------------------------------
  if (slice) {
    const cs = slice.crossSection
    const SLICE_ROAD_Y = 0.142
    const SLICE_SW_Y = 0.292 // 0.150 m curb height above road, 6 mm below bridge paver sidewalks (0.298)
    const SLICE_CURB_BOT = SLICE_ROAD_Y - 0.06
    const hwSlice = cs.roadHalfW
    const vehBridges = slice.bridges.filter((br) => br.kind === 'vehicular')

    const isInSliceVehBridge = (px: number, pz: number, extraPad = 0.04): boolean => {
      for (let bi = 0; bi < vehBridges.length; bi++) {
        const br = vehBridges[bi]
        const bhw = br.width * 0.5 + extraPad
        const bpts = br.pts
        for (let k = 0; k < bpts.length - 1; k++) {
          const [ax, az] = bpts[k]
          const [bx, bz] = bpts[k + 1]
          if (px < Math.min(ax, bx) - bhw || px > Math.max(ax, bx) + bhw) continue
          if (pz < Math.min(az, bz) - bhw || pz > Math.max(az, bz) + bhw) continue
          if (distToSeg(px, pz, ax, az, bx, bz) <= bhw) return true
        }
      }
      return false
    }

    const isInSlicePolyOnlyExclusion = (px: number, pz: number): boolean => {
      if (isInAlamedaExclusion(px, pz, 0.2)) return true
      if (isInsideSantaRosaFootprint(px, pz)) return true
      if (isInBQCurbExclusion(px, pz)) return true
      for (let i = 0; i < sliceExclusionPolys.length; i++) {
        const p = sliceExclusionPolys[i]
        if (px < p.box.minX - 1 || px > p.box.maxX + 1 || pz < p.box.minZ - 1 || pz > p.box.maxZ + 1) continue
        if (pointInPoly2D(px, pz, p.pts)) return true
      }
      const list = swExcludeGrid.get(`${Math.floor(px / ECELL)},${Math.floor(pz / ECELL)}`)
      if (list) {
        for (let i = 0; i < list.length; i++) {
          const ip = list[i]
          if (px < ip.box.minX || px > ip.box.maxX || pz < ip.box.minZ || pz > ip.box.maxZ) continue
          if (pointInPoly2D(px, pz, ip.pts)) return true
        }
      }
      return false
    }

    const isInNonUnivOsmRoad = (px: number, pz: number, shrinkM = 0.04): boolean => {
      const list = vehGrid.get(`${Math.floor(px / VCELL)},${Math.floor(pz / VCELL)}`)
      if (!list) return false
      for (let i = 0; i < list.length; i++) {
        const other = list[i]
        if (other.roadIdx < 0 || other.isVirtual) continue
        if (data.roads[other.roadIdx].n === 'Avenida Universidad') continue
        if (distToSeg(px, pz, other.x1, other.z1, other.x2, other.z2) < other.hw - shrinkM) {
          return true
        }
      }
      return false
    }

    const isSliceEdgeCurbBlocked = (px: number, pz: number): boolean =>
      isInSlicePolyOnlyExclusion(px, pz) ||
      isInSliceVehBridge(px, pz, 0.06) ||
      isInNonUnivOsmRoad(px, pz, 0.04)

    const isSliceOuterSwBlocked = (px: number, pz: number): boolean =>
      isInSlicePolyOnlyExclusion(px, pz) ||
      isInSliceVehBridge(px, pz, 0.02) ||
      isInNonUnivOsmRoad(px, pz, -0.04)

    const computePolyNormals = (pts: Vec2[]): [number, number][] => {
      const n = pts.length
      const norms: [number, number][] = new Array(n)
      for (let i = 0; i < n; i++) {
        let nx = 0
        let nz = 0
        if (i > 0) {
          const dx = pts[i][0] - pts[i - 1][0]
          const dz = pts[i][1] - pts[i - 1][1]
          const l = Math.hypot(dx, dz) || 1
          nx += -dz / l
          nz += dx / l
        }
        if (i < n - 1) {
          const dx = pts[i + 1][0] - pts[i][0]
          const dz = pts[i + 1][1] - pts[i][1]
          const l = Math.hypot(dx, dz) || 1
          nx += -dz / l
          nz += dx / l
        }
        const l = Math.hypot(nx, nz) || 1
        norms[i] = [nx / l, nz / l]
      }
      return norms
    }

    const sliceBanks: { pts: Vec2[]; side: 1 | -1 }[] = [
      { pts: slice.southRoad, side: 1 },
      { pts: slice.northRoad, side: -1 }
    ]

    for (const bank of sliceBanks) {
      const pts = bank.pts
      if (pts.length < 2) continue
      const side = bank.side
      const norms = computePolyNormals(pts)
      let runDist = 0
      const batter = 0.02

      for (let i = 0; i < pts.length - 1; i++) {
        const [x1, z1] = pts[i]
        const [x2, z2] = pts[i + 1]
        const dx = x2 - x1
        const dz = z2 - z1
        const len = Math.hypot(dx, dz)
        if (len < 0.2) continue
        const ux = dx / len
        const uz = dz / len
        const [n1x, n1z] = norms[i]
        const [n2x, n2z] = norms[i + 1]
        const out1x = n1x * side, out1z = n1z * side
        const out2x = n2x * side, out2z = n2z * side
        const midX = 0.5 * (x1 + x2)
        const midZ = 0.5 * (z1 + z2)
        const outMidX = 0.5 * (out1x + out2x)
        const outMidZ = 0.5 * (out1z + out2z)
        const inCentroS = isInsideCentroHistorico(midX + outMidX * 4.5, midZ + outMidZ * 4.5)
        const curbBucket: BucketKey = inCentroS ? 'curbCantera' : 'curbConcrete'
        const swBucket: BucketKey = inCentroS ? 'centroSw' : 'urbanSw'
        const curbU = inCentroS ? curbCanteraU : curbConcreteU
        const swScaleU = inCentroS ? centroSwScaleU : urbanSwScaleU
        const swScaleV = inCentroS ? centroSwScaleV : urbanSwScaleV
        const maxSwOuter = inCentroS ? 13.5 : 10.0

        const bufCurb = getBuf(midX, midZ, curbBucket)
        const bufSw = getBuf(midX, midZ, swBucket)
        const stepLen = 1.0
        const nSub = Math.max(1, Math.ceil(len / stepLen))
        const curbActive = new Uint8Array(nSub)
        const capEdgeD = new Float32Array(nSub + 1)

        const interpAt = (t: number) => {
          const px = x1 + dx * t
          const pz = z1 + dz * t
          const ox = out1x + (out2x - out1x) * t
          const oz = out1z + (out2z - out1z) * t
          const ol = Math.hypot(ox, oz) || 1
          return { px, pz, ox: ox / ol, oz: oz / ol }
        }

        for (let s = 0; s < nSub; s++) {
          const pM = interpAt((s + 0.5) / nSub)
          curbActive[s] = isSliceEdgeCurbBlocked(pM.px + pM.ox * hwSlice, pM.pz + pM.oz * hwSlice) ? 0 : 1
        }

        for (let s = 0; s <= nSub; s++) {
          const p = interpAt(s / nSub)
          const bx = p.px + p.ox * hwSlice
          const bz = p.pz + p.oz * hwSlice
          let outer = CURB_CAP_WIDTH
          const marchStep = 0.5
          for (let test = CURB_CAP_WIDTH + marchStep; test <= maxSwOuter + 0.001; test += marchStep) {
            if (isSliceOuterSwBlocked(bx + p.ox * test, bz + p.oz * test)) {
              const half = test - marchStep * 0.5
              if (!isSliceOuterSwBlocked(bx + p.ox * half, bz + p.oz * half)) {
                outer = half
              }
              break
            }
            outer = test
          }
          capEdgeD[s] = outer
        }

        for (let s = 0; s < nSub; s++) {
          if (!curbActive[s]) continue
          const t0 = s / nSub
          const t1 = (s + 1) / nSub
          const p0 = interpAt(t0)
          const p1 = interpAt(t1)
          const ax = p0.px + p0.ox * hwSlice, az = p0.pz + p0.oz * hwSlice
          const bx = p1.px + p1.ox * hwSlice, bz = p1.pz + p1.oz * hwSlice

          const g0 = sampleY(ax, az)
          const g1 = sampleY(bx, bz)
          const rY0 = g0 + SLICE_CURB_BOT
          const rY1 = g1 + SLICE_CURB_BOT
          const sY0 = g0 + SLICE_SW_Y
          const sY1 = g1 + SLICE_SW_Y
          const u0 = (runDist + t0 * len) / curbU
          const u1 = (runDist + t1 * len) / curbU

          // Vertical curb face facing back into the road
          pushVerticalQuad(
            bufCurb,
            ax, rY0, sY0, az, u0,
            bx, rY1, sY1, bz, u1,
            -p0.ox, -p0.oz,
            0.0,
            1.0
          )

          // Top beveled curb cap (`0.22 m` wide)
          const cx0 = ax + p0.ox * batter, cz0 = az + p0.oz * batter
          const cx1 = bx + p1.ox * batter, cz1 = bz + p1.oz * batter
          const cap0x = ax + p0.ox * CURB_CAP_WIDTH, cap0z = az + p0.oz * CURB_CAP_WIDTH
          const cap1x = bx + p1.ox * CURB_CAP_WIDTH, cap1z = bz + p1.oz * CURB_CAP_WIDTH
          const capY0 = sY0 + 0.003
          const capY1 = sY1 + 0.003
          if (side > 0) {
            pushUpQuad(bufCurb, cx0, capY0, cz0, u0, 0.87, cap0x, capY0, cap0z, u0, 0.99, cx1, capY1, cz1, u1, 0.87, cap1x, capY1, cap1z, u1, 0.99)
          } else {
            pushUpQuad(bufCurb, cap0x, capY0, cap0z, u0, 0.99, cx0, capY0, cz0, u0, 0.87, cap1x, capY1, cap1z, u1, 0.99, cx1, capY1, cz1, u1, 0.87)
          }

          // Vertical end-caps where curb opens into cross streets / bridges
          if (s === 0 || !curbActive[s - 1]) {
            pushVerticalQuad(bufCurb, ax, rY0, sY0, az, 0.0, cap0x, rY0, sY0, cap0z, CURB_CAP_WIDTH / curbU, -ux, -uz, 0.0, 1.0)
          }
          if (s === nSub - 1 || !curbActive[s + 1]) {
            pushVerticalQuad(bufCurb, bx, rY1, sY1, bz, 0.0, cap1x, rY1, sY1, cap1z, CURB_CAP_WIDTH / curbU, ux, uz, 0.0, 1.0)
          }

          // Raised sidewalk apron behind curb cap up to adjacent building facades
          const ox0 = Math.max(CURB_CAP_WIDTH, capEdgeD[s])
          const ox1 = Math.max(CURB_CAP_WIDTH, capEdgeD[s + 1])
          if (ox0 > CURB_CAP_WIDTH + 0.04 || ox1 > CURB_CAP_WIDTH + 0.04) {
            const sx0out = ax + p0.ox * ox0, sz0out = az + p0.oz * ox0
            const sx1out = bx + p1.ox * ox1, sz1out = bz + p1.oz * ox1
            const sy0in = sampleY(cap0x, cap0z) + SLICE_SW_Y
            const sy1in = sampleY(cap1x, cap1z) + SLICE_SW_Y
            const sy0out = sampleY(sx0out, sz0out) + SLICE_SW_Y
            const sy1out = sampleY(sx1out, sz1out) + SLICE_SW_Y
            const [ui0, vi0] = swWorldUv(cap0x, cap0z, swScaleU, swScaleV)
            const [ui1, vi1] = swWorldUv(cap1x, cap1z, swScaleU, swScaleV)
            const [uo0, vo0] = swWorldUv(sx0out, sz0out, swScaleU, swScaleV)
            const [uo1, vo1] = swWorldUv(sx1out, sz1out, swScaleU, swScaleV)
            if (side > 0) {
              pushUpQuad(bufSw, cap0x, sy0in, cap0z, ui0, vi0, sx0out, sy0out, sz0out, uo0, vo0, cap1x, sy1in, cap1z, ui1, vi1, sx1out, sy1out, sz1out, uo1, vo1)
            } else {
              pushUpQuad(bufSw, sx0out, sy0out, sz0out, uo0, vo0, cap0x, sy0in, cap0z, ui0, vi0, sx1out, sy1out, sz1out, uo1, vo1, cap1x, sy1in, cap1z, ui1, vi1)
            }
          }
        }
        runDist += len
      }
    }
  }

  // -------------------------------------------------------------------------
  // 3. Build merged static BufferGeometries per (chunk, material)
  // -------------------------------------------------------------------------
  const bucketMaterial: Record<BucketKey, THREE.Material> = {
    adoquin: entries.adoquin.mat,
    asphalt: entries.asphalt.mat,
    centroSw: entries.centroSw.mat,
    urbanSw: entries.urbanSw.mat,
    pedCantera: entries.pedCantera.mat,
    curbCantera: entries.curbCantera.mat,
    curbConcrete: entries.curbConcrete.mat,
    dashes: dashMat
  }

  let meshCount = 0
  let triCount = 0

  for (const chunk of chunks.values()) {
    for (const key of Object.keys(chunk) as BucketKey[]) {
      const buf = chunk[key]
      if (buf.pos.length === 0) continue
      const geo = new THREE.BufferGeometry()
      geo.setAttribute('position', new THREE.Float32BufferAttribute(buf.pos, 3))
      geo.setAttribute('uv', new THREE.Float32BufferAttribute(buf.uv, 2))
      geo.setAttribute('normal', new THREE.Float32BufferAttribute(buf.norm, 3))
      geo.computeBoundingBox()
      geo.computeBoundingSphere()

      const mesh = new THREE.Mesh(geo, bucketMaterial[key])
      mesh.castShadow = false
      mesh.receiveShadow = true
      mesh.matrixAutoUpdate = false
      mesh.updateMatrix()
      mesh.userData.noPs1Snap = true
      group.add(mesh)
      meshCount++
      triCount += buf.pos.length / 9
    }
  }

  // -------------------------------------------------------------------------
  // Wetness / weather response (seco / damp / sunshower)
  // -------------------------------------------------------------------------
  const allEntries = Object.values(entries)
  const setWetness = (rawW: number) => {
    const w = Math.max(0, Math.min(1, rawW))
    for (let i = 0; i < allEntries.length; i++) {
      const e = allEntries[i]
      e.mat.color.copy(e.dryCol).lerp(e.wetCol, w)
      e.mat.roughness = e.dryRough + (e.wetRough - e.dryRough) * w
      e.mat.envMapIntensity = e.dryEnv + (e.wetEnv - e.dryEnv) * w
    }
    dashMat.color.copy(dashDryCol).lerp(dashWetCol, w)
  }
  const setSurfaceMode = (mode: SurfaceMode) => {
    setWetness(mode === 'damp' ? 0.55 : 0.0)
  }
  setWetness(0)

  return {
    group,
    setSurfaceMode,
    setWetness,
    stats: {
      chunks: chunks.size,
      meshes: meshCount,
      triangles: Math.round(triCount),
      pbrActive: pbr !== null
    }
  }
}
