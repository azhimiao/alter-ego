import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import catalog from '../../../../../../packages/shared-schema/anatomy.json'
import nerves from '../../../../../../packages/shared-schema/nerves.json'
import extensions from '../../../../../../packages/shared-schema/extensions.json'
import landmarks from '../../../../../../packages/shared-schema/anchors.json'
import { MeshPicker } from './picking'
import { attachStroke, nerveInk } from './stroke'

export type Sex = 'female' | 'male'
export type Layer = 'surface' | 'muscle' | 'neural' | 'visceral'

interface Region {
  label: string
  layer: string
  meshes: string[]
  side: string
  view: string
  female: number[] | null
  male: number[] | null
  system?: string
  latin?: string
  en?: string
  mirrored?: boolean
}

const anchors: Record<string, Region> = landmarks
export const systems: Record<string, string> = {
  skin: '体表', muscles: '肌肉', skeleton: '骨骼', joints: '关节定位',
  nerves: '神经', organs: '器官', vessels: '血管',
}

function pigment(key: string, region: Region) {
  if (region.system === 'skin') return 0xc7d9eb
  if (region.system === 'skeleton') return 0xf3dfc3
  if (region.system === 'muscles') return 0xca786f
  if (region.system === 'nerves') return 0xe7a538
  if (region.system === 'vessels') return /vein|vena/.test(key) ? 0x507fc2 : 0xc25956
  if (region.layer === 'neural') return 0xcf9b92
  if (/lung|trachea|bronchi/.test(key)) return 0xe1acaa
  if (/heart|liver|kidney|spleen/.test(key)) return 0xab5156
  return 0xda997c
}

// The GLBs contain geometry only. Include the panel and orientation textures in teardown.
export function disposeTree(root: THREE.Object3D) {
  const resources = new Set<{ dispose(): void }>()
  root.traverse(object => {
    if (!(object instanceof THREE.Mesh || object instanceof THREE.Sprite)) return
    if (object instanceof THREE.Mesh) resources.add(object.geometry)
    for (const material of Array.isArray(object.material) ? object.material : [object.material]) {
      resources.add(material)
      if (material.map) resources.add(material.map)
    }
  })
  resources.forEach(resource => resource.dispose())
  root.clear()
}

async function readGLB(url: string, signal: AbortSignal) {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error('无法读取本地解剖模型。')
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const gltf = await loader.parseAsync(await response.arrayBuffer(), '/models/')
  // Meshopt decoding can finish after the session (and its scene) have ended.
  if (signal.aborted) {
    disposeTree(gltf.scene)
    return null
  }
  return gltf.scene
}

export async function loadModel(sex: Sex, signal: AbortSignal) {
  const suffix = sex === 'female' ? '-female.glb' : '-male.glb'
  // Each nerve set can be used independently. A missing optional GLB must
  // neither hide the other set nor leave a decoded scene behind on exit.
  const [main, ...sets] = await Promise.allSettled([
    readGLB('/models/anatomy' + suffix, signal),
    readGLB('/models/nerves' + suffix, signal),
    readGLB('/models/extensions' + suffix, signal),
  ])
  if (main.status === 'rejected' || !main.value || signal.aborted) {
    for (const result of [main, ...sets]) {
      if (result.status === 'fulfilled' && result.value) disposeTree(result.value)
    }
    if (signal.aborted) return null
    throw new Error('无法读取本地解剖模型。')
  }
  for (const result of sets) {
    if (result.status === 'fulfilled' && result.value) main.value.add(result.value)
  }
  return main.value
}

interface Part {
  mesh: THREE.Mesh
  region: Region
  paint: THREE.MeshPhongMaterial
  color: number
  stroke?: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>
}

export interface Detail {
  source: THREE.Mesh
  ink?: THREE.ShaderMaterial
  transform: THREE.Matrix4
  factor: number
  label: string
}

/** One atlas per session. Its coordinates stay in the original GLB metre scale. */
export class Atlas {
  readonly root = new THREE.Group()
  readonly targets: THREE.Mesh[] = []
  readonly picker: MeshPicker
  private readonly parts = new Map<THREE.Mesh, Part>()
  private ink?: THREE.ShaderMaterial
  private readonly mark = new THREE.Mesh(
    new THREE.SphereGeometry(0.012, 16, 10),
    new THREE.MeshBasicMaterial({ color: 0x004b86, transparent: true, depthWrite: false }),
  )
  private readonly entries: Region[]
  readonly nervesLoaded: boolean
  readonly extensionsLoaded: boolean
  private readonly sex: Sex
  layer: Layer
  selected: Region | null = null
  detail: Detail | null = null
  isolated = false
  outline = true

  constructor(model: THREE.Group, sex: Sex, layer: Layer, regionId: string) {
    this.sex = sex
    this.layer = layer
    this.root.add(model, this.mark)
    this.mark.renderOrder = 5
    const entries: (Region & { key: string, aliases: string[] })[] =
      [...catalog, ...nerves, ...extensions].filter(entry => entry[sex] !== null)
    const direct = new Map(entries.map(entry => [entry.key, entry]))
    const original = new Set<THREE.Material>()
    model.traverse(mesh => {
      if (!(mesh instanceof THREE.Mesh)) return
      const entry = direct.get(mesh.name) ?? entries.find(e => e.system !== 'joints' && e.meshes.includes(mesh.name))
      if (!entry) {
        mesh.visible = false
        return
      }
      for (const mat of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) original.add(mat)
      const color = pigment(mesh.name, entry)
      const paint = new THREE.MeshPhongMaterial({
        color, specular: 0x273440, shininess: 28, vertexColors: mesh.geometry.hasAttribute('color'),
      })
      mesh.material = paint
      mesh.geometry.computeBoundingBox()
      this.parts.set(mesh, { mesh, region: entry, paint, color })
    })
    original.forEach(material => material.dispose())
    this.entries = entries.filter(entry => this.hasMesh(entry))
    this.nervesLoaded = nerves.every(entry => !entry[sex] || this.hasMesh(entry))
    this.extensionsLoaded = extensions.every(entry => !entry[sex] || this.hasMesh(entry))
    for (const region of Object.values(anchors)) {
      if (region.layer === 'surface' && region[sex] && this.hasMesh(region) && !this.entries.some(e => e.label === region.label)) {
        this.entries.push(region)
      }
    }
    const anchor = Object.hasOwn(anchors, regionId) ? anchors[regionId] : undefined
    const initial = direct.get(regionId) ?? this.entries.find(e => e.label === anchor?.label)
      ?? entries.find(e => e.aliases.includes(regionId)) ?? anchor
    if (initial?.[sex] && initial.layer === layer) {
      this.selected = initial
      const angle = initial.view === 'back' ? 180 : initial.view === 'left' ? -90 : initial.view === 'right' ? 90 : 0
      this.root.rotation.y = THREE.MathUtils.degToRad(angle)
    }
    this.refresh()
    this.picker = new MeshPicker(new Set([...this.targets, ...this.parts.keys()]))
  }

  private hasMesh(region: Region) {
    for (const { mesh, region: other } of this.parts.values()) {
      if (other.layer === region.layer && region.meshes.includes(mesh.name)) return true
    }
    return false
  }

  get canIsolate() {
    return this.layer !== 'surface' && !!this.selected && this.selected.system !== 'joints' && this.hasMesh(this.selected)
  }

  get list() {
    return this.entries.filter(entry => entry.layer === this.layer)
  }

  private getDetail(): Detail | null {
    if (!this.selected?.system || !this.canIsolate || this.selected.meshes.length !== 1) return null
    const source = this.targets.find(m => m.name === this.selected?.meshes[0])
    if (!source || !source.geometry.boundingBox) return null
    source.updateWorldMatrix(true, false)
    const transform = this.root.matrixWorld.clone().invert().multiply(source.matrixWorld)
    const bounds = source.geometry.boundingBox.clone().applyMatrix4(transform)
    const size = bounds.getSize(new THREE.Vector3()).length()
    if (!(size > 0)) return null
    // Leave room for rotation in a 52 cm display area. Show the actual scale to one decimal.
    const factor = Math.min(24, Math.floor((0.52 / size) * 10) / 10)
    if (factor < 1.2) return null
    const center = bounds.getCenter(new THREE.Vector3())
    transform.premultiply(new THREE.Matrix4().makeTranslation(-center.x, -center.y, -center.z))
    const label = this.selected.label + (this.selected.mirrored ? '（镜像）' : '')
    return { source, transform, factor, label, ink: this.parts.get(source)?.stroke?.material }
  }

  get description() {
    const entry = this.selected
    if (!entry) return '用手柄指向结构，再按扳机'
    const system = entry.system ? systems[entry.system] : '区域定位'
    const side = entry.side === 'left' ? '分身左侧' : entry.side === 'right' ? '分身右侧' : ''
    return [system, side, entry.mirrored && '镜像示意', this.isolated && '单独显示'].filter(Boolean).join('  ·  ')
  }

  get guide() {
    const region = this.selected
    if (region && !this.hasMesh(region)) return '此模型未载入对应结构'
    if (region === anchors.whole_body) return '显示整套参考模型的教学外壳'
    if (region && !region.system) return this.layer === 'surface' ? '圆点透视标出区域参考位置' : '圆点为区域参考位置，着色为关联结构'
    if (region?.system === 'joints') return '圆点透视标出关节中心参考位置'
    return region?.latin || region?.en || '也可打开目录，按名称选择'
  }

  get note() {
    if (this.layer === 'neural') {
      const partial = !this.nervesLoaded || !this.extensionsLoaded
      if (this.selected?.system === 'nerves' && this.canIsolate) {
        if (partial) return '部分神经未载入，描边不代表神经粗细'
        return this.selected.mirrored ? '对侧镜像示意，描边不代表神经粗细' : '选中描边用于辨识，不代表神经粗细'
      }
      if (partial) return '部分神经模型未载入，可用结构见目录'
      return '仅展示部分神经，未显示不代表缺失'
    }
    if (this.layer === 'surface') return '体表为教学外壳，可从目录定位区域'
    return this.canIsolate && !this.isolated ? '青色为选中结构，若有遮挡可单独查看' : '青色表示选中，不提示异常'
  }

  changeLayer(layer: Layer) {
    if (this.layer === layer) return
    this.layer = layer
    this.selected = null
    this.isolated = false
    this.refresh()
  }

  cycle(delta: number) {
    const list = this.list
    if (!list.length) return
    const current = this.selected ? list.indexOf(this.selected) : -1
    const index = current < 0 ? (delta > 0 ? 0 : list.length - 1) : (current + delta + list.length) % list.length
    this.selectAt(index)
  }

  selectAt(index: number) {
    const region = this.list[index]
    if (!region) return
    this.selected = region
    if (!this.canIsolate) this.isolated = false
    this.refresh()
  }

  pick(ray: THREE.Raycaster) {
    // Full triangle intersection only on a deliberate select, never for passive hover.
    const hit = this.picker.nearest(ray, this.targets)
    if (!hit) return false
    const part = this.parts.get(hit.object)
    if (!part) return false
    this.selected = part.region
    this.refresh()
    this.mark.position.copy(this.root.worldToLocal(hit.point))
    this.mark.material.depthTest = true
    this.mark.visible = true
    return true
  }

  reset() {
    this.root.rotation.y = 0
    this.isolated = false
    this.outline = true
    this.selected = null
    this.refresh()
  }

  refresh() {
    this.targets.length = 0
    const selected = this.selected
    this.mark.visible = false
    for (const part of this.parts.values()) {
      const { mesh, region, paint, color } = part
      const focus = selected?.system !== 'joints' && selected?.meshes.includes(mesh.name)
      const active = this.layer === region.layer && (!this.isolated || !!focus)
      const ghost = region.system === 'skin' && this.layer !== 'surface' && this.outline && !this.isolated
      // Keep the shared ink and geometry attached for disposeTree, even after deselection.
      if (active && focus && region.system === 'nerves') {
        this.ink ??= nerveInk()
        part.stroke ??= attachStroke(mesh, this.ink)
        part.stroke.visible = true
      } else if (part.stroke) part.stroke.visible = false
      mesh.visible = active || ghost
      if (!mesh.visible) continue
      if (active) this.targets.push(mesh)
      paint.color.setHex(focus && this.layer !== 'surface' ? 0x16a1c8 : color)
      paint.emissive.setHex(focus && this.layer !== 'surface' ? 0x07314d : 0)
      if (paint.transparent !== ghost) {
        paint.transparent = ghost
        paint.opacity = ghost ? 0.12 : 1
        paint.depthWrite = !ghost
        paint.needsUpdate = true
      }
    }
    // Reference points are explicitly labelled as see-through, not tissue boundaries.
    const point = selected?.[this.sex]
    if (point && selected !== anchors.whole_body && (selected?.system === 'joints' || !selected?.system)) {
      this.mark.position.fromArray(point)
      this.mark.material.depthTest = false
      this.mark.visible = true
    }
    this.detail = this.getDetail()
  }
}
