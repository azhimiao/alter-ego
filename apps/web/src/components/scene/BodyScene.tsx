'use client'
import {
  Component,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { pairedMarkers } from '@/lib/atlas'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as T from 'three'
import { RotateCcw, Aperture, Loader2 } from 'lucide-react'
import {
  anchors,
  bodyHeight,
  byKey,
  pointOf,
  type AnatomyView,
  type Direction,
  type DisplayGhost,
  type Shape,
  type Sex,
  type Point,
} from '@/lib/atlas'
import {
  studio,
  model,
  buildTissues,
  styleTissues,
  type Tissue,
  pigment,
  demand,
  detail,
  type Detail,
} from './shading'
import { createSections, disposeSections } from './sections'
import { Hotspot, Platform } from './Platform'
import { createFilaments } from './filaments'
import { Signals } from './Signals'
import { surfacePick } from './surfacePick'
import { useAvatar, restPoint, dressed, type Rig } from './Avatar'
import { NeuroTrace } from './NeuroTrace'

export type SceneProps = {
  shape: Shape
  view: AnatomyView
  ghost?: DisplayGhost | null
  hr?: number
  breathing?: number
  simulated?: boolean
  trial?: number
  paused?: boolean
  reduced?: boolean
  inset?: boolean
  onPick?: (id: string) => void
  onChange?: (change: Partial<AnatomyView>) => void
  onHint?: (s: string) => void
  onFacing?: (angle: number) => void
  onPoint?: (x: number, y: number, visible: boolean) => void
}
const YAW: Record<Direction, number> = {
  front: 0,
  back: Math.PI,
  left: -Math.PI / 2,
  right: Math.PI / 2,
  top: 0,
  bottom: 0,
}
const clamp = T.MathUtils.clamp
const fullH = (s: Shape) => (s.height ? s.height / 100 : bodyHeight(s.sex))
const matrixOf = (s: Shape) => {
  const a = fullH(s) / bodyHeight(s.sex)
  return new T.Matrix4().makeScale(a, a, a)
}
const makePoint = (p: Point, m: T.Matrix4) => new T.Vector3(...p).applyMatrix4(m)
const zero = [0, 0, 0] as Point

function Person({
  parts,
  shape,
  view,
  ghost = false,
  dual,
  hr = 72,
  breathing = 14,
  paused,
  reduced,
  trial = 1,
  simulated,
  rig,
  inset,
}: Omit<SceneProps, 'ghost'> & { parts: Tissue[]; ghost?: boolean; dual: boolean; rig?: Rig }) {
  const ref = useRef<T.Group>(null)
  const matrix = useMemo(() => matrixOf(shape), [shape])
  const split = view.split
  const plane = useMemo(() => (split ? new T.Plane() : null), [!!split])
  const local = useMemo(() => {
    if (!split) return null
    const sign = split.flip ? 1 : -1
    const n = new T.Vector3()
    n[split.axis] = sign
    return new T.Plane(n, -split.offset * sign)
  }, [split])
  const decorative =
    !inset &&
    !ghost &&
    !dual &&
    !view.split &&
    !view.isolate &&
    !view.picking &&
    !view.systems.length &&
    !view.zoomed &&
    view.layer === 'surface' &&
    view.skinAlpha > 0.55
  const shell = parts.find((p) => p.name === 'skin')?.mesh
  const threads = useMemo(() => {
    return shell && !ghost && rig ? createFilaments(shell) : null
  }, [shell, ghost, rig])
  useEffect(() => () => threads?.dispose(), [threads])
  const surfaces = useMemo(() => parts.map((t) => t.mesh), [parts])
  const markers = useMemo(
    () =>
      Array.from(new Set(view.markers.flatMap((id) => pairedMarkers(id, shape.sex) || [id]))).filter((id) =>
        pointOf(id, shape.sex),
      ),
    [view.markers, shape.sex],
  )
  const shade = ghost
    ? '#f5a82c'
    : trial < 1
      ? '#0bab88'
      : view.picking
        ? '#009fde'
        : simulated
          ? '#8b5cf6'
          : '#f1772c'
  useLayoutEffect(() => {
    styleTissues(parts, view, plane, ghost)
    if (!split || !ref.current || ghost) return
    const active = parts.filter((p) => p.goal > 0).map((p) => p.mesh)
    const colors: Record<string, string> = {}
    for (const m of active) {
      const meta = byKey[m.name]
      colors[m.name] =
        meta?.system === 'skeleton' ? '#365274' : m.name === 'skin' ? '#155274' : pigment(m.name)
    }
    const sections = createSections(active, split.axis, split.offset, { colors })
    ref.current.add(sections)
    return () => disposeSections(sections)
  }, [
    parts,
    view.layer,
    view.focus,
    view.picking,
    view.hidden,
    view.isolate,
    view.systems,
    view.skinAlpha,
    view.zoomed,
    split,
    plane,
    ghost,
  ])
  const elapsed = useRef(0.1)
  useFrame((_, dt) => {
    if (!paused && !reduced) elapsed.current += Math.min(dt, 0.1)
    const time = elapsed.current
    if (plane && local && ref.current) {
      ref.current.updateWorldMatrix(true, false)
      plane.copy(local).applyMatrix4(ref.current.matrixWorld)
    }
    const breath =
      split || view.isolate || reduced
        ? 0
        : 0.5 - 0.5 * Math.cos((time * clamp(breathing, 6, 32) * Math.PI) / 30)
    if (rig) {
      const deliberate = view.gesture || 'rest'
      const animate = !dual && !ghost && !inset && !view.zoomed
      if (reduced && animate && deliberate !== 'rest') {
        rig.update(0, 1, deliberate, 0)
        rig.update(2, 1, deliberate, 0)
      } else rig.update(time, animate && !reduced ? 1 : 0, deliberate, breath)
      rig.finish.update(time, !ghost)
    }
    threads?.update(decorative ? 1 : 0, time, breath)
    const phase = ((time * clamp(hr, 32, 185)) / 60) % 1
    const beat =
      split || reduced
        ? 0
        : Math.exp(-Math.pow((phase - 0.16) * 14, 2)) + 0.33 * Math.exp(-Math.pow((phase - 0.36) * 19, 2))
    for (const item of parts) {
      const { mesh, material, goal, name } = item
      if (!mesh.visible && goal === 0) continue
      const a = material.opacity
      material.opacity =
        reduced || Math.abs(a - goal) < 0.008 ? goal : T.MathUtils.damp(a, goal, 15, Math.min(0.1, dt))
      if (material.opacity === 0) {
        mesh.visible = false
        continue
      }
      if (mesh.morphTargetInfluences) mesh.morphTargetInfluences[item.breath] = breath
      if (name === 'heart') {
        const d = 0.043 * beat
        mesh.scale.copy(item.baseScale).multiplyScalar(1 + d)
        mesh.position.copy(item.base).addScaledVector(item.center, -d)
        material.emissiveIntensity = 0.26 + beat * 0.34
      }
    }
  }, -3)
  return (
    <>
      <group ref={ref} matrix={matrix} matrixAutoUpdate={false} dispose={null}>
        {surfaces.map((obj) => (
          <primitive object={obj} key={obj.uuid} />
        ))}
        {threads && <primitive object={threads.group} />}
        {rig && <primitive object={rig.finish.group} />}
        {!split && !ghost && view.zoomed && view.layer === 'neural' && !view.systems.length && (
          <NeuroTrace parts={parts} focus={view.focus} />
        )}
        {decorative && <Signals shape={shape} pulse={hr} reduced={reduced || paused} />}
      </group>
      {!split &&
        !view.isolate &&
        !(view.zoomed && view.focus && byKey[view.focus] && view.picking) &&
        markers.map((id, i) => {
          const base = new T.Vector3(...(pointOf(id, shape.sex) || zero))
          const point = base.clone().applyMatrix4(matrix)
          return (
            <Hotspot
              key={id}
              point={point}
              follow={rig ? (out) => rig.follow(base, out).applyMatrix4(matrix) : undefined}
              colour={shade}
              amount={
                (i === 0 || (i === 1 && pairedMarkers(view.markers[0], shape.sex)) ? 1 : 0.73) *
                (view.zoomed ? 0.51 : 1) *
                trial
              }
              pulse={id === 'heart' ? hr : 48}
              animate={!paused && !reduced}
            />
          )
        })}
      {!split && !view.zoomed && !view.isolate && (
        <Platform small={dual} gold={ghost} still={reduced || paused} />
      )}
    </>
  )
}

type Spring = { x: number; v: number }
function spring(value: Spring, target: number, dt: number, natural: number, instant?: boolean) {
  if (instant) {
    value.x = target
    value.v = 0
    return target
  }
  const d = value.x - target
  const v = value.v + natural * d
  const k = Math.exp(-natural * dt)
  value.x = target + (d + v * dt) * k
  value.v = (value.v - natural * v * dt) * k
  return value.x
}
function elastic(initial = 0) {
  return { x: initial, v: 0 }
}
const flatView = (view: AnatomyView) => view.direction === 'top' || view.direction === 'bottom'
const getRoll = (v: AnatomyView) => (YAW[v.direction] || 0) + v.turn
const yawValue = (v: AnatomyView) => getRoll(v) + (v.seq === 0 && !v.zoomed ? -0.225 : 0)

function Stage(
  props: SceneProps & { parts: Tissue[]; past: Tissue[]; onReady: () => void; rig?: Rig; pastRig?: Rig },
) {
  const { view, parts, past, shape, ghost, onReady, reduced, paused, inset } = props
  const group = useRef<T.Group>(null)
  const pastGroup = useRef<T.Group>(null)
  const { camera, size, gl, scene } = useThree()
  const baseH = fullH(shape),
    dual = !!ghost
  const isolated = useMemo(() => {
    if (!view.isolate || !view.focus) return null
    const chosen = new Set(anchors[view.focus]?.meshes || [])
    const box = new T.Box3()
    for (const part of parts)
      if (chosen.has(part.name) && part.mesh.geometry.boundingBox) box.union(part.mesh.geometry.boundingBox)
    if (box.isEmpty()) return null
    const size = box.getSize(new T.Vector3())
    return { center: box.getCenter(new T.Vector3()), size }
  }, [view.isolate, view.focus, parts])
  const target = useMemo(() => {
    if (isolated) return isolated.center
    const pos = view.zoomed && view.focus ? pointOf(view.focus, shape.sex) : null
    const m = matrixOf(shape)
    const p = pos
      ? makePoint(pos, m)
      : new T.Vector3(0, baseH * (inset ? 0.473 : view.portrait ? 0.755 : 0.465), 0)
    if (view.split) {
      p[view.split.axis] = makePoint([view.split.offset, view.split.offset, view.split.offset], m)[
        view.split.axis
      ]
    }
    if (dual) {
      p.set(0, Math.max(baseH, fullH(ghost!.shape)) * 0.48, 0)
    }
    return p
  }, [shape, view.focus, view.portrait, view.zoomed, view.split, dual, ghost, baseH, inset, isolated])
  const controls = useRef({
    yaw: elastic(yawValue(view)),
    pitch: elastic(0.082),
    dist: elastic(3.3),
    x: elastic(0),
    y: elastic(baseH * 0.49),
    z: elastic(0),
    first: true,
  })
  const tmp = useMemo(
    () => ({
      point: new T.Vector3(),
      axis: new T.Vector3(0, 1, 0),
      cam: new T.Vector3(),
      look: new T.Vector3(),
      project: new T.Vector3(),
    }),
    [],
  )
  const pastView = useMemo<AnatomyView>(
    () => ({
      ...view,
      layer: 'surface',
      markers: ghost?.regionId ? [ghost.regionId] : [],
      focus: '',
      isolate: false,
      split: null,
    }),
    [ghost, view],
  )
  const liveView = useRef(view)
  liveView.current = view
  const movement = useRef(false)
  const lastFrame = useRef(0)
  useLayoutEffect(() => {
    gl.localClippingEnabled = true
    const close = studio(gl, scene)
    return close
  }, [gl, scene])
  useEffect(() => {
    onReady()
  }, [onReady, parts])
  useEffect(() => {
    const el = gl.domElement
    const coords = new Map<number, { x: number; y: number }>()
    const cursor = new T.Vector2(),
      ray = new T.Raycaster()
    const targets = parts.map((x) => x.mesh)
    let startX = 0,
      startY = 0,
      pinch = 0
    function distance() {
      const [a, b] = Array.from(coords.values())
      return Math.hypot(a.x - b.x, a.y - b.y)
    }
    function down(e: PointerEvent) {
      if (e.button !== 0 && e.button !== 2 && e.button !== 1) return
      ;({ turn, zoom, pose, panX: x, panY: y } = liveView.current)
      el.setPointerCapture(e.pointerId)
      coords.set(e.pointerId, { x: e.clientX, y: e.clientY })
      if (coords.size === 2) {
        pinch = distance()
        movement.current = true
      } else {
        movement.current = false
        startX = e.clientX
        startY = e.clientY
      }
      el.style.cursor = 'grabbing'
    }
    let turn = view.turn,
      zoom = view.zoom,
      pose = view.pose,
      x = view.panX,
      y = view.panY
    function move(e: PointerEvent) {
      const old = coords.get(e.pointerId)
      if (!old) return
      const dx = e.clientX - old.x,
        dy = e.clientY - old.y
      coords.set(e.pointerId, { x: e.clientX, y: e.clientY })
      if (coords.size === 2) {
        const next = distance()
        if (pinch > 2) {
          zoom = clamp((zoom * next) / pinch, 0.42, 7)
          props.onChange?.({ zoom })
        }
        pinch = next
        return
      }
      if (Math.hypot(startX - e.clientX, startY - e.clientY) > 4) movement.current = true
      if (e.shiftKey || e.buttons === 2 || e.buttons === 4) {
        const ratio = (controls.current.dist.x * 0.57) / el.clientHeight
        x = clamp(x - dx * ratio, -1.4, 1.4)
        y = clamp(y + dy * ratio, -1.85, 1.85)
        props.onChange?.({ panX: x, panY: y })
      } else if (movement.current) {
        turn += dx * 0.011
        pose = clamp(pose + dy * 0.0065, -1.36, 1.36)
        props.onChange?.({ turn, pose })
      }
    }
    function up(e: PointerEvent) {
      if (!coords.has(e.pointerId)) return
      coords.delete(e.pointerId)
      el.style.cursor = 'grab'
      if (movement.current || e.type !== 'pointerup' || e.button !== 0 || !props.onPick || dual) return
      const rect = el.getBoundingClientRect()
      cursor.set(
        ((e.clientX - rect.left) * 2) / rect.width - 1,
        1 - ((e.clientY - rect.top) * 2) / rect.height,
      )
      ray.setFromCamera(cursor, camera)
      // Only test on release, avoiding a full-body raycast on every mouse move.
      const hits = ray.intersectObjects(
        targets.filter((obj) => {
          if (!obj.visible) return false
          if (obj.name === 'skin') return view.layer === 'surface' && !view.systems.length && !view.split
          if (view.layer === 'surface' && !view.systems.length && !view.split) return false
          return true
        }),
        false,
      )
      for (const hit of hits) {
        const obj = hit.object as T.Mesh
        const material = obj.material as T.MeshStandardMaterial
        if (material.opacity < 0.09 || material.clippingPlanes?.some((q) => q.distanceToPoint(hit.point) < 0))
          continue
        if (!byKey[obj.name]) continue
        if (obj.name === 'skin') {
          if (view.layer !== 'surface' || view.systems.length || view.split) continue
          const local = restPoint(hit, props.rig)
          const chosen = surfacePick(local, shape.sex)
          if (chosen) props.onPick(chosen)
          else props.onHint?.('点击图层切入内部，或从结构目录选择目标。')
        } else props.onPick(obj.name)
        return
      }
    }
    function wheel(e: WheelEvent) {
      e.preventDefault()
      zoom = clamp(
        liveView.current.zoom * Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.036 : 0.0012)),
        0.42,
        7,
      )
      props.onChange?.({ zoom })
    }
    const block = (e: Event) => e.preventDefault()
    el.addEventListener('pointerdown', down)
    el.addEventListener('pointermove', move)
    el.addEventListener('pointerup', up)
    el.addEventListener('pointercancel', up)
    el.addEventListener('lostpointercapture', up)
    el.addEventListener('wheel', wheel, { passive: false })
    el.addEventListener('contextmenu', block)
    el.style.touchAction = 'none'
    el.style.cursor = 'grab'
    return () => {
      el.removeEventListener('pointerdown', down)
      el.removeEventListener('pointermove', move)
      el.removeEventListener('pointerup', up)
      el.removeEventListener('pointercancel', up)
      el.removeEventListener('lostpointercapture', up)
      el.removeEventListener('wheel', wheel)
      el.removeEventListener('contextmenu', block)
    }
  }, [
    gl,
    parts,
    camera,
    view.seq,
    view.zoomed,
    view.layer,
    view.isolate,
    view.split,
    view.systems,
    shape.sex,
    dual,
  ])
  useFrame(({ clock }, delta) => {
    if (!group.current) return
    const c = controls.current,
      instant = c.first || reduced
    const dt = clamp(delta, 0.001, 0.12)
    const ratio = size.width / size.height
    const focus = view.zoomed && view.focus && !dual
    const head = flatView(view)
    const magnitude = ((anchors[view.focus]?.radius || 0.1) * fullH(shape)) / bodyHeight(shape.sex)
    const innerBrain = view.layer === 'neural' && byKey[view.focus]?.system === 'organs'
    const focusH = isolated
      ? Math.max(0.037, isolated.size.y * 1.25, isolated.size.z * 0.86)
      : view.layer === 'neural'
        ? clamp(magnitude * 3.18, innerBrain ? 0.143 : 0.228, 0.68)
        : clamp(magnitude * 4.5, 0.29, 1.55)
    const h = dual
      ? Math.max(fullH(ghost!.shape), baseH) * 1.21
      : focus
        ? focusH
        : head
          ? 0.91
          : baseH * (inset ? 1.2 : view.portrait ? 0.565 : 1.165)
    const horizontalRoom = inset ? 0.87 : size.width > 760 ? 0.47 : 0.6
    const w = isolated
      ? Math.max(0.039, (Math.max(isolated.size.x, isolated.size.z) * 1.16) / horizontalRoom)
      : dual
        ? 1.72
        : focus
          ? Math.min(1, Math.max(0.17, focusH * 0.79))
          : head
            ? 0.97
            : view.portrait
              ? (0.68 * baseH) / 1.62
              : ((view.gesture === 'open' ? 1.32 : 0.87) * baseH) / 1.62
    const span = Math.max(h, w / ratio)
    const dist = clamp(span / 0.57349 / view.zoom, 0.05, 12)
    const goalYaw = yawValue(view)
    const shortest = Math.atan2(Math.sin(goalYaw - c.yaw.x), Math.cos(goalYaw - c.yaw.x))
    const yaw = spring(c.yaw, c.yaw.x + shortest, dt, movement.current ? 29 : 13, instant)
    const pitchTarget = clamp(
      (head ? (view.direction === 'top' ? 1.567 : -1.567) : focus || view.portrait ? 0.013 : 0.038) +
        view.pose,
      -1.568,
      1.568,
    )
    const pitch = spring(c.pitch, pitchTarget, dt, 17, instant)
    const radius = spring(c.dist, dist, dt, 14, instant)
    const gap = dual ? 0.425 : 0
    group.current.position.x = gap
    group.current.rotation.y = yaw
    if (pastGroup.current) {
      pastGroup.current.position.x = -gap
      pastGroup.current.rotation.y = yaw
    }
    tmp.point.copy(target).applyAxisAngle(tmp.axis, yaw)
    tmp.look.set(
      spring(c.x, tmp.point.x, dt, 23, instant) + view.panX,
      spring(c.y, tmp.point.y, dt, 20, instant) + view.panY,
      spring(c.z, tmp.point.z, dt, 23, instant),
    )
    tmp.cam.set(0, Math.sin(pitch) * radius, Math.cos(pitch) * radius).add(tmp.look)
    camera.position.copy(tmp.cam)
    camera.lookAt(tmp.look)
    c.first = false
    if (clock.elapsedTime - lastFrame.current > 0.04) {
      lastFrame.current = clock.elapsedTime
      props.onFacing?.(yaw)
      if (props.onPoint) {
        const id = view.markers[0],
          pt = pointOf(pairedMarkers(id, shape.sex)?.[0] || id, shape.sex)
        if (pt && !view.split && !view.isolate && !dual) {
          camera.updateMatrixWorld()
          tmp.project.set(...pt)
          if (props.rig) props.rig.follow(tmp.project, tmp.project)
          tmp.project.applyMatrix4(matrixOf(shape)).applyAxisAngle(tmp.axis, yaw).project(camera)
          props.onPoint(
            (tmp.project.x + 1) * 0.5 * size.width,
            (1 - tmp.project.y) * 0.5 * size.height,
            tmp.project.z < 1,
          )
        } else props.onPoint(0, 0, false)
      }
    }
  }, -2)
  return (
    <>
      <hemisphereLight args={['#f3f8ff', '#7b8c9c', 0.88]} />
      <directionalLight color="#ffeddc" position={[3.6, 3.4, 3]} intensity={1.95} />
      <directionalLight color="#91dbff" position={[-3, 1.9, 0.2]} intensity={1.52} />
      <directionalLight color="#0284c7" position={[1.2, 3, -2]} intensity={1.35} />
      <group ref={group}>
        <Person {...props} ghost={false} dual={dual} />
      </group>
      {ghost && past.length > 0 && (
        <group ref={pastGroup}>
          <Person
            parts={past}
            view={pastView}
            rig={props.pastRig}
            shape={ghost.shape}
            ghost
            dual
            hr={ghost.hr}
            breathing={ghost.breathing}
            paused={paused}
            reduced={reduced}
          />
        </group>
      )}
    </>
  )
}

class Boundary extends Component<{ children: ReactNode; onError: () => void }, { bad: boolean }> {
  state = { bad: false }
  static getDerivedStateFromError() {
    return { bad: true }
  }
  componentDidCatch() {
    this.props.onError()
  }
  render() {
    return this.state.bad ? null : this.props.children
  }
}

function hasGraphics() {
  if (typeof window === 'undefined' || !window.WebGL2RenderingContext) return false
  try {
    const gl = document.createElement('canvas').getContext('webgl2', { alpha: true, antialias: true })
    if (!gl) return false
    gl.getExtension('WEBGL_lose_context')?.loseContext()
    return true
  } catch {
    return false
  }
}
export default function BodyScene(props: SceneProps) {
  const [available, check] = useState(hasGraphics)
  if (available) return <InteractiveScene {...props} />
  return (
    <div className="bodyScene staticBody" data-ready="static" aria-label="静态参考图">
      <img
        src={'/space/fallback-' + props.view.layer + '.webp'}
        alt="女性参考模型静态示意"
        draggable={false}
      />
      <div className="staticCaption">
        <strong>静态参考图 · 未启用三维</strong>
        <span>
          {props.view.focus && anchors[props.view.focus]?.label + ' · '}请开启浏览器图形加速以旋转或定位
        </span>
        <button className="quiet" onClick={() => check(hasGraphics())}>
          <RotateCcw size={14} />
          重试
        </button>
      </div>
    </div>
  )
}

type Model = Awaited<ReturnType<typeof model>>

function useTissues(meshes: T.Mesh[] | undefined, ghost = false) {
  const parts = useMemo(() => (meshes ? buildTissues(meshes, ghost) : []), [meshes, ghost])
  useEffect(
    () => () => {
      parts.forEach((t) => t.material.dispose())
    },
    [parts],
  )
  return parts
}

/**
 * Each canvas owns its current model. Upgrades are atomic, so a partially
 * loaded neural set cannot masquerade as a complete anatomical view. A sex
 * change invalidates the old skin synchronously, before rig fitting or picking.
 */
function useModel(sex: Sex | undefined, level: Detail, retry: number) {
  const [settled, setSettled] = useState<Model>()
  const [failure, fail] = useState<string>()
  const active = settled?.sex === sex ? settled : undefined
  const pending = !!sex && (!active || active.level < level)
  const key = sex + '-' + level + '-' + retry
  useEffect(() => {
    fail(undefined)
    if (!sex || !pending) return
    let stale = false
    model(sex, level)
      .then((value) => {
        if (!stale) setSettled(value)
      })
      .catch(() => {
        if (!stale) fail(key)
      })
    return () => {
      stale = true
    }
  }, [sex, level, pending, key])
  return { active, pending, failed: pending && failure === key }
}

function InteractiveScene(props: SceneProps) {
  const { shape, ghost, reduced, paused } = props
  const [renderedSex, rendered] = useState<Sex>()
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)
  const onReady = useCallback(() => rendered(shape.sex), [shape.sex])
  const onError = useCallback(() => setError(true), [])
  const level = demand(props.view)
  const current = useModel(shape.sex, level, retry)
  const history = useModel(ghost?.shape.sex, detail.surface, retry)
  const pending = current.pending || history.pending
  const failed = current.failed || history.failed
  const ready = renderedSex === shape.sex && !!current.active && !pending && !error
  const lastView = useRef(props.view)
  useLayoutEffect(() => {
    if (!pending) lastView.current = props.view
    else props.onPoint?.(0, 0, false)
  }, [pending, props.view, props.onPoint])
  // Keep the last frame's anatomy and camera intact while a layer is fetched.
  // Do not project the new label or let the user pick against obsolete geometry.
  const view = pending ? lastView.current : props.view
  const skin = useTissues(current.active?.shell)
  const anatomy = useTissues(current.active?.atlas)
  const nerves = useTissues(current.active?.nerves)
  const extensions = useTissues(current.active?.extensions)
  const parts = useMemo(
    () => [...skin, ...anatomy, ...nerves, ...extensions],
    [skin, anatomy, nerves, extensions],
  )
  const past = useTissues(history.active?.shell, true)
  const usePersonal = dressed(view) && !props.inset
  const active = useAvatar(parts, shape, usePersonal, !props.inset)
  const archived = useAvatar(past, ghost?.shape || shape, !!ghost, !!ghost)
  const refShape = useMemo(() => ({ ...shape, build: 0, posture: 0, height: null, sections: [] }), [shape])
  return (
    <div
      className="bodyScene"
      role="img"
      aria-label="交互式三维解剖分身"
      data-ready={ready ? 'yes' : 'no'}
      aria-busy={pending && !failed}
    >
      {!error && (
        <Boundary onError={onError}>
          <Canvas
            gl={{
              antialias: true,
              alpha: true,
              powerPreference: 'high-performance',
              preserveDrawingBuffer: false,
            }}
            onCreated={({ gl }) => {
              gl.toneMapping = T.ACESFilmicToneMapping
              gl.toneMappingExposure = 1.04
            }}
            camera={{ fov: 32, near: 0.012, far: 45, position: [0, 1.15, 3.3] }}
            dpr={[1, 1.65]}
            style={{ pointerEvents: pending ? 'none' : 'auto', opacity: pending ? 0.28 : 1 }}
            frameloop={paused || pending ? 'demand' : 'always'}
            fallback={<div className="sceneFeedback">当前环境缺少 WebGL 2。可继续用目录和档案。</div>}
          >
            {current.active && (
              <Stage
                {...props}
                view={view}
                onPoint={pending ? undefined : props.onPoint}
                ghost={history.active ? ghost : null}
                shape={usePersonal ? shape : refShape}
                reduced={reduced}
                parts={active.parts}
                rig={active.rig}
                past={archived.parts}
                pastRig={archived.rig}
                onReady={onReady}
              />
            )}
          </Canvas>
        </Boundary>
      )}
      {error || failed ? (
        <div className="sceneFeedback" role="alert">
          <Aperture size={29} />
          {failed ? '图层加载失败，请重试或切换其他图层。' : '无法显示三维图谱，请检查浏览器图形加速。'}
          <button
            className="quiet"
            onClick={() => {
              setError(false)
              setRetry((x) => x + 1)
            }}
          >
            <RotateCcw size={15} />
            重试
          </button>
        </div>
      ) : (
        !ready && (
          <div className="sceneFeedback" role="status">
            <Loader2 className="spin" size={24} />
            {history.pending
              ? '正在载入历史分身'
              : level === detail.neural
                ? '正在载入神经图谱'
                : level === detail.anatomy
                  ? '正在载入解剖图谱'
                  : '正在载入分身'}
          </div>
        )
      )}
    </div>
  )
}
