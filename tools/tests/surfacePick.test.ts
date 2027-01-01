/**
 * From the project root after npm ci:
 * npx tsc tools/tests/surfacePick.test.ts --target ES2022 --module node16 --strict --skipLibCheck --outDir .check
 * node --test .check/tools/tests/surfacePick.test.js
 */
import { strict as assert } from 'node:assert'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { PerspectiveCamera, Raycaster, Vector2, Vector3, type Mesh } from 'three'
import { surfacePick } from '../../apps/web/src/components/scene/surfacePick'

type Sex = 'male' | 'female'
type Direction = 'front' | 'back' | 'left' | 'right'
type Point = [number, number, number]
const anchors: Record<string, Record<Sex, Point> & { side: string }> = JSON.parse(
  readFileSync('packages/shared-schema/anchors.json', 'utf8'),
)
const axes: Record<Direction, Point> = {
  front: [0, 0, 1], back: [0, 0, -1], left: [1, 0, 0], right: [-1, 0, 0],
}

async function loadSkin(sex: Sex) {
  const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js')
  const { MeshoptDecoder } = await import('three/addons/libs/meshopt_decoder.module.js')
  const bytes = readFileSync('apps/web/public/models/anatomy-' + sex + '.glb')
  const file = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(Uint8Array.from(bytes).buffer, '')
  const mesh = file.scene.getObjectByName('skin') as Mesh
  assert.ok(mesh?.isMesh)
  mesh.updateWorldMatrix(true, false)
  return mesh
}

function hit(mesh: Mesh, sex: Sex, point: Vector3, view: Direction) {
  const outward = new Vector3(...axes[view])
  const origin = point.clone().addScaledVector(outward, 3)
  const ray = new Raycaster(origin, outward.negate())
  const nearest = ray.intersectObject(mesh, false)[0]
  assert.ok(nearest, sex + ' ' + view + ' ray missed at ' + point.toArray().join())
  return surfacePick(mesh.worldToLocal(nearest.point), sex)
}

test('non-finite or invalid model coordinates return no result', () => {
  for (const p of [new Vector3(0, Infinity, 0), new Vector3(NaN, 1, 0), new Vector3(.6, 2, .6)]) {
    assert.equal(surfacePick(p, 'male'), null)
  }
})

for (const sex of ['female', 'male'] as const) {
  const skin = loadSkin(sex)

  test(sex + ' · lower abdomen and pelvic midline cannot pick an adjacent wrist', async () => {
    const mesh = await skin
    const mid = anchors.lower_abdomen[sex][1]
    for (const offset of [-.014, 0, .024]) {
      for (const x of [-.057, -.032, -.005, 0, .005, .032, .057]) {
        const p = new Vector3(x, mid + offset, 0)
        assert.equal(hit(mesh, sex, p, 'front'), 'lower_abdomen', p.toArray().join())
      }
    }
    for (const y of [anchors.pelvic[sex][1], anchors.left_wrist[sex][1]]) {
      assert.equal(hit(mesh, sex, new Vector3(0, y, 0), 'front'), 'pelvic')
    }
  })

  test(sex + ' · orthographic rays through anterior, posterior and both lateral landmarks', async () => {
    const mesh = await skin
    const probes: [string, Direction][] = []
    for (const id of ['forehead', 'nose', 'jaw', 'neck', 'throat', 'chest', 'upper_abdomen', 'abdomen', 'lower_abdomen', 'pelvic']) {
      probes.push([id, 'front'])
    }
    for (const id of ['head', 'nape', 'upper_back', 'back', 'lower_back', 'glute']) probes.push([id, 'back'])
    for (const side of ['left', 'right'] as const) {
      for (const id of ['eye', 'cheek', 'chest', 'abdomen', 'hip', 'shoulder', 'upper_arm', 'elbow', 'forearm', 'wrist', 'hand', 'finger', 'thigh', 'knee', 'shin', 'ankle']) {
        probes.push([side + '_' + id, 'front'])
      }
      for (const id of ['back', 'waist', 'glute', 'calf']) probes.push([side + '_' + id, 'back'])
      for (const id of ['ear', 'temple', 'neck', 'shoulder', 'upper_arm', 'elbow', 'forearm', 'wrist', 'hand', 'ankle', 'foot', 'heel', 'toe']) {
        probes.push([side + '_' + id, side])
      }
    }
    const errors: string[] = []
    for (const [id, view] of probes) {
      const p = new Vector3(...anchors[id][sex])
      // In front elevation the male chin occludes the upper throat anchor.
      // Aim below the visible jaw instead of selecting through the skin.
      if (id === 'throat' && sex === 'male') p.y = 1.488
      const selected = hit(mesh, sex, p, view)
      if (selected !== id) errors.push(view + ' ' + id + ' → ' + selected)
    }
    assert.deepEqual(errors, [])
  })

  test(sex + ' · abdominal surface picks survive perspective, camera distance and yaw', async () => {
    const mesh = (await skin).clone()
    const height = sex === 'male' ? 1.71943 : 1.62
    const aim = new Vector3(0, height * .465, 0)
    const ray = new Raycaster()
    const anchor = new Vector3(...anchors.lower_abdomen[sex])
    for (const yaw of [-.57, -.225, 0, .28, .57]) {
      mesh.rotation.y = yaw
      mesh.updateMatrixWorld()
      for (const [w, h] of [[1440, 684], [1280, 542], [390, 597]]) {
        const camera = new PerspectiveCamera(32, w / h, .012, 45)
        const distance = height * 1.165 / (.57349 * (w === 1280 ? 1.6 : 1))
        camera.position.set(0, Math.sin(.038) * distance, Math.cos(.038) * distance).add(aim)
        camera.lookAt(aim)
        camera.updateMatrixWorld()
        const ndc = mesh.localToWorld(anchor.clone()).project(camera)
        // Quantize to visible pixels and include ±2px of ordinary pointer error.
        for (const offset of [-2, 0, 2]) {
          const x = (Math.round(ndc.x * w / 2) + offset) * 2 / w
          const y = (Math.round(ndc.y * h / 2) + offset) * 2 / h
          ray.setFromCamera(new Vector2(x, y), camera)
          const hit = ray.intersectObject(mesh, false)[0]
          assert.ok(hit)
          assert.equal(surfacePick(mesh.worldToLocal(hit.point), sex), 'lower_abdomen')
        }
      }
    }
  })

  test(sex + ' · every rest vertex selects an existing, correctly sided catalog ID', async () => {
    const mesh = await skin
    const position = mesh.geometry.attributes.position
    const v = new Vector3()
    const visited = new Set<string>()
    for (let i = 0; i < position.count; i++) {
      v.fromBufferAttribute(position, i)
      const id = surfacePick(v, sex)
      assert.ok(id && anchors[id]?.[sex], 'unmapped vertex ' + i + ' at ' + v.toArray().join())
      if (id.startsWith('left_')) assert.ok(v.x >= 0)
      if (id.startsWith('right_')) assert.ok(v.x < 0)
      if (Math.abs(v.x) < .115) assert.doesNotMatch(id, /_(wrist|finger|hand|elbow|forearm|upper_arm)$/)
      visited.add(id)
    }
    assert.ok(visited.size >= 60)
  })
}
