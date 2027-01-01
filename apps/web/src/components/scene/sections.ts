import * as THREE from 'three'

type Axis = 'x' | 'y' | 'z'
type Options = { colors?: Record<string, string> }
type Position = THREE.BufferAttribute | THREE.InterleavedBufferAttribute
type SegmentBuffer = { data: Float32Array; length: number }

// 世界坐标以米为单位。容差只吸收浮点舍入误差，不跨越模型缺口。
const EPS = 1e-7

// 相邻三角形在 Meshopt 网格中通常靠得很近。拖动切面时只访问
// 轴向范围可能相交的块。只缓存 CPU 数值，生命周期跟随源几何。
const BLOCK = 3 * 32
type Bounds = {
  position: Position
  index: THREE.BufferAttribute | null
  vertexVersion: number
  indexVersion: number | undefined
  start: number
  end: number
  ranges: Partial<Record<Axis, Float64Array>>
}
const boundsCache = new WeakMap<THREE.BufferGeometry, Bounds>()

function blockBounds(geometry: THREE.BufferGeometry, position: Position, start: number, end: number) {
  const { index } = geometry
  const vertexVersion = 'data' in position ? position.data.version : position.version
  const indexVersion = index?.version
  let bounds = boundsCache.get(geometry)
  if (
    !bounds ||
    bounds.position !== position ||
    bounds.index !== index ||
    bounds.vertexVersion !== vertexVersion ||
    bounds.indexVersion !== indexVersion ||
    bounds.start !== start ||
    bounds.end !== end
  ) {
    bounds = { position, index, vertexVersion, indexVersion, start, end, ranges: {} }
    boundsCache.set(geometry, bounds)
  }
  return bounds.ranges
}

function contourColor(mesh: THREE.Mesh, colors?: Options['colors']) {
  const override = colors?.[mesh.name]
  if (typeof override === 'string') return new THREE.Color(override)
  const mat = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material
  if (mat && 'color' in mat && mat.color instanceof THREE.Color) {
    // 珠白背景下，浅色材质的截线需要比模型本身更深。
    const color = mat.color.clone()
    const luminance = 0.213 * color.r + 0.715 * color.g + 0.072 * color.b
    if (luminance > 0.4) color.multiplyScalar(0.4 / luminance)
    return color
  }
  return new THREE.Color('#0284c7')
}

function readAxis(position: Position, component: number) {
  // 半精度和归一化整型必须先解码。普通浮点坐标只需读取当前切面轴。
  if (position instanceof THREE.Float16BufferAttribute) {
    return (i: number) =>
      component === 0 ? position.getX(i) : component === 1 ? position.getY(i) : position.getZ(i)
  }
  if (position.normalized) return (i: number) => position.getComponent(i, component)
  const array = position.array
  const interleaved = 'isInterleavedBufferAttribute' in position
  const stride = interleaved ? position.data.stride : position.itemSize
  const start = interleaved ? position.offset + component : component
  return (i: number) => array[i * stride + start]
}

function intersect(
  geometry: THREE.BufferGeometry,
  position: Position,
  axis: Axis,
  offset: number,
  points: SegmentBuffer,
) {
  const component = axis === 'x' ? 0 : axis === 'y' ? 1 : 2
  const index = geometry.index?.array
  const { start, count } = geometry.drawRange
  const end = Math.min(index?.length ?? position.count, start + count)
  if (end - start < 3) return
  const ranges = blockBounds(geometry, position, start, end)
  const needsBounds = !ranges[axis]
  const range = ranges[axis] ?? new Float64Array(2 * Math.ceil((end - start) / BLOCK))
  const coord = readAxis(position, component)
  const a = new THREE.Vector3()
  const b = new THREE.Vector3()
  const tip = new THREE.Vector3()

  function emit() {
    a[axis] = b[axis] = offset
    if (!Number.isFinite(a.x + a.y + a.z + b.x + b.y + b.z) || a.distanceToSquared(b) <= EPS * EPS) return
    if (points.length === points.data.length) {
      const next = new Float32Array(2 * points.length)
      next.set(points.data)
      points.data = next
    }
    a.toArray(points.data, points.length)
    b.toArray(points.data, points.length + 3)
    points.length += 6
  }

  // i 是与另外两个顶点异侧的顶点。只插值相交的两条边。
  function cross(i: number, j: number, k: number, di: number, dj: number, dk: number) {
    tip.fromBufferAttribute(position, i)
    a.fromBufferAttribute(position, j).lerp(tip, dj / (dj - di))
    b.fromBufferAttribute(position, k).lerp(tip, dk / (dk - di))
    emit()
  }

  // 共面的三角形只描外边，不显示剖分对角线。按坐标识别边，
  // 以兼容未索引的三角形和 UV 接缝处重复的顶点。
  const edges = new Map<string, { i: number; j: number; faces: number; onEdge: boolean }>()
  function key(point: THREE.Vector3) {
    const u = Math.round(point.getComponent((component + 1) % 3) / EPS)
    const v = Math.round(point.getComponent((component + 2) % 3) / EPS)
    return u + ',' + v
  }
  function edge(i: number, j: number, coplanar: boolean) {
    const p = key(a.fromBufferAttribute(position, i))
    const q = key(b.fromBufferAttribute(position, j))
    if (p === q) return
    const id = p < q ? p + '/' + q : q + '/' + p
    const entry = edges.get(id) ?? { i, j, faces: 0, onEdge: false }
    if (coplanar) entry.faces++
    else entry.onEdge = true
    edges.set(id, entry)
  }

  function cut(i: number, j: number, k: number, di: number, dj: number, dk: number) {
    if (!Number.isFinite(di + dj + dk)) return
    if (Math.abs(di) <= EPS) di = 0
    if (Math.abs(dj) <= EPS) dj = 0
    if (Math.abs(dk) <= EPS) dk = 0

    if (di === 0 && dj === 0 && dk === 0) {
      // 共线或重复顶点构成的退化面不能抵消相邻有效面的边界。
      tip.fromBufferAttribute(position, i)
      a.fromBufferAttribute(position, j).sub(tip)
      b.fromBufferAttribute(position, k).sub(tip)
      const area = a.cross(b)[axis]
      if (!Number.isFinite(area) || Math.abs(area) <= EPS * EPS) return
      edge(i, j, true)
      edge(j, k, true)
      edge(k, i, true)
    } else if (di === 0 && dj === 0) {
      edge(i, j, false)
    } else if (dj === 0 && dk === 0) {
      edge(j, k, false)
    } else if (dk === 0 && di === 0) {
      edge(k, i, false)
    } else if (di < 0 !== dj < 0) {
      if (di < 0 === dk < 0) cross(j, i, k, dj, di, dk)
      else cross(i, j, k, di, dj, dk)
    } else if (dk < 0 !== di < 0) {
      cross(k, i, j, dk, di, dj)
    }
  }

  const lower = offset - EPS
  const upper = offset + EPS
  for (let block = start, id = 0; block + 2 < end; block += BLOCK, id += 2) {
    if (!needsBounds && (range[id] > upper || range[id + 1] < lower)) continue
    const limit = Math.min(end, block + BLOCK)
    let min = Infinity
    let max = -Infinity
    for (let t = block; t + 2 < limit; t += 3) {
      const i = index ? index[t] : t
      const j = index ? index[t + 1] : t + 1
      const k = index ? index[t + 2] : t + 2
      const pi = coord(i)
      const pj = coord(j)
      const pk = coord(k)
      if (needsBounds) {
        min = Math.min(min, pi, pj, pk)
        max = Math.max(max, pi, pj, pk)
      }
      if ((pi > upper && pj > upper && pk > upper) || (pi < lower && pj < lower && pk < lower)) continue
      cut(i, j, k, pi - offset, pj - offset, pk - offset)
    }
    if (needsBounds) {
      range[id] = min
      range[id + 1] = max
    }
  }
  if (needsBounds) ranges[axis] = range
  for (const { i, j, faces, onEdge } of edges.values()) {
    if (!onEdge && faces !== 1) continue
    a.fromBufferAttribute(position, i)
    b.fromBufferAttribute(position, j)
    emit()
  }
}

/**
 * 在已烘焙的模型根坐标中，截取传入网格的静息表面。offset 以米为单位。
 * 与模型共用父节点；不叠加场景变换、呼吸变形或裁剪材质。
 * 仅绘真实交线，不为开放表面封口，也不跨内腔填色。
 * 改写源坐标或索引后应按 Three.js 约定设置 needsUpdate 并更新已有包围盒。
 */
export function createSections(
  meshes: THREE.Mesh[],
  axis: Axis,
  offset: number,
  options: Options = {},
): THREE.Group {
  const group = new THREE.Group()
  group.name = 'anatomy-sections'
  if (!Number.isFinite(offset)) return group
  const points: SegmentBuffer = { data: new Float32Array(6 * 128), length: 0 }
  const spans: { end: number; color: THREE.Color }[] = []

  for (const mesh of meshes) {
    const { geometry } = mesh
    const bounds = geometry.boundingBox
    if (bounds && (bounds.min[axis] > offset + EPS || bounds.max[axis] < offset - EPS)) continue
    const position = geometry.getAttribute('position')
    if (!position || position.itemSize < 3) continue
    const start = points.length
    intersect(geometry, position, axis, offset, points)
    if (points.length === start) continue
    spans.push({ end: points.length, color: contourColor(mesh, options.colors) })
  }
  if (!points.length) return group

  // 所有器官一次绘制。保留深度遮挡，避免覆盖未切开的近侧表面。
  const colors = new Float32Array(points.length)
  let p = 0
  for (const { end, color } of spans) {
    for (; p < end; p += 3) color.toArray(colors, p)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(points.data.subarray(0, points.length), 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  const material = new THREE.LineBasicMaterial({
    vertexColors: true,
    toneMapped: false,
    transparent: true,
    depthTest: true,
    depthWrite: false,
  })
  const lines = new THREE.LineSegments(geometry, material)
  lines.name = 'section-contours'
  lines.raycast = () => {} // 不拦截器官拾取
  group.renderOrder = lines.renderOrder = 5
  group.add(lines)
  return group
}

/** 只释放本次截线的资源，不触碰模型的几何或材质。可重复调用。 */
export function disposeSections(group: THREE.Group): void {
  group.removeFromParent()
  for (const child of group.children) {
    if (!(child instanceof THREE.LineSegments)) continue
    child.geometry.dispose()
    if (Array.isArray(child.material)) child.material.forEach((m) => m.dispose())
    else child.material.dispose()
  }
  group.clear()
}
