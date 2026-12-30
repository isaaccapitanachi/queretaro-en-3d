import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { TimeOfDay, Vec2 } from './types'
import type { ColliderShape } from './city'
import {
  cloneDualTexture,
  registerDualTexture,
  type PbrMaterialLibrary,
  type StreetMaterialLibrary
} from './pbrTextures'
import { loadPbrGlb } from './glbLoader'

// ---------------------------------------------------------------------------
// Data contract (`public/data/bq_calesa.json`, ~8.6 KiB)
// ---------------------------------------------------------------------------

export interface BqCalesaData {
  meta: {
    id: string
    riverLengthM: number
    source: string
    zeroGoogleData: boolean
  }
  river: {
    pts: Vec2[]
    trenchPoly: Vec2[]
    trenchTopHalfW: number
    waterHalfW: number
    floorOff: number
    waterOff: number
    wallThick: number
    culvertEastExit: {
      x: number
      z: number
      dirX: number
      dirZ: number
      width: number
    }
  }
  bridge: {
    name: string
    pts: Vec2[]
    width: number
    sidewalkW: number
  }
  plaza: {
    poly: Vec2[]
    apronPts: Vec2[]
    yellowCurbs: Vec2[][]
  }
  extraRoads: {
    avDelRioPoniente: { pts: Vec2[]; width: number }
    underViaductWbLink: { pts: Vec2[]; width: number }
  }
  planters: {
    id: string
    kind: string
    wallH: number
    poly: Vec2[]
  }[]
  crosswalks: {
    id: string
    cx: number
    cz: number
    dirX: number
    dirZ: number
    len: number
    w: number
  }[]
  calesaSign: {
    id: string
    x: number
    z: number
    poleX: number
    poleZ: number
    yaw: number
    clearH: number
    lineTop: string
    bandYellow: string
  }
  calesaRightSignal: {
    x: number
    z: number
    yaw: number
    state: 'red' | 'green'
  }
  vLamps: { x: number; z: number; yaw: number }[]
  colonialLamps: { x: number; z: number; yaw: number }[]
  conicalBollards: Vec2[]
  slimBollards: Vec2[]
  trees: { x: number; z: number; sp: 'willow' | 'laurel' | 'jacaranda'; s: number; y: number }[]
  agaves: [number, number, number][]
  deckPoly: Vec2[]
}

export interface BqCalesaHelpers {
  trenchPoly: Vec2[]
  skipPoly: Vec2[]
  isInsideRiver: (x: number, z: number) => boolean
  shouldSkipLegacyTree: (x: number, z: number) => boolean
  cutoutGroundGeometry: (
    geo: THREE.BufferGeometry,
    sampleY: (x: number, z: number) => number,
    groundSinkM?: number
  ) => void
}

export interface BqCalesaWorld {
  group: THREE.Group
  ready: Promise<void>
  update: (timeSec: number, timeOfDay: TimeOfDay) => void
  setWetness: (w: number) => void
  colliders: ColliderShape[]
}

// ---------------------------------------------------------------------------
// 2D geometry helpers
// ---------------------------------------------------------------------------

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

function pointInPoly2D(px: number, pz: number, poly: Vec2[]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], zi = poly[i][1]
    const xj = poly[j][0], zj = poly[j][1]
    const intersect = zi > pz !== zj > pz && px < ((xj - xi) * (pz - zi)) / (zj - zi + 1e-12) + xi
    if (intersect) inside = !inside
  }
  return inside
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
  return { x: pts[i][0] + dx * t, z: pts[i][1] + dz * t, tx: dx / L, tz: dz / L }
}

/** Subdivides a polyline and gently rounds interior bends while pinning endpoints. */
function smoothRiverPolyline(pts: Vec2[], stepM = 6.0): Vec2[] {
  if (pts.length < 2) return pts
  const cum = polylineCumLen(pts)
  const total = cum[cum.length - 1]
  const n = Math.max(4, Math.ceil(total / stepM))
  const resampled: Vec2[] = []
  for (let i = 0; i <= n; i++) {
    const s = samplePolylineAt(pts, cum, (i / n) * total)
    resampled.push([s.x, s.z])
  }
  let cur = resampled
  for (let pass = 0; pass < 2; pass++) {
    const nxt: Vec2[] = [cur[0]]
    for (let i = 1; i < cur.length - 1; i++) {
      nxt.push([
        0.2 * cur[i - 1][0] + 0.6 * cur[i][0] + 0.2 * cur[i + 1][0],
        0.2 * cur[i - 1][1] + 0.6 * cur[i][1] + 0.2 * cur[i + 1][1]
      ])
    }
    nxt.push(cur[cur.length - 1])
    cur = nxt
  }
  return cur
}

function clipPolylineByFn(pts: Vec2[], isSafe: (x: number, z: number) => boolean, minLen = 1.0): Vec2[][] {
  if (pts.length < 2) return []
  const cum = polylineCumLen(pts)
  const total = cum[cum.length - 1]
  if (total < 0.25) return []
  const step = 0.4
  const nSteps = Math.max(2, Math.ceil(total / step))
  const samples: { x: number; z: number; safe: boolean }[] = []
  for (let i = 0; i <= nSteps; i++) {
    const s = samplePolylineAt(pts, cum, (i / nSteps) * total)
    samples.push({ x: s.x, z: s.z, safe: isSafe(s.x, s.z) })
  }
  const bisect = (ax: number, az: number, bx: number, bz: number, safeA: boolean): Vec2 => {
    let lo = 0
    let hi = 1
    for (let it = 0; it < 10; it++) {
      const m = 0.5 * (lo + hi)
      const mx = ax + (bx - ax) * m
      const mz = az + (bz - az) * m
      if (isSafe(mx, mz) === safeA) lo = m
      else hi = m
    }
    const t = safeA ? lo : hi
    return [ax + (bx - ax) * t, az + (bz - az) * t]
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
    if (prev.safe && s.safe) cur!.push([s.x, s.z])
    else if (prev.safe && !s.safe) {
      cur!.push(bisect(prev.x, prev.z, s.x, s.z, true))
      runs.push(cur!)
      cur = null
    } else if (!prev.safe && s.safe) {
      cur = [bisect(prev.x, prev.z, s.x, s.z, false), [s.x, s.z]]
    }
  }
  if (cur) runs.push(cur)
  return runs.filter((r) => r.length >= 2 && polylineCumLen(r)[r.length - 1] >= minLen)
}

function makeColliderPoly(pts: Vec2[]): ColliderShape {
  const b = polyBounds(pts)
  return { kind: 'poly', pts, minX: b.minX, maxX: b.maxX, minZ: b.minZ, maxZ: b.maxZ }
}

function makeColliderCircle(x: number, z: number, r: number): ColliderShape {
  return { kind: 'circle', x, z, r, minX: x - r, maxX: x + r, minZ: z - r, maxZ: z + r }
}

// ---------------------------------------------------------------------------
// Watertight DEM terrain cutout helper (disjoint from universidadSlice column!)
// ---------------------------------------------------------------------------

function cutoutCalesaGroundGeometry(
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

  // Exact same DEM sub-grid constants as `terrain.ts` / `universidadSlice.ts`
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
      if (distToPolyline(cx, cz, riverPts) <= nearThresh) {
        const k = cellKey(ix, iz)
        cellMask.add(k)
        markedCells.push([ix, iz])
      }
    }
  }
  if (cellMask.size === 0) return

  // Eliminate diagonal pinches so outer rim forms one clean closed loop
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
    const isInterior =
      Math.max(x0, x1, x2) - Math.min(x0, x1, x2) < 60 &&
      Math.max(z0, z1, z2) - Math.min(z0, z1, z2) < 60
    let drop = false
    if (isInterior) {
      const cx = (x0 + x1 + x2) / 3
      const cz = (z0 + z1 + z2) / 3
      drop = cellMask.has(cellKey(Math.floor((cx - xMin) / sdx), Math.floor((cz - zMin) / sdz)))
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

export function createBqCalesaHelpers(data: BqCalesaData): BqCalesaHelpers {
  const trenchB = polyBounds(data.river.trenchPoly)
  const plazaB = polyBounds(data.plaza.poly)
  const skipPoly: Vec2[] = data.river.trenchPoly

  const isInsideRiver = (x: number, z: number) => {
    if (x < trenchB.minX - 1 || x > trenchB.maxX + 1 || z < trenchB.minZ - 1 || z > trenchB.maxZ + 1) return false
    return pointInPoly2D(x, z, data.river.trenchPoly)
  }

  const shouldSkipLegacyTree = (x: number, z: number) => {
    if (isInsideRiver(x, z)) return true
    if (distToPolyline(x, z, data.river.pts) < data.river.trenchTopHalfW + 3.2) return true
    if (x >= plazaB.minX && x <= plazaB.maxX && z >= plazaB.minZ && z <= plazaB.maxZ) {
      if (pointInPoly2D(x, z, data.plaza.poly)) return true
    }
    for (const pl of data.planters) {
      const b = polyBounds(pl.poly)
      if (x >= b.minX - 1 && x <= b.maxX + 1 && z >= b.minZ - 1 && z <= b.maxZ + 1) {
        if (pointInPoly2D(x, z, pl.poly)) return true
      }
    }
    return false
  }

  return {
    trenchPoly: data.river.trenchPoly,
    skipPoly,
    isInsideRiver,
    shouldSkipLegacyTree,
    cutoutGroundGeometry: (geo, sampleY, groundSinkM = 0.22) =>
      cutoutCalesaGroundGeometry(
        geo,
        data.river.trenchPoly,
        data.river.pts,
        data.river.trenchTopHalfW,
        sampleY,
        groundSinkM
      )
  }
}

// ---------------------------------------------------------------------------
// Procedural HD-first -> PS1-derived CanvasTextures (dual registered!)
// ---------------------------------------------------------------------------

function createCalesaSignTexture(lineTop: string, bandYellow: string): THREE.CanvasTexture {
  const w = 512
  const h = 256
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  const ctx = c.getContext('2d')!

  // SCT Mexico green highway background
  ctx.fillStyle = '#0f6b3d'
  ctx.fillRect(0, 0, w, h)

  // Subtle metallic/reflective micro-texture
  ctx.fillStyle = 'rgba(255,255,255,0.03)'
  for (let y = 0; y < h; y += 6) ctx.fillRect(0, y, w, 2)

  // Outer white SCT frame border around upper green panel
  const pad = 10
  const bandH = 66
  const greenH = h - bandH
  ctx.strokeStyle = '#f4f3ee'
  ctx.lineWidth = 7
  ctx.strokeRect(pad, pad, w - pad * 2, greenH - pad * 1.6)

  // Yellow bottom destination band
  ctx.fillStyle = '#e0bc1c'
  ctx.fillRect(0, greenH, w, bandH)
  ctx.fillStyle = '#151815'
  ctx.fillRect(0, greenH, w, 4)

  // Crisp left-arrow + highway text (left-to-right, upright, NEVER mirrored!)
  ctx.fillStyle = '#f8f7f2'
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'center'

  const label = lineTop.replace(/^←\s*/, '').trim()
  // Hand-drawn bold SCT left arrow
  const ax = 42
  const ay = greenH * 0.48
  ctx.beginPath()
  ctx.moveTo(ax, ay)
  ctx.lineTo(ax + 38, ay - 30)
  ctx.lineTo(ax + 38, ay - 12)
  ctx.lineTo(ax + 78, ay - 12)
  ctx.lineTo(ax + 78, ay + 12)
  ctx.lineTo(ax + 38, ay + 12)
  ctx.lineTo(ax + 38, ay + 30)
  ctx.closePath()
  ctx.fill()

  ctx.font = 'bold 42px "Arial Narrow", "Helvetica Neue", Arial, sans-serif'
  ctx.fillText(label, w * 0.58, greenH * 0.49)

  // Yellow band text
  ctx.fillStyle = '#141714'
  ctx.font = 'bold 31px "Arial Narrow", "Helvetica Neue", Arial, sans-serif'
  ctx.fillText(bandYellow, w * 0.5, greenH + bandH * 0.54)

  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = THREE.ClampToEdgeWrapping
  tex.wrapT = THREE.ClampToEdgeWrapping
  return registerDualTexture(tex)
}

function createCrosswalkTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 256
  c.height = 128
  const ctx = c.getContext('2d')!
  ctx.clearRect(0, 0, 256, 128)
  ctx.fillStyle = 'rgba(242,238,228,0.90)'
  for (let x = 14; x < 244; x += 36) ctx.fillRect(x, 12, 20, 104)
  // Subtle wheel wear bands
  ctx.fillStyle = 'rgba(60,62,65,0.22)'
  ctx.fillRect(0, 32, 256, 14)
  ctx.fillRect(0, 82, 256, 14)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.wrapS = THREE.ClampToEdgeWrapping
  tex.wrapT = THREE.ClampToEdgeWrapping
  return registerDualTexture(tex)
}

function createLawnTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas')
  c.width = 256
  c.height = 256
  const ctx = c.getContext('2d')!
  ctx.fillStyle = '#4e6c38'
  ctx.fillRect(0, 0, 256, 256)
  let seed = 99123
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0
    return seed / 4294967296
  }
  for (let i = 0; i < 4200; i++) {
    const p = rand()
    ctx.fillStyle = p < 0.36 ? 'rgba(54,78,36,0.30)' : p < 0.72 ? 'rgba(98,128,58,0.26)' : 'rgba(130,114,72,0.18)'
    const r = 1 + rand() * 3.8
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
  g.addColorStop(0.0, 'rgba(255,226,158,0.95)')
  g.addColorStop(0.32, 'rgba(255,188,82,0.46)')
  g.addColorStop(0.7, 'rgba(255,152,48,0.12)')
  g.addColorStop(1.0, 'rgba(255,120,25,0.0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 64, 64)
  const tex = new THREE.CanvasTexture(c)
  tex.colorSpace = THREE.SRGBColorSpace
  return registerDualTexture(tex)
}

// ---------------------------------------------------------------------------
// Reusable geometry builders (verified outward/+Y winding)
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
  u1 = 1
): THREE.BufferGeometry {
  const norms = polylineNormals(pts)
  const cum = polylineCumLen(pts)
  const pos: number[] = []
  const uv: number[] = []

  const vAt = (i: number) => {
    const [x, z] = pts[i]
    const [nx, nz] = norms[i]
    const cy = sampleY(x, z)
    return {
      lx: x + nx * leftOff, ly: cy + leftYOff, lz: z + nz * leftOff,
      rx: x + nx * rightOff, ry: cy + rightYOff, rz: z + nz * rightOff,
      v: cum[i] / vScale
    }
  }
  for (let i = 0; i < pts.length - 1; i++) {
    const a = vAt(i)
    const b = vAt(i + 1)
    pos.push(
      a.lx, a.ly, a.lz, a.rx, a.ry, a.rz, b.rx, b.ry, b.rz,
      a.lx, a.ly, a.lz, b.rx, b.ry, b.rz, b.lx, b.ly, b.lz
    )
    uv.push(u0, a.v, u1, a.v, u1, b.v, u0, a.v, u1, b.v, u0, b.v)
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
  uScale = 1.0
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
      lx: x - nx * halfW, lz: z - nz * halfW,
      rx: x + nx * halfW, rz: z + nz * halfW,
      yb: gy + yBot, yt: gy + yTop, v: cum[i] / vScale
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

function buildPolygonTopGeo(
  poly: Vec2[],
  yOff: number,
  sampleY: (x: number, z: number) => number,
  uvScale = 4.0
): THREE.BufferGeometry | null {
  if (poly.length < 3) return null
  const pts2 = poly.map(([x, z]) => new THREE.Vector2(x, -z))
  if (THREE.ShapeUtils.isClockWise(pts2)) pts2.reverse()
  const geo = new THREE.ShapeGeometry(new THREE.Shape(pts2))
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
  return geo
}

function buildPolygonSkirtGeo(
  poly: Vec2[],
  yBot: number,
  yTop: number,
  sampleY: (x: number, z: number) => number,
  uvScale = 3.2
): THREE.BufferGeometry {
  const pos: number[] = []
  const uv: number[] = []
  const n = poly.length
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
    const v1 = Math.max(0.15, (yTop - yBot) / uvScale)
    pos.push(
      a[0], ya + yBot, a[1], b[0], yb + yBot, b[1], b[0], yb + yTop, b[1],
      a[0], ya + yBot, a[1], b[0], yb + yTop, b[1], a[0], ya + yTop, a[1]
    )
    uv.push(u0, 0, u1, 0, u1, v1, u0, 0, u1, v1, u0, v1)
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geo.computeVertexNormals()
  return geo
}

function createFountainGrassGeometry(): THREE.BufferGeometry {
  const pos: number[] = []
  const uv: number[] = []
  const blades = 7
  for (let b = 0; b < blades; b++) {
    const a = (b / blades) * Math.PI * 2 + (b % 2) * 0.25
    const dx = Math.cos(a), dz = Math.sin(a)
    const px = -dz, pz = dx
    const h = 0.44 + ((b * 13) % 7) * 0.045
    const reach = 0.28 + ((b * 17) % 5) * 0.045
    const w0 = 0.044, w1 = 0.026
    const x0 = dx * 0.03, y0 = 0, z0 = dz * 0.03
    const x1 = dx * reach * 0.52, y1 = h * 0.72, z1 = dz * reach * 0.52
    const x2 = dx * reach, y2 = h * 0.92, z2 = dz * reach
    pos.push(
      x0 - px * w0, y0, z0 - pz * w0, x0 + px * w0, y0, z0 + pz * w0, x1 + px * w1, y1, z1 + pz * w1,
      x0 - px * w0, y0, z0 - pz * w0, x1 + px * w1, y1, z1 + pz * w1, x1 - px * w1, y1, z1 - pz * w1,
      x1 - px * w1, y1, z1 - pz * w1, x1 + px * w1, y1, z1 + pz * w1, x2, y2, z2
    )
    uv.push(0, 0, 1, 0, 1, 0.6, 0, 0, 1, 0.6, 0, 0.6, 0, 0.6, 1, 0.6, 0.5, 1)
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geo.computeVertexNormals()
  return geo
}

function createAgaveRosetteGeometry(): THREE.BufferGeometry {
  const parts: THREE.BufferGeometry[] = []
  const rings: [number, number, number, number][] = [
    [9, 0.30, 0.95, 0.14], // outer splayed leaves
    [7, 0.72, 0.80, 0.12], // mid ring
    [5, 1.15, 0.58, 0.09]  // inner upright spears
  ]
  for (const [count, pitch, len, w] of rings) {
    for (let i = 0; i < count; i++) {
      const yaw = (i / count) * Math.PI * 2 + pitch * 0.9
      const blade = new THREE.ConeGeometry(w, len, 4)
      blade.scale(1.0, 1.0, 0.28)
      blade.translate(0, len * 0.5, 0)
      blade.rotateX(Math.PI * 0.5 - pitch)
      blade.rotateY(yaw)
      const ni = blade.index ? blade.toNonIndexed() : blade
      blade.dispose()
      parts.push(ni)
    }
  }
  const merged = mergeGeometries(parts, false)!
  for (const p of parts) p.dispose()
  merged.computeVertexNormals()
  return merged
}

/** Single twin-arm V-shaped highway lamp steel geometry (base Y=0, height ~8.3 m). */
function createVLampPoleGeometry(): THREE.BufferGeometry {
  const parts: THREE.BufferGeometry[] = []
  const push = (g: THREE.BufferGeometry) => {
    const ni = g.index ? g.toNonIndexed() : g
    if (ni !== g) g.dispose()
    parts.push(ni)
  }
  // Base flange + collar
  const base = new THREE.CylinderGeometry(0.18, 0.22, 0.26, 7)
  base.translate(0, 0.13, 0)
  push(base)
  // Tapered main mast
  const mast = new THREE.CylinderGeometry(0.068, 0.115, 6.2, 7)
  mast.translate(0, 3.25, 0)
  push(mast)
  // Symmetrical V-arms sweeping out to ±1.75 m, height ~8.2 m
  for (const sgn of [-1, 1]) {
    const lower = new THREE.CylinderGeometry(0.042, 0.058, 2.25, 6)
    lower.rotateZ(sgn * -0.56)
    lower.translate(sgn * 0.58, 7.12, 0)
    push(lower)
    const upper = new THREE.CylinderGeometry(0.036, 0.042, 1.05, 6)
    upper.rotateZ(sgn * -1.18)
    upper.translate(sgn * 1.48, 8.15, 0)
    push(upper)
    // Sleek flat LED head housing
    const head = new THREE.BoxGeometry(0.58, 0.10, 0.26)
    head.translate(sgn * 1.98, 8.32, 0)
    push(head)
  }
  const merged = mergeGeometries(parts, false)!
  for (const p of parts) p.dispose()
  merged.computeVertexNormals()
  return merged
}

/** Single-sided front-facing green LED lens pair matching the V-lamp arms. */
function createVLampBulbGeometry(): THREE.BufferGeometry {
  const parts: THREE.BufferGeometry[] = []
  for (const sgn of [-1, 1]) {
    const lens = new THREE.BoxGeometry(0.46, 0.05, 0.20)
    lens.translate(sgn * 1.98, 8.26, 0)
    parts.push(lens.index ? lens.toNonIndexed() : lens)
    if (lens.index) lens.dispose()
  }
  const merged = mergeGeometries(parts, false)!
  for (const p of parts) p.dispose()
  return merged
}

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
    inst.matrixAutoUpdate = false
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
// Main builder: under-viaduct BQ x Universidad + Río Querétaro en Colonia Calesa
// ---------------------------------------------------------------------------

export function buildBqCalesaZone(
  data: BqCalesaData,
  sampleY: (x: number, z: number) => number,
  pbrLib: PbrMaterialLibrary,
  streetPbrLib?: StreetMaterialLibrary | null
): BqCalesaWorld {
  const group = new THREE.Group()
  group.name = 'BqCalesaZone'
  const colliders: ColliderShape[] = []

  // ---------------- Shared Dual HD <-> PS1 PBR Materials ----------------
  const riv = smoothRiverPolyline(data.river.pts, 6.0)
  const tHalf = data.river.trenchTopHalfW
  const wHalf = data.river.waterHalfW
  const floorY = data.river.floorOff
  const waterY = data.river.waterOff

  const stoneWarmMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.stone.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(1.2, 1.2),
    color: 0xd0c2ab, // Photo 4 warm limestone masonry
    roughness: 0.90,
    metalness: 0.03,
    side: THREE.DoubleSide
  })

  const stoneDarkPlanterMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.stone.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(1.3, 1.3),
    color: 0x767066, // Photos 1 & 3 dark basaltic masonry planters
    roughness: 0.92,
    metalness: 0.04,
    side: THREE.DoubleSide
  })

  const albardonMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.plaster.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.plaster.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.plaster.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.65, 0.65),
    color: 0xddd2b4, // Photo 4 cream/ochre coping stone
    roughness: 0.78,
    metalness: 0.02
  })

  const yellowCurbMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.plaster.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.plaster.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.plaster.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.6, 0.6),
    color: 0xd9a11e, // Photo 1 & 4 worn yellow curb paint
    roughness: 0.76,
    metalness: 0.02
  })

  const concreteMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.plaster.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.plaster.normalMap, 1, 1),
    color: 0xa5a29a,
    roughness: 0.86,
    metalness: 0.02
  })

  const ironMat = new THREE.MeshStandardMaterial({
    color: 0x1d2022,
    roughness: 0.44,
    metalness: 0.72
  })

  const galvSteelMat = new THREE.MeshStandardMaterial({
    color: 0x9ca2a8,
    roughness: 0.40,
    metalness: 0.68
  })

  const riverBedMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 1, 1),
    color: 0x2e3521,
    roughness: 0.96,
    metalness: 0.0
  })

  const riprapMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.stone.map, 0.6, 0.6),
    normalMap: cloneDualTexture(pbrLib.stone.normalMap, 0.6, 0.6),
    color: 0x625a4e,
    roughness: 0.88,
    metalness: 0.05
  })

  const headwallDarkMat = new THREE.MeshStandardMaterial({
    color: 0x131712,
    roughness: 0.98,
    side: THREE.DoubleSide
  })

  const waterNormal = cloneDualTexture(pbrLib.waterNormal, 2.0, 14.0)
  const waterMat = new THREE.MeshPhysicalMaterial({
    color: 0x314a29,
    roughness: 0.28,
    metalness: 0.08,
    clearcoat: 0.26,
    clearcoatRoughness: 0.34,
    envMapIntensity: 0.56,
    normalMap: waterNormal,
    normalScale: new THREE.Vector2(0.55, 0.55),
    transparent: true,
    opacity: 0.94,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1
  })

  // Reuse `pbrLib.pavers` tinted bright warm limestone-grey (matches Photo 4 stamped grey plaza
  // from BOTH street level and aerial view — avoids dark brown terracotta porphyry tint!)
  const plazaMat = new THREE.MeshStandardMaterial({
    map: cloneDualTexture(pbrLib.pavers.map, 1, 1),
    normalMap: cloneDualTexture(pbrLib.pavers.normalMap, 1, 1),
    roughnessMap: cloneDualTexture(pbrLib.pavers.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.75, 0.75),
    color: 0xd8d4cb,
    roughness: 0.84,
    metalness: 0.02,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1
  })

  // Clean continuous concrete/gravel pad under viaduct & medians (y = +0.008 m, BELOW streetSurfaces +0.020 m!)
  const underPadMat = new THREE.MeshStandardMaterial({
    map: streetPbrLib ? cloneDualTexture(streetPbrLib.urbanSidewalk.map, 1, 1) : cloneDualTexture(pbrLib.pavers.map, 1, 1),
    normalMap: streetPbrLib ? cloneDualTexture(streetPbrLib.urbanSidewalk.normalMap, 1, 1) : cloneDualTexture(pbrLib.pavers.normalMap, 1, 1),
    roughnessMap: streetPbrLib ? cloneDualTexture(streetPbrLib.urbanSidewalk.roughnessMap, 1, 1) : cloneDualTexture(pbrLib.pavers.roughnessMap, 1, 1),
    normalScale: new THREE.Vector2(0.55, 0.55),
    color: 0xbcb8af,
    roughness: 0.88,
    metalness: 0.02,
    polygonOffset: true,
    polygonOffsetFactor: 1,
    polygonOffsetUnits: 1
  })

  const extraRoadMat = new THREE.MeshStandardMaterial({
    map: streetPbrLib ? cloneDualTexture(streetPbrLib.urbanAsphalt.map, 1, 1) : undefined,
    normalMap: cloneDualTexture((streetPbrLib?.urbanAsphalt.normalMap ?? pbrLib.asphalt.normalMap), 1, 1),
    roughnessMap: cloneDualTexture((streetPbrLib?.urbanAsphalt.roughnessMap ?? pbrLib.asphalt.roughnessMap), 1, 1),
    normalScale: new THREE.Vector2(0.65, 0.65),
    color: streetPbrLib ? 0xb8bbc0 : 0x45484e,
    roughness: 0.82,
    metalness: 0.04,
    polygonOffset: true,
    polygonOffsetFactor: -3,
    polygonOffsetUnits: -3
  })

  const soilMat = new THREE.MeshStandardMaterial({ color: 0x3b2f23, roughness: 0.98, metalness: 0.0 })
  const lawnMat = new THREE.MeshStandardMaterial({
    map: createLawnTexture(),
    color: 0xd8e2c6,
    roughness: 0.94,
    metalness: 0.0,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1
  })

  const crosswalkMat = new THREE.MeshStandardMaterial({
    map: createCrosswalkTexture(),
    transparent: true,
    depthWrite: false,
    roughness: 0.85,
    polygonOffset: true,
    polygonOffsetFactor: -6,
    polygonOffsetUnits: -6
  })

  // GPU wind-swaying ornamental grasses (same pattern as universidadSlice.ts)
  const grassWindUniform = { value: 0 }
  const grassBladeMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    roughness: 0.78,
    metalness: 0.0,
    side: THREE.DoubleSide
  })
  grassBladeMat.customProgramCacheKey = () => 'bq-calesa-grass-wind-v1'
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
      transformed.x += sin(uGrassTime * 1.55 + instPhase) * 0.042 * swayW;`
    )
  }

  const shrubMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.88, metalness: 0.0 })
  const flowerMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.72, metalness: 0.0 })
  const agaveMat = new THREE.MeshStandardMaterial({ color: 0x5c7d4d, roughness: 0.74, metalness: 0.02, side: THREE.DoubleSide })

  const vLampBulbMat = new THREE.MeshStandardMaterial({
    color: 0xe6e4dc,
    emissive: new THREE.Color('#ffd38a'),
    emissiveIntensity: 0.1,
    roughness: 0.25
  })
  const lampHaloMat = new THREE.MeshBasicMaterial({
    map: createLampGlowTexture(),
    color: 0xffd07a,
    transparent: true,
    opacity: 0.0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide
  })

  // ---------------- Static geometry batcher (~12 merged draw calls!) ----------------
  interface Bucket {
    mat: THREE.Material
    castShadow: boolean
    receiveShadow: boolean
    noPs1Snap: boolean
    geos: THREE.BufferGeometry[]
  }
  const buckets = new Map<string, Bucket>()
  const normalizeGeo = (src: THREE.BufferGeometry): THREE.BufferGeometry => {
    const g = src.index ? src.toNonIndexed() : src.clone()
    if (!g.getAttribute('normal')) g.computeVertexNormals()
    if (!g.getAttribute('uv')) {
      g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(g.getAttribute('position').count * 2), 2))
    }
    for (const k of Object.keys(g.attributes)) {
      if (k !== 'position' && k !== 'normal' && k !== 'uv') g.deleteAttribute(k)
    }
    return g
  }
  const pushGeo = (
    key: string,
    mat: THREE.Material,
    src: THREE.BufferGeometry,
    opts?: { matrix?: THREE.Matrix4; castShadow?: boolean; receiveShadow?: boolean; noPs1Snap?: boolean }
  ) => {
    const cast = Boolean(opts?.castShadow)
    const recv = opts?.receiveShadow !== false
    const noSnap = opts?.noPs1Snap !== false
    const bKey = `${key}|${cast ? 1 : 0}|${recv ? 1 : 0}|${noSnap ? 1 : 0}`
    let b = buckets.get(bKey)
    if (!b) {
      b = { mat, castShadow: cast, receiveShadow: recv, noPs1Snap: noSnap, geos: [] }
      buckets.set(bKey, b)
    }
    const g = normalizeGeo(src)
    if (opts?.matrix) g.applyMatrix4(opts.matrix)
    b.geos.push(g)
  }
  const flushBuckets = () => {
    for (const b of buckets.values()) {
      if (b.geos.length === 0) continue
      const merged = mergeGeometries(b.geos, false)
      for (const g of b.geos) g.dispose()
      if (!merged) continue
      merged.computeBoundingBox()
      merged.computeBoundingSphere()
      const m = new THREE.Mesh(merged, b.mat)
      m.castShadow = b.castShadow
      m.receiveShadow = b.receiveShadow
      m.matrixAutoUpdate = false
      m.updateMatrix()
      if (b.noPs1Snap) m.userData.noPs1Snap = true
      group.add(m)
    }
    buckets.clear()
  }

  const tmpM = new THREE.Matrix4()
  const tmpPos = new THREE.Vector3()
  const tmpQuat = new THREE.Quaternion()
  const tmpEuler = new THREE.Euler()
  const unitScale = new THREE.Vector3(1, 1, 1)
  const dummy = new THREE.Object3D()

  // ---------------- 1. Sunken Río Querétaro en Colonia Calesa (Photo 4!) ----------------
  const rivCum = polylineCumLen(riv)
  const rivLen = rivCum[rivCum.length - 1]
  const rivNorms = polylineNormals(riv)

  // Riverbed, sloped limestone banks & rim lips
  {
    const bed = buildPolylineRibbonGeometry(riv, -(wHalf + 0.45), wHalf + 0.45, floorY, floorY, sampleY, 4.0, 0, 1.4)
    pushGeo('riverBed', riverBedMat, bed)
    bed.dispose()

    const nSlope = buildPolylineRibbonGeometry(riv, -tHalf, -wHalf, 0.08, floorY, sampleY, 4.0, 0, 1.5)
    const sSlope = buildPolylineRibbonGeometry(riv, wHalf, tHalf, floorY, 0.08, sampleY, 4.0, 0, 1.5)
    pushGeo('stoneWarm', stoneWarmMat, nSlope)
    pushGeo('stoneWarm', stoneWarmMat, sSlope)
    nSlope.dispose(); sSlope.dispose()

    // East terminus masonry end cap (cleanly before urbanlab_fill[2282])
    const pPrev = riv[riv.length - 2]
    const pEnd = riv[riv.length - 1]
    const edx = pEnd[0] - pPrev[0], edz = pEnd[1] - pPrev[1]
    const capGeo = new THREE.PlaneGeometry(tHalf * 2.2, Math.abs(floorY) + 1.0)
    tmpEuler.set(0, Math.atan2(-edx, -edz), 0)
    tmpQuat.setFromEuler(tmpEuler)
    tmpPos.set(pEnd[0], sampleY(pEnd[0], pEnd[1]) + floorY * 0.5 + 0.25, pEnd[1])
    tmpM.compose(tmpPos, tmpQuat, unitScale)
    pushGeo('headwall', headwallDarkMat, capGeo, { matrix: tmpM, receiveShadow: false, noPs1Snap: false })
    capGeo.dispose()
  }

  // East culvert mouth portal exiting from beneath Blvd. Bernardo Quintana (`974.63, -849.07`)
  {
    const ce = data.river.culvertEastExit
    const gy = sampleY(ce.x, ce.z)
    const portalM4 = new THREE.Matrix4()
    // Orient local +Z outward (+east along the Calesa river channel)
    tmpEuler.set(0, Math.atan2(ce.dirX, ce.dirZ), 0)
    tmpQuat.setFromEuler(tmpEuler)
    tmpPos.set(ce.x, gy, ce.z)
    portalM4.compose(tmpPos, tmpQuat, unitScale)

    const addPart = (key: string, mat: THREE.Material, geo: THREE.BufferGeometry, lx: number, ly: number, lz: number, rotY = 0) => {
      const lm = new THREE.Matrix4().makeTranslation(lx, ly, lz)
      if (rotY !== 0) lm.multiply(new THREE.Matrix4().makeRotationY(rotY))
      tmpM.multiplyMatrices(portalM4, lm)
      pushGeo(key, mat, geo, { matrix: tmpM, noPs1Snap: false })
      geo.dispose()
    }

    const outerW = ce.width + 2.2
    const floorD = Math.abs(floorY)
    const archR = 2.15
    const springY = -2.35
    const pShape = new THREE.Shape()
    pShape.moveTo(-outerW * 0.5, -floorD - 0.3)
    pShape.lineTo(outerW * 0.5, -floorD - 0.3)
    pShape.lineTo(outerW * 0.5, 0.92)
    pShape.lineTo(-outerW * 0.5, 0.92)
    pShape.closePath()
    const hole = new THREE.Path()
    hole.moveTo(-archR, -floorD + 0.02)
    hole.lineTo(-archR, springY)
    hole.absarc(0, springY, archR, Math.PI, 0, true)
    hole.lineTo(archR, -floorD + 0.02)
    hole.closePath()
    pShape.holes.push(hole)

    addPart('stoneWarm', stoneWarmMat, new THREE.ExtrudeGeometry(pShape, { depth: 1.65, bevelEnabled: false, curveSegments: 16 }), 0, 0, -0.9)
    addPart('albardon', albardonMat, new THREE.BoxGeometry(outerW + 0.3, 0.18, 1.85), 0, 1.01, -0.08)
    for (const px of [-outerW * 0.45, -archR - 0.48, archR + 0.48, outerW * 0.45]) {
      addPart('concrete', concreteMat, new THREE.BoxGeometry(0.56, floorD + 1.08, 0.48), px, -floorD * 0.5 + 0.42, 0.85)
      addPart('albardon', albardonMat, new THREE.BoxGeometry(0.68, 0.15, 0.62), px, 1.08, 0.85)
    }
    // Wrought-iron rail atop portal
    addPart('iron', ironMat, new THREE.BoxGeometry(outerW, 0.06, 0.06), 0, 1.62, 0.55)
    addPart('iron', ironMat, new THREE.BoxGeometry(outerW, 0.04, 0.04), 0, 1.32, 0.55)
    // Recessed dark vault & vertical grate bars
    const plug = new THREE.Shape()
    plug.moveTo(-archR - 0.02, -floorD + 0.01)
    plug.lineTo(-archR - 0.02, springY)
    plug.absarc(0, springY, archR + 0.02, Math.PI, 0, true)
    plug.lineTo(archR + 0.02, -floorD + 0.01)
    plug.closePath()
    addPart('headwall', headwallDarkMat, new THREE.ShapeGeometry(plug, 16), 0, 0, -0.78)
    for (let gx = -archR + 0.36; gx <= archR - 0.36; gx += 0.56) {
      const topY = springY + Math.sqrt(Math.max(0.04, archR * archR - gx * gx)) - 0.04
      const barH = Math.max(0.35, topY + floorD - 0.02)
      addPart('iron', ironMat, new THREE.CylinderGeometry(0.032, 0.032, barH, 5), gx, -floorD + 0.02 + barH * 0.5, 0.48)
    }
    // Flared wing walls sweeping east into the curved stone embankments
    for (const sgn of [-1, 1]) {
      const wx = sgn * (outerW * 0.5 - 0.3)
      addPart('stoneWarm', stoneWarmMat, new THREE.BoxGeometry(0.55, floorD + 0.85, 3.8), wx + sgn * 0.35, -floorD * 0.5 + 0.3, 2.4, sgn * 0.16)
      addPart('albardon', albardonMat, new THREE.BoxGeometry(0.68, 0.15, 3.9), wx + sgn * 0.35, 0.84, 2.4, sgn * 0.16)
    }
  }

  // Animated olive-green Río Querétaro water surface (separate non-merged mesh for UV scrolling)
  const waterMesh = new THREE.Mesh(
    buildPolylineRibbonGeometry(riv, -(wHalf + 0.8), wHalf + 0.8, waterY, waterY, sampleY, 14.0, 0, 1.0),
    waterMat
  )
  waterMesh.receiveShadow = true
  waterMesh.castShadow = false
  waterMesh.matrixAutoUpdate = false
  waterMesh.updateMatrix()
  waterMesh.userData.noPs1Snap = true
  group.add(waterMesh)

  // Curved masonry parapet walls (pretil), cream/ochre albardón & black wrought-iron railing
  // Opening cleanly around `Circuito Calesa` bridge crossing (q[998]/[1033])
  const br = data.bridge
  const brHw = br.width * 0.5
  const isClearOfBridge = (x: number, z: number) => distToPolyline(x, z, br.pts) >= brHw + 0.45

  const railPostGeo = new THREE.CylinderGeometry(0.028, 0.032, 0.62, 5)
  railPostGeo.translate(0, 0.31, 0)
  const balusterGeo = new THREE.CylinderGeometry(0.012, 0.012, 0.50, 4)
  balusterGeo.translate(0, 0.30, 0)
  const railPosts: THREE.Matrix4[] = []
  const balusters: THREE.Matrix4[] = []

  for (const sgn of [-1, 1] as const) {
    const wallPts: Vec2[] = riv.map(([x, z], i) => [
      x + rivNorms[i][0] * sgn * (tHalf + 0.18),
      z + rivNorms[i][1] * sgn * (tHalf + 0.18)
    ])
    const runs = clipPolylineByFn(wallPts, isClearOfBridge, 1.0)
    for (const seg of runs) {
      const wG = buildPolylineBoxGeometry(seg, data.river.wallThick * 0.5, -0.35, 0.84, sampleY, 3.2, 1.4)
      const cG = buildPolylineBoxGeometry(seg, data.river.wallThick * 0.5 + 0.06, 0.84, 0.99, sampleY, 3.8, 1.0)
      const tG = buildPolylineBoxGeometry(seg, 0.028, 1.54, 1.60, sampleY, 4.0, 1.0)
      const bG = buildPolylineBoxGeometry(seg, 0.022, 1.08, 1.12, sampleY, 4.0, 1.0)
      pushGeo('stoneWarm', stoneWarmMat, wG, { noPs1Snap: true })
      pushGeo('albardon', albardonMat, cG, { noPs1Snap: true })
      pushGeo('iron', ironMat, tG, { receiveShadow: false, noPs1Snap: false })
      pushGeo('iron', ironMat, bG, { receiveShadow: false, noPs1Snap: false })
      wG.dispose(); cG.dispose(); tG.dispose(); bG.dispose()

      const sCum = polylineCumLen(seg)
      const sLen = sCum[sCum.length - 1]
      for (let d = 0.5; d <= sLen - 0.3; d += 3.0) {
        const sp = samplePolylineAt(seg, sCum, d)
        dummy.position.set(sp.x, sampleY(sp.x, sp.z) + 0.99, sp.z)
        dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix()
        railPosts.push(dummy.matrix.clone())
      }
      for (let d = 0.6; d < sLen - 0.4; d += 0.58) {
        const sp = samplePolylineAt(seg, sCum, d)
        dummy.position.set(sp.x, sampleY(sp.x, sp.z) + 0.99, sp.z)
        dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix()
        balusters.push(dummy.matrix.clone())
      }

      // Add slender riverbank wall collider so cars can't dive into the sunken river!
      const wallNorms = polylineNormals(seg)
      const colPoly: Vec2[] = [
        ...seg.map((p, idx) => [p[0] - wallNorms[idx][0] * 0.32, p[1] - wallNorms[idx][1] * 0.32] as Vec2),
        ...[...seg].reverse().map((p, idx) => {
          const ri = seg.length - 1 - idx
          return [p[0] + wallNorms[ri][0] * 0.32, p[1] + wallNorms[ri][1] * 0.32] as Vec2
        })
      ]
      if (colPoly.length >= 4) colliders.push(makeColliderPoly(colPoly))
    }
  }

  // Circuito Calesa bridge stone side parapets, coping & iron rails (road deck itself stays in streetSurfaces.ts!)
  {
    const brNorms = polylineNormals(br.pts)
    const sideOff = brHw + 0.35
    for (const sgn of [-1, 1] as const) {
      const sidePts: Vec2[] = br.pts.map(([x, z], i) => [
        x + brNorms[i][0] * sgn * sideOff,
        z + brNorms[i][1] * sgn * sideOff
      ])
      const overRiv = clipPolylineByFn(sidePts, (x, z) => distToPolyline(x, z, riv) <= tHalf + 1.2, 1.0)
      for (const seg of overRiv) {
        const bpG = buildPolylineBoxGeometry(seg, 0.24, -1.65, 0.65, sampleY, 3.2, 1.4)
        const bcG = buildPolylineBoxGeometry(seg, 0.29, 0.65, 0.79, sampleY, 3.8, 1.0)
        const brG = buildPolylineBoxGeometry(seg, 0.028, 1.28, 1.34, sampleY, 3.8, 1.0)
        pushGeo('stoneWarm', stoneWarmMat, bpG, { noPs1Snap: false })
        pushGeo('albardon', albardonMat, bcG, { noPs1Snap: false })
        pushGeo('iron', ironMat, brG, { receiveShadow: false, noPs1Snap: false })
        bpG.dispose(); bcG.dispose(); brG.dispose()
        const sCum = polylineCumLen(seg)
        const sLen = sCum[sCum.length - 1]
        for (let d = 0.6; d < sLen - 0.3; d += 2.6) {
          const sp = samplePolylineAt(seg, sCum, d)
          dummy.position.set(sp.x, sampleY(sp.x, sp.z) + 0.79, sp.z)
          dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 0.85, 1); dummy.updateMatrix()
          railPosts.push(dummy.matrix.clone())
        }
      }
    }
  }

  // Waterline volcanic riprap boulders along both banks (1 InstancedMesh, no shadow cast)
  const rockGeo = new THREE.DodecahedronGeometry(0.40, 0)
  rockGeo.scale(1.25, 0.60, 0.92)
  const rockMats: THREE.Matrix4[] = []
  let rSeed = 8841
  const rRand = () => {
    rSeed = (rSeed * 1664525 + 1013904223) >>> 0
    return rSeed / 4294967296
  }
  for (const sgn of [-1, 1]) {
    let d = 4.0
    while (d < rivLen - 4.0) {
      const sp = samplePolylineAt(riv, rivCum, d)
      const nx = -sp.tz * sgn, nz = sp.tx * sgn
      const off = wHalf + 0.55 + rRand() * 0.75
      dummy.position.set(sp.x + nx * off, sampleY(sp.x, sp.z) + waterY + 0.04 + rRand() * 0.22, sp.z + nz * off)
      dummy.rotation.set(rRand() * 0.35, rRand() * Math.PI * 2, rRand() * 0.35)
      const sc = 0.70 + rRand() * 0.85
      dummy.scale.set(sc, sc * (0.7 + rRand() * 0.35), sc)
      dummy.updateMatrix()
      rockMats.push(dummy.matrix.clone())
      d += 3.5 + rRand() * 2.5
    }
  }
  const riprapInst = new THREE.InstancedMesh(rockGeo, riprapMat, rockMats.length)
  rockMats.forEach((m, i) => riprapInst.setMatrixAt(i, m))
  riprapInst.instanceMatrix.needsUpdate = true
  riprapInst.castShadow = false
  riprapInst.receiveShadow = true
  riprapInst.matrixAutoUpdate = false
  riprapInst.updateMatrix()
  group.add(riprapInst)

  // ---------------- 2. Calesa Riverbank Turf, Under-Viaduct Pad, Plaza & Yellow Curbs ----------------
  // Continuous ground turf/concrete underlays sitting at y=+0.005..+0.008 m (BELOW streetSurfaces +0.020 m!)
  // Completely eliminates pixelated Esri z16 ground squares under viaduct, Photos 1/3 foreground & Calesa banks.
  {
    const calesaGroundPoly: Vec2[] = [
      [965.0, -868.0], [1172.0, -868.0], [1172.0, -768.0], [965.0, -768.0]
    ]
    const rivHoles = [data.river.trenchPoly]
    const pts2 = calesaGroundPoly.map(([x, z]) => new THREE.Vector2(x, -z))
    if (THREE.ShapeUtils.isClockWise(pts2)) pts2.reverse()
    const sh = new THREE.Shape(pts2)
    for (const hPoly of rivHoles) {
      const hp = hPoly.map(([x, z]) => new THREE.Vector2(x, -z))
      if (!THREE.ShapeUtils.isClockWise(hp)) hp.reverse()
      sh.holes.push(new THREE.Path(hp))
    }
    const cGeo = new THREE.ShapeGeometry(sh)
    cGeo.rotateX(-Math.PI / 2)
    const pAttr = cGeo.getAttribute('position') as THREE.BufferAttribute
    const uvs = new Float32Array(pAttr.count * 2)
    for (let i = 0; i < pAttr.count; i++) {
      const x = pAttr.getX(i)
      const z = pAttr.getZ(i)
      pAttr.setY(i, sampleY(x, z) + 0.004)
      uvs[i * 2] = x / 7.5
      uvs[i * 2 + 1] = z / 7.5
    }
    cGeo.setAttribute('uv', new THREE.BufferAttribute(uvs, 2))
    cGeo.computeVertexNormals()
    pushGeo('lawnUnder', lawnMat, cGeo)
    cGeo.dispose()

    // Under-viaduct concrete/median pad (expands deckPoly bounds cleanly under approaches & V-lamps)
    const vMinX = Math.min(...data.deckPoly.map((p) => p[0])) - 16.0
    const vMaxX = Math.max(...data.deckPoly.map((p) => p[0])) + 14.0
    const vMinZ = Math.min(...data.deckPoly.map((p) => p[1])) - 16.0
    const vMaxZ = Math.max(...data.deckPoly.map((p) => p[1])) + 16.0
    // Subdivide cleanly so terrain DEM slope is hugged seamlessly without clipping
    const nx = 14, nz = 18
    const pos: number[] = []
    const uv: number[] = []
    for (let iz = 0; iz < nz; iz++) {
      const z0 = vMinZ + ((vMaxZ - vMinZ) * iz) / nz
      const z1 = vMinZ + ((vMaxZ - vMinZ) * (iz + 1)) / nz
      for (let ix = 0; ix < nx; ix++) {
        const x0 = vMinX + ((vMaxX - vMinX) * ix) / nx
        const x1 = vMinX + ((vMaxX - vMinX) * (ix + 1)) / nx
        const mx = 0.5 * (x0 + x1), mz = 0.5 * (z0 + z1)
        // Skip pad cells over the sunken river trench on the east/west edges
        if (pointInPoly2D(mx, mz, data.river.trenchPoly)) continue
        if (mx < 915 && mz > -838 && mz < -806) continue
        // Keep only the corridor hugging the viaduct deck (no boxy bleed into houses!)
        if (distToPolyline(mx, mz, [...data.deckPoly, data.deckPoly[0]]) > 12.0 && !pointInPoly2D(mx, mz, data.deckPoly)) continue
        const y00 = sampleY(x0, z0) + 0.008
        const y10 = sampleY(x1, z0) + 0.008
        const y11 = sampleY(x1, z1) + 0.008
        const y01 = sampleY(x0, z1) + 0.008
        pos.push(
          x0, y00, z0, x0, y01, z1, x1, y11, z1,
          x0, y00, z0, x1, y11, z1, x1, y10, z0
        )
        const s = 4.2
        uv.push(
          x0 / s, z0 / s, x0 / s, z1 / s, x1 / s, z1 / s,
          x0 / s, z0 / s, x1 / s, z1 / s, x1 / s, z0 / s
        )
      }
    }
    if (pos.length > 0) {
      const padGeo = new THREE.BufferGeometry()
      padGeo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
      padGeo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
      padGeo.computeVertexNormals()
      pushGeo('underPad', underPadMat, padGeo)
      padGeo.dispose()
    }
  }

  // Green turf banks flanking both sides of the river (sits cleanly over Esri z16!)
  for (const sgn of [-1, 1] as const) {
    const outer = sgn < 0 ? 11.2 : 13.5
    const strip = buildPolylineRibbonGeometry(
      riv,
      sgn < 0 ? -outer : tHalf - 0.1,
      sgn < 0 ? -(tHalf - 0.1) : outer,
      0.015, 0.015, sampleY, 7.0, 0, 1.8
    )
    pushGeo('lawn', lawnMat, strip)
    strip.dispose()
  }

  // Plaza / vado adoquinado (`surface=sett`, Photo 4!)
  const plazaTop = buildPolygonTopGeo(data.plaza.poly, 0.044, sampleY, 2.6)
  if (plazaTop) {
    pushGeo('plaza', plazaMat, plazaTop)
    plazaTop.dispose()
  }
  // Apron strictly south of q[1011] carriageway + white curb (never encroaches crosswalk or road!)
  if (data.plaza.apronPts.length >= 2) {
    const apron = buildPolylineRibbonGeometry(data.plaza.apronPts, -4.6, 4.6, 0.042, 0.042, sampleY, 2.6, 0, 3.6)
    pushGeo('plaza', plazaMat, apron)
    apron.dispose()
  }

  // Extra missing Overpass streets: Av. del Río Poniente & under-viaduct WB link
  for (const road of [data.extraRoads.avDelRioPoniente, data.extraRoads.underViaductWbLink]) {
    if (road.pts.length < 2) continue
    const hw = road.width * 0.5
    const rGeo = buildPolylineRibbonGeometry(road.pts, -hw, hw, 0.028, 0.028, sampleY, 3.6, 0, road.width / 3.6)
    pushGeo('extraRoad', extraRoadMat, rGeo)
    rGeo.dispose()
  }
  // Subtle concrete curb along south (river) edge of Av. del Río Poniente
  {
    const av = data.extraRoads.avDelRioPoniente
    const avN = polylineNormals(av.pts)
    const southEdge: Vec2[] = av.pts.map(([x, z], i) => [
      x - avN[i][0] * (av.width * 0.5 + 0.14),
      z - avN[i][1] * (av.width * 0.5 + 0.14)
    ])
    const cg = buildPolylineBoxGeometry(southEdge, 0.14, 0.0, 0.16, sampleY, 4.5, 1.0)
    pushGeo('concrete', concreteMat, cg, { noPs1Snap: true })
    cg.dispose()
  }

  // Curved yellow curbs (`guarnición amarilla`, Photos 1, 2, 4!) — exact 0.18 m flush height with city curbs
  for (const curbPts of data.plaza.yellowCurbs) {
    if (curbPts.length < 2) continue
    const cg = buildPolylineBoxGeometry(curbPts, 0.14, 0.0, 0.175, sampleY, 4.0, 1.0)
    pushGeo('yellowCurb', yellowCurbMat, cg, { noPs1Snap: true })
    cg.dispose()
  }

  // ---------------- 3. Four Stone-Masonry Raised Planters Under Viaduct (Photos 1, 2, 3) ----------------
  const shrubMats: THREE.Matrix4[] = []
  const shrubColors: number[] = []
  const flowerMats: THREE.Matrix4[] = []
  const flowerColors: number[] = []
  const grassEntries: { x: number; y: number; z: number; s: number; yaw: number }[] = []

  const shrubPalette = [0x3d5c32, 0x4c703b, 0x2f4d29, 0x5c7f43]
  const flowerPalette = [0xc82b6e, 0xd83b36, 0xe87b4a, 0xa8286a] // magenta / red / peach (Photo 1!)

  let fSeed = 20161007
  const fRand = () => {
    fSeed = (fSeed * 1664525 + 1013904223) >>> 0
    return fSeed / 4294967296
  }

  for (const pl of data.planters) {
    const h = pl.wallH
    const wallSkirt = buildPolygonSkirtGeo(pl.poly, -0.25, h, sampleY, 2.8)
    pushGeo('stoneDark', stoneDarkPlanterMat, wallSkirt, { noPs1Snap: true })
    wallSkirt.dispose()

    const closed: Vec2[] = [...pl.poly, pl.poly[0]]
    const cap = buildPolylineBoxGeometry(closed, 0.17, h - 0.02, h + 0.08, sampleY, 3.6, 1.0)
    pushGeo('albardon', albardonMat, cap, { noPs1Snap: true })
    cap.dispose()

    const soilTop = buildPolygonTopGeo(pl.poly, h - 0.04, sampleY, 4.0)
    if (soilTop) {
      pushGeo('soil', soilMat, soilTop)
      soilTop.dispose()
    }
    const grassTop = buildPolygonTopGeo(pl.poly, h - 0.015, sampleY, 5.5)
    if (grassTop) {
      pushGeo('lawn', lawnMat, grassTop)
      grassTop.dispose()
    }

    // Exact collider matching planter stone rim
    colliders.push(makeColliderPoly(pl.poly))

    // Scatter organic low shrubs, floral accents & ornamental fountain grasses strictly inside planter
    const b = polyBounds(pl.poly)
    const step = 1.95
    for (let x = b.minX + 0.8; x <= b.maxX - 0.8; x += step) {
      for (let z = b.minZ + 0.8; z <= b.maxZ - 0.8; z += step) {
        const px = x + (fRand() - 0.5) * 0.9
        const pz = z + (fRand() - 0.5) * 0.9
        if (!pointInPoly2D(px, pz, pl.poly)) continue
        if (distToPolyline(px, pz, closed) < 0.72) continue
        const py = sampleY(px, pz) + h
        const roll = fRand()
        if (roll < 0.55) {
          const sx = 0.65 + fRand() * 0.52
          const sy = 0.42 + fRand() * 0.28
          dummy.position.set(px, py + sy * 0.45, pz)
          dummy.rotation.set(0, fRand() * Math.PI * 2, 0)
          dummy.scale.set(sx, sy, sx * (0.8 + fRand() * 0.35))
          dummy.updateMatrix()
          shrubMats.push(dummy.matrix.clone())
          shrubColors.push(shrubPalette[Math.floor(fRand() * shrubPalette.length)])
          // Floral accent buds clustered on shrub tops
          const nFl = 1 + Math.floor(fRand() * 3)
          const fCol = flowerPalette[Math.floor(fRand() * flowerPalette.length)]
          for (let k = 0; k < nFl; k++) {
            const ang = fRand() * Math.PI * 2
            const rr = fRand() * sx * 0.6
            dummy.position.set(px + Math.cos(ang) * rr, py + sy * 0.72 + fRand() * 0.14, pz + Math.sin(ang) * rr)
            dummy.rotation.set(fRand(), fRand() * Math.PI, fRand())
            dummy.scale.setScalar(0.85 + fRand() * 0.5)
            dummy.updateMatrix()
            flowerMats.push(dummy.matrix.clone())
            flowerColors.push(fCol)
          }
        } else {
          grassEntries.push({ x: px, y: py, z: pz, s: 0.8 + fRand() * 0.45, yaw: fRand() * Math.PI * 2 })
        }
      }
    }
  }

  // Shrubs InstancedMesh (no castShadow for speed!)
  const shrubGeo = new THREE.DodecahedronGeometry(0.62, 0)
  const shrubInst = new THREE.InstancedMesh(shrubGeo, shrubMat, shrubMats.length)
  const colTmp = new THREE.Color()
  shrubMats.forEach((m, i) => {
    shrubInst.setMatrixAt(i, m)
    shrubInst.setColorAt(i, colTmp.setHex(shrubColors[i]))
  })
  shrubInst.instanceMatrix.needsUpdate = true
  if (shrubInst.instanceColor) shrubInst.instanceColor.needsUpdate = true
  shrubInst.castShadow = false
  shrubInst.receiveShadow = true
  shrubInst.matrixAutoUpdate = false
  shrubInst.updateMatrix()
  group.add(shrubInst)

  // Flowers InstancedMesh
  const flowerGeo = new THREE.IcosahedronGeometry(0.17, 0)
  const flowerInst = new THREE.InstancedMesh(flowerGeo, flowerMat, flowerMats.length)
  flowerMats.forEach((m, i) => {
    flowerInst.setMatrixAt(i, m)
    flowerInst.setColorAt(i, colTmp.setHex(flowerColors[i]))
  })
  flowerInst.instanceMatrix.needsUpdate = true
  if (flowerInst.instanceColor) flowerInst.instanceColor.needsUpdate = true
  flowerInst.castShadow = false
  flowerInst.receiveShadow = false
  flowerInst.matrixAutoUpdate = false
  flowerInst.updateMatrix()
  group.add(flowerInst)

  // Fountain grass InstancedMesh (GPU wind sway)
  const tuftGeo = createFountainGrassGeometry()
  const tuftInst = new THREE.InstancedMesh(tuftGeo, grassBladeMat, grassEntries.length)
  const grassPalette = ['#9aa454', '#b4ac5e', '#7e9146', '#c2b46b', '#87984b']
  grassEntries.forEach((g, i) => {
    dummy.position.set(g.x, g.y, g.z)
    dummy.rotation.set(0, g.yaw, 0)
    dummy.scale.setScalar(g.s)
    dummy.updateMatrix()
    tuftInst.setMatrixAt(i, dummy.matrix)
    tuftInst.setColorAt(i, colTmp.set(grassPalette[i % grassPalette.length]))
  })
  tuftInst.instanceMatrix.needsUpdate = true
  if (tuftInst.instanceColor) tuftInst.instanceColor.needsUpdate = true
  tuftInst.castShadow = false
  tuftInst.receiveShadow = true
  tuftInst.matrixAutoUpdate = false
  tuftInst.updateMatrix()
  group.add(tuftInst)

  // Agaves / fan palmettos (Photo 4 right corner + Photo 3 stone nose!)
  if (data.agaves.length > 0) {
    const agaveGeo = createAgaveRosetteGeometry()
    const agaveInst = new THREE.InstancedMesh(agaveGeo, agaveMat, data.agaves.length)
    data.agaves.forEach(([x, z, sc], i) => {
      const inPlanter = data.planters.some((pl) => pointInPoly2D(x, z, pl.poly))
      const yOff = inPlanter ? 0.68 : 0.04
      dummy.position.set(x, sampleY(x, z) + yOff, z)
      dummy.rotation.set(0, i * 1.13, 0)
      dummy.scale.setScalar(sc)
      dummy.updateMatrix()
      agaveInst.setMatrixAt(i, dummy.matrix)
    })
    agaveInst.instanceMatrix.needsUpdate = true
    agaveInst.castShadow = false
    agaveInst.receiveShadow = true
    agaveInst.matrixAutoUpdate = false
    agaveInst.updateMatrix()
    group.add(agaveInst)
  }

  // ---------------- 4. Straight `makeBasis` Zebra Crosswalks (0 Euler tilt!) ----------------
  const cwGeo = new THREE.PlaneGeometry(1, 1)
  const cwX = new THREE.Vector3()
  const cwY = new THREE.Vector3()
  const cwZ = new THREE.Vector3(0, 1, 0)
  const cwScale = new THREE.Vector3()
  for (const xw of data.crosswalks) {
    const l = Math.hypot(xw.dirX, xw.dirZ) || 1
    const tx = xw.dirX / l
    const tz = xw.dirZ / l
    // Stripes stretch along `len` perpendicular to road dir (`tx, tz`), band width `w` along road dir
    cwX.set(-tz, 0, tx)
    cwY.set(tx, 0, tz)
    tmpM.makeBasis(cwX, cwY, cwZ)
    cwScale.set(xw.len, xw.w, 1)
    tmpM.scale(cwScale)
    tmpM.setPosition(xw.cx, sampleY(xw.cx, xw.cz) + 0.058, xw.cz)
    pushGeo('crosswalk', crosswalkMat, cwGeo, { matrix: tmpM, receiveShadow: false, noPs1Snap: true })
  }
  cwGeo.dispose()

  // Flush static merged batches
  flushBuckets()

  // Wrought-iron posts & balusters InstancedMesh
  const postInst = new THREE.InstancedMesh(railPostGeo, ironMat, railPosts.length)
  railPosts.forEach((m, i) => postInst.setMatrixAt(i, m))
  postInst.instanceMatrix.needsUpdate = true
  postInst.castShadow = false
  postInst.matrixAutoUpdate = false
  postInst.updateMatrix()
  const balInst = new THREE.InstancedMesh(balusterGeo, ironMat, balusters.length)
  balusters.forEach((m, i) => balInst.setMatrixAt(i, m))
  balInst.instanceMatrix.needsUpdate = true
  balInst.castShadow = false
  balInst.matrixAutoUpdate = false
  balInst.updateMatrix()
  group.add(postInst, balInst)

  // ---------------- 5. Conical Concrete Bollards (Photo 1!) ----------------
  if (data.conicalBollards.length > 0) {
    const coneGeo = new THREE.CylinderGeometry(0.11, 0.24, 0.86, 8)
    coneGeo.translate(0, 0.43, 0)
    const coneInst = new THREE.InstancedMesh(coneGeo, concreteMat, data.conicalBollards.length)
    data.conicalBollards.forEach(([x, z], i) => {
      dummy.position.set(x, sampleY(x, z) + 0.02, z)
      dummy.rotation.set(0, 0, 0)
      dummy.scale.set(1, 1, 1)
      dummy.updateMatrix()
      coneInst.setMatrixAt(i, dummy.matrix)
    })
    coneInst.instanceMatrix.needsUpdate = true
    coneInst.castShadow = false
    coneInst.receiveShadow = true
    coneInst.matrixAutoUpdate = false
    coneInst.updateMatrix()
    group.add(coneInst)
  }

  // ---------------- 6. Twin-Arm V-Shaped Highway Lamps (Photo 1 — 3 draw calls!) ----------------
  const haloMatrices: THREE.Matrix4[] = []
  const haloGeo = new THREE.PlaneGeometry(2.8, 2.8)
  if (data.vLamps.length > 0) {
    const vPoleGeo = createVLampPoleGeometry()
    const vBulbGeo = createVLampBulbGeometry()
    const vPoleInst = new THREE.InstancedMesh(vPoleGeo, galvSteelMat, data.vLamps.length)
    const vBulbInst = new THREE.InstancedMesh(vBulbGeo, vLampBulbMat, data.vLamps.length)
    data.vLamps.forEach((l, i) => {
      const gy = sampleY(l.x, l.z) + 0.02
      dummy.position.set(l.x, gy, l.z)
      dummy.rotation.set(0, l.yaw, 0)
      dummy.scale.set(1, 1, 1)
      dummy.updateMatrix()
      vPoleInst.setMatrixAt(i, dummy.matrix)
      vBulbInst.setMatrixAt(i, dummy.matrix)

      const cx = Math.cos(l.yaw)
      const sz = Math.sin(l.yaw)
      for (const sgn of [-1.98, 1.98]) {
        const bx = l.x + cx * sgn
        const bz = l.z - sz * sgn
        dummy.position.set(bx, gy + 8.15, bz)
        dummy.rotation.set(0, l.yaw, 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        haloMatrices.push(dummy.matrix.clone())
        dummy.rotation.set(0, l.yaw + Math.PI * 0.5, 0)
        dummy.updateMatrix()
        haloMatrices.push(dummy.matrix.clone())
      }
    })
    vPoleInst.instanceMatrix.needsUpdate = true
    vBulbInst.instanceMatrix.needsUpdate = true
    vPoleInst.castShadow = true
    vPoleInst.receiveShadow = false
    vPoleInst.frustumCulled = false
    vBulbInst.frustumCulled = false
    vPoleInst.matrixAutoUpdate = false; vPoleInst.updateMatrix()
    vBulbInst.matrixAutoUpdate = false; vBulbInst.updateMatrix()
    group.add(vPoleInst, vBulbInst)
  }

  // Colonial lamp glow halos (for Calesa riverside promenade)
  for (const l of data.colonialLamps) {
    const gy = sampleY(l.x, l.z) + 5.10
    const cx = Math.cos(l.yaw)
    const sz = Math.sin(l.yaw)
    for (const sgn of [-1.02, 1.02]) {
      dummy.position.set(l.x + cx * sgn, gy, l.z - sz * sgn)
      dummy.rotation.set(0, l.yaw, 0)
      dummy.scale.set(0.88, 0.88, 0.88)
      dummy.updateMatrix()
      haloMatrices.push(dummy.matrix.clone())
      dummy.rotation.set(0, l.yaw + Math.PI * 0.5, 0)
      dummy.updateMatrix()
      haloMatrices.push(dummy.matrix.clone())
    }
  }
  const haloInst = new THREE.InstancedMesh(haloGeo, lampHaloMat, haloMatrices.length)
  haloMatrices.forEach((m, i) => haloInst.setMatrixAt(i, m))
  haloInst.instanceMatrix.needsUpdate = true
  haloInst.frustumCulled = false
  haloInst.matrixAutoUpdate = false
  haloInst.updateMatrix()
  haloInst.userData.noPs1Snap = true
  group.add(haloInst)

  // ---------------- 7. Calesa Green Highway Sign & Companion Signals (Photo 4!) ----------------
  const sigGreenMat = new THREE.MeshStandardMaterial({
    color: 0x38d96b,
    emissive: new THREE.Color('#28e05c'),
    emissiveIntensity: 0.9,
    roughness: 0.25
  })
  const sigRedMat = new THREE.MeshStandardMaterial({
    color: 0xeb3b30,
    emissive: new THREE.Color('#ff2e22'),
    emissiveIntensity: 0.9,
    roughness: 0.25
  })
  const sigHousingMat = new THREE.MeshStandardMaterial({ color: 0x1d2022, roughness: 0.52, metalness: 0.35 })

  const addSignalHead = (parent: THREE.Object3D, lx: number, ly: number, lz: number, state: 'red' | 'green') => {
    const housing = new THREE.Mesh(new THREE.BoxGeometry(0.42, 1.12, 0.34), sigHousingMat)
    housing.position.set(lx, ly, lz)
    housing.castShadow = false
    parent.add(housing)
    const lensGeo = new THREE.CircleGeometry(0.125, 10)
    const lensY = [0.33, 0.0, -0.33]
    for (let i = 0; i < 3; i++) {
      let mat: THREE.Material
      if (i === 0 && state === 'red') mat = sigRedMat
      else if (i === 2 && state === 'green') mat = sigGreenMat
      else mat = ironMat
      const lens = new THREE.Mesh(lensGeo, mat)
      lens.position.set(lx, ly + lensY[i], lz + 0.175)
      parent.add(lens)
    }
  }

  // Mast-arm sign `← AV 5 DE FEBRERO / BLVD BERNARDO QUINTANA`
  {
    const sg = data.calesaSign
    const signGroup = new THREE.Group()
    signGroup.name = 'CalesaHighwaySign'
    const baseGy = sampleY(sg.poleX, sg.poleZ)
    signGroup.position.set(sg.poleX, baseGy, sg.poleZ)
    signGroup.rotation.y = sg.yaw

    // Transform desired sign center into signGroup local coords
    const invCos = Math.cos(-sg.yaw)
    const invSin = Math.sin(-sg.yaw)
    const dx = sg.x - sg.poleX
    const dz = sg.z - sg.poleZ
    const localSignX = dx * invCos + dz * invSin
    const localSignZ = -dx * invSin + dz * invCos
    const panelH = 1.48
    const panelW = 3.85
    const signCenterY = sg.clearH + panelH * 0.5

    // Vertical galvanized pole
    const armZ = localSignZ - 0.16
    const armY = signCenterY
    const poleH = armY + 0.30
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.145, poleH, 8), galvSteelMat)
    pole.position.set(0, poleH * 0.5, 0)
    pole.castShadow = true
    signGroup.add(pole)

    // Rear offset stub from pole (0, armY, 0) back to the parallel beam plane (0, armY, armZ)
    // so the cross-arm runs strictly parallel BEHIND the sign panel and never pierces its face!
    const stubLen = Math.abs(armZ)
    if (stubLen > 0.05) {
      const stub = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.082, stubLen, 7), galvSteelMat)
      stub.rotation.x = Math.PI * 0.5
      stub.position.set(0, armY, armZ * 0.5)
      stub.castShadow = true
      signGroup.add(stub)
      const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.095, 0.095, 0.18, 7), galvSteelMat)
      collar.position.set(0, armY, armZ)
      signGroup.add(collar)
    }

    // Horizontal cantilever mast arm strictly parallel to board (-Z local) at vertical center
    // so it NEVER peeks above the top green border or crosses the front from photo4 or side views!
    const armEndX = localSignX + panelW * 0.32
    const armLen = Math.max(0.5, armEndX)
    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.062, 0.078, armLen, 7), galvSteelMat)
    arm.rotation.z = Math.PI * 0.5
    arm.position.set(armLen * 0.5, armY, armZ)
    arm.castShadow = true
    signGroup.add(arm)

    // Rear structural mounting brackets strictly hidden behind the aluminum backplate
    for (const bx of [-panelW * 0.28, panelW * 0.28]) {
      const strut = new THREE.Mesh(new THREE.BoxGeometry(0.09, panelH * 0.58, 0.16), galvSteelMat)
      strut.position.set(localSignX + bx, signCenterY, localSignZ - 0.08)
      signGroup.add(strut)
    }

    // Panel sits cleanly IN FRONT of the arm (local +Z faces camera directly -> upright, NOT mirrored!)
    const signTex = createCalesaSignTexture(sg.lineTop, sg.bandYellow)
    const frontMat = new THREE.MeshStandardMaterial({
      map: signTex,
      roughness: 0.42,
      metalness: 0.08,
      emissiveMap: signTex,
      emissive: new THREE.Color('#dbe8dc'),
      emissiveIntensity: 0.08
    })
    const backMat = new THREE.MeshStandardMaterial({ color: 0x82878c, roughness: 0.55, metalness: 0.55 })
    const board = new THREE.Mesh(new THREE.BoxGeometry(panelW, panelH, 0.08), [
      backMat, backMat, backMat, backMat, frontMat, backMat
    ])
    board.position.set(localSignX, signCenterY, localSignZ + 0.06)
    board.castShadow = true
    board.userData.noPs1Snap = true
    signGroup.add(board)

    // Left mast-mounted green traffic signal hanging neatly beside the panel (clear of text & mounted to arm!)
    const sigX = localSignX - panelW * 0.57
    const sigZ = localSignZ - 0.02
    const sigBracket = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.14, 0.18), galvSteelMat)
    sigBracket.position.set(sigX, armY, (armZ + sigZ) * 0.5)
    signGroup.add(sigBracket)
    addSignalHead(signGroup, sigX, signCenterY - 0.12, sigZ, 'green')
    signGroup.updateMatrixWorld(true)
    group.add(signGroup)
    colliders.push(makeColliderCircle(sg.poleX, sg.poleZ, 0.28))

    // Store sign emissive handle on closure via userData
    signGroup.userData.frontMat = frontMat
    ;(group as THREE.Group & { _calesaSignMat?: THREE.MeshStandardMaterial })._calesaSignMat = frontMat
  }

  // Companion right-corner red signal pole on yellow-curb sidewalk (Photo 4 right!)
  {
    const rs = data.calesaRightSignal
    const rsGroup = new THREE.Group()
    rsGroup.name = 'CalesaRightSignal'
    rsGroup.position.set(rs.x, sampleY(rs.x, rs.z), rs.z)
    rsGroup.rotation.y = rs.yaw
    const p = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.11, 4.9, 7), galvSteelMat)
    p.position.set(0, 2.45, 0)
    p.castShadow = true
    rsGroup.add(p)
    addSignalHead(rsGroup, 0, 3.85, 0.24, rs.state)
    group.add(rsGroup)
    colliders.push(makeColliderCircle(rs.x, rs.z, 0.22))
  }

  // ---------------- 8. Wetness & Day/Golden/Sunset/Night Sync ----------------
  const plazaDry = new THREE.Color(0xd8d4cb)
  const plazaWet = new THREE.Color(0x908c84)
  const padDry = new THREE.Color(0xbcb8af)
  const padWet = new THREE.Color(0x7d7a74)
  const stoneDry = new THREE.Color(0xd0c2ab)
  const stoneWet = new THREE.Color(0x968976)
  const roadDry = new THREE.Color(streetPbrLib ? 0xb8bbc0 : 0x45484e)
  const roadWet = new THREE.Color(streetPbrLib ? 0x626a74 : 0x2a2f36)
  const lawnDry = new THREE.Color(0xd8e2c6)
  const lawnWet = new THREE.Color(0x96aa84)

  const setWetness = (rawW: number) => {
    const w = Math.max(0, Math.min(1, rawW))
    plazaMat.color.copy(plazaDry).lerp(plazaWet, w)
    plazaMat.roughness = 0.84 + (0.48 - 0.84) * w
    underPadMat.color.copy(padDry).lerp(padWet, w)
    underPadMat.roughness = 0.88 + (0.56 - 0.88) * w
    stoneWarmMat.color.copy(stoneDry).lerp(stoneWet, w)
    stoneWarmMat.roughness = 0.90 + (0.64 - 0.90) * w
    extraRoadMat.color.copy(roadDry).lerp(roadWet, w)
    extraRoadMat.roughness = 0.82 + (0.50 - 0.82) * w
    lawnMat.color.copy(lawnDry).lerp(lawnWet, w)
    lawnMat.roughness = 0.94 + (0.68 - 0.94) * w
  }
  setWetness(0)

  const colonialEmissiveMats: THREE.MeshStandardMaterial[] = []
  const signFrontMat = (group as THREE.Group & { _calesaSignMat?: THREE.MeshStandardMaterial })._calesaSignMat
  let lastMood: TimeOfDay | null = null

  const applyMood = (mood: TimeOfDay) => {
    if (mood === 'day') {
      waterMat.color.set('#314a29')
      waterMat.envMapIntensity = 0.56
      lampHaloMat.opacity = 0.0
      vLampBulbMat.emissiveIntensity = 0.1
      sigGreenMat.emissiveIntensity = 0.85
      sigRedMat.emissiveIntensity = 0.85
      if (signFrontMat) signFrontMat.emissiveIntensity = 0.04
      for (const m of colonialEmissiveMats) m.emissiveIntensity = 0.08
    } else if (mood === 'golden') {
      waterMat.color.set('#3a5233')
      waterMat.envMapIntensity = 0.92
      lampHaloMat.opacity = 0.28
      vLampBulbMat.emissiveIntensity = 1.2
      sigGreenMat.emissiveIntensity = 1.4
      sigRedMat.emissiveIntensity = 1.4
      if (signFrontMat) signFrontMat.emissiveIntensity = 0.16
      for (const m of colonialEmissiveMats) m.emissiveIntensity = 1.05
    } else if (mood === 'sunset') {
      waterMat.color.set('#313728')
      waterMat.envMapIntensity = 0.72
      lampHaloMat.opacity = 0.52
      vLampBulbMat.emissiveIntensity = 1.85
      sigGreenMat.emissiveIntensity = 1.9
      sigRedMat.emissiveIntensity = 1.9
      if (signFrontMat) signFrontMat.emissiveIntensity = 0.24
      for (const m of colonialEmissiveMats) m.emissiveIntensity = 1.65
    } else {
      waterMat.color.set('#182419')
      waterMat.envMapIntensity = 0.85
      lampHaloMat.opacity = 0.85
      vLampBulbMat.emissiveIntensity = 3.1
      sigGreenMat.emissiveIntensity = 2.6
      sigRedMat.emissiveIntensity = 2.6
      if (signFrontMat) signFrontMat.emissiveIntensity = 0.34
      for (const m of colonialEmissiveMats) m.emissiveIntensity = 2.95
    }
  }

  // ---------------- 9. Reuse Cached `univ_*.glb` Assets via InstancedMesh (~0 KB extra download!) ----------------
  const ready = (async () => {
    const tryLoad = async (url: string) => {
      try {
        return await loadPbrGlb(url, { cloneMaterials: false, applySnap: true })
      } catch (err) {
        console.warn(`[bqCalesaZone] optional GLB failed (${url}):`, err)
        return null
      }
    }
    const [willowG, laurelG, jacG, lampG, bollardG] = await Promise.all([
      tryLoad('./models/univ_tree_willow.glb'),
      tryLoad('./models/univ_tree_laurel.glb'),
      tryLoad('./models/univ_tree_jacaranda.glb'),
      tryLoad('./models/univ_lamp.glb'),
      tryLoad('./models/univ_bollard.glb')
    ])

    const willowM: THREE.Matrix4[] = []
    const laurelM: THREE.Matrix4[] = []
    const jacM: THREE.Matrix4[] = []
    for (const t of data.trees) {
      dummy.position.set(t.x, sampleY(t.x, t.z) + 0.02, t.z)
      dummy.rotation.set(0, t.y, 0)
      dummy.scale.setScalar(t.s)
      dummy.updateMatrix()
      if (t.sp === 'willow') willowM.push(dummy.matrix.clone())
      else if (t.sp === 'jacaranda') jacM.push(dummy.matrix.clone())
      else laurelM.push(dummy.matrix.clone())
    }
    if (willowG) buildInstancedFromGlb(willowG.scene, willowM, group)
    if (laurelG) buildInstancedFromGlb(laurelG.scene, laurelM, group)
    if (jacG) buildInstancedFromGlb(jacG.scene, jacM, group)

    if (lampG) {
      for (const mat of lampG.findMaterials((name) => /emissive|glass|bulb|glow/i.test(name))) {
        mat.emissive = new THREE.Color('#ffbe55')
        colonialEmissiveMats.push(mat)
      }
      const lampMats = data.colonialLamps.map((l) => {
        dummy.position.set(l.x, sampleY(l.x, l.z) + 0.04, l.z)
        dummy.rotation.set(0, l.yaw, 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        return dummy.matrix.clone()
      })
      buildInstancedFromGlb(lampG.scene, lampMats, group)
    }

    if (bollardG) {
      const bollMats = data.slimBollards.map(([x, z]) => {
        dummy.position.set(x, sampleY(x, z) + 0.05, z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        return dummy.matrix.clone()
      })
      buildInstancedFromGlb(bollardG.scene, bollMats, group)
    }

    if (lastMood) applyMood(lastMood)
  })()

  // ---------------- 10. Animated update ----------------
  const update = (timeSec: number, timeOfDay: TimeOfDay) => {
    waterNormal.offset.set(timeSec * 0.024, -timeSec * 0.052)
    grassWindUniform.value = timeSec
    if (timeOfDay !== lastMood) {
      lastMood = timeOfDay
      applyMood(timeOfDay)
    }
  }

  return { group, ready, update, setWetness, colliders }
}
