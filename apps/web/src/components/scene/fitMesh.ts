import * as THREE from 'three'

/** Each length and the plane height are divided by standing height. */
export type Section = { level: number; width: number; depth: number | null }
type Sex = 'female' | 'male'
type Knot = [number, number]
type Field = (u: number) => number

// Calibrated on the two *clothed* ALTER EGO training shells, in metres.
// At the fused sleeve/torso and thigh boundaries the cut is a design landmark.
// Columns are head, shoulder, chest, waist, hip, one thigh and one calf.
const levels = [0.94, 0.82, 0.73, 0.62, 0.53, 0.42, 0.2]
const templates = {
  female: {
    height: 1.62,
    width: [0.148, 0.371, 0.294, 0.259, 0.336, 0.169, 0.11],
    depth: [0.192, 0.137, 0.209, 0.168, 0.22, 0.162, 0.115],
    center: [-0.008, -0.042, -0.0005, 0.004, -0.036, 0.001, -0.037],
    edges: [0.187, 0.188, 0.174, 0.156, 0.136, 0.128, 0.133, 0.147],
    gaps: [0.022, 0.011, 0.023, 0.017, 0.02, 0.019, 0.012, 0.026],
    calfGap: 0.071,
  },
  male: {
    height: 1.71943,
    width: [0.162, 0.431, 0.32, 0.284, 0.332, 0.167, 0.119],
    depth: [0.212, 0.189, 0.261, 0.211, 0.231, 0.177, 0.134],
    center: [-0.02, -0.038, -0.0065, 0.0045, -0.026, -0.0115, -0.046],
    edges: [0.174, 0.177, 0.172, 0.159, 0.148, 0.154, 0.156, 0.16],
    gaps: [0.051, 0.042, 0.046, 0.033, 0.026, 0.013, 0.019, 0.025],
    calfGap: 0.017,
  },
}

// Appearance controls. These are interpolation limits, not population estimates.
const low = [0.92, 0.83, 0.79, 0.76, 0.79, 0.78, 0.8]
const high = [1.09, 1.2, 1.27, 1.4, 1.27, 1.27, 1.23]
const gain = [0.015, 0.09, 0.105, 0.145, 0.104, 0.112, 0.104]
const maxJump = [0.3, 0.2, 0.23, 0.21, 0.15, 0.26]
const clamp = THREE.MathUtils.clamp
const mix = THREE.MathUtils.lerp
const bounded = (x: number) => (Number.isFinite(x) ? clamp(x, -1, 1) : 0)

// Shape-preserving cubic interpolation, with level tangents at extrema.
// The fixed endpoints keep the soles, face and crown from inheriting a bend.
function curve(knots: Knot[]): Field {
  const differences = knots.slice(1).map(([x, y], i) => (y - knots[i][1]) / (x - knots[i][0]))
  const slopes = knots.map(([x], i) => {
    if (!i || i === knots.length - 1) return 0
    const left = differences[i - 1],
      right = differences[i]
    if (left * right <= 0) return 0
    const a = x - knots[i - 1][0],
      b = knots[i + 1][0] - x
    return (3 * (a + b)) / ((2 * b + a) / left + (b + 2 * a) / right)
  })
  return (u: number) => {
    if (u <= knots[0][0]) return knots[0][1]
    let i = 0
    while (i + 1 < knots.length && u > knots[i + 1][0]) ++i
    if (i === knots.length - 1) return knots[i][1]
    const [x, y] = knots[i],
      [nextX, nextY] = knots[i + 1]
    const gap = nextX - x,
      s = (u - x) / gap,
      c = 1 - s
    return mix(y, nextY, s * s * (3 - 2 * s)) + gap * s * c * (c * slopes[i] - s * slopes[i + 1])
  }
}

function coefficients(sections: Section[], sex: Sex, dimension: 'width' | 'depth', build: number) {
  const template = templates[sex]
  const values = levels.map((level, i) => {
    const reading = sections.find((s) => s && Math.abs(s.level - level) < 0.001)?.[dimension]
    const ratio =
      reading != null && reading > 0 && Number.isFinite(reading)
        ? (reading * template.height) / template[dimension][i]
        : 1
    return clamp(ratio + gain[i] * build, low[i], high[i])
  })
  // A stray sleeve, loose clothing or hair must not create a spike between rows.
  // Spread only the excess jump over the two neighbouring landmarks.
  for (let pass = 0; pass < 5; pass++) {
    for (let i = 0; i < values.length - 1; i++) {
      const d = values[i + 1] - values[i]
      if (Math.abs(d) <= maxJump[i]) continue
      const e = (d - Math.sign(d) * maxJump[i]) * 0.5
      values[i] = clamp(values[i] + e, low[i], high[i])
      values[i + 1] = clamp(values[i + 1] - e, low[i + 1], high[i + 1])
    }
  }
  return values
}

function throughSections(values: number[], foot: number): Field {
  return curve([
    [0.055, foot],
    [0.2, values[6]],
    [0.42, values[5]],
    [0.53, values[4]],
    [0.62, values[3]],
    [0.73, values[2]],
    [0.82, values[1]],
    [0.888, values[0]],
  ])
}

// At fixed y, X is strictly increasing. A softly rounded change of slope
// preserves the negative space between torso and arms. The origin stays put.
function smoothHinge(x: number, band: number) {
  if (x >= band) return x
  if (x <= -band) return 0
  return ((x + band) * (x + band)) / (4 * band)
}

const resolution = 1024
const stride = 8

/**
 * Fit the visible suit only. Never call this on the atlas organs or skeleton.
 * Independent output buffers keep the shared GLTF and historical views intact.
 * bindAvatar may use project for its joints before applying the user's scale.
 */
export function fitSurface(
  source: THREE.BufferGeometry,
  sex: Sex,
  sections: Section[],
  build: number,
  posture: number,
) {
  const geometry = source.clone()
  const template = templates[sex]
  const height = template.height
  build = bounded(build)
  posture = bounded(posture)
  const widths = coefficients(sections, sex, 'width', build)
  const depths = coefficients(sections, sex, 'depth', build)
  const identity = (p: THREE.Vector3) => p.clone()
  if (!posture && widths.every((v) => v === 1) && depths.every((v) => v === 1)) {
    return { geometry, project: identity, unproject: identity }
  }

  const sx = throughSections(widths, 1)
  const sz = throughSections(depths, 1)
  const center = throughSections(template.center, 0)
  const spine = curve([
    [0.38, 0],
    [0.53, -0.065],
    [0.7, 0.19],
    [0.84, 0.66],
    [0.918, 1],
  ])
  // Limit the effect of a waist or hip change on palm and sleeve thickness.
  // At the calf, keep the negative space between the legs close to the source.
  const cuts = [0.42, 0.475, 0.53, 0.58, 0.62, 0.66, 0.69, 0.73]
  const edge = curve([
    [0.2, template.calfGap],
    [0.35, template.calfGap * 0.56],
    [0.38, template.edges[0]],
    ...cuts.map((u, i): Knot => [u, template.edges[i]]),
  ])
  const gap = curve(cuts.map((u, i) => [u, template.gaps[i]]))
  const hands = curve([
    [0.394, 0],
    [0.42, 1],
    [0.63, 1],
    [0.707, 0.35],
    [0.772, 0],
  ])
  const inside = curve([
    [0.07, 0],
    [0.208, 1],
    [0.3, 0.89],
    [0.36, 0],
  ])
  const armWidth = 1 + 0.27 * (widths[2] - 1) + 0.16 * (widths[3] - 1)
  // Fit a smooth path through the sleeve separately. Without this correction
  // a narrow thigh, a wide shirt and a narrow chest would bend the fingers
  // and elbows to match the clothing outline.
  const shoulder = template.width[1] * 0.5 * (widths[1] - 1)
  const hip = template.width[4] * 0.5 * (0.8 * (widths[4] - 1) + 0.2 * (widths[5] - 1))
  const elbow = Math.max(
    0.31 * hip + 0.37 * shoulder + 0.32 * template.width[2] * 0.5 * (widths[2] - 1),
    template.width[3] * 0.5 * (widths[3] - 1) - 0.006,
  )
  const sleeve = curve([
    [0.51, hip],
    [0.627, elbow],
    [0.81, shoulder],
  ])

  // A small, per-fit lookup table makes the same map cheap to apply to the
  // 57k vertices, their normals, every breath endpoint, joints and pick points.
  const table = new Float64Array((resolution + 1) * stride)
  for (let i = 0; i <= resolution; ++i) {
    const u = i / resolution,
      k = i * stride
    const w = sx(u),
      d = sz(u)
    const a = mix(w, 1 - 0.25 * (w - 1), inside(u))
    const b = mix(w, armWidth, hands(u))
    table[k] = a
    table[k + 1] = b - a
    table[k + 2] = edge(u)
    table[k + 3] = Math.min(0.018, 0.45 * table[k + 2], mix(0.018, 0.36 * gap(u), hands(u)))
    table[k + 4] = d
    table[k + 5] = center(u) * (1 - d) + posture * 0.041 * height * spine(u)
    table[k + 6] = table[k + 2] + gap(u)
    const slope = 1 + (sleeve(u) - (a - 1) * table[k + 2] - (b - 1) * 0.031) / gap(u)
    table[k + 7] = hands(u) * (clamp(slope, 0.55, 2.35) - b)
  }

  const at = (y: number) => clamp((y * resolution) / height, 0, resolution)
  const offset = (t: number) => Math.min(Math.floor(t), resolution - 1) * stride
  function read(k: number, s: number) {
    return table[k] + (table[k + stride] - table[k]) * s
  }
  function magnitude(x: number, k: number, s: number) {
    const band = read(k + 3, s),
      h = smoothHinge(x - read(k + 2, s), band)
    return x * read(k, s) + read(k + 1, s) * h + read(k + 7, s) * (h - smoothHinge(x - read(k + 6, s), band))
  }
  function map(x: number, y: number, z: number, out: THREE.Vector3) {
    const t = at(y),
      k = offset(t),
      s = t - k / stride
    return out.set(Math.sign(x) * magnitude(Math.abs(x), k, s), y, read(k + 4, s) * z + read(k + 5, s))
  }
  const project = (p: THREE.Vector3) => map(p.x, p.y, p.z, new THREE.Vector3())
  function unproject(p: THREE.Vector3) {
    const t = at(p.y),
      k = offset(t),
      s = t - k / stride
    const x = Math.abs(p.x)
    let l = 0,
      r = x / 0.55
    for (let i = 0; i < 40; ++i) {
      const m = (l + r) * 0.5
      if (magnitude(m, k, s) < x) l = m
      else r = m
    }
    return new THREE.Vector3(Math.sign(p.x) * (l + r) * 0.5, p.y, (p.z - read(k + 5, s)) / read(k + 4, s))
  }

  const position = geometry.getAttribute('position')
  const normal = geometry.getAttribute('normal')
  const deltas = geometry.morphAttributes.position || []
  const base = new THREE.Vector3(),
    tip = new THREE.Vector3()
  const n = new THREE.Vector3()
  for (let i = 0; i < position.count; ++i) {
    const x = position.getX(i),
      y = position.getY(i),
      z = position.getZ(i)
    map(x, y, z, base)
    position.setXYZ(i, base.x, base.y, base.z)
    for (const delta of deltas) {
      const dx = delta.getX(i),
        dy = delta.getY(i),
        dz = delta.getZ(i)
      if (geometry.morphTargetsRelative) {
        if (dx === 0 && dy === 0 && dz === 0) continue
        map(x + dx, y + dy, z + dz, tip).sub(base)
      } else {
        map(dx, dy, dz, tip)
      }
      delta.setXYZ(i, tip.x, tip.y, tip.z)
    }
    if (normal) {
      // Inverse transpose of the spatial Jacobian. Preserve the original
      // smoothly shaded face and suit seams, including quantised GLTF normals.
      const t = at(y),
        k = offset(t),
        s = t - k / stride
      const ax = Math.abs(x)
      const band = read(k + 3, s),
        hinge = ax - read(k + 2, s)
      const near = clamp(0.5 + (0.5 * hinge) / band, 0, 1)
      const far = clamp(0.5 + (0.5 * (ax - read(k + 6, s))) / band, 0, 1)
      const fx = read(k, s) + read(k + 1, s) * near + read(k + 7, s) * (near - far)
      const fy = (Math.sign(x) * (magnitude(ax, k, 1) - magnitude(ax, k, 0)) * resolution) / height
      const gy =
        (((table[k + stride + 4] - table[k + 4]) * z + table[k + stride + 5] - table[k + 5]) * resolution) /
        height
      n.x = normal.getX(i) / fx
      n.z = normal.getZ(i) / read(k + 4, s)
      n.y = normal.getY(i) - fy * n.x - gy * n.z
      n.normalize()
      normal.setXYZ(i, n.x, n.y, n.z)
    }
  }
  if (!normal) geometry.computeVertexNormals()
  geometry.computeBoundingBox()
  geometry.computeBoundingSphere()
  return { geometry, project, unproject }
}
