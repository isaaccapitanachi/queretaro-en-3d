import * as THREE from 'three'

export type DualTextureStyle = 'hd' | 'ps1'

export interface PbrTextureSet {
  map: THREE.Texture
  normalMap: THREE.Texture
  roughnessMap: THREE.Texture
}

export interface PbrAsphaltTextureSet {
  map?: THREE.Texture
  normalMap: THREE.Texture
  roughnessMap: THREE.Texture
}

export interface StreetPbrTextureSet extends PbrTextureSet {
  /** World meters covered by 1 full UV repeat horizontally (U: across road / along curb). */
  metersPerRepeatU: number
  /** World meters covered by 1 full UV repeat vertically (V: along road / curb height). */
  metersPerRepeatV: number
}

/**
 * Physical world-space tiling scales (meters per UV repeat) for the street/sidewalk/curb PBR sets.
 * Match U/V distances directly to these values so stones, slabs and curbs render at real scale.
 */
export const STREET_PBR_SCALES = {
  /** Historic porphyry/terracotta setts (~15.6 cm each; transverse courses run along U). */
  centroAdoquin: { metersPerRepeatU: 2.5, metersPerRepeatV: 2.5 },
  /** Dark urban charcoal asphalt (fine aggregate + subtle wear). */
  urbanAsphalt: { metersPerRepeatU: 3.2, metersPerRepeatV: 3.2 },
  /** Historic warm sand-cantera sidewalk (~0.80 x 0.50 m running-bond slabs). */
  centroSidewalk: { metersPerRepeatU: 2.4, metersPerRepeatV: 3.0 },
  /** Warm-grey brushed concrete sidewalk (exact 0.70 x 0.70 m slabs). */
  urbanSidewalk: { metersPerRepeatU: 2.1, metersPerRepeatV: 1.4 },
  /** Pedestrian walkways (k === 'D'): arena-terracotta cantera ashlar. */
  pedestrianCantera: { metersPerRepeatU: 3.0, metersPerRepeatV: 3.0 },
  /** Vertical cantera curb face (4 blocks x 0.60 m; v=0 gutter base -> v=1 top sunlit lip). */
  curbCantera: { metersPerRepeatU: 2.4, metersPerRepeatV: 0.2 },
  /** Vertical concrete curb face (2 blocks x 1.20 m; v=0 gutter base -> v=1 top sunlit lip). */
  curbConcrete: { metersPerRepeatU: 2.4, metersPerRepeatV: 0.2 }
} as const

export interface StreetMaterialLibrary {
  /** Calles vehiculares del Centro Histórico: transverse courses along U (U = width, V = length). */
  centroAdoquin: StreetPbrTextureSet
  /** Avenidas y calles asfaltadas (shares `asphalt_nor.jpg`/`asphalt_rough.jpg` with `loadPbrMaterialLibrary`). */
  urbanAsphalt: StreetPbrTextureSet
  /** Banquetas históricas de cantera cálida en el Centro. */
  centroSidewalk: StreetPbrTextureSet
  /** Banquetas de concreto cálido fuera del Centro. */
  urbanSidewalk: StreetPbrTextureSet
  /** Andadores peatonales (`k === 'D'`), cantera clara arena-terracotta. */
  pedestrianCantera: StreetPbrTextureSet
  /** Guarnición vertical de cantera (Centro). `wrapS = Repeat`, `wrapT = ClampToEdge`, `v=0` base -> `v=1` lip. */
  curbCantera: StreetPbrTextureSet
  /** Guarnición vertical de concreto (fuera Centro). `wrapS = Repeat`, `wrapT = ClampToEdge`, `v=0` base -> `v=1` lip. */
  curbConcrete: StreetPbrTextureSet
  maxAnisotropy: number
}

export interface PbrMaterialLibrary {
  asphalt: PbrAsphaltTextureSet
  pavers: PbrTextureSet
  stone: PbrTextureSet
  plaster: PbrTextureSet
  bark?: PbrTextureSet
  waterNormal: THREE.Texture
  leafLaurel?: THREE.Texture
  leafWillow?: THREE.Texture
  maxAnisotropy: number
}

const dualTextures = new Set<THREE.Texture>()
const textureCache = new Map<string, Promise<THREE.Texture>>()
let currentStyle: DualTextureStyle = 'hd'
let maxAniso = 4
let cachedLibPromise: Promise<PbrMaterialLibrary> | null = null
let cachedStreetLibPromise: Promise<StreetMaterialLibrary> | null = null

export function setDualTextureMaxAnisotropy(value: number): void {
  maxAniso = Math.max(1, Math.min(8, Math.floor(value || 1)))
  if (currentStyle === 'hd') {
    for (const tex of dualTextures) {
      tex.anisotropy = Math.min(4, maxAniso)
      tex.needsUpdate = true
    }
  }
}

export function getDualTextureStyle(): DualTextureStyle {
  return currentStyle
}

function applyStyleToTexture(tex: THREE.Texture, style: DualTextureStyle): void {
  if (style === 'hd') {
    tex.magFilter = THREE.LinearFilter
    // Keep generateMipmaps stable once registered so WebGL never reallocates immutable storage.
    tex.minFilter = tex.generateMipmaps ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter
    tex.anisotropy = Math.min(4, maxAniso)
  } else {
    tex.magFilter = THREE.NearestFilter
    tex.minFilter = THREE.NearestFilter
    tex.anisotropy = 1
  }
  tex.needsUpdate = true
}

/**
 * Registers a texture so `P` (HD <-> PS1) cleanly switches its filtering at runtime
 * without WebGL mipmap warnings or GPU texture reallocation.
 * Call before the texture's first render upload when possible.
 */
export function registerDualTexture<T extends THREE.Texture>(tex: T): T {
  if (!tex || !tex.isTexture) return tex
  if (dualTextures.has(tex)) return tex
  const special = tex as {
    isDepthTexture?: boolean
    isCompressedTexture?: boolean
    isVideoTexture?: boolean
    isFramebufferTexture?: boolean
  }
  const isSpecial =
    special.isDepthTexture ||
    special.isCompressedTexture ||
    special.isVideoTexture ||
    special.isFramebufferTexture
  // Never flip generateMipmaps after registration so HD <-> PS1 only swaps filter modes.
  if (!isSpecial && tex.version === 0) {
    tex.generateMipmaps = true
  }
  dualTextures.add(tex)
  applyStyleToTexture(tex, currentStyle)
  return tex
}

/**
 * Switches all registered HD-first PBR / GLB / slice textures between smooth
 * mipmapped filtering (HD) and crisp pixelated sampling (PS1).
 */
export function setDualTexturesStyle(style: DualTextureStyle): void {
  currentStyle = style
  for (const tex of dualTextures) {
    applyStyleToTexture(tex, style)
  }
}

/**
 * Clones a registered dual texture with custom UV repeat while sharing the underlying image source.
 */
export function cloneDualTexture(
  tex: THREE.Texture,
  repeatX = 1,
  repeatY = 1
): THREE.Texture {
  const c = tex.clone()
  c.repeat.set(repeatX, repeatY)
  c.wrapS = tex.wrapS
  c.wrapT = tex.wrapT
  c.colorSpace = tex.colorSpace
  c.flipY = tex.flipY
  c.generateMipmaps = tex.generateMipmaps
  c.needsUpdate = true
  return registerDualTexture(c)
}

function configureTexture(
  tex: THREE.Texture,
  isColor: boolean,
  repeatS: boolean,
  repeatT: boolean
): THREE.Texture {
  tex.colorSpace = isColor ? THREE.SRGBColorSpace : THREE.NoColorSpace
  tex.wrapS = repeatS ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping
  tex.wrapT = repeatT ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping
  tex.generateMipmaps = true
  return registerDualTexture(tex)
}

function loadTexture(
  loader: THREE.TextureLoader,
  url: string,
  isColor: boolean,
  repeatS: boolean,
  repeatT = repeatS
): Promise<THREE.Texture> {
  const key = `${url}|${isColor ? 1 : 0}|${repeatS ? 1 : 0}|${repeatT ? 1 : 0}`
  const existing = textureCache.get(key)
  if (existing) return existing
  const promise = loader
    .loadAsync(url)
    .then((tex) => configureTexture(tex, isColor, repeatS, repeatT))
    .catch((err) => {
      textureCache.delete(key)
      throw err
    })
  textureCache.set(key, promise)
  return promise
}

async function loadSet(
  loader: THREE.TextureLoader,
  base: string,
  prefix: string,
  ext: 'jpg' | 'webp' = 'jpg',
  repeatS = true,
  repeatT = true
): Promise<PbrTextureSet> {
  const [map, normalMap, roughnessMap] = await Promise.all([
    loadTexture(loader, `${base}/${prefix}_diff.${ext}`, true, repeatS, repeatT),
    loadTexture(loader, `${base}/${prefix}_nor.${ext}`, false, repeatS, repeatT),
    loadTexture(loader, `${base}/${prefix}_rough.${ext}`, false, repeatS, repeatT)
  ])
  return { map, normalMap, roughnessMap }
}

async function loadStreetSet(
  loader: THREE.TextureLoader,
  base: string,
  prefix: string,
  ext: 'jpg' | 'webp',
  scale: { metersPerRepeatU: number; metersPerRepeatV: number },
  repeatT = true
): Promise<StreetPbrTextureSet> {
  const set = await loadSet(loader, base, prefix, ext, true, repeatT)
  return {
    ...set,
    metersPerRepeatU: scale.metersPerRepeatU,
    metersPerRepeatV: scale.metersPerRepeatV
  }
}

/**
 * Loads and caches the 512x512 CC0 PBR texture kit in `public/textures/pbr/`.
 * All maps are registered for live HD <-> PS1 switching.
 */
export function loadPbrMaterialLibrary(opts?: {
  baseUrl?: string
  maxAnisotropy?: number
}): Promise<PbrMaterialLibrary> {
  if (opts?.maxAnisotropy !== undefined) {
    setDualTextureMaxAnisotropy(opts.maxAnisotropy)
  }
  if (cachedLibPromise) return cachedLibPromise

  const base = opts?.baseUrl ?? './textures/pbr'
  const loader = new THREE.TextureLoader()

  cachedLibPromise = (async () => {
    // Load ONLY the 12 PBR maps actually consumed at runtime (skips unused bark_*,
    // leaf_laurel, leaf_willow, asphalt_diff -> saves ~472 KB download + ~8.0 MB VRAM).
    // Source files remain untouched on disk in public/textures/pbr/ for Blender scripts.
    const [asphaltNor, asphaltRough, pavers, stone, plaster, waterNormal] =
      await Promise.all([
        loadTexture(loader, `${base}/asphalt_nor.jpg`, false, true),
        loadTexture(loader, `${base}/asphalt_rough.jpg`, false, true),
        loadSet(loader, base, 'pavers'),
        loadSet(loader, base, 'stone'),
        loadSet(loader, base, 'plaster'),
        loadTexture(loader, `${base}/water_normal.png`, false, true)
      ])

    return {
      asphalt: { normalMap: asphaltNor, roughnessMap: asphaltRough },
      pavers,
      stone,
      plaster,
      waterNormal,
      maxAnisotropy: maxAniso
    }
  })()

  return cachedLibPromise
}

/**
 * Loads and caches the street, sidewalk, pedestrian walkway and vertical curb PBR kit
 * in `public/textures/pbr/`. Shares `asphalt_nor.jpg`/`asphalt_rough.jpg` with
 * `loadPbrMaterialLibrary()` (no duplicate downloads or VRAM) and never loads the
 * pruned Etapa 10 unused maps (`bark_*`, `leaf_laurel`, `leaf_willow`).
 * All textures are registered for live `P` (HD <-> PS1) switching.
 */
export function loadStreetMaterialLibrary(opts?: {
  baseUrl?: string
  maxAnisotropy?: number
}): Promise<StreetMaterialLibrary> {
  if (opts?.maxAnisotropy !== undefined) {
    setDualTextureMaxAnisotropy(opts.maxAnisotropy)
  }
  if (cachedStreetLibPromise) return cachedStreetLibPromise

  const base = opts?.baseUrl ?? './textures/pbr'
  const loader = new THREE.TextureLoader()

  cachedStreetLibPromise = (async () => {
    const [
      centroAdoquin,
      urbanAsphalt,
      centroSidewalk,
      urbanSidewalk,
      pedestrianCantera,
      curbCantera,
      curbConcrete
    ] = await Promise.all([
      loadStreetSet(loader, base, 'centro_adoquin', 'webp', STREET_PBR_SCALES.centroAdoquin, true),
      loadStreetSet(loader, base, 'asphalt', 'jpg', STREET_PBR_SCALES.urbanAsphalt, true),
      loadStreetSet(loader, base, 'centro_sidewalk', 'webp', STREET_PBR_SCALES.centroSidewalk, true),
      loadStreetSet(loader, base, 'urban_sidewalk', 'webp', STREET_PBR_SCALES.urbanSidewalk, true),
      loadStreetSet(loader, base, 'pedestrian_cantera', 'webp', STREET_PBR_SCALES.pedestrianCantera, true),
      loadStreetSet(loader, base, 'curb_cantera', 'webp', STREET_PBR_SCALES.curbCantera, false),
      loadStreetSet(loader, base, 'curb_concrete', 'webp', STREET_PBR_SCALES.curbConcrete, false)
    ])

    return {
      centroAdoquin,
      urbanAsphalt,
      centroSidewalk,
      urbanSidewalk,
      pedestrianCantera,
      curbCantera,
      curbConcrete,
      maxAnisotropy: maxAniso
    }
  })()

  return cachedStreetLibPromise
}
