import type { Vector3 } from 'three'

type Sex = 'female' | 'male'
type Cut = readonly [height: number, lateralDistance: number]

/**
 * Anatomical navigation on the two supplied reference meshes only. Values are
 * mm in the rest-pose coordinate system of anatomy-{sex}.glb, not measurements
 * of a user. +X points to the model's left, +Y cranially, +Z anteriorly.
 *
 * Each piecewise line crosses the gap between the trunk/thigh and the inner
 * edge of the arm, checked on transverse mesh sections at 5 mm intervals.
 * Above the axilla the surfaces merge, so the cut continues toward the deltoid.
 * Recalibrate after any re-meshing that changes the neutral silhouette.
 */
const armBoundary: Record<Sex, readonly Cut[]> = {
  female: [
    [660, 196],
    [725, 196],
    [735, 190],
    [800, 190],
    [850, 185],
    [900, 171],
    [950, 159],
    [1000, 144],
    [1050, 136],
    [1100, 134],
    [1125, 136],
    [1175, 141],
    [1210, 144],
    [1255, 136],
  ],
  male: [
    [720, 199],
    [850, 194],
    [900, 193],
    [950, 185],
    [1000, 172],
    [1050, 160],
    [1100, 158],
    [1150, 158],
    [1175, 159],
    [1225, 165],
    [1300, 174],
    [1340, 156],
  ],
}

function armCut(y: number, profile: readonly Cut[]): number {
  if (y < profile[0][0]) return Infinity
  for (let i = 1; i < profile.length; i++) {
    const [highY, highX] = profile[i]
    if (y > highY) continue
    const [lowY, lowX] = profile[i - 1]
    return lowX + ((y - lowY) / (highY - lowY)) * (highX - lowX)
  }
  return profile[profile.length - 1][1]
}

/**
 * Pick the visible *region*, never the nearest underlying organ. Pass the hit
 * transformed back to the unmodified GLB in metres, before photo deformation,
 * skeletal motion, display scale, posture, or camera rotation.
 */
export function surfacePick(local: Vector3, sex: Sex): string | null {
  const x = Math.abs(local.x) * 1000
  const y = local.y * 1000
  const z = local.z * 1000
  const male = sex === 'male'
  if (
    !Number.isFinite(x + y + z) ||
    y < -4 ||
    y > (male ? 1724 : 1625) ||
    x > (male ? 340 : 246) ||
    Math.abs(z) > 158
  )
    return null
  const side = (region: string) => (local.x >= 0 ? 'left_' : 'right_') + region

  // Use a local head datum instead of scaling the entire body by its height.
  const faceY = y - (male ? 84 : 0)
  if (faceY >= 1447 || (faceY >= 1417 && z > 42)) {
    if (faceY >= 1460 && faceY < 1522 && x >= (male ? 74 : 65) && z < 23 && z > -51) return side('ear')
    if (faceY >= 1492 && faceY <= 1555 && x >= 52 && z >= 8) return side('temple')
    if (z < 23 || faceY > 1580) return 'head'
    if (faceY >= 1530) return 'forehead'
    if (faceY >= 1496 && faceY <= 1528 && x > 11 && x < 48 && z > 53) return side('eye')
    if (faceY >= 1465 && faceY <= 1510 && x <= 17 && z >= 86) return 'nose'
    if (faceY < 1453) return 'jaw'
    if (x >= 27 && faceY < 1506) return side('cheek')
    return 'face'
  }
  if (y >= (male ? 1441 : 1349) && x < (male ? 70 : 58)) {
    if (z < -46) return 'nape'
    if (x > (male ? 30 : 22)) return side('neck')
    if (faceY >= 1396 && z > 5) return 'throat'
    return 'neck'
  }

  // The trunk and upper limbs overlap vertically. A lateral gate must be
  // applied before any wrist/hand test, including at the abdominal midline.
  if (y >= (male ? 1340 : 1255) && x >= (male ? 113 : 97)) return side('shoulder')
  if (x >= armCut(y, armBoundary[sex])) {
    if (y >= (male ? 1168 : 1097)) return side('upper_arm')
    if (y >= (male ? 1082 : 1014)) return side('elbow')
    if (y >= (male ? 924 : 865)) return side('forearm')
    if (y >= (male ? 874 : 810)) return side('wrist')
    if (y >= (male ? 794 : 738)) return side('hand')
    return side('finger')
  }

  const pelvicTop = male ? 924 : 867
  const hipTop = male ? 979 : 918
  const torsoBottom = male ? 790 : 732
  const waistLevel = male ? 1102 : 1039
  const chestLevel = male ? 1217 : 1130
  // A small central wedge covers the perineal bridge where the thighs meet.
  if (y >= torsoBottom - Math.max(0, 57 - x)) {
    const posterior = z < (male ? -12 : -10)
    if (y < hipTop && x > (male ? 90 : 78) && z > -61) return side('hip')
    if (posterior) {
      if (y < hipTop) return x < 24 ? 'glute' : side('glute')
      if (y < waistLevel + 27) return x > 38 ? side('waist') : 'lower_back'
      if (y >= (male ? 1310 : 1230)) return 'upper_back'
      return x > 38 ? side('back') : 'back'
    }
    if (y < pelvicTop) return 'pelvic'
    if (y < (male ? 994 : 945)) return 'lower_abdomen'
    if (y < waistLevel) return x > 40 ? side('abdomen') : 'abdomen'
    if (y < chestLevel) return 'upper_abdomen'
    if (y >= (male ? 1412 : 1310) && x > 69) return side('shoulder')
    return x > 37 ? side('chest') : 'chest'
  }

  if (y >= 514) return side('thigh')
  if (y >= 410) return side('knee')
  if (y > 107) return side(z < (male ? -34 : -29) ? 'calf' : 'shin')
  if (y >= 55 && z < (y >= 65 ? 45 : 31)) return side('ankle')
  if (z < -23) return side('heel')
  if (z >= (male ? 101 : 96)) return side('toe')
  return side('foot')
}
