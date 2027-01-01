import * as THREE from 'three'
import { Atlas, disposeTree, loadModel, type Layer, type Sex } from './atlas'
import { layers, Magnifier, makeSideBadge, Panel, perPage, type Action } from './panel'

const degrees = THREE.MathUtils.degToRad
const views = ['前观', '左前斜观', '左侧观', '左后斜观', '后观', '右后斜观', '右侧观', '右前斜观']
const shortcuts: Record<string, Action> = {
  ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'prev', ArrowDown: 'next',
  KeyR: 'reset', KeyC: 'credits', KeyI: 'isolate', KeyO: 'outline', Escape: 'exit',
  KeyM: 'detail', KeyD: 'index',
}
const distance = 1.9

function floor() {
  const group = new THREE.Group()
  group.rotation.x = -Math.PI / 2
  const disk = new THREE.Mesh(new THREE.CircleGeometry(9, 96), new THREE.MeshBasicMaterial({ color: 0xe1edf6 }))
  disk.position.z = -0.005
  // Bake the scale marks and a soft contact shadow into one static texture.
  // The pedestal stays fixed while the anatomy turns.
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 1024
  const ctx = canvas.getContext('2d')!
  ctx.translate(512, 512)
  const pearl = ctx.createRadialGradient(0, 0, 24, 0, 0, 512)
  pearl.addColorStop(0, '#c9dae7')
  pearl.addColorStop(0.52, '#fbfeff')
  pearl.addColorStop(0.84, '#eff7fc')
  pearl.addColorStop(1, '#c2d9e9')
  ctx.fillStyle = pearl
  ctx.fillRect(-512, -512, 1024, 1024)
  for (const r of [365, 400, 452, 507]) {
    ctx.beginPath()
    ctx.arc(0, 0, r, 0, 2 * Math.PI)
    ctx.strokeStyle = r === 452 ? '#faffff' : '#8bb7cf'
    ctx.lineWidth = r === 452 || r === 507 ? 8 : 3
    ctx.stroke()
  }
  for (let i = 0; i < 120; i++) {
    ctx.fillStyle = i % 10 === 0 ? '#038dc7' : '#87aeca'
    ctx.fillRect(-1.5, 456, 3, i % 10 === 0 ? 39 : 14)
    ctx.rotate(Math.PI / 60)
  }
  const surface = new THREE.CanvasTexture(canvas)
  surface.colorSpace = THREE.SRGBColorSpace
  const plinth = new THREE.Mesh(new THREE.CircleGeometry(0.56, 96), new THREE.MeshBasicMaterial({ map: surface }))
  group.add(disk, plinth)
  return group
}

function pointer() {
  const root = new THREE.Group()
  const shaft = new THREE.CylinderGeometry(0.0014, 0.001, 1, 6)
  shaft.rotateX(-Math.PI / 2).translate(0, 0, -0.5)
  const paint = new THREE.MeshBasicMaterial({ color: 0x006d9e })
  const beam = new THREE.Mesh(shaft, paint)
  const dot = new THREE.Mesh(new THREE.SphereGeometry(0.008, 12, 8), paint)
  root.add(beam, dot)
  root.visible = false
  return { root, beam, dot }
}

export class Stage {
  readonly scene = new THREE.Scene()
  readonly camera = new THREE.PerspectiveCamera(60, 1, 0.04, 14)
  private readonly room = new THREE.Group()
  private readonly panel: Panel
  private readonly magnifier = new Magnifier()
  private readonly hands = [pointer(), pointer()]
  private readonly ray = new THREE.Raycaster()
  private readonly transform = new THREE.Matrix4()
  private readonly eye = new THREE.Vector3()
  private readonly badges = ['左 L', '右 R', '前 A', '后 P'].map(makeSideBadge)
  private readonly exit: () => void
  private readonly ref: XRReferenceSpace
  private readonly hasFloor: boolean
  private placed = false
  private tracking = false
  private lateral = false

  constructor(sex: Sex, ref: XRReferenceSpace, hasFloor: boolean, exit: () => void) {
    this.panel = new Panel(sex)
    this.ref = ref
    this.hasFloor = hasFloor
    this.exit = exit
    const color = 0xeff6fa
    this.scene.background = new THREE.Color(color)
    this.scene.fog = new THREE.Fog(color, 3, 9)
    const key = new THREE.DirectionalLight(0xfff9f2, 1.85)
    const rim = new THREE.DirectionalLight(0xe5f7ff, 2.1)
    key.target = rim.target = this.room
    key.position.set(-2.3, 4, 4)
    rim.position.set(2.5, 2, -3)
    this.room.add(key, rim, new THREE.HemisphereLight(0xffffff, 0xbadcf6, 1.55), floor(), this.panel.mesh, this.magnifier.root)
    this.scene.add(this.room, ...this.hands.map(hand => hand.root))
    this.ray.far = 6
    const y = sex === 'female' ? 1.395 : 1.48
    this.badges[0].position.set(0.43, y, 0)
    this.badges[1].position.set(-0.43, y, 0)
    this.badges[2].position.set(0, y, 0.43)
    this.badges[3].position.set(0, y, -0.43)
    this.room.add(...this.badges)
    this.badges.forEach(badge => { badge.visible = false })
  }

  async load(sex: Sex, layer: Layer, regionId: string, signal: AbortSignal) {
    try {
      const model = await loadModel(sex, signal)
      if (!model) return
      if (signal.aborted) {
        disposeTree(model)
        return
      }
      const atlas = new Atlas(model, sex, layer, regionId)
      this.panel.atlas = atlas
      this.room.add(atlas.root)
      atlas.root.add(...this.badges)
      atlas.root.updateWorldMatrix(true, true)
    } catch {
      if (signal.aborted) return
      this.panel.failed = true
    }
    this.panel.draw()
  }

  private act(action: Action) {
    if (action === 'exit') return this.exit()
    const atlas = this.panel.atlas
    const previous = atlas?.selected
    if (action === 'credits' && !this.panel.inDirectory) this.panel.credits = !this.panel.credits
    else if (atlas && !this.panel.credits) {
      if (this.panel.inDirectory || action === 'index' || typeof action === 'number') this.panel.directory(action)
      else switch (action) {
        case 'left': atlas.root.rotation.y -= degrees(30); break
        case 'right': atlas.root.rotation.y += degrees(30); break
        case 'reset': atlas.reset(); break
        case 'prev': atlas.cycle(-1); break
        case 'next': atlas.cycle(1); break
        case 'outline':
          if (atlas.layer === 'surface' || atlas.isolated) return
          atlas.outline = !atlas.outline
          atlas.refresh()
          break
        case 'isolate':
          if (!atlas.canIsolate) return
          atlas.isolated = !atlas.isolated
          atlas.refresh()
          break
        case 'detail':
          if (!atlas.detail) return
          this.panel.enlarged = !this.panel.enlarged
          break
        case 'credits': break
        default: atlas.changeLayer(action)
      }
      atlas.root.updateWorldMatrix(true, true)
      if (atlas.selected !== previous) this.panel.enlarged = false
      if (action === 'detail' || atlas.selected !== previous) {
        this.magnifier.set(this.panel.enlarged ? atlas.detail : null, atlas.root.rotation.y)
      }
      this.magnifier.rotate(atlas.root.rotation.y)
    }
    this.panel.draw()
  }

  key = (event: KeyboardEvent) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return
    const digit = Number(event.code.replace(/^Digit/, ''))
    const action = shortcuts[event.code] ?? (this.panel.inDirectory && digit >= 1 && digit <= perPage
      ? this.panel.page * perPage + digit - 1 : layers[digit - 1]?.[0])
    if (action === undefined) return
    event.preventDefault()
    event.stopPropagation()
    if (!event.repeat) this.act(action)
  }

  private aim(frame: XRFrame, input: XRInputSource) {
    const pose = frame.getPose(input.targetRaySpace, this.ref)
    if (!pose) return false
    this.transform.fromArray(pose.transform.matrix)
    this.ray.ray.origin.setFromMatrixPosition(this.transform)
    this.ray.ray.direction.set(0, 0, -1).transformDirection(this.transform)
    return true
  }

  select = (event: XRInputSourceEvent) => {
    if (!this.placed || !this.tracking || event.frame.session.visibilityState !== 'visible') return
    if (!this.aim(event.frame, event.inputSource)) return
    const hit = this.panel.hit(this.ray)
    if (hit?.action !== undefined) this.act(hit.action)
    else if (!hit && !this.panel.credits && !this.panel.inDirectory && this.panel.atlas?.pick(this.ray)) {
      this.panel.enlarged = false
      this.magnifier.set(null, 0)
      this.panel.draw()
    }
  }

  clearRays = () => {
    for (const hand of this.hands) hand.root.visible = false
    this.panel.hover([])
  }

  recenter = () => {
    this.placed = false
    this.clearRays()
  }

  // Use the first horizontal gaze only. Neither pitch nor subsequent head motion moves the room.
  private place(pose: XRViewerPose) {
    this.transform.fromArray(pose.transform.matrix)
    const forward = new THREE.Vector3(0, 0, -1).transformDirection(this.transform)
    forward.y = 0
    if (forward.lengthSq() < 0.01) forward.set(0, 0, -1)
    forward.normalize()
    this.room.rotation.y = Math.atan2(-forward.x, -forward.z)
    this.room.position.copy(this.eye).addScaledVector(forward, distance)
    this.room.position.y = this.hasFloor ? 0 : this.eye.y - 1.45
    const height = this.eye.y - this.room.position.y
    this.panel.mesh.position.set(0.85, Math.max(0.57, height - 0.23), 0.29)
    this.panel.mesh.rotation.y = -Math.atan2(0.85, distance - 0.29)
    this.magnifier.root.position.copy(this.panel.mesh.position)
    this.magnifier.root.position.x *= -1
    this.magnifier.root.rotation.y = -this.panel.mesh.rotation.y
    this.room.updateWorldMatrix(true, true)
    this.placed = true
  }

  private orient(atlas: Atlas) {
    // Model +X is anatomical left and +Z is anterior. Include actual viewer motion.
    atlas.root.worldToLocal(this.eye)
    const angle = Math.atan2(this.eye.x, this.eye.z)
    const index = (Math.round(angle * 4 / Math.PI) + 8) % 8
    const offset = angle - views.indexOf(this.panel.heading) * Math.PI / 4
    // A small dead band avoids label flicker if the viewer sways near a boundary.
    if (views[index] !== this.panel.heading && Math.cos(offset) < Math.cos(degrees(25))) {
      this.panel.heading = views[index]
      this.panel.draw()
    }
    const axis = Math.abs(Math.sin(angle)) - Math.abs(Math.cos(angle))
    if (Math.abs(axis) > 0.05) this.lateral = axis > 0
    this.badges[0].visible = this.badges[1].visible = !this.lateral
    this.badges[2].visible = this.badges[3].visible = this.lateral
  }

  render(renderer: THREE.WebGLRenderer, frame: XRFrame) {
    const pose = frame.getViewerPose(this.ref)
    this.tracking = !!pose
    if (!pose || frame.session.visibilityState === 'hidden') {
      this.clearRays()
      return
    }
    this.eye.setFromMatrixPosition(this.transform.fromArray(pose.transform.matrix))
    if (!this.placed) this.place(pose)
    if (this.panel.atlas) this.orient(this.panel.atlas)
    const hover: Action[] = []
    for (let i = 0; i < this.hands.length; i++) {
      const hand = this.hands[i]
      const input = frame.session.inputSources[i]
      hand.root.visible = frame.session.visibilityState === 'visible' && !!input && this.aim(frame, input)
      if (!hand.root.visible) continue
      hand.root.position.copy(this.ray.ray.origin)
      hand.root.quaternion.setFromRotationMatrix(this.transform)
      const hit = this.panel.hit(this.ray)
      hand.beam.scale.z = hit?.distance ?? 3.6
      hand.dot.visible = !!hit
      if (hit) hand.dot.position.z = -hit.distance + 0.005
      if (hit?.action !== undefined) hover.push(hit.action)
    }
    this.panel.hover(hover)
    renderer.render(this.scene, this.camera)
    if (frame.session.visibilityState === 'visible') this.panel.atlas?.picker.warm()
  }

  dispose() {
    disposeTree(this.scene)
    this.panel.atlas = null
  }
}
