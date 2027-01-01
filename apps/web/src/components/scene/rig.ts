import * as T from 'three'

export type AvatarPose = 'rest' | 'open' | 'reach'
type Sex = 'female' | 'male'
type Attr = T.BufferAttribute | T.InterleavedBufferAttribute
type V = T.Vector3
type Project = (point: V) => V
interface Joint {
  bone: T.Bone
  base: V
  center: V
  index: number
}
type Segment = ReturnType<typeof lateralJoints>
type Weight = [number, number]

const clamp = T.MathUtils.clamp
const rad = Math.PI / 180
const smooth = (v: number, a: number, b: number) => {
  const t = clamp((v - a) / (b - a), 0, 1)
  return t * t * (3 - 2 * t)
}
const point = (x: number, y: number, z: number) => new T.Vector3(x, y, z)
const X = point(1, 0, 0)
type AddBone = (name: string, at: V, parent?: Joint) => Joint

/** Rest guides in the baked educational mesh. Positive x is the wearer's left. */
function lateralJoints(s: number, male: boolean, add: AddBone, chest: Joint, hips: Joint) {
  const id = s > 0 ? '.L' : '.R'
  function addSide(name: string, parent: Joint, x: number, y: number, z: number) {
    return add(name + id, point(x * s, y, z), parent)
  }
  const clavicle = addSide('Clavicle', chest, 0.013, male ? 1.389 : 1.27, male ? 0.037 : 0.03)
  const axilla = addSide('AxillaSupport', chest, male ? 0.158 : 0.134, male ? 1.169 : 1.131, -0.032)
  const arm = addSide('UpperArm', clavicle, male ? 0.17 : 0.159, male ? 1.393 : 1.285, male ? -0.024 : -0.035)
  const roll = addSide(
    'UpperArmTwist',
    arm,
    male ? 0.17 : 0.159,
    male ? 1.393 : 1.285,
    male ? -0.024 : -0.035,
  )
  const armEnd = [male ? 0.212 : 0.185, male ? 1.124 : 1.064, male ? -0.036 : -0.033] as const
  const forearm = addSide('Forearm', roll, ...armEnd)
  const elbow = addSide('ElbowSupport', roll, ...armEnd)
  const radial = addSide('ForearmTwist', forearm, ...armEnd)
  const hand = addSide('Hand', radial, male ? 0.252 : 0.217, male ? 0.891 : 0.84, male ? 0.014 : -0.016)
  const fingers: Joint[] = []
  const fingertips: Joint[] = []
  // Thumb, index, middle, ring and little finger. The two reference bodies
  // have different resting hand orientations and cannot share one frame.
  const digits = male
    ? [
        [0.289, 0.855, 0.029],
        [0.292, 0.814, 0.043],
        [0.269, 0.808, 0.047],
        [0.248, 0.814, 0.052],
        [0.227, 0.824, 0.049],
      ]
    : [
        [0.215, 0.802, 0.016],
        [0.218, 0.763, 0.016],
        [0.219, 0.758, -0.007],
        [0.218, 0.762, -0.028],
        [0.217, 0.77, -0.041],
      ]
  const names = ['Thumb', 'Index', 'Middle', 'Ring', 'Little']
  digits.forEach(([x, y, z], k) => {
    const root = addSide(names[k] + 'Base', hand, x, y, z)
    fingers.push(root)
    fingertips.push(
      addSide(
        names[k] + 'Tip',
        root,
        x + (male ? (k === 0 ? 0.021 : 0.003) : -0.001),
        y - (k === 0 ? 0.022 : 0.033),
        z + (male ? 0.015 : k === 0 ? 0.011 : 0),
      ),
    )
  })
  const thigh = addSide('Thigh', hips, male ? 0.095 : 0.096, male ? 0.895 : 0.83, male ? -0.025 : -0.039)
  const shin = addSide('Shin', thigh, male ? 0.075 : 0.117, male ? 0.45 : 0.455, male ? -0.001 : -0.008)
  const foot = addSide('Foot', shin, male ? 0.087 : 0.129, 0.067, male ? -0.037 : -0.025)
  return {
    s,
    clavicle,
    axilla,
    arm,
    roll,
    elbow,
    forearm,
    radial,
    hand,
    fingers,
    fingertips,
    thigh,
    shin,
    foot,
    humerusAxis: arm.center.clone().sub(forearm.center).normalize(),
    radialAxis: forearm.center.clone().sub(hand.center).normalize(),
    upper: shin.center.clone().sub(thigh.center),
    lower: foot.center.clone().sub(shin.center),
  }
}

/** Arm and leg envelopes are deliberately disjoint at the wrist. */
function border(y: number, male: boolean) {
  const lo = male ? 0.197 : 0.189
  const hi = male ? 0.156 : 0.134
  return T.MathUtils.lerp(lo, hi, smooth(y, male ? 0.82 : 0.782, male ? 1.15 : 1.068))
}

function makeWeights(
  male: boolean,
  root: Joint,
  waist: Joint,
  chest: Joint,
  neck: Joint,
  head: Joint,
  left: Segment,
  right: Segment,
) {
  const cells: Weight[] = []
  const emit = (j: Joint, w: number) => {
    if (w > 1e-7) cells.push([j.index, w])
  }
  return function sample(x: number, y: number, z: number) {
    cells.length = 0
    const side = x > 0 ? left : right
    const a = Math.abs(x)
    const yAx = male ? 1.166 : 1.126
    const yShoulder = male ? 1.393 : 1.285
    const yElbow = male ? 1.124 : 1.064
    const yWrist = male ? 0.891 : 0.84
    const yHip = male ? 0.895 : 0.83
    const yKnee = male ? 0.45 : 0.455
    const gap = border(y, male)
    const rise = smooth(y, yAx - 0.017, yShoulder - 0.003)
    const shoulder = smooth(y, yShoulder - 0.104, yShoulder)
    const band = 0.002 + 0.013 * smooth(y, yAx - 0.026, yAx + 0.019) + 0.029 * shoulder
    const front = (male ? 0.005 : 0.034) * smooth(z, -0.017, 0.032) * (1 - shoulder)
    const center =
      gap +
      (0.009 * smooth(z, -0.077, 0.019) + front - 0.008 * shoulder) * smooth(y, yAx - 0.023, yAx + 0.015)
    const axillary =
      (1 - smooth(Math.abs(a - center), 0.003, 0.027 + 0.01 * rise)) *
      smooth(y, yAx - 0.051, yAx + 0.009) *
      (1 - smooth(y, yShoulder - 0.114, yShoulder + 0.012)) *
      (1 - smooth(Math.abs(z + 0.034), 0.049, 0.089))
    const towardArm =
      (1 - axillary) *
      smooth(a, center - band, center + band) *
      smooth(y, male ? 0.699 : 0.635, male ? 0.728 : 0.658) *
      (1 - smooth(y, yShoulder + 0.05, yShoulder + 0.108))
    const limb = towardArm * (1 - 0.68 * smooth(y, yShoulder - 0.07, yShoulder + 0.043))
    const clav =
      smooth(y, yShoulder - 0.125, yShoulder - 0.01) *
      (1 - smooth(y, yShoulder + 0.044, yShoulder + 0.105)) *
      smooth(a, 0.018, 0.116) *
      (1 - limb - axillary)
    const free = 1 - limb - clav - axillary
    emit(side.axilla, axillary)
    emit(side.clavicle, clav)

    if (limb > 0) {
      const wrist = smooth(y, yWrist + 0.026, yWrist - 0.031)
      const elbow = smooth(y, yElbow + 0.042, yElbow - 0.049)
      const wrap = smooth(y, yShoulder - 0.023, yElbow + 0.021)
      const support = Math.sin(Math.PI * elbow) * 0.72
      const armWeight = limb * (1 - elbow) * (1 - support)
      const foreWeight = limb * elbow * (1 - support) * (1 - wrist)
      const twist = smooth(y, yElbow - 0.027, yWrist + 0.024)
      emit(side.arm, armWeight * (1 - wrap))
      emit(side.roll, armWeight * wrap)
      emit(side.elbow, support * limb)
      emit(side.forearm, foreWeight * (1 - twist))
      emit(side.radial, foreWeight * twist)
      const hand = limb * wrist
      if (hand > 0) {
        const thumb = male
          ? smooth(a, 0.295, 0.318) * smooth(y, 0.891, 0.838)
          : smooth(z, 0.018, 0.036) * smooth(y, 0.818, 0.788)
        const digit = male ? clamp((0.298 - a) / 0.023, 0, 3) : clamp((0.017 - z) / 0.021, 0, 3)
        const base = Math.floor(digit)
        let rest = 1
        for (let k = 0; k < 5; k++) {
          const w = k === 0 ? thumb : (1 - thumb) * Math.max(0, 1 - Math.abs(k - 1 - digit))
          if (!w || (k > 0 && k - 1 !== base && k - 1 !== base + 1)) continue
          const knuckle = male ? (k === 0 ? 0.855 : 0.812) : k === 0 ? 0.8 : 0.762
          const blend = smooth(y, knuckle + 0.013, knuckle - 0.015) * w
          const end = smooth(y, knuckle - 0.019, knuckle - 0.041)
          emit(side.fingers[k], hand * blend * (1 - end))
          emit(side.fingertips[k], hand * blend * end)
          rest -= blend
        }
        emit(side.hand, hand * rest)
      }
    }
    if (free > 0) {
      const thigh = smooth(y, yHip + 0.039, yHip - 0.098)
      const shin = smooth(y, yKnee + 0.061, yKnee - 0.063)
      const foot = smooth(y, 0.105, 0.04)
      emit(side.foot, free * foot)
      emit(side.shin, free * shin * (1 - foot))
      emit(side.thigh, free * thigh * (1 - shin))
      const lumbar = smooth(y, yHip + 0.002, yHip + 0.177)
      const rib = smooth(y, yHip + 0.138, yHip + 0.354)
      const throat = smooth(y, yShoulder + 0.022, yShoulder + 0.126) * (1 - smooth(a, 0.035, 0.095))
      const headWeight = smooth(y, (male ? 1.454 : 1.371) - z * 0.24, (male ? 1.532 : 1.447) - z * 0.24)
      emit(root, free * (1 - lumbar) * (1 - thigh))
      emit(waist, free * lumbar * (1 - rib))
      emit(chest, free * rib * (1 - throat) * (1 - headWeight))
      emit(neck, free * throat * (1 - headWeight))
      emit(head, free * headWeight)
    }
    if (cells.length > 4) {
      cells.sort((a, b) => b[1] - a[1])
      cells.length = 4
    }
    let sum = 0
    for (const cell of cells) sum += cell[1]
    for (const cell of cells) cell[1] /= sum
    return cells
  }
}

function attributes(pos: Attr, sample: ReturnType<typeof makeWeights>) {
  const index = new Uint16Array(pos.count * 4)
  const weight = new Float32Array(pos.count * 4)
  for (let i = 0; i < pos.count; i++) {
    const values = sample(pos.getX(i), pos.getY(i), pos.getZ(i))
    for (let j = 0; j < values.length; j++) {
      index[i * 4 + j] = values[j][0]
      weight[i * 4 + j] = values[j][1]
    }
  }
  return { index: new T.Uint16BufferAttribute(index, 4), weight: new T.Float32BufferAttribute(weight, 4) }
}

/**
 * Each projected vertex belongs to several faces. Memoize CPU skinning
 * only for the duration of one synchronous raycast. Next click may use
 * different bones, parent transforms and breathing weights.
 */
class PickableAvatar extends T.SkinnedMesh {
  private vertices?: Float64Array
  private visited?: Uint8Array
  private casting = false

  override raycast(raycaster: T.Raycaster, hits: T.Intersection[]) {
    const count = this.geometry.attributes.position.count
    this.vertices ??= new Float64Array(3 * count)
    this.visited ??= new Uint8Array(count)
    this.visited.fill(0)
    this.casting = true
    try {
      super.raycast(raycaster, hits)
    } finally {
      this.casting = false
    }
  }

  override getVertexPosition(index: number, target: V) {
    if (!this.casting || !this.visited || !this.vertices) return super.getVertexPosition(index, target)
    if (this.visited[index]) return target.fromArray(this.vertices, 3 * index)
    super.getVertexPosition(index, target).toArray(this.vertices, 3 * index)
    this.visited[index] = 1
    return target
  }
}

/** Record a hit on the *visible*, articulated triangle in the unchanged reference atlas. */
function recoverPoint(hit: T.Intersection, mesh: T.SkinnedMesh, rest: Attr) {
  const local = mesh.worldToLocal(hit.point.clone())
  const face = hit.face
  if (!face) return local
  const a = mesh.getVertexPosition(face.a, new T.Vector3())
  const b = mesh.getVertexPosition(face.b, new T.Vector3())
  const c = mesh.getVertexPosition(face.c, new T.Vector3())
  const k = T.Triangle.getBarycoord(local, a, b, c, new T.Vector3())
  if (!k) return a.fromBufferAttribute(rest, face.a)
  return a
    .fromBufferAttribute(rest, face.a)
    .multiplyScalar(k.x)
    .addScaledVector(b.fromBufferAttribute(rest, face.b), k.y)
    .addScaledVector(c.fromBufferAttribute(rest, face.c), k.z)
}

/** Solve shoulder rotation, shoulder flexion and elbow bend together so the
 * palm follows the fitted suit. Evaluate the actual maximal-breath envelope
 * once when binding, never during a frame or while moving the camera. */
function fitReach(mesh: T.SkinnedMesh, reference: Attr, male: boolean, pose: (offset: number) => void) {
  const influence = mesh.morphTargetInfluences
  const saved = influence?.[0]
  if (influence && saved !== undefined) influence[0] = 1
  pose(0)
  const stride = 96
  const tile = (p: V) => Math.floor(p.x * 80) + 48 + stride * Math.floor((p.y - 0.65) * 80)
  const shell = new Float32Array(stride * stride).fill(-Infinity)
  const p = new T.Vector3()
  const hand: number[] = []
  for (let i = 0; i < reference.count; i++) {
    const y = reference.getY(i),
      x = reference.getX(i)
    if (y > 0.65 && y < (male ? 0.97 : 0.92) && x > border(y, male) + 0.002) hand.push(i)
    if (y < 0.88 || y > 1.5 || Math.abs(x) > (male ? 0.146 : 0.133) || reference.getZ(i) < -0.015) continue
    mesh.getVertexPosition(i, p)
    const k = tile(p)
    for (let row = -stride; row <= stride; row += stride) {
      for (let index = k + row - 1; index <= k + row + 1; index++) {
        shell[index] = Math.max(shell[index], p.z)
      }
    }
  }
  // At full reach a degree of coordinated rotation moves the fingertips
  // and wrist at different rates. Use a bounded search on their closest gap.
  let lo = -8,
    hi = 19
  for (let n = 0; n < 6; n++) {
    const mid = (lo + hi) * 0.5
    pose(mid)
    let gap = Infinity
    for (const i of hand) {
      mesh.getVertexPosition(i, p)
      const depth = shell[tile(p)]
      if (Number.isFinite(depth)) gap = Math.min(gap, p.z - depth)
    }
    if (gap < 0.008) lo = mid
    else hi = mid
  }
  if (influence && saved !== undefined) influence[0] = saved
  return hi
}

/**
 * Bind a separate GPU shell. Bake any silhouette fit into source.geometry
 * before binding. reference always refers to the original unposed topology.
 * Neither the caller's geometry nor their material is mutated or disposed.
 */
export function bindAvatar(
  source: T.Mesh,
  sex: Sex,
  customFit: Project = (p) => p,
  reference: T.BufferGeometry = source.geometry,
) {
  const male = sex === 'male'
  const ref = reference.attributes.position
  if (ref.count !== source.geometry.attributes.position.count)
    throw new Error('外形网格与原始图谱的点数不一致。')
  const geometry = source.geometry.clone()
  const joints: Joint[] = []
  const add: AddBone = (name, at, parent) => {
    const center = customFit(at).clone()
    const bone = new T.Bone()
    const base = center.clone()
    if (parent) {
      parent.bone.add(bone)
      base.sub(parent.center)
    }
    bone.name = name
    bone.position.copy(base)
    const item = { bone, base, center, index: joints.length }
    joints.push(item)
    return item
  }
  const hips = add('Pelvis', point(0, male ? 0.894 : 0.83, -0.025))
  const waist = add('Spine', point(0, male ? 1.025 : 0.958, -0.04), hips)
  const chest = add('Chest', point(0, male ? 1.218 : 1.125, -0.049), waist)
  const neck = add('Neck', point(0, male ? 1.423 : 1.337, -0.049), chest)
  const head = add('Head', point(0, male ? 1.527 : 1.435, -0.036), neck)
  const left = lateralJoints(1, male, add, chest, hips),
    right = lateralJoints(-1, male, add, chest, hips)
  const sample = makeWeights(male, hips, waist, chest, neck, head, left, right)
  const w = attributes(ref, sample)
  geometry.setAttribute('skinIndex', w.index)
  geometry.setAttribute('skinWeight', w.weight)
  const mesh: T.SkinnedMesh = new PickableAvatar(geometry, source.material)
  mesh.name = source.name
  mesh.visible = source.visible
  mesh.renderOrder = source.renderOrder
  mesh.userData = { ...source.userData }
  mesh.morphTargetDictionary = { ...source.morphTargetDictionary }
  if (source.morphTargetInfluences) mesh.morphTargetInfluences = [...source.morphTargetInfluences]
  mesh.add(hips.bone)
  mesh.updateMatrixWorld(true)
  const skeleton = new T.Skeleton(joints.map((j) => j.bone))
  mesh.bind(skeleton)
  // The hand may move outside the rest AABB. Use a conservative sphere so
  // raycasting a raised arm remains reliable without a per-frame vertex scan.
  mesh.boundingSphere = new T.Sphere(point(0, male ? 0.864 : 0.816, 0), 1.34)
  const t1 = new T.Vector3(),
    t2 = new T.Vector3(),
    t3 = new T.Vector3()
  const q1 = new T.Quaternion(),
    q2 = new T.Quaternion()
  let reachOffset = 0
  const previous = {
    time: -1,
    open: 0,
    reach: 0,
    pose: 'rest' as AvatarPose,
    fromOpen: 0,
    fromReach: 0,
    start: 0,
    amount: 1,
  }
  function update(
    time: number,
    amount: number,
    pose: AvatarPose = 'rest',
    breath = 0.5 - 0.5 * Math.cos(time * 1.466),
  ) {
    const old = previous
    const a = clamp(amount, 0, 1)
    if (!a && !old.amount) return
    if (old.time < 0 || time < old.time || pose !== old.pose || (!old.amount && a)) {
      old.start = time
      old.fromOpen = old.open
      old.fromReach = old.reach
      old.pose = pose
    }
    const t = smooth(time - old.start, 0, 1.34)
    const u = t * t * (3 - 2 * t)
    old.time = time
    old.amount = a
    old.open = T.MathUtils.lerp(old.fromOpen, pose === 'open' ? 1 : 0, u)
    old.reach = T.MathUtils.lerp(old.fromReach, pose === 'reach' ? 1 : 0, u)
    if (a === 0) {
      old.open = 0
      old.reach = 0
      for (const j of joints) {
        j.bone.position.copy(j.base)
        j.bone.quaternion.identity()
        j.bone.scale.setScalar(1)
      }
      mesh.updateMatrixWorld(true)
      return
    }
    const open = old.open,
      reach = old.reach
    const breathWave = clamp(breath, 0, 1) - 0.42
    const shift = Math.sin(time * 0.635 + 0.17) * 0.82 + 0.18 * Math.sin(time * 1.63 + 0.22)
    const sway = Math.sin(time * 0.492 - 1.2)
    const glance = Math.sin(time * 0.731 + 0.53) * 0.82 + 0.18 * Math.sin(time * 1.213 - 1.1)
    const turn = 2.4 * glance + 4.6 * reach
    const set = (j: Joint, x: number, y: number, z: number) =>
      j.bone.rotation.set(x * rad * a, y * rad * a, z * rad * a, 'ZXY')
    hips.bone.position
      .copy(hips.base)
      .add(t1.set(0.0045 * shift, -0.00048 * (0.5 + 0.5 * shift * shift), 0.0014 * sway).multiplyScalar(a))
    set(hips, 0.16 * sway, 0.42 * shift, 0.22 * shift)
    set(waist, -0.28 * breathWave, -0.66 * shift, -0.46 * shift)
    set(chest, -0.58 * breathWave - 0.85 * open + 1.1 * reach, 0.55 * sway - 2.3 * reach, 0.26 * shift)
    set(neck, 0.4 * breathWave + 0.8 * reach, 0.32 * turn, -0.45 * sway)
    set(
      head,
      0.35 * glance + 0.7 * breathWave + 4.6 * reach - 0.75 * open,
      0.68 * turn,
      -0.82 * sway - 1.5 * reach,
    )
    for (const side of [left, right]) {
      const { s, arm, roll, elbow, clavicle, forearm, radial, hand, thigh, shin, foot } = side
      const reachArm = s > 0 ? reach : 0
      const resting = 1 - open - reachArm
      // The original suit is continuous under the arm. Lift the fabric
      // locally instead of pulling the side of the rib cage off the torso.
      const lift = a * (0.013 + open * 0.922 + reachArm * 0.72)
      side.axilla.bone.position.copy(side.axilla.base)
      side.axilla.bone.position.x += s * (male ? 0.006 : 0.0) * lift
      side.axilla.bone.position.y += (male ? 0.095 : 0.071) * lift
      side.axilla.bone.position.z += (0.009 + 0.024 * reachArm) * lift
      side.axilla.bone.scale.y = 1 - 0.44 * lift
      set(
        clavicle,
        0,
        s * (1.45 * open - 3.25 * reachArm),
        s * (0.86 * breathWave + 0.14 * sway + 3.35 * open + 2.45 * reachArm),
      )
      const flex =
        ((male ? -18.5 : -16.3) - 0.78 * reachOffset) * reachArm -
        8.5 * open -
        0.66 * breathWave +
        0.46 * Math.sin(0.88 * time + s)
      const abduction =
        (male ? 17.3 : 23.75) * reachArm +
        28.5 * open +
        (1 - 0.4 * open - reachArm) * (1.75 + 0.59 * breathWave + 0.46 * Math.sin(0.713 * time + s))
      set(arm, flex, 0, s * abduction)
      const twist = ((male ? -59.3 : -54.3) + reachOffset) * reachArm + 4.1 * open - 0.8 * breathWave
      roll.bone.quaternion.setFromAxisAngle(side.humerusAxis, s * rad * a * twist)
      const bend =
        ((male ? -108.1 : -109.1) + 1.08 * reachOffset) * reachArm -
        9 * open -
        resting * (4.8 + 1.13 * Math.sin(time * 0.721 + s) - 0.8 * breathWave)
      forearm.bone.quaternion.setFromAxisAngle(X, bend * rad * a)
      elbow.bone.quaternion.setFromAxisAngle(X, bend * 0.5 * rad * a)
      const pronate = (male ? -54.3 : 23.8) * reachArm + (male ? -9 : 48) * open + (male ? -41 : 0) * resting
      radial.bone.quaternion.setFromAxisAngle(
        side.radialAxis,
        s * rad * a * (pronate + 1.1 * Math.cos(0.696 * time + s)),
      )
      const wrist =
        (male ? -26.2 : -28.7) * reachArm +
        3.3 * open +
        0.94 * Math.sin(0.842 * time + s) +
        (male ? 7 : 0) * resting
      set(hand, wrist, 0, s * ((male ? 7.7 : -35) * reachArm - 2.8 * open))
      for (let k = 0; k < 5; k++) {
        const curl =
          (1 - open) * (1 - reachArm) * (2 + 0.76 * k + 1.5 * Math.sin(1.21 * time + s + k * 0.4)) +
          reachArm * 1.75
        const spread = (2 - k) * open * 1.6
        set(side.fingers[k], male ? -curl : spread, 0, s * (male ? spread : -curl))
        set(side.fingertips[k], male ? -curl * 0.75 : 0, 0, male ? 0 : -s * curl * 0.75)
      }
      // Balance at the hips, returning the shins to a steady ankle target.
      const hp = t1.copy(thigh.base).applyQuaternion(hips.bone.quaternion).add(hips.bone.position)
      const knee = t2
        .copy(shin.center)
        .add(t3.set(0.002 * shift * a, 0, 0.0021 * a * (0.55 + 0.45 * s * shift)))
      q1.setFromUnitVectors(t3.copy(side.upper).normalize(), knee.sub(hp).normalize())
      thigh.bone.quaternion.copy(hips.bone.quaternion).invert().multiply(q1)
      knee.copy(side.upper).applyQuaternion(q1).add(hp)
      q2.setFromUnitVectors(t3.copy(side.lower).normalize(), t1.copy(foot.center).sub(knee).normalize())
      shin.bone.quaternion.copy(q1).invert().multiply(q2)
      foot.bone.quaternion.copy(q2).invert()
      foot.bone.position.copy(foot.center).sub(knee).applyQuaternion(foot.bone.quaternion)
    }
    mesh.updateMatrixWorld(true)
  }
  update(0, 1, 'reach', 1)
  reachOffset = fitReach(mesh, ref, male, (offset) => {
    reachOffset = offset
    update(3.5, 1, 'reach', 1)
  })
  update(0, 0, 'rest', 0)
  const forward = new T.Matrix4()
  const local = new T.Matrix4()
  const fitted = new T.Vector3()
  function follow(p: V, target = new T.Vector3()) {
    const cells = sample(p.x, p.y, p.z)
    fitted.copy(customFit(p.clone()))
    target.set(0, 0, 0)
    local.copy(mesh.matrixWorld).invert()
    for (const [idx, w] of cells) {
      forward.multiplyMatrices(local, joints[idx].bone.matrixWorld).multiply(skeleton.boneInverses[idx])
      target.addScaledVector(t1.copy(fitted).applyMatrix4(forward), w)
    }
    return target
  }
  return {
    mesh,
    update,
    follow,
    pick: (hit: T.Intersection) => recoverPoint(hit, mesh, ref),
    dispose() {
      skeleton.dispose()
      geometry.dispose()
    },
  }
}
