import * as THREE from 'three'
import { systems, type Atlas, type Detail, type Layer, type Sex } from './atlas'
import { attachStroke } from './stroke'

export const layers: [Layer, string][] = [
  ['surface', '体表'], ['muscle', '肌骨'], ['neural', '神经'], ['visceral', '内脏'],
]
export type Action = Layer | 'prev' | 'next' | 'isolate' | 'outline' | 'left' | 'right'
  | 'reset' | 'credits' | 'exit' | 'detail' | 'index' | number
type Button = { action: Action, x: number, y: number, width: number, height: number }
type Align = 'left' | 'center' | 'right'
const W = 1024
const H = 1408
export const perPage = 7
const ink = '#0f243c'
const blue = '#026d9f'
const muted = '#425f79'

function surface(width: number, height: number) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('浏览器不支持解剖面板。')
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return { ctx, texture }
}

export function makeSideBadge(label: string) {
  const { ctx, texture } = surface(320, 136)
  ctx.fillStyle = '#faffff'
  ctx.strokeStyle = '#85b5ce'
  ctx.lineWidth = 4
  ctx.beginPath()
  ctx.roundRect(4, 4, 312, 128, 64)
  ctx.fill()
  ctx.stroke()
  ctx.fillStyle = ink
  ctx.font = '600 78px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(label, 160, 74)
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, toneMapped: false }))
  sprite.scale.set(0.147, 0.0625, 1)
  return sprite
}

/** The enlarged copy shares the original geometry. The main atlas stays at 1:1. */
export class Magnifier {
  readonly root = new THREE.Group()
  private readonly heading = surface(1024, 144)
  private readonly specimen = new THREE.Group()

  constructor() {
    const label = new THREE.Mesh(
      new THREE.PlaneGeometry(0.63, 0.089),
      new THREE.MeshBasicMaterial({ map: this.heading.texture, toneMapped: false, alphaTest: 0.4 }),
    )
    label.position.y = -0.36
    this.root.add(this.specimen, label)
    this.root.visible = false
  }

  set(detail: Detail | null, rotation: number) {
    this.specimen.clear()
    this.root.visible = !!detail
    if (!detail) return
    const { source, transform, factor, label } = detail
    const copy = new THREE.Mesh(source.geometry, source.material)
    if (detail.ink) attachStroke(copy, detail.ink)
    copy.applyMatrix4(transform)
    this.specimen.add(copy)
    this.specimen.scale.setScalar(factor)
    this.specimen.rotation.y = rotation
    const { ctx, texture } = this.heading
    ctx.clearRect(0, 0, 1024, 144)
    ctx.fillStyle = '#ffffff'
    ctx.beginPath()
    ctx.roundRect(0, 0, 1024, 144, 52)
    ctx.fill()
    ctx.fillStyle = blue
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.font = '600 54px "Microsoft YaHei", sans-serif'
    ctx.fillText(label + '   ·   放大副本 ×' + factor, 512, 77, 938)
    texture.needsUpdate = true
  }

  rotate(angle: number) {
    this.specimen.rotation.y = angle
  }
}

/** A world-anchored plane. Draw and test controls in the same texture coordinates. */
export class Panel {
  private readonly surface = surface(W, H)
  readonly mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(0.704, 0.704 * H / W),
    new THREE.MeshBasicMaterial({ map: this.surface.texture, toneMapped: false, alphaTest: 0.4 }),
  )
  private readonly buttons: Button[] = []
  private hovered: Action[] = []
  private readonly sex: Sex
  credits = false
  page = -1
  enlarged = false
  failed = false
  heading = '前观'
  atlas: Atlas | null = null

  constructor(sex: Sex) {
    this.sex = sex
    this.draw()
  }

  get inDirectory() {
    return this.page >= 0
  }

  directory(action: Action) {
    const atlas = this.atlas
    if (!atlas) return
    const list = atlas.list
    const total = Math.max(1, Math.ceil(list.length / perPage))
    if (action === 'index') {
      const index = atlas.selected ? list.indexOf(atlas.selected) : 0
      this.page = this.inDirectory ? -1 : Math.floor(Math.max(0, index) / perPage)
    } else if (action === 'prev') this.page = (this.page + total - 1) % total
    else if (action === 'next') this.page = (this.page + 1) % total
    else if (typeof action === 'number' && list[action]) {
      atlas.selectAt(action)
      this.page = -1
    }
  }

  hit(ray: THREE.Raycaster) {
    const intersection = ray.intersectObject(this.mesh, false)[0]
    if (!intersection?.uv) return null
    const x = intersection.uv.x * W
    const y = (1 - intersection.uv.y) * H
    const button = this.buttons.find(b => x >= b.x && x <= b.x + b.width && y >= b.y && y <= b.y + b.height)
    return { action: button?.action, distance: intersection.distance }
  }

  hover(actions: Action[]) {
    if (this.hovered.length === actions.length && actions.every((a, i) => a === this.hovered[i])) return
    this.hovered = actions
    this.draw()
  }

  draw() {
    const { ctx, texture } = this.surface
    const atlas = this.atlas
    this.buttons.length = 0
    ctx.clearRect(0, 0, W, H)
    const box = (x: number, y: number, width: number, height: number, fill: string | CanvasGradient, radius = 24) => {
      ctx.fillStyle = fill
      ctx.beginPath()
      ctx.roundRect(x, y, width, height, radius)
      ctx.fill()
    }
    const text = (label: string, x: number, y: number, size: number, color = ink, align: Align = 'left', weight = 500, maxWidth = 928) => {
      ctx.font = weight + ' ' + size + 'px "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif'
      ctx.fillStyle = color
      ctx.textAlign = align
      ctx.textBaseline = 'middle'
      ctx.fillText(label, x, y, maxWidth)
    }
    const button = (action: Action, label: string, x: number, y: number, width: number, active = false, enabled = true) => {
      const height = 104
      const hover = enabled && this.hovered.includes(action)
      if (enabled) this.buttons.push({ action, x, y, width, height })
      if (hover) box(x - 5, y - 5, width + 10, height + 10, '#00a6e5', 28)
      const fill = active ? blue : hover ? '#c9ebfb' : enabled ? '#dfecf5' : '#ebf0f4'
      box(x, y, width, height, fill)
      text(label, x + width / 2, y + height / 2 + 1, 44,
        active ? '#ffffff' : enabled ? ink : '#74889a', 'center', 600, width - 24)
    }

    const pearl = ctx.createLinearGradient(0, 0, W, H)
    pearl.addColorStop(0, '#e4f3fe')
    pearl.addColorStop(0.35, '#ffffff')
    pearl.addColorStop(1, '#eef6fb')
    box(0, 0, W, H, '#b6d0e3', 52)
    box(4, 4, W - 8, H - 8, pearl, 48)
    box(48, 48, 10, 49, '#0284c7', 5)
    text('ALTER EGO', 79, 73, 47, ink, 'left', 700)
    text('实验性 VR  ·  主模型 1 ∶ 1', 976, 73, 40, blue, 'right', 600)

    if (this.credits) {
      text('模型署名', 48, 193, 66, ink, 'left', 700)
      const lines = [
        'BodyParts3D 4.0 © The Database Center',
        'for Life Science  ·  CC BY 4.0',
        '女性器官  ·  Human Reference Atlas',
        'HuBMAP  ·  CC BY 4.0',
        '女性体表  ·  MakeHuman  ·  CC0',
        'open-anatomy-3d  ·  CC BY 4.0',
        'github.com/MervinR07/open-anatomy-3d',
        'BodyParts3D 4.3 © DBCLS',
        'CC BY-SA 2.1 Japan  ·  含神经扩展',
        'Z-Anatomy  ·  The libre 3D atlas of anatomy',
        'CC BY-SA 4.0  ·  含神经走行及镜像',
        'ALTER EGO 分层、标注、着色与曲线转网格',
        '合成模型与神经改作  ·  CC BY-SA 4.0',
        'creativecommons.org/licenses/by-sa/4.0/',
        '/models/ATTRIBUTION.md',
      ]
      lines.forEach((line, index) => text(line, 48, 280 + index * 58, 41, index === lines.length - 1 ? blue : ink))
    } else if (!atlas) {
      text(this.failed ? '无法打开解剖模型' : '正在加载本地模型', 48, 510, 66, ink, 'left', 700)
      text(this.failed ? '请退出后检查模型文件和本地服务。' : '准备好后，请用手柄指向结构并按扳机。', 48, 630, 42, muted)
    } else if (this.inDirectory) {
      const list = atlas.list
      const name = layers.find(([id]) => id === atlas.layer)?.[1]
      text(name + '目录', 48, 170, 52, ink, 'left', 700)
      text('第 ' + (this.page + 1) + ' / ' + Math.ceil(list.length / perPage) + ' 页', 976, 170, 40, muted, 'right')
      const offset = this.page * perPage
      list.slice(offset, offset + perPage).forEach((item, i) => {
        const prefix = item.system ? systems[item.system] : '区域定位'
        const label = item.label + (item.mirrored ? '（镜像示意）' : '')
        button(offset + i, prefix + '   ·   ' + label, 48, 228 + i * 112, 928, item === atlas.selected)
      })
      button('prev', '上一页', 48, 1020, 444)
      button('next', '下一页', 512, 1020, 464)
    } else {
      const ref = this.sex === 'female' ? '女性参考模型' : '男性参考模型'
      text(ref + '  ·  ' + this.heading, 48, 169, 43, ink, 'left', 600)
      text('左右以分身为准', 976, 169, 39, muted, 'right')
      layers.forEach(([id, label], i) => button(id, label, 48 + i * 236, 233, 220, atlas.layer === id))
      text(atlas.description, 48, 419, 41, blue, 'left', 600)
      text(atlas.selected?.label || '选择一个结构', 48, 512, 66, ink, 'left', 700)
      text(atlas.guide, 48, 594, 40, muted)
      button('prev', '上一个', 48, 665, 254)
      button('isolate', atlas.isolated ? '显示全层' : '单独查看', 318, 665, 388, atlas.isolated, atlas.canIsolate)
      button('next', '下一个', 722, 665, 254)
      button('left', '左转 30°', 48, 800, 296)
      button('reset', '正面复位', 364, 800, 296)
      button('right', '右转 30°', 680, 800, 296)
      const canOutline = atlas.layer !== 'surface' && !atlas.isolated
      button('outline', canOutline && atlas.outline ? '隐藏轮廓' : '体表轮廓', 48, 935, 296, false, canOutline)
      button('detail', this.enlarged ? '收起副本' : '放大副本', 364, 935, 296, this.enlarged, !!atlas.detail)
      button('index', '结构目录', 680, 935, 296)
      const enlargedNote = atlas.detail?.ink ? '左方为放大副本，描边不代表神经粗细' : '左方为放大副本，中央模型保持原比例'
      text(this.enlarged ? enlargedNote : atlas.note, 512, 1100, 40, muted, 'center')
    }
    text('仅供解剖教学，不作诊断。若不适请立即退出。', 512, 1162, 40, muted, 'center')
    const back = !this.credits && this.inDirectory
    button(back ? 'index' : 'credits', this.credits || back ? '返回查看' : '模型署名', 48, 1240, 444)
    button('exit', '退出 VR', 512, 1240, 464, true)
    texture.needsUpdate = true
  }
}
