import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'

/**
 * Draws many small things with few draw calls. What stays still is joined into one mesh per material. What moves is
 * drawn with `InstancedMesh`: the original meshes stay in the scene without being drawn, so the code that animates
 * them does not change.
 */

type PlainMesh = THREE.Mesh<THREE.BufferGeometry, THREE.Material>

const isPlain = (object: THREE.Object3D): object is PlainMesh => {
  const { isMesh, material } = object as THREE.Mesh
  return isMesh && !Array.isArray(material) && !material.transparent
}

// Two materials that look the same give the same text. Textures count by identity, and so do custom shaders.
const lookOf = (material: THREE.Material): string => {
  if (Object.hasOwn(material, 'onBeforeCompile')) return material.uuid
  return JSON.stringify(Object.entries(material).map(([key, value]) => (key === 'uuid' ? '' : (value?.uuid ?? value))))
}

const shapeOf = (geometry: THREE.BufferGeometry): string => {
  const { parameters } = geometry as THREE.BufferGeometry & { parameters?: object }
  if (!parameters) return geometry.uuid
  // The box tells apart equal shapes that were moved or turned after being created
  if (!geometry.boundingBox) geometry.computeBoundingBox()
  return JSON.stringify([geometry.type, parameters, geometry.boundingBox])
}

const geometries = new Map<string, THREE.BufferGeometry>()
const materials = new Map<string, THREE.Material>()

/** Hand-made models create their shapes and materials every time. This swaps each one for the first equal one. */
export function shareLooks(root: THREE.Object3D): void {
  root.traverse((mesh) => {
    if (!isPlain(mesh)) return
    const [shape, look] = [shapeOf(mesh.geometry), lookOf(mesh.material)]
    if (!geometries.has(shape)) geometries.set(shape, mesh.geometry)
    if (!materials.has(look)) materials.set(look, mesh.material)
    mesh.geometry = geometries.get(shape)!
    mesh.material = materials.get(look)!
  })
}

/** Joins the meshes of a group that never moves, one per material. */
export function mergeStill(group: THREE.Group): void {
  group.updateMatrixWorld(true)
  const sets = new Map<string, PlainMesh[]>()
  group.traverse((mesh) => {
    if (!isPlain(mesh)) return
    const key = [lookOf(mesh.material), Object.keys(mesh.geometry.attributes), mesh.castShadow, mesh.receiveShadow].join()
    sets.set(key, [...(sets.get(key) ?? []), mesh])
  })
  for (const meshes of sets.values()) {
    if (meshes.length < 2) continue
    const pieces = meshes.map(({ geometry, matrixWorld }) =>
      (geometry.index ? geometry.toNonIndexed() : geometry.clone()).applyMatrix4(matrixWorld)
    )
    const geometry = mergeGeometries(pieces)
    for (const piece of pieces) piece.dispose()
    if (!geometry) continue
    const merged = new THREE.Mesh(geometry, meshes[0].material)
    merged.castShadow = meshes[0].castShadow
    merged.receiveShadow = meshes[0].receiveShadow
    for (const mesh of meshes) mesh.removeFromParent()
    group.add(merged)
  }
}

/** One draw call: every part with the same shape and material. Those in view go first. */
interface Batch {
  mesh: THREE.InstancedMesh
  casts: boolean
  inView: number
  count: number
  inSunlight: boolean
}

interface Part {
  mesh: PlainMesh
  material?: THREE.Material
  batch?: Batch
}

interface Model {
  root: THREE.Object3D
  reach: number
  parts: Part[]
  inView: boolean
  inSunlight: boolean
}

export interface Instancer {
  /** Takes over the drawing of a model. `reach`: how many meters it extends from its origin. */
  add: (root: THREE.Object3D, reach: number) => void
  /** Call it once per frame, when everything is in its place and right before drawing. */
  update: (camera: THREE.Camera, sun: THREE.DirectionalLight) => void
}

/** `parent` must stay at the origin of the world. */
export function createInstancer(parent: THREE.Object3D): Instancer {
  const models: Model[] = []
  const batches = new Map<string, Batch>()
  const view = new THREE.Frustum()
  const matrix = new THREE.Matrix4()
  const sphere = new THREE.Sphere()

  const resize = (batch: Batch, size: number): void => {
    const old = batch.mesh
    const mesh = new THREE.InstancedMesh(old.geometry, old.material, size)
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
    mesh.instanceMatrix.array.set(old.instanceMatrix.array)
    mesh.receiveShadow = old.receiveShadow
    mesh.frustumCulled = false // update() already leaves out what is out of view
    // The shadows are drawn first, with everything. The picture, only with what is in view.
    mesh.onBeforeShadow = () => { mesh.count = batch.count }
    mesh.onBeforeRender = () => { mesh.count = batch.inView }
    old.removeFromParent()
    old.dispose()
    parent.add(mesh)
    batch.mesh = mesh
  }
  const batchOf = ({ geometry, material, castShadow, receiveShadow }: PlainMesh): Batch => {
    const key = [geometry.uuid, material.uuid, castShadow, receiveShadow].join()
    let batch = batches.get(key)
    if (!batch) {
      batch = { mesh: new THREE.InstancedMesh(geometry, material, 0), casts: castShadow, inView: 0, count: 0, inSunlight: false }
      batch.mesh.receiveShadow = receiveShadow
      resize(batch, 16)
      batches.set(key, batch)
    }
    return batch
  }
  const place = ({ parts, inView, inSunlight }: Model): void => {
    for (const part of parts) {
      if (!inView && !part.mesh.castShadow) continue
      if (!part.batch || part.material !== part.mesh.material) {
        part.material = part.mesh.material
        part.batch = batchOf(part.mesh)
      }
      const { batch } = part
      if (batch.count === batch.mesh.instanceMatrix.count) resize(batch, batch.count * 2)
      part.mesh.matrixWorld.toArray(batch.mesh.instanceMatrix.array, batch.count * 16)
      batch.count++
      batch.inSunlight ||= inSunlight
    }
  }

  return {
    add: (root, reach) => {
      const parts: Part[] = []
      root.traverse((mesh) => {
        if (!isPlain(mesh)) return
        mesh.layers.disableAll()
        parts.push({ mesh })
      })
      models.push({ root, reach, parts, inView: false, inSunlight: false })
    },

    update: (camera, sun) => {
      view.setFromProjectionMatrix(matrix.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse))
      sun.shadow.updateMatrices(sun) // it may have just moved, always together with its shadow map
      const sunlight = sun.shadow.getFrustum()
      for (const batch of batches.values()) {
        batch.count = 0
        batch.inSunlight = false
      }
      for (const model of models) {
        sphere.center.setFromMatrixPosition(model.root.matrixWorld)
        sphere.radius = model.reach
        model.inView = model.root.visible && view.intersectsSphere(sphere)
        model.inSunlight = model.root.visible && sunlight.intersectsSphere(sphere)
        if (model.inView) place(model)
      }
      for (const batch of batches.values()) batch.inView = batch.count
      // What is out of view can still cast its shadow into it
      for (const model of models) if (model.inSunlight && !model.inView) place(model)
      for (const { mesh, casts, count, inSunlight } of batches.values()) {
        mesh.visible = count > 0
        mesh.castShadow = casts && inSunlight
        if (!count) continue
        mesh.instanceMatrix.clearUpdateRanges()
        mesh.instanceMatrix.addUpdateRange(0, count * 16)
        mesh.instanceMatrix.needsUpdate = true
      }
    }
  }
}
