import { strict as assert } from 'node:assert'
import { test } from 'node:test'
import * as THREE from 'three'
import { createSections, disposeSections } from '../../apps/web/src/components/scene/sections'

type Axis = 'x' | 'y' | 'z'

function near(actual: number, expected: number, tolerance = 1e-6) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} ≠ ${expected}`)
}

function measure(group: THREE.Group, axis: Axis, offset: number) {
  assert.equal(group.children.length, 1)
  const line = group.children[0]
  assert.ok(line instanceof THREE.LineSegments)
  const positions = line.geometry.getAttribute('position')
  assert.equal(positions.count % 2, 0)
  const vertices: THREE.Vector3[] = []
  const degree = new Map<string, number>()
  let length = 0
  for (let i = 0; i < positions.count; i++) {
    const p = new THREE.Vector3().fromBufferAttribute(positions, i)
    assert.ok(p.toArray().every(Number.isFinite))
    near(p[axis], offset)
    const key = p.toArray().map(v => Math.round(v * 1e6)).join(',')
    degree.set(key, 1 + (degree.get(key) ?? 0))
    if (i % 2) {
      const size = p.distanceTo(vertices[i - 1])
      assert.ok(size > 0)
      length += size
    }
    vertices.push(p)
  }
  return { line, length, vertices, degrees: [...degree.values()] }
}

test('球的赤道边只画一次，偏心截线仍闭合，切点与外部平面无伪线', () => {
  const sphere = new THREE.Mesh(new THREE.SphereGeometry(0.4, 64, 32))
  for (const offset of [0, 0.123]) {
    const group = createSections([sphere], 'y', offset)
    const { length, vertices, degrees } = measure(group, 'y', offset)
    const radius = Math.sqrt(0.4 ** 2 - offset ** 2)
    for (const p of vertices) near(Math.hypot(p.x, p.z), radius, 0.001)
    near(length, 2 * Math.PI * radius, 0.006)
    assert.ok(degrees.every(d => d === 2))
    if (!offset) assert.equal(vertices.length, 128)
    disposeSections(group)
  }
  for (const offset of [-0.4, 0.4, 0.41, NaN]) {
    assert.equal(createSections([sphere], 'y', offset).children.length, 0)
  }
})

test('立方体三轴内切与贴面剖切，索引和非索引几何均无对角线', () => {
  const box = new THREE.BoxGeometry(2, 2, 2)
  for (const geometry of [box, box.toNonIndexed()]) {
    for (const axis of ['x', 'y', 'z'] as const) {
      for (const offset of [-1, -0.24, 0, 0.63, 1]) {
        const group = createSections([new THREE.Mesh(geometry)], axis, offset)
        const { length, vertices, degrees } = measure(group, axis, offset)
        near(length, 8)
        assert.equal(vertices.length, Math.abs(offset) === 1 ? 8 : 16)
        assert.ok(degrees.every(d => d === 2))
        disposeSections(group)
      }
    }
  }
})

test('缺面的截线保留两个开口端点，内外两层边界不连桥或填色', () => {
  const box = new THREE.BoxGeometry(2, 2, 2)
  box.setDrawRange(6, 30)
  const open = createSections([new THREE.Mesh(box)], 'z', 0)
  const gap = measure(open, 'z', 0)
  near(gap.length, 6)
  assert.equal(gap.degrees.filter(d => d === 1).length, 2)
  disposeSections(open)

  const shells = new THREE.BufferGeometry()
  const outer = box.toNonIndexed().getAttribute('position')
  const inner = new THREE.BoxGeometry(1, 1, 1).toNonIndexed().getAttribute('position')
  shells.setAttribute('position', new THREE.Float32BufferAttribute([...outer.array, ...inner.array], 3))
  const group = createSections([new THREE.Mesh(shells)], 'z', 0)
  const hollow = measure(group, 'z', 0)
  near(hollow.length, 12)
  assert.ok(hollow.degrees.every(d => d === 2))
  assert.ok(hollow.vertices.every(v => Math.max(Math.abs(v.x), Math.abs(v.y)) >= 0.5))
  disposeSections(group)
})

test('交错量化坐标按归一化值切割，不跟随呼吸变形和父级姿态', () => {
  const base = new THREE.InterleavedBuffer(new Int16Array([
    17, -32768, -32768, 0, 18, 32767, -32768, 0, 19, -32768, 32767, 0,
  ]), 4)
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.InterleavedBufferAttribute(base, 3, 1, true))
  geometry.setIndex([0, 1, 2])
  geometry.morphTargetsRelative = true
  geometry.morphAttributes.position = [new THREE.Float32BufferAttribute([2, 0, 0, 2, 0, 0, 2, 0, 0], 3)]
  const mesh = new THREE.Mesh(geometry)
  mesh.morphTargetInfluences = [1]
  const root = new THREE.Group()
  root.add(mesh)
  root.rotation.x = 0.6
  root.position.set(1, 2, 3)
  root.updateMatrixWorld()
  const group = createSections([mesh], 'x', 0)
  const { length, vertices } = measure(group, 'x', 0)
  near(length, 1)
  assert.deepEqual(vertices.map(p => p.y).sort(), [-1, 0])
  assert.deepEqual(mesh.morphTargetInfluences, [1])
  assert.equal(geometry.boundingBox, null)
  disposeSections(group)
})

test('长网格使用 32 位索引，越过 65535 号顶点且不截断结果', () => {
  const geometry = new THREE.PlaneGeometry(2, 2, 40_000, 1)
  assert.ok(geometry.index?.array instanceof Uint32Array)
  const mesh = new THREE.Mesh(geometry)
  for (const offset of [-0.99998, 0, 0.99998]) {
    const group = createSections([mesh], 'x', offset)
    near(measure(group, 'x', offset).length, 2)
    disposeSections(group)
  }
  const across = createSections([mesh], 'y', 0)
  const line = across.children[0]
  assert.ok(line instanceof THREE.LineSegments)
  assert.equal(line.geometry.getAttribute('position').count, 160_000)
  disposeSections(across)
})

test('半精度顶点、索引、绘制区间变化时，先前的分块范围失效', () => {
  const geometry = new THREE.BufferGeometry()
  const positions = new THREE.Float16BufferAttribute(new Uint16Array(12), 3)
  positions.setXYZ(0, 1, -1, 0)
  positions.setXYZ(1, 1, 1, 0)
  positions.setXYZ(2, 0.5, 0, 0)
  positions.setXYZ(3, -1, 0, 0)
  geometry.setAttribute('position', positions)
  geometry.setIndex([0, 1, 2, 0, 1, 3])
  const mesh = new THREE.Mesh(geometry)
  const section = () => createSections([mesh], 'x', 0)
  function assertCrossing() {
    const group = section()
    near(measure(group, 'x', 0).length, 1)
    disposeSections(group)
  }
  geometry.setDrawRange(0, 3)
  assert.equal(section().children.length, 0)
  geometry.setDrawRange(3, 3)
  assertCrossing()
  geometry.setDrawRange(0, 3)
  assert.equal(section().children.length, 0)
  positions.setX(2, -1)
  positions.needsUpdate = true
  assertCrossing()
  positions.setX(2, 0.5)
  positions.needsUpdate = true
  assert.equal(section().children.length, 0)
  assert.ok(geometry.index)
  geometry.index.setX(2, 3)
  geometry.index.needsUpdate = true
  assertCrossing()
})

test('退化、无位置、无效索引和残缺三角形都不生成伪截线', () => {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([
    0, 0, 0, 0, 1, 0, NaN, 0, 0, 1, 1, 0, 0, 2, 0,
  ], 3))
  geometry.setIndex([0, 0, 0, 0, 1, 2, 0, 1, 42, 1, 3, 3, 0, 1, 4, 0, 1])
  const group = createSections([new THREE.Mesh(), new THREE.Mesh(geometry)], 'x', 0)
  assert.equal(group.children.length, 0)
  disposeSections(group)
})

test('颜色按网格名优先，合批不拦截拾取，重复释放不影响原模型', () => {
  const geometry = new THREE.BoxGeometry(1, 1, 1)
  const mat = new THREE.MeshBasicMaterial({ color: '#276139' })
  const first = new THREE.Mesh(geometry, mat)
  const second = new THREE.Mesh(geometry, mat)
  first.name = 'a'
  second.name = 'b'
  const group = createSections([first, second], 'x', 0, { colors: { a: '#ea5634' } })
  new THREE.Group().add(group)
  const { line } = measure(group, 'x', 0)
  const color = line.geometry.getAttribute('color')
  assert.equal(color.count, 32)
  for (let i = 0; i < color.count; i++) {
    const actual = new THREE.Color().fromBufferAttribute(color, i).getHexString()
    assert.equal(actual, i < 16 ? 'ea5634' : '276139')
  }
  assert.equal(new THREE.Raycaster().intersectObject(group).length, 0)
  let disposed = 0
  line.geometry.addEventListener('dispose', () => disposed++)
  line.material.addEventListener('dispose', () => disposed++)
  mat.addEventListener('dispose', () => assert.fail('释放了原材质'))
  geometry.addEventListener('dispose', () => assert.fail('释放了原几何体'))
  disposeSections(group)
  disposeSections(group)
  assert.equal(disposed, 2)
  assert.equal(group.parent, null)
  assert.equal(group.children.length, 0)
})
