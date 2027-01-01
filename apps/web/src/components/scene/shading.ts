import * as T from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import tokens from '@shared/design-tokens.json'
import { anchors, byKey, type AnatomyView, type Sex } from '@/lib/atlas'

export function studio(renderer: T.WebGLRenderer, scene: T.Scene) {
  const env = new RoomEnvironment()
  const pm = new T.PMREMGenerator(renderer)
  const tex = pm.fromScene(env, 0.03)
  scene.environment = tex.texture
  scene.environmentIntensity = 0.47
  pm.dispose()
  env.dispose()
  return () => {
    scene.environment = null
    tex.dispose()
  }
}
// Only source geometry is shared between canvases. Tints, clipping planes,
// morph influences and rig state must remain local to the displaying scene.
type Piece = 'skin' | 'anatomy' | 'nerves' | 'extensions'
const cache = new Map<string, Promise<T.Mesh[]>>()

function loadPiece(sex: Sex, piece: Piece): Promise<T.Mesh[]> {
  const url = '/models/' + piece + '-' + sex + '.glb'
  const existing = cache.get(url)
  if (existing) return existing
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const request = loader
    .loadAsync(url)
    .then((gltf) => {
      const output: T.Mesh[] = []
      gltf.scene.traverse((obj) => {
        if (!(obj instanceof T.Mesh)) return
        obj.geometry.computeBoundingBox()
        obj.geometry.computeBoundingSphere()
        output.push(obj)
      })
      if (
        !output.length ||
        ((piece === 'skin' || piece === 'anatomy') && !output.some((m) => m.name === 'skin'))
      ) {
        throw new Error('图谱文件缺少网格')
      }
      return output
    })
    .catch((e) => {
      cache.delete(url)
      throw e
    })
  cache.set(url, request)
  return request
}

export const detail = { surface: 0, anatomy: 1, neural: 2 } as const
export type Detail = (typeof detail)[keyof typeof detail]

/** Match actual visibility, including layer overrides and an isolated landmark
 * spanning multiple reference tissues. A marker by itself only needs a point. */
export function demand(view: AnatomyView): Detail {
  const targets = view.isolate ? anchors[view.focus]?.meshes : undefined
  if (targets?.length) {
    if (targets.some((key) => byKey[key]?.system === 'nerves')) return detail.neural
    return targets.some((key) => key !== 'skin') ? detail.anatomy : detail.surface
  }
  if (view.systems.length) {
    if (view.systems.includes('nerves')) return detail.neural
    return view.systems.some((system) => system !== 'skin') ? detail.anatomy : detail.surface
  }
  if (view.layer === 'neural') return detail.neural
  return view.layer === 'surface' ? detail.surface : detail.anatomy
}

export function loadSkin(sex: Sex) {
  return loadPiece(sex, 'skin')
}

export async function model(sex: Sex, level: Detail) {
  // Always reuse the same shell. Do not rebuild the fitted rig on layer changes.
  const [shell, atlas, nerves, extensions] = await Promise.all([
    loadSkin(sex),
    level >= detail.anatomy ? loadPiece(sex, 'anatomy') : undefined,
    level >= detail.neural ? loadPiece(sex, 'nerves') : undefined,
    level >= detail.neural ? loadPiece(sex, 'extensions') : undefined,
  ])
  return { sex, level, shell, atlas: atlas?.filter((m) => m.name !== 'skin'), nerves, extensions }
}

const config = tokens.threeJsAvatarBaseline
const muscleHues = ['#ce7967', '#be695a', '#a6514b', '#d4997b', '#b96450', '#c77764']
export function pigment(name: string) {
  const meta = byKey[name]
  if (name === 'skin') return config.bodyColor
  if (meta?.system === 'skeleton') return '#fff0cf'
  if (meta?.system === 'muscles') {
    const hash = Array.from(name.replace(/_[lr]$/, '')).reduce((h, k) => h + k.charCodeAt(0), 0)
    return muscleHues[hash % muscleHues.length]
  }
  if (meta?.system === 'vessels') return /vein|vena|pulmonary/.test(name) ? '#397dbb' : '#d26357'
  if (meta?.system === 'nerves') return /cranial|spinal/.test(name) ? '#ffe498' : '#fec661'
  if (meta?.layer === 'neural')
    return /eye/.test(name)
      ? '#cbe8f5'
      : name === 'brain'
        ? '#59b7d7'
        : name === 'cerebellum'
          ? '#7587d7'
          : '#f5b870'
  if (/lung|bronchi/.test(name)) return '#92bfce'
  if (name === 'heart') return '#e8715b'
  if (name === 'thyroid') return '#d597a3'
  if (/liver|spleen|kidney/.test(name)) return '#b36966'
  if (/stomach|esophagus/.test(name)) return '#f6ad82'
  if (/trachea|larynx/.test(name)) return '#b4d9e4'
  return '#db9e7e'
}

export function pearl(vertexColors: boolean, ghost: boolean) {
  const mat = new T.MeshPhysicalMaterial({
    color: ghost ? '#ffce79' : config.bodyColor,
    metalness: 0.34,
    roughness: 0.29,
    clearcoat: config.clearcoat,
    clearcoatRoughness: config.roughness,
    emissive: ghost ? '#ee972e' : config.emissive,
    emissiveIntensity: ghost ? 0.21 : 0.075,
    iridescence: 0.39,
    iridescenceIOR: 1.34,
    reflectivity: 0.46,
    vertexColors,
    transparent: true,
    depthWrite: true,
    side: T.FrontSide,
  })
  mat.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <opaque_fragment>',
      `
      float fresnel = pow(1.0-clamp(dot(normal,normalize(vViewPosition)),0.0,1.0),2.0);
      vec3 halo = ${ghost ? 'vec3(1.0,0.53,0.12)' : 'vec3(0.12,0.66,1.0)'};
      outgoingLight = outgoingLight + halo * fresnel * 0.72;
      outgoingLight += vec3(0.45,0.41,0.28)*pow(fresnel,2.5);
      float alphaBase=diffuseColor.a;
      diffuseColor.a=min(1.0,alphaBase*(1.0+2.3*fresnel*(1.-alphaBase)));
      #include <opaque_fragment>
    `,
    )
  }
  mat.customProgramCacheKey = () => (ghost ? 'historic-shell' : 'pearl-shell')
  return mat
}
export type Tissue = {
  name: string
  mesh: T.Mesh
  material: T.MeshStandardMaterial
  initial: T.Color
  base: T.Vector3
  center: T.Vector3
  baseScale: T.Vector3
  goal: number
  breath: number
}
export function buildTissues(originals: T.Mesh[], ghost: boolean) {
  const items: Tissue[] = []
  for (const original of originals) {
    const name = original.name
    if (ghost && name !== 'skin') continue
    const skin = name === 'skin'
    const nerve = byKey[name]?.system === 'nerves'
    const mat = skin
      ? pearl(!!original.geometry.attributes.color, ghost)
      : new T.MeshStandardMaterial({
          color: pigment(name),
          metalness: nerve ? 0.12 : 0.05,
          roughness: nerve ? 0.36 : 0.55,
          transparent: true,
          depthWrite: true,
          emissive: nerve ? '#e69722' : name === 'heart' ? '#c74332' : '#000000',
          emissiveIntensity: nerve ? 0.39 : name === 'heart' ? 0.22 : 0,
          side: T.FrontSide,
        })
    const mesh = original.clone(false)
    mesh.material = mat
    mesh.visible = skin
    const center = original.geometry.boundingBox!.getCenter(new T.Vector3())
    items.push({
      name,
      mesh,
      material: mat,
      initial: new T.Color(pigment(name)),
      base: mesh.position.clone(),
      center,
      baseScale: mesh.scale.clone(),
      goal: skin ? 1 : 0,
      breath: mesh.morphTargetDictionary?.breathe ?? 0,
    })
    mat.opacity = skin ? 1 : 0
  }
  return items
}
export function styleTissues(parts: Tissue[], view: AnatomyView, plane: T.Plane | null, ghost: boolean) {
  const focus = anchors[view.focus]?.meshes || []
  const scope = new Set(focus)
  const hidden = new Set(view.hidden)
  const special = view.systems.length > 0
  const skinTint = new T.Color(
    ghost
      ? '#ffcd7a'
      : view.layer === 'neural'
        ? '#3f6383'
        : view.layer === 'surface'
          ? '#b5b3bd'
          : '#92adc3',
  )
  for (const t of parts) {
    const { name, mesh, material: mat, initial } = t
    const system = byKey[name]?.system || ''
    const isSkin = name === 'skin',
      mark = scope.has(name),
      neural = system === 'nerves'
    let alpha = 0
    if (ghost) {
      alpha = 0.61
    } else if (hidden.has(name)) {
      alpha = 0
    } else if (view.isolate && focus.length) {
      alpha = mark ? 1 : 0
    } else if (isSkin) {
      alpha = special && !view.systems.includes('skin') ? 0 : view.skinAlpha
      if (view.split) alpha = Math.min(0.32, alpha)
    } else if (special) {
      alpha = view.systems.includes(system) ? 1 : 0
    } else if (view.layer === 'surface') {
      // A posed suit is a surface-only view. Keep all reference anatomy in its own frame.
      alpha = 0
    } else if (view.layer === 'muscle') {
      if (system === 'skeleton') alpha = 1
      if (system === 'muscles') alpha = !!view.focus && !mark ? 0.32 : 0.94
    } else if (view.layer === 'neural') {
      if (neural) alpha = 1
      else if (byKey[name]?.layer === 'neural') alpha = name === 'brain' ? 0.57 : 0.86
      else if (system === 'skeleton') alpha = 0.1
    } else if (view.layer === 'visceral') {
      if (byKey[name]?.layer === 'visceral') alpha = /lung/.test(name) ? 0.6 : 1
      else if (system === 'skeleton') alpha = 0.08
    }
    if (
      !ghost &&
      mark &&
      view.picking &&
      !hidden.has(name) &&
      !isSkin &&
      !special &&
      byKey[name]?.layer === view.layer
    ) {
      alpha = 1
    }
    const deep =
      view.zoomed && view.layer === 'neural' && !special && !view.split && !ghost && focus.length > 0
    if (deep && !mark && !view.isolate && alpha > 0)
      alpha = Math.min(alpha, isSkin ? 0.1 : system === 'skeleton' ? 0.045 : name === 'brain' ? 0.18 : 0.22)
    if (!ghost && mark && view.zoomed && view.layer === 'neural' && !view.split && !special) alpha = 1
    const prev = !!mat.clippingPlanes?.length
    mat.clippingPlanes = plane && !ghost ? [plane] : null
    if (prev !== !!mat.clippingPlanes) mat.needsUpdate = true
    mat.color.copy(isSkin ? skinTint : initial)
    if (neural && view.layer === 'neural' && !special) mat.color.set('#003861')
    if (neural) {
      mat.emissive.set(view.layer === 'neural' && !special ? '#046498' : '#e69722')
      mat.emissiveIntensity = 0.41
    }
    if (mark && view.zoomed && !isSkin && alpha > 0 && !ghost) {
      mat.color.lerp(new T.Color(view.picking ? '#13a9e9' : '#ed773b'), 0.46)
      mat.emissive.set(view.picking ? '#0d8ac2' : '#d3520e')
      mat.emissiveIntensity = 0.32
    } else if (!neural && !isSkin && name !== 'heart') mat.emissiveIntensity = 0
    if (name === 'heart' && !mark) mat.emissive.set('#c74332')
    if (deep && mark && !isSkin) {
      mat.color.set(neural ? '#06508d' : '#d97721')
      mat.emissive.set(neural ? '#004b90' : '#994413')
      mat.emissiveIntensity = 0.23
    }
    t.goal = alpha
    mat.depthWrite = alpha > 0.55
    mesh.renderOrder = deep && mark ? 8 : isSkin ? 4 : mark ? 2 : alpha >= 0.95 ? 0 : 1
    if (alpha > 0) mesh.visible = true
  }
}
