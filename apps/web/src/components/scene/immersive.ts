'use client'

import type { WebGLRenderer } from 'three'
import type { Layer, Sex } from './immersive/atlas'
import type { Stage } from './immersive/stage'

interface Options {
  sex: Sex
  layer: Layer
  regionId: string
  onExit: () => void
}

let occupied = false

class ViewerError extends Error {}

function readableError(error: unknown) {
  if (error instanceof ViewerError) return error
  const name = error instanceof Error ? error.name : ''
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return new ViewerError('浏览器未授权本次头显查看。可检查站点权限，或继续在桌面查看。')
  }
  if (name === 'InvalidStateError') return new ViewerError('请先结束其他头显会话，再从当前页面进入。')
  if (name === 'NotSupportedError') return new ViewerError('当前设备或浏览器暂不支持沉浸式 VR。')
  if (name === 'AbortError') return new ViewerError('本次头显查看已取消。')
  return new ViewerError('未能打开头显查看。请检查设备连接和本地服务，或继续在桌面查看。')
}

function system() {
  if (typeof window === 'undefined' || !window.isSecureContext || !window.WebGL2RenderingContext) return
  return navigator.xr
}

/** Capability probe only. Never prompts for a session or loads an anatomy model. */
export async function canEnterXR(): Promise<boolean> {
  try {
    return (await system()?.isSessionSupported('immersive-vr')) === true
  } catch {
    return false
  }
}

/** Invoke directly inside a click. Return the same idempotent exit function used by the VR panel. */
export async function enterXR({ sex, layer, regionId, onExit }: Options): Promise<() => void> {
  const xr = system()
  if (!xr) throw new Error('此浏览器或页面暂不支持沉浸式查看。')
  if (occupied) throw new Error('已有沉浸式会话正在打开或运行。')
  occupied = true
  let session: XRSession
  try {
    // The request must consume the original user activation, before any other await.
    session = await xr.requestSession('immersive-vr', { optionalFeatures: ['local-floor'] })
  } catch (error) {
    occupied = false
    throw readableError(error)
  }

  const abort = new AbortController()
  const { signal } = abort
  let renderer: WebGLRenderer | undefined
  let context: WebGL2RenderingContext | null = null
  let stage: Stage | undefined
  let closing = false
  let started = false
  let disposed = false

  function dispose() {
    if (disposed) return
    disposed = true
    occupied = false
    abort.abort()
    renderer?.setAnimationLoop(null)
    stage?.dispose()
    renderer?.dispose()
    context?.getExtension('WEBGL_lose_context')?.loseContext()
    context = null
    renderer = undefined
    stage = undefined
    if (started) onExit()
  }

  function exit() {
    if (closing || disposed) return
    closing = true
    void session.end().then(dispose, dispose)
  }

  session.addEventListener(
    'end',
    () => {
      closing = true
    },
    { signal, once: true },
  )
  window.addEventListener('pagehide', exit, { signal })

  try {
    // Resolve a usable space before attaching Three's session listeners. Ending a
    // half-initialized r180 WebXRManager can otherwise leave its RAF context unset.
    const [hasFloor, { WebGLRenderer }, { Stage }] = await Promise.all([
      session.requestReferenceSpace('local-floor').then(
        () => true,
        async () => {
          await session.requestReferenceSpace('local')
          return false
        },
      ),
      import('three'),
      import('./immersive/stage'),
    ])
    if (closing) throw new ViewerError('沉浸式会话已结束。')
    const canvas = document.createElement('canvas')
    // Detached canvas, independent of the React Three Fiber desktop scene.
    context = canvas.getContext('webgl2', {
      antialias: true,
      powerPreference: 'high-performance',
      xrCompatible: true,
    })
    if (!context) throw new ViewerError('暂时无法创建头显所需的 WebGL 2 画布。')
    if (!context.getContextAttributes()?.xrCompatible) await context.makeXRCompatible()
    if (closing) throw new ViewerError('沉浸式会话已结束。')
    const gl = new WebGLRenderer({ canvas, context })
    renderer = gl
    gl.xr.enabled = true
    gl.xr.setReferenceSpaceType(hasFloor ? 'local-floor' : 'local')
    gl.setAnimationLoop((_, frame) => {
      if (!frame || !stage || closing) return
      try {
        stage.render(gl, frame)
      } catch {
        // With tracking or GPU failure, leave the headset instead of trapping the
        // user behind a stale frame. The desktop viewer owns its own renderer.
        exit()
      }
    })
    await gl.xr.setSession(session)
    const ref = gl.xr.getReferenceSpace()
    if (closing || !ref) throw new ViewerError('无法取得头显参考空间。')
    // Register after Three's end handler so its framebuffer is restored first.
    session.addEventListener('end', dispose, { signal, once: true })
    stage = new Stage(sex, ref, hasFloor, exit)
    session.addEventListener('select', stage.select, { signal })
    session.addEventListener('visibilitychange', stage.clearRays, { signal })
    ref.addEventListener('reset', stage.recenter, { signal })
    canvas.addEventListener('webglcontextlost', exit, { signal })
    window.addEventListener(
      'keydown',
      (event) => {
        if (!closing && session.visibilityState === 'visible') stage?.key(event)
      },
      { signal, capture: true },
    )
    started = true
    void stage.load(sex, layer, regionId, signal)
    return exit
  } catch (error) {
    if (!closing) {
      closing = true
      await session.end().catch(() => undefined)
    }
    dispose()
    throw readableError(error)
  }
}
