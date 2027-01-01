import { create } from 'zustand'
import {
  anchors,
  areaLevel,
  bodyHeight,
  initialView,
  type AnatomyView,
  type Direction,
  type Layer,
  type Sex,
  type Slice,
} from './atlas'
import { play } from './sound'
type Change = Partial<AnatomyView>
type Explorer = {
  view: AnatomyView
  set: (changes: Change) => void
  locate: (id: string, zoom?: boolean, markers?: string[]) => void
  home: (resetLayer?: boolean) => void
  layer: (name: Layer) => void
  orient: (direction: Direction) => void
  slice: (axis: Slice['axis'] | null, sex: Sex) => void
  spin: (amount: number) => void
  scale: (factor: number) => void
  tilt: (dx: number, dy: number) => void
}
const pose = { panX: 0, panY: 0, turn: 0, pose: 0, zoom: 1 }
export const useExplorer = create<Explorer>((set, get) => ({
  view: initialView,
  set: (changes) => set((s) => ({ view: { ...s.view, ...changes } })),
  locate: (id, zoom = true, mark) => {
    const entry = anchors[id]
    if (!entry) return
    const v = get().view
    play('move')
    if (id === 'heart') navigator.vibrate?.([10, 65, 8])
    get().set({
      ...pose,
      inspect: false,
      portrait: false,
      focus: id,
      markers: mark || [id],
      zoomed: zoom,
      seq: v.seq + 1,
      direction: entry.view || 'front',
      isolate: false,
      picking: v.picking,
      layer: entry.layer,
      skinAlpha: areaLevel(entry.layer),
      split: null,
      systems: [],
      hidden: [],
    })
  },
  home: (resetLayer = false) => {
    const v = get().view
    get().set({
      ...initialView,
      seq: v.seq + 1,
      layer: resetLayer ? 'surface' : v.layer,
      picking: !resetLayer && v.picking,
      skinAlpha: resetLayer ? 1 : areaLevel(v.layer),
    })
  },
  layer: (name) => {
    const v = get().view
    play('move')
    get().set({
      portrait: false,
      layer: name,
      skinAlpha: areaLevel(name),
      systems: [],
      hidden: [],
      isolate: false,
      focus: v.zoomed ? v.focus : '',
      markers: v.markers,
      picking: v.picking,
    })
  },
  orient: (direction) => {
    const v = get().view
    get().set({ direction, pose: 0, turn: 0, panX: 0, panY: 0, seq: v.seq + 1 })
  },
  slice: (axis, sex) => {
    const v = get().view
    if (!axis) {
      get().set({ split: null })
      return
    }
    const pt = anchors[v.focus]?.[sex]
    const y = bodyHeight(sex)
    const start = axis === 'x' ? (pt?.[0] ?? 0) : axis === 'y' ? (pt?.[1] ?? y * 0.69) : (pt?.[2] ?? 0)
    get().set({
      portrait: false,
      split: { axis, offset: start, flip: false },
      picking: true,
      direction: axis === 'x' ? 'left' : axis === 'z' ? 'front' : 'top',
      pose: 0,
      turn: 0,
      seq: v.seq + 1,
      systems:
        v.layer === 'surface' ? ['skin', 'skeleton', 'muscles', 'organs', 'nerves', 'vessels'] : v.systems,
    })
  },
  spin: (amount) => get().set({ turn: get().view.turn + amount }),
  scale: (factor) => get().set({ zoom: Math.max(0.42, Math.min(7, get().view.zoom * factor)) }),
  tilt: (dx, dy) => get().set({ panX: get().view.panX + dx, panY: get().view.panY + dy }),
}))
