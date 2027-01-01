'use client'
import dynamic from 'next/dynamic'
import { useCallback, useEffect, useMemo, useRef } from 'react'
import { useDesk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import {
  pairedMarkers,
  anchors,
  defaultShape,
  initialView,
  titleOf,
  type Shape,
  type AnatomyView,
} from '@/lib/atlas'
import type { DoctorBrief } from '@/lib/types'
import { Maximize2, Rotate3D } from 'lucide-react'
const AtlasTools = dynamic(() => import('./ExplorerControls').then((m) => m.AtlasTools), { ssr: false })
const CameraTools = dynamic(() => import('./ExplorerControls').then((m) => m.CameraTools), { ssr: false })
import { useState } from 'react'

const BodyScene = dynamic(() => import('./BodyScene'), { ssr: false })
export function StageView({ shape }: { shape: Shape }) {
  const {
    data,
    mode,
    session,
    open,
    ghost,
    route,
    reduce,
    showDetail,
    trial,
    forks,
    forkId,
    timeMode,
    mini,
    announce,
    modeDetail,
  } = useDesk()
  const { view, set, locate } = useExplorer()
  const pointer = useRef<HTMLButtonElement>(null)
  const compass = useRef<HTMLSpanElement>(null)
  const yaw = useRef(0)
  const state = useRef({ showDetail, announce, locate, set, mode, ghost })
  state.current = { showDetail, announce, locate, set, mode, ghost }
  const focus = anchors[view.focus]
  const item = view.markers[0]
  const point = useCallback((x: number, y: number, visible: boolean) => {
    const el = pointer.current
    if (!el) return
    const width = el.parentElement?.clientWidth || 0
    const nearSide = width <= 760
    const height = el.parentElement?.clientHeight || 0
    const compact = nearSide || height < 380
    const flip = compact ? x < width * 0.5 : x > width - 195 || (x < width * 0.46 && x > 145)
    el.dataset.flip = flip ? 'yes' : 'no'
    let px = x,
      py = y
    if (compact) {
      // Keep the caption on the lateral side of the shoulder, away from the
      // face. If there is too little space beside the arm, drop it below.
      const tag = el.lastElementChild as HTMLElement | null
      const w = tag?.offsetWidth || 64,
        h = tag?.offsetHeight || 24
      const here = flip ? x - 18 - w : x + 18
      const gutter = 10
      const adjusted = Math.max(gutter, Math.min(here, width - w - gutter))
      if (Math.abs(adjusted - here) > 6 || y < 20 + h) py += h + 42
      px += adjusted - here
      py = Math.min(height + 7, Math.max(h + 18, py))
    }
    el.style.visibility = visible && x >= 0 && x <= width && y >= 0 && y <= height ? 'visible' : 'hidden'
    el.style.transform = 'translate(' + Math.round(px) + 'px,' + Math.round(py) + 'px)'
  }, [])
  const facing = useCallback((angle: number) => {
    yaw.current = angle
    if (!compass.current) return
    const d = Math.round(((((angle * 180) / Math.PI) % 360) + 360) % 360)
    const w = Math.round(d / 90) % 4
    compass.current.innerText =
      ['前面', '右侧', '后面', '左侧'][w] + '  ' + String(d % 360).padStart(3, '0') + '°'
  }, [])
  const pick = useCallback((id: string) => {
    const h = state.current
    if (h.ghost) return
    h.locate(id)
    const narrow = window.matchMedia('(max-width: 760px), (max-height:540px)').matches
    h.set({ inspect: true, picking: !narrow })
    h.showDetail(!narrow)
  }, [])
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        e.defaultPrevented ||
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        document.querySelector('dialog[open]') ||
        (e.target as HTMLElement).matches('input,textarea,select,[contenteditable]')
      )
        return
      const p = useExplorer.getState()
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault()
        p.spin(e.key === 'ArrowLeft' ? -0.16 : 0.16)
      } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
        e.preventDefault()
        p.set({ pose: Math.max(-1.5, Math.min(1.5, p.view.pose + (e.key === 'ArrowUp' ? 0.08 : -0.08))) })
      } else if ('1234'.includes(e.key) && !ghost)
        p.layer((['surface', 'muscle', 'neural', 'visceral'] as const)[Number(e.key) - 1])
      else if (e.key === '0') p.home()
      else if (e.key === '=' || e.key === '+') p.scale(1.15)
      else if (e.key === '-') p.scale(0.86)
      else if (e.key === 'Escape') {
        p.home(true)
        showDetail(false)
      }
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [ghost, showDetail])
  const shaping = route?.type === 'shape'
  const past = useMemo(
    () =>
      ghost && !shaping
        ? {
            shape: ghost.shape,
            regionId: ghost.regionId,
            label: ghost.title,
            hr: ghost.summary.hr,
            breathing: ghost.summary.breathing,
          }
        : null,
    [ghost, shaping],
  )
  const compared = !shaping && mode === 'time' && timeMode === 'future'
  const intervention = session?.interventions.find((i) => i.id === trial) as
    { remaining?: { body: number } } | undefined
  // A fork concerns global daily ratings. Never apply it to a local symptom marker.
  const effect = mode === 'chain' && trial ? intervention?.remaining?.body || 1 : 1
  // Compact screens collapse the directory while retaining the same
  // model emphasis and hit targets as a desktop inspection.
  const renderView = useMemo(() => {
    if (compared) return { ...view, markers: [] }
    if (mini && view.inspect && view.focus) return { ...view, picking: true }
    return view
  }, [compared, view, mini])
  const showHotspot =
    !!item &&
    !(view.zoomed && focus && renderView.picking) &&
    !view.isolate &&
    !view.split &&
    !ghost &&
    (!view.zoomed || (!view.picking && !modeDetail)) &&
    !compared
  return (
    <>
      <div
        className={
          'stageWrap' +
          (ghost ? ' comparing' : '') +
          (view.zoomed ? ' zoomed' : '') +
          (view.portrait ? ' portrait' : '')
        }
      >
        <BodyScene
          shape={shape}
          view={renderView}
          ghost={past}
          simulated={compared || !!trial}
          trial={effect}
          hr={data.summary.hr}
          breathing={data.summary.breathing}
          onPick={pick}
          onChange={set}
          onFacing={facing}
          onPoint={point}
          onHint={announce}
          paused={!!route && route.type !== 'shape'}
          reduced={reduce}
        />
        {showHotspot && (
          <button
            className="floatingAnchor"
            ref={pointer}
            onClick={() => {
              locate(item)
              showDetail(false)
            }}
            aria-label={'聚焦' + titleOf(item)}
          >
            <span className="leader" />
            <span className="pinLabel">
              <i />
              {titleOf(item)}
              {pairedMarkers(item, shape.sex) ? ' · 未分侧' : ''}
              <Maximize2 size={11} />
            </span>
          </button>
        )}
        {ghost && !shaping && (
          <div className="ghostLabels">
            <span>{ghost.date} · 存档</span>
            <span>当前分身</span>
          </div>
        )}
        {compared && (
          <div className="scenarioTag">
            情景试算 · {forks?.forks.find((f) => f.id === forkId)?.title || '读取中'}
          </div>
        )}
      </div>
      {(!mini || view.picking) && <AtlasTools />}
      <div className="orientation">
        <Rotate3D size={17} />
        <span ref={compass}>前面 000°</span>
        <i />
        拖动旋转
      </div>
      {!mini && <CameraTools />}
      <button className="credit" onClick={() => open('legal')}>
        图谱来源 · BodyParts3D 等
      </button>
    </>
  )
}

export function ReadOnlyScene({ brief }: { brief: DoctorBrief }) {
  const id = brief.region.regionId
  const shape = useMemo(
    () => ({ ...defaultShape, sex: anchors[id]?.female || !id ? ('female' as const) : ('male' as const) }),
    [id],
  )
  const [view, set] = useState<AnatomyView>(() => ({
    ...initialView,
    markers: id ? [id] : [],
    focus: id,
    direction: anchors[id]?.view || 'front',
    seq: 1,
  }))
  useEffect(() => {
    set({
      ...initialView,
      markers: id ? [id] : [],
      focus: id,
      direction: anchors[id]?.view || 'front',
      seq: 1,
    })
  }, [id])
  const change = useCallback((c: Partial<AnatomyView>) => set((v) => ({ ...v, ...c })), [])
  function flip() {
    const a = anchors[id]
    set((v) => ({
      ...initialView,
      markers: id ? [id] : [],
      focus: id,
      direction: a?.view || 'front',
      seq: v.seq + 1,
      layer: v.zoomed ? 'surface' : a?.layer || 'surface',
      zoomed: !v.zoomed,
      skinAlpha: v.zoomed ? 1 : 0.18,
    }))
  }
  return (
    <div className="readOnlyScene">
      <BodyScene shape={shape} view={view} reduced inset onChange={change} />
      <div className="readOnlyCaption">
        {id && (
          <button type="button" className="quiet" onClick={flip}>
            {view.zoomed ? '全身视角' : '聚焦 · ' + titleOf(id)}
          </button>
        )}
        <span>
          通用模型 · BodyParts3D / DBCLS ·{' '}
          <a href="/credits/" target="_blank" rel="noreferrer">
            来源
          </a>
        </span>
      </div>
    </div>
  )
}
