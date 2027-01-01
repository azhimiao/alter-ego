import * as THREE from 'three'
import artwork from '../../../public/space/filaments.json'

/**
 * Decorative light on the training suit. The caller hides this layer during
 * anatomical inspection. No measurement, symptom, signal or inferred path is
 * encoded by the shader. The threads share the fitted mesh, breathing and rig.
 */
type Pattern = { signature: string; curves: [number, number, string][] }
type Attribute = THREE.BufferAttribute | THREE.InterleavedBufferAttribute

function signature(g: THREE.BufferGeometry) {
  const index = g.index
  if (!index) return ''
  let text = g.attributes.position.count + '-' + index.count
  for (let i = 0; i < 13; i++) text += '-' + index.getX(Math.floor((index.count * i) / 13))
  return text
}

function surfacePoint(attr: Attribute, a: number, b: number, c: number, v: number, w: number) {
  const u = 1 - v - w
  return new THREE.Vector3(
    attr.getX(a) * u + attr.getX(b) * v + attr.getX(c) * w,
    attr.getY(a) * u + attr.getY(b) * v + attr.getY(c) * w,
    attr.getZ(a) * u + attr.getZ(b) * v + attr.getZ(c) * w,
  )
}

// One entry for every bone with non-zero influence at an anchor. Multiplying an
// average position by an average skin weight would slide at bending joints.
// Instead distribute the barycentric sum over the three vertices' skin sums.
// This retains all influences and also works when a fit has changed the shape.
type Weights = Map<number, Float64Array>

function boneContributions(
  g: THREE.BufferGeometry,
  a: number,
  b: number,
  c: number,
  v: number,
  w: number,
): Weights {
  const { skinIndex, skinWeight, position, normal } = g.attributes
  const morph = g.morphAttributes.position![0]
  const mix: Weights = new Map()
  function vertex(i: number, fraction: number) {
    if (!fraction) return
    for (let lane = 0; lane < 4; lane++) {
      const amount = fraction * skinWeight.getComponent(i, lane)
      if (!amount) continue
      const key = skinIndex.getComponent(i, lane)
      let q = mix.get(key)
      if (!q) {
        q = new Float64Array(10)
        mix.set(key, q)
      }
      q[0] += position.getX(i) * amount
      q[1] += position.getY(i) * amount
      q[2] += position.getZ(i) * amount
      q[3] += amount
      q[4] += morph.getX(i) * amount
      q[5] += morph.getY(i) * amount
      q[6] += morph.getZ(i) * amount
      q[7] += normal.getX(i) * amount
      q[8] += normal.getY(i) * amount
      q[9] += normal.getZ(i) * amount
    }
  }
  vertex(a, 1 - v - w)
  vertex(b, v)
  vertex(c, w)
  return mix
}

const empty = new Float64Array(10)

// The longitudinal derivative must bend too. Its homogeneous component is
// the *difference* of the neighbours' weights, so bone translations matter.
function packContributions(target: number[], before: Weights, here: Weights, after: Weights) {
  const keys = new Set([...here.keys(), ...before.keys(), ...after.keys()])
  for (const key of keys) {
    const p = here.get(key) ?? empty
    const a = before.get(key) ?? empty
    const b = after.get(key) ?? empty
    target.push(
      p[0],
      p[1],
      p[2],
      p[3],
      p[4],
      p[5],
      p[6],
      key,
      p[7],
      p[8],
      p[9],
      0,
      b[0] - a[0],
      b[1] - a[1],
      b[2] - a[2],
      b[3] - a[3],
      b[4] - a[4],
      b[5] - a[5],
      b[6] - a[6],
      0,
    )
  }
}

/** Expand each anchor into both sides of one camera-facing ribbon. */
function ribbons(g: THREE.BufferGeometry, pattern: Pattern, skinned: boolean) {
  const count = pattern.curves.reduce((n, c) => n + atob(c[2]).length / 5, 0)
  const origin = new Float32Array(count * 6)
  const basicSize = skinned ? 0 : count * 6
  const normal = new Float32Array(basicSize)
  const breathe = new Float32Array(basicSize)
  const direction = new Float32Array(basicSize)
  const morphDirection = new Float32Array(basicSize)
  const design = new Float32Array(count * 8)
  const style = new Float32Array(count * 4)
  const ranges = skinned ? new Float32Array(count * 4) : null
  const records: number[] = []
  const indices: number[] = []
  const tangent = new THREE.Vector3(),
    change = new THREE.Vector3()
  const index = g.index!
  let cursor = 0
  pattern.curves.forEach(([warm, strength, path], curve) => {
    // Each five-byte unit stores a 24-bit face number followed by two
    // normalized barycentric coordinates. The third weight is implicit.
    const packed = atob(path)
    const points: THREE.Vector3[] = [],
      normals: THREE.Vector3[] = [],
      offsets: THREE.Vector3[] = []
    const along: number[] = []
    const bones: Weights[] = []
    let distance = 0
    for (let i = 0; i < packed.length; i += 5) {
      const base =
        3 * (packed.charCodeAt(i) + 256 * packed.charCodeAt(i + 1) + 65536 * packed.charCodeAt(i + 2))
      const a = index.getX(base),
        b = index.getX(base + 1),
        c = index.getX(base + 2)
      const v = packed.charCodeAt(i + 3) / 255,
        w = packed.charCodeAt(i + 4) / 255
      const n = surfacePoint(g.attributes.normal, a, b, c, v, w).normalize()
      if (skinned) bones.push(boneContributions(g, a, b, c, v, w))
      else {
        normals.push(n)
        offsets.push(surfacePoint(g.morphAttributes.position![0], a, b, c, v, w))
      }
      const p = surfacePoint(g.attributes.position, a, b, c, v, w).addScaledVector(n, 0.00085)
      if (points.length) distance += p.distanceTo(points[points.length - 1])
      points.push(p)
      along.push(distance)
    }
    const phase = (curve * 0.618034) % 1
    for (let i = 0; i < points.length; i++) {
      const lo = Math.max(0, i - 1),
        hi = Math.min(i + 1, points.length - 1)
      // Taper tips to avoid visible flat ribbon caps, including near a seam.
      const taper = Math.min(1, Math.min(along[i], distance - along[i]) / Math.min(0.032, distance * 0.26))
      const n = cursor
      if (ranges) {
        const start = records.length / 4
        packContributions(records, bones[lo], bones[i], bones[hi])
        const end = records.length / 4
        ranges.set([start, end, start, end], n * 2)
      } else {
        tangent.subVectors(points[hi], points[lo])
        change.subVectors(offsets[hi], offsets[lo])
      }
      for (const sign of [-1, 1]) {
        points[i].toArray(origin, cursor * 3)
        if (!skinned) {
          normals[i].toArray(normal, cursor * 3)
          offsets[i].toArray(breathe, cursor * 3)
          tangent.toArray(direction, cursor * 3)
          change.toArray(morphDirection, cursor * 3)
        }
        design.set([sign, along[i], warm, strength], cursor * 4)
        style.set([phase, taper], cursor * 2)
        cursor++
      }
      if (i > 0) indices.push(n - 2, n - 1, n, n, n - 1, n + 1)
    }
  })
  const built = new THREE.BufferGeometry()
  built.setAttribute('position', new THREE.BufferAttribute(origin, 3))
  let influences: THREE.DataTexture | null = null
  if (ranges) {
    const width = 1024,
      height = Math.ceil(records.length / (width * 4))
    const texels = new Float32Array(width * height * 4)
    texels.set(records)
    influences = new THREE.DataTexture(texels, width, height, THREE.RGBAFormat, THREE.FloatType)
    influences.needsUpdate = true
    built.setAttribute('contributionRange', new THREE.BufferAttribute(ranges, 2))
  } else {
    built.setAttribute('normal', new THREE.BufferAttribute(normal, 3))
    built.setAttribute('offsetIn', new THREE.BufferAttribute(breathe, 3))
    built.setAttribute('alongIn', new THREE.BufferAttribute(direction, 3))
    built.setAttribute('alongInhale', new THREE.BufferAttribute(morphDirection, 3))
  }
  built.setAttribute('design', new THREE.BufferAttribute(design, 4))
  built.setAttribute('phaseTip', new THREE.BufferAttribute(style, 2))
  built.setIndex(indices)
  built.computeBoundingSphere()
  built.boundingSphere!.radius += 0.018
  return { geometry: built, influences }
}

const vertexShader = /* glsl */ `
  uniform vec2 viewportPx;
  uniform float pixelRatio;
  uniform float breath;
  #include <skinning_pars_vertex>
  #ifdef USE_SKINNING
  attribute vec2 contributionRange;
  uniform highp sampler2D contributions;
  vec4 entryAt(int index) {
    int width = textureSize(contributions,0).x;
    return texelFetch(contributions,ivec2(index % width,index / width),0);
  }
  #else
  attribute vec3 offsetIn;
  attribute vec3 alongIn;
  attribute vec3 alongInhale;
  #endif
  attribute vec4 design;
  attribute vec2 phaseTip;
  varying vec4 thread;
  varying vec2 phasePower;

  void main() {
    #ifdef USE_SKINNING
    vec4 p=vec4(0.);
    vec4 tangentSum=vec4(0.);
    vec3 normalSum=vec3(0.);
    for(int i=int(contributionRange.x); i<int(contributionRange.y); i+=5) {
      vec4 delta=entryAt(i+1);
      mat4 joint=getBoneMatrix(delta.w) * bindMatrix;
      p+=joint*(entryAt(i)+vec4(delta.xyz*breath,0.));
      normalSum+=mat3(joint)*entryAt(i+2).xyz;
      tangentSum+=joint*(entryAt(i+3)+entryAt(i+4)*breath);
    }
    vec3 localNormal=normalize(mat3(bindMatrixInverse)*normalSum);
    vec3 centre=(bindMatrixInverse*p).xyz+.00085*localNormal;
    vec3 longitudinal=(bindMatrixInverse*tangentSum).xyz;
    #else
    vec3 centre=position+offsetIn*breath;
    vec3 longitudinal=alongIn+alongInhale*breath;
    vec3 localNormal=normal;
    #endif
    vec4 eye = modelViewMatrix * vec4(centre, 1.);
    vec4 dEye = modelViewMatrix * vec4(longitudinal, 0.);
    vec4 clip = projectionMatrix * eye;
    vec4 deriv = projectionMatrix * dEye;
    vec2 screen = (deriv.xy * clip.w - clip.xy * deriv.w) * viewportPx;
    vec2 across = vec2(-screen.y, screen.x) / max(1.e-6, length(screen));
    float facing = dot(normalize(normalMatrix * localNormal), normalize(-eye.xyz));
    float strength = design.w;
    // Width is metric except at normal full-body scale, where a subpixel
    // floor keeps the finest strokes from flickering on low-DPI displays.
    float texels = .5 * projectionMatrix[1][1] * viewportPx.y / max(.02,clip.w);
    float base = max(.59 * pixelRatio, .00106 * texels);
    float radius = min(23.*pixelRatio, base*6.3) * (.64+.52*strength) * (.62+.38*phaseTip.y);
    clip.xy += across * design.x * 2. * radius * clip.w / viewportPx;
    // Lift the projected strip slightly towards the eye so MSAA samples at
    // its edges are not needlessly clipped by the same sloping surface.
    clip.z -= .000038 / max(.18, clip.w);
    gl_Position = clip;
    thread = design;
    phasePower = vec2(phaseTip.x, phaseTip.y * smoothstep(.05,.55,facing));
  }
`

const fragmentShader = /* glsl */ `
  uniform float time;
  uniform float opacity;
  varying vec4 thread;
  varying vec2 phasePower;
  void main() {
    float side = thread.x * thread.x;
    float d = thread.y;
    float warm = thread.z;
    float gain = thread.w;
    float phase = fract(d*2.1 - time*(.090 + phasePower.x*.038) + phasePower.x) - .5;
    float glint = exp(-phase*phase*4100.) * smoothstep(.44,1.,gain);
    // Approximate integration of the narrow Gaussian across one pixel.
    vec2 edgeGradient = vec2(dFdx(thread.x), dFdy(thread.x));
    float aa = 1. + 6.5 * min(1.,dot(edgeGradient,edgeGradient));
    float core = exp(-side*39./aa) * inversesqrt(aa);
    float haze = exp(-side*5.);
    float power = phasePower.y * (.28 + .69*gain) * opacity;
    // A cold rim and an ivory centre stay legible over both lit and shaded
    // sides of the suit. The alpha gradient avoids flat, opaque grid lines.
    vec3 edge = mix(vec3(.04,.52,1.),vec3(1.,.43,.075),warm);
    vec3 line = mix(vec3(.67,.95,1.),vec3(1.,.84,.5),warm);
    vec3 color = mix(edge,line,min(1.,core*1.5+.86*glint));
    color = mix(color,vec3(1.),glint*.7);
    float alpha = power * (core*.92 + haze*(.28+.93*glint)) * (.60+.46*gain);
    gl_FragColor = vec4(color, clamp(alpha,0.,1.));
    #include <colorspace_fragment>
  }
`

export function createFilaments(skin: THREE.Mesh) {
  const group = new THREE.Group()
  group.name = 'Suit | light filaments'
  const g = skin.geometry
  const key = signature(g)
  const pattern = (artwork as Pattern[]).find((item) => item.signature === key)
  // An updated or third-party suit may need the offline projection rebuilt.
  // Silently omit the ornamental layer instead of inventing positions.
  if (!pattern || !g.morphTargetsRelative || !g.morphAttributes.position?.length) {
    return {
      group,
      update: (_opacity: number, _seconds: number, _breath: number) => {},
      dispose: () => group.removeFromParent(),
    }
  }
  const viewport = new THREE.Vector4()
  const bound = skin as THREE.SkinnedMesh
  const skinned = !!(
    bound.isSkinnedMesh &&
    bound.skeleton &&
    g.attributes.skinIndex &&
    g.attributes.skinWeight
  )
  const { geometry, influences } = ribbons(g, pattern, skinned)
  const uniforms = {
    opacity: { value: 0 },
    time: { value: 0 },
    breath: { value: 0 },
    contributions: { value: influences },
    viewportPx: { value: new THREE.Vector2(1, 1) },
    pixelRatio: { value: 1 },
  }
  const material = new THREE.ShaderMaterial({
    uniforms,
    vertexShader,
    fragmentShader,
    transparent: true,
    side: THREE.DoubleSide,
    depthWrite: false,
    depthTest: true,
    toneMapped: false,
  })
  material.forceSinglePass = true
  const mesh = skinned ? new THREE.SkinnedMesh(geometry, material) : new THREE.Mesh(geometry, material)
  if (mesh instanceof THREE.SkinnedMesh) {
    mesh.bindMode = bound.bindMode
    mesh.bind(bound.skeleton, bound.bindMatrix)
    // This is a drawn overlay, not a second animation or pick target. Its
    // attributes store all contributing bones in a texture instead of four
    // weights, so avoid the native CPU skinning path for bounds.
    mesh.boundingSphere = geometry.boundingSphere!.clone()
    mesh.frustumCulled = false
  }
  group.matrixAutoUpdate = false
  mesh.renderOrder = 6
  mesh.raycast = () => {}
  mesh.onBeforeRender = (renderer) => {
    renderer.getCurrentViewport(viewport)
    uniforms.viewportPx.value.set(Math.max(1, viewport.z), Math.max(1, viewport.w))
    uniforms.pixelRatio.value = renderer.getPixelRatio()
  }
  group.add(mesh)
  group.visible = false
  return {
    group,
    update(opacity: number, elapsedSeconds: number, breath: number) {
      group.visible = opacity > 0.001
      if (group.visible) {
        if (skin.matrixAutoUpdate) skin.updateMatrix()
        group.matrix.copy(skin.matrix)
        group.matrixWorldNeedsUpdate = true
      }
      uniforms.opacity.value = THREE.MathUtils.clamp(opacity, 0, 1)
      uniforms.time.value = elapsedSeconds
      uniforms.breath.value = breath
    },
    dispose() {
      group.removeFromParent()
      group.clear()
      influences?.dispose()
      material.dispose()
      geometry.dispose()
    },
  }
}
