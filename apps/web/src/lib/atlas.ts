import raw from '@shared/anatomy.json'
import nerves from '@shared/nerves.json'
import extra from '@shared/extensions.json'
import landmarks from '@shared/anchors.json'
import type { XRayLayer } from '@shared/src/twin-state'

export type Layer = XRayLayer
export type Sex = 'male' | 'female'
export type Shape = {
  sex: Sex
  build: number
  posture: number
  height: number | null
  sections?: { level: number; width: number; depth: number | null }[]
}
export const defaultShape: Shape = { sex: 'female', build: 0, posture: 0, height: null }
export type Point = [number, number, number]
export type Direction = 'front' | 'back' | 'left' | 'right' | 'top' | 'bottom'
export type Landmark = {
  key?: string
  label: string
  en?: string
  latin?: string
  system?: string
  mirrored?: boolean
  layer: Layer
  meshes: string[]
  side: string
  view: Direction
  male: Point | null
  female: Point | null
  radius: number
  aliases: string[]
}
export type Entry = Landmark & { key: string; system: string; en: string; latin: string }
export const atlas = [...raw, ...nerves, ...extra] as unknown as Entry[]
export const byKey: Record<string, Entry> = Object.fromEntries(atlas.map((a) => [a.key, a]))
export const anchors: Record<string, Landmark> = {
  ...(landmarks as unknown as Record<string, Landmark>),
  ...byKey,
}
export const titleOf = (id: string) => anchors[id]?.label || '全身'
export const pointOf = (id: string, sex: Sex): Point | null => anchors[id]?.[sex] || null
// A generic limb name does not specify a side. Display both candidates,
// without changing the recorded region, its camera target or its meaning.
const paired = new Set([
  'ankle',
  'elbow',
  'hip',
  'knee',
  'shoulder',
  'wrist',
  'calf',
  'foot',
  'forearm',
  'hand',
  'patella',
  'deltoid',
  'clavicle',
  'scapula',
  'upper_arm_muscles',
  'shoulder_muscles',
  'rotator_cuff',
])
export function pairedMarkers(id: string, sex: Sex) {
  if (!paired.has(id)) return null
  const left = 'left_' + id,
    right = 'right_' + id
  return pointOf(left, sex) && pointOf(right, sex) ? [left, right] : null
}
export const regions = (sex: Sex) =>
  Object.entries(anchors)
    .filter(([, v]) => v[sex])
    .map(([id, a]) => ({ id, label: a.label }))
    .sort((a, b) => a.label.localeCompare(b.label, 'zh'))
export const systemLabels: Record<string, string> = {
  skin: '体表',
  skeleton: '骨骼',
  muscles: '肌肉',
  joints: '关节',
  nerves: '神经',
  organs: '器官',
  vessels: '血管',
}
export const layers: Record<Layer, string> = {
  surface: '体表外观',
  muscle: '肌肉骨骼',
  neural: '神经通路',
  visceral: '内脏循环',
}
export const views: Record<Direction, string> = {
  front: '前面',
  back: '后面',
  left: '左侧',
  right: '右侧',
  top: '头侧',
  bottom: '足侧',
}
export const bodyHeight = (sex: Sex) => (sex === 'male' ? 1.71943 : 1.62)
export type Slice = { axis: 'x' | 'y' | 'z'; offset: number; flip: boolean }
export type AnatomyView = {
  catalogTab?: 'parts' | 'cut' | 'display'
  inspect?: boolean
  portrait?: boolean
  gesture?: 'rest' | 'open' | 'reach'
  layer: Layer
  focus: string
  markers: string[]
  zoomed: boolean
  isolate: boolean
  split: Slice | null
  hidden: string[]
  skinAlpha: number
  systems: string[]
  seq: number
  direction: Direction
  pose: number
  zoom: number
  turn: number
  panX: number
  panY: number
  picking: boolean
}
export const initialView: AnatomyView = {
  catalogTab: 'parts',
  inspect: false,
  portrait: false,
  layer: 'surface',
  focus: '',
  markers: [],
  zoomed: false,
  isolate: false,
  split: null,
  hidden: [],
  skinAlpha: 1,
  systems: [],
  seq: 0,
  direction: 'front',
  pose: 0,
  zoom: 1,
  turn: 0,
  panX: 0,
  panY: 0,
  picking: false,
}
export type DisplayGhost = { shape: Shape; regionId: string; label: string; hr?: number; breathing?: number }
export const areaLevel = (l: Layer) =>
  l === 'surface' ? 1 : l === 'muscle' ? 0.13 : l === 'visceral' ? 0.21 : 0.28

export function zoneInfo(id: string): { heading: string; description: string; source: string } {
  if (/heart|coronary|cardia|aorta|vein|arter|vagus/.test(id))
    return {
      heading: '心率与情境',
      description: 'HRV 需要注明算法、测量时长和当时活动。日汇总无法代替某一瞬间的情绪。',
      source: 'hrv-methods',
    }
  if (/trapezius|shoulder|neck|cervical/.test(id))
    return {
      heading: '感受与肌肉活动',
      description: '主观发紧和肌电活动是不同记录。这里标出你提到的范围，没有测量该处的肌张力。',
      source: 'trapezius-emg',
    }
  if (/stomach|liver|colon|intestine|gut|abdomen|esophagus/.test(id))
    return {
      heading: '脑与消化系统',
      description: '研究观察到不同的出现顺序。对个人而言，需要分别对照饮食、生活事件与感觉的时间。',
      source: 'gut-brain',
    }
  if (/brain|hippocamp|amygdala|spinal|insula|nerv|cerebell|thalamus/.test(id))
    return {
      heading: '结构与感知',
      description: '这里展示的是参考结构。感知、对感受的评价和判断把握需要分别观察，模型未测量神经活动。',
      source: 'interoception',
    }
  return {
    heading: '解剖定位',
    description: '空间位置来自通用解剖图谱。标记只用于查看相关结构，无法据此定位病灶或判断病因。',
    source: 'visual-patient',
  }
}
