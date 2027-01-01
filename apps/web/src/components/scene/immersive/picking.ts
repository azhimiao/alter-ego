import * as THREE from 'three'

type Block = { bounds: THREE.Box3, start: number, end: number }
const blockSize = 128 * 3

/**
 * Meshopt stores neighbouring triangles together. Bounds per contiguous index
 * range cheaply reject most of a dense mesh before Three's exact triangle test.
 * Prepare a little at a time. Unprepared meshes still use normal raycasting.
 */
export class MeshPicker {
  private readonly blocks = new WeakMap<THREE.Mesh, Block[]>()
  private readonly inverse = new THREE.Matrix4()
  private readonly localRay = new THREE.Ray()
  private pending: Iterator<void> | null

  constructor(meshes: Iterable<THREE.Mesh>) {
    this.pending = this.prepare(meshes)
  }

  private *prepare(meshes: Iterable<THREE.Mesh>) {
    const vertex = new THREE.Vector3()
    for (const mesh of meshes) {
      const { index, attributes } = mesh.geometry
      if (!index || index.count < 4800 || mesh instanceof THREE.SkinnedMesh) continue
      const blocks: Block[] = []
      for (let start = 0; start < index.count; start += blockSize) {
        const end = Math.min(start + blockSize, index.count)
        const bounds = new THREE.Box3()
        for (let i = start; i < end; i++) {
          vertex.fromBufferAttribute(attributes.position, index.getX(i))
          bounds.expandByPoint(vertex)
        }
        blocks.push({ start, end, bounds })
        if (blocks.length % 10 === 0) yield
      }
      this.blocks.set(mesh, blocks)
    }
  }

  warm() {
    if (!this.pending) return
    const deadline = performance.now() + 0.65
    do {
      if (this.pending.next().done) {
        this.pending = null
        break
      }
    } while (performance.now() < deadline)
  }

  nearest(raycaster: THREE.Raycaster, meshes: THREE.Mesh[]) {
    const hits: THREE.Intersection<THREE.Mesh>[] = []
    for (const mesh of meshes) {
      if (!mesh.visible || !mesh.layers.test(raycaster.layers)) continue
      const blocks = this.blocks.get(mesh)
      const geometry = mesh.geometry
      const { start, count } = geometry.drawRange
      // Bounds describe the rest pose only. Let Three handle morphs and custom draw ranges.
      if (!blocks || start !== 0 || count !== Infinity || mesh.morphTargetInfluences?.some(weight => weight !== 0)) {
        mesh.raycast(raycaster, hits)
        continue
      }
      this.localRay.copy(raycaster.ray).applyMatrix4(this.inverse.copy(mesh.matrixWorld).invert())
      if (geometry.boundingBox && !this.localRay.intersectsBox(geometry.boundingBox)) continue
      // Geometry is private to this XR session. Restore it before the next render,
      // including when the magnified copy shares the selected mesh's buffers.
      try {
        let i = 0
        while (i < blocks.length) {
          const block = blocks[i++]
          if (!this.localRay.intersectsBox(block.bounds)) continue
          let end = block.end
          while (i < blocks.length && this.localRay.intersectsBox(blocks[i].bounds)) end = blocks[i++].end
          geometry.setDrawRange(block.start, end - block.start)
          mesh.raycast(raycaster, hits)
        }
      } finally {
        geometry.setDrawRange(start, count)
      }
    }
    return hits.sort((a, b) => a.distance - b.distance)[0]
  }
}
