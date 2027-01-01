'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
import dynamic from 'next/dynamic'
import PhoneNav, { useMobileBack, useViewport, isCompanionDevice } from '@/components/mobile/PhoneNav'
import type { Thread } from '@/components/assistant/types'
import Header from '@/components/hud/Header'
import Dock from '@/components/hud/Dock'
const Panels = dynamic(() => import('@/components/hud/Panels'))
import { Mark, Sheet, Loading } from '@/components/hud/Common'
import { StageView } from '@/components/scene/StageView'
import Dialogs from '@/components/hud/Dialogs'
import { Context, type Desk, type Route } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import { initialView, anchors, type Shape } from '@/lib/atlas'
import { request, message, APIError } from '@/lib/api'
import type { Session, Profile, State, Mode, Channel, Checkpoint, Notice, DoctorBrief } from '@/lib/types'
import type { Horizon, ForkId, ForkData } from '@/components/timeline/ForkView'
import { play } from '@/lib/sound'
import { LockKeyhole, RefreshCcw } from 'lucide-react'

let startup: Promise<unknown> | null = null
function unlock() {
  if (startup) return startup
  const hash = new URLSearchParams(window.location.hash.slice(1))
  const ticket = hash.get('start')
  if (!ticket) return Promise.resolve()
  history.replaceState(null, '', location.pathname)
  startup = request('unlock', { ticket })
    .catch(() => {})
    .finally(() => {
      startup = null
    })
  return startup
}

export default function Page() {
  useViewport()
  const [profile, select] = useState<Profile>('demo')
  const [data, save] = useState<State | null>(null)
  const [loadError, setError] = useState('')
  const [round, retry] = useState(0)
  useEffect(() => {
    let alive = true
    let id: Profile = 'demo'
    try {
      if (!isCompanionDevice() && localStorage.getItem('ae-last-profile') === 'personal') id = 'personal'
    } catch {}
    unlock()
      .then(() => request<State>(id + '/state'))
      .then((v) => {
        if (alive) {
          save(v)
          select(id)
          setError('')
        }
      })
      .catch((e) => {
        if (alive) setError(message(e))
      })
    return () => {
      alive = false
    }
  }, [round])
  async function change(next: Profile) {
    if (profile === next || isCompanionDevice()) return
    select(next)
    save(null)
    useExplorer.setState({ view: { ...initialView } })
    try {
      localStorage.setItem('ae-last-profile', next)
    } catch {}
    retry((x) => x + 1)
  }
  if (!data)
    return (
      <div className="entrance">
        <Mark />
        {loadError ? (
          <div className="entryCard glass">
            <LockKeyhole size={26} />
            <h1>本机档案已锁定</h1>
            <p>{loadError}</p>
            <button
              className="quiet"
              onClick={() => {
                setError('')
                retry((x) => x + 1)
              }}
            >
              <RefreshCcw size={15} />
              重试
            </button>
          </div>
        ) : (
          <Loading />
        )}
      </div>
    )
  return <Workbench key={profile} data={data} profile={profile} save={save} switchProfile={change} />
}

function Workbench({
  profile,
  data,
  save,
  switchProfile,
}: {
  profile: Profile
  data: State
  save: (v: State) => void
  switchProfile: (p: Profile) => void
}) {
  const [mode, modeNow] = useState<Mode>('home')
  const [session, selectSession] = useState<Session | null>(data.current)
  const [pending, setPending] = useState(false)
  const [routes, stack] = useState<Route[]>([])
  const [toast, toastNow] = useState('')
  const [mini, screen] = useState(() => window.matchMedia('(max-width:760px), (max-height:540px)').matches)
  const conversation = useRef<Thread | null>(null)
  const [reduce, less] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [trial, chooseTrial] = useState<Channel | null>(null)
  const [brief, preview] = useState<DoctorBrief | null>(null)
  const [draft, shapeOverride] = useState<Shape | null>(null)
  const [timeMode, time] = useState<'past' | 'future'>('past')
  const [ghost, compare] = useState<Checkpoint | null>(null)
  const [horizon, setHorizon] = useState<Horizon>(14)
  const [forkId, setFork] = useState<ForkId>('base')
  const [forks, setForks] = useState<ForkData | null>(null)
  const [modeDetail, showDetail] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const mounted = useRef(true)
  const mutex = useRef(false)
  const current = useRef(data)
  current.current = data
  const route = routes.at(-1) || null
  const open = useCallback<Desk['open']>((type, key) => {
    clearTimeout(timer.current)
    toastNow('')
    stack((old) => [...old, { type, key }])
  }, [])
  const back = useCallback(() => stack((old) => old.slice(0, -1)), [])
  const close = useCallback(() => {
    stack([])
    preview(null)
  }, [])
  const alert = useCallback((n: Notice) => {
    setNotice(n)
    stack([{ type: 'alert' }])
    chooseTrial(null)
  }, [])
  const announce = useCallback((v: string) => {
    clearTimeout(timer.current)
    toastNow(v)
    timer.current = setTimeout(() => toastNow(''), 4200)
  }, [])
  const setReduce = useCallback((val: boolean) => {
    less(val)
    try {
      localStorage.setItem('ae-reduced', val ? '1' : '0')
    } catch {}
  }, [])
  useEffect(() => {
    mounted.current = true
    const match = window.matchMedia('(max-width:760px), (max-height:540px)')
    const update = () => {
      screen(match.matches)
      showDetail(false)
    }
    update()
    match.addEventListener('change', update)
    let val = window.matchMedia('(prefers-reduced-motion:reduce)').matches
    try {
      const stored = localStorage.getItem('ae-reduced')
      if (stored) val = stored === '1'
    } catch {}
    less(val)
    const selected = current.current.current
    useExplorer.setState({
      view: { ...initialView, markers: selected?.directorCommand.highlightRegionIds || [] },
    })
    return () => {
      mounted.current = false
      match.removeEventListener('change', update)
      clearTimeout(timer.current)
    }
  }, [])
  const read = useCallback(
    <T,>(path: string, body?: unknown) => request<T>(profile + '/' + path, body),
    [profile],
  )
  const refresh = useCallback(async () => {
    const v = await read<State>('state')
    if (mounted.current && v.revision >= current.current.revision) {
      current.current = v
      save(v)
    }
    return v
  }, [read, save])
  const update = useCallback(
    async <T,>(path: string, payload: object | FormData = {}): Promise<T> => {
      if (mutex.current) throw new Error('上一次操作还在保存，请稍候。')
      mutex.current = true
      setPending(true)
      try {
        let dataIn
        if (payload instanceof FormData) {
          payload.set('revision', String(current.current.revision))
          dataIn = payload
        } else dataIn = { ...payload, revision: current.current.revision }
        const result = await read<T>(path, dataIn)
        if (!(typeof result === 'object' && result && 'notice' in result)) await refresh()
        return result
      } catch (e) {
        if (e instanceof APIError && e.status === 409) await refresh().catch(() => {})
        throw e
      } finally {
        mutex.current = false
        setPending(false)
      }
    },
    [read, refresh],
  )
  const selectGhost = useCallback(
    (c: Checkpoint | null) => {
      compare(c)
      const chosen = useExplorer.getState()
      chosen.home(true)
      chosen.set({ markers: session?.directorCommand.highlightRegionIds || [] })
      if (c) play('seal')
    },
    [session],
  )
  const setTime = useCallback(
    (t: 'past' | 'future') => {
      time(t)
      selectGhost(t === 'past' ? data.checkpoints[0] || null : null)
      if (t === 'future') play('move')
    },
    [data.checkpoints, selectGhost],
  )
  const setMode = useCallback(
    (m: Mode) => {
      const p = useExplorer.getState()
      compare(null)
      chooseTrial(null)
      modeNow(m)
      showDetail(mini && m !== 'home')
      p.home(true)
      p.set({ markers: session?.directorCommand.highlightRegionIds || [] })
      if (m === 'time') {
        time('past')
        if (data.checkpoints.length) selectGhost(data.checkpoints[0])
      } else if (m === 'chain') {
        play('link')
        if (session?.observations.regionIds.length)
          p.set({
            markers: session.observations.regionIds,
            layer: session.directorCommand.activeXRayLayer,
            skinAlpha: 0.24,
          })
      } else if (m === 'clinical') {
        const region = data.clinical.records.at(-1)?.regionId
        if (region) p.set({ markers: [region] })
        play('tap')
      } else play('tap')
    },
    [mini, data.checkpoints, data.clinical.records, selectGhost, session],
  )

  useEffect(() => {
    if (mode !== 'time' || timeMode !== 'future') return
    let active = true
    setForks(null)
    read<ForkData>('forks/' + horizon)
      .then((v) => {
        if (active) setForks(v)
      })
      .catch((e) => {
        if (active) announce(message(e))
      })
    return () => {
      active = false
    }
  }, [mode, timeMode, horizon, data.revision, read, announce])
  const submit = useCallback(
    async (text: string) => {
      try {
        const result = await update<Session | { notice: Notice }>('chat-sense', { text })
        if (route?.type === 'quick') close()
        if ('notice' in result) {
          alert(result.notice)
          return true
        }
        const p = useExplorer.getState()
        const { observations: o, directorCommand: cmd } = result
        const id = cmd.highlightRegionIds[0]
        compare(null)
        chooseTrial(null)
        modeNow('home')
        showDetail(false)
        p.home(true)
        if (id) p.locate(id, true, cmd.highlightRegionIds)
        if (o.intent === 'sense') {
          selectSession(result)
          if (Object.keys(o.metrics).length > 0) open('confirm')
          else if (mini || !id) announce(result.assistantReply)
          else announce('已记录 · ' + (anchors[id]?.label || '自述') + (data.demo ? ' · 演示档案' : ''))
        } else if (o.intent === 'explore' && id) {
          p.set({ picking: !mini, inspect: true })
          showDetail(!mini)
        } else {
          announce(result.assistantReply)
          if (o.intent === 'question') {
            if (result.evidenceIds[0]) open('library', result.evidenceIds[0])
          }
        }
        return true
      } catch (e) {
        announce(message(e))
        return false
      }
    },
    [update, open, announce, alert, mini, data.demo, route, close],
  )
  const challenge = useCallback(
    async (reason: string) => {
      if (!session) return
      const res = await update<Session | { notice: Notice }>('therapy/override', { id: session.id, reason })
      if ('notice' in res) {
        alert(res.notice)
        return
      }
      selectSession(res)
      close()
      chooseTrial(null)
      play('dispute')
      const p = useExplorer.getState()
      p.home(true)
      p.set({
        markers: res.observations.regionIds,
        layer: res.alternatives[0].id === 'body' ? res.directorCommand.activeXRayLayer : 'surface',
        skinAlpha: res.alternatives[0].id === 'body' ? 0.19 : 0.94,
      })
      modeNow('chain')
      showDetail(mini)
      announce('已保留反例并重新排序')
    },
    [session, update, alert, announce, close, mini],
  )
  const ctx: Desk = {
    conversation,
    data,
    profile,
    mode,
    setMode,
    session,
    selectSession,
    pending,
    announce,
    alert,
    notice,
    switchProfile,
    refresh,
    submit,
    update,
    read,
    route,
    open,
    back,
    close,
    hasParent: routes.length > 1,
    challenge,
    ghost,
    selectGhost,
    timeMode,
    setTime,
    horizon,
    setHorizon,
    forkId,
    setFork,
    forks,
    trial,
    setTrial: chooseTrial,
    brief,
    preview,
    shapeOverride,
    modeDetail,
    showDetail,
    reduce,
    setReduce,
    mini,
  }
  useMobileBack(ctx)
  return (
    <Context.Provider value={ctx}>
      <main
        className={
          'workbench mode-' + mode + (reduce ? ' reduced' : '') + (route?.type === 'shape' ? ' shaping' : '')
        }
      >
        <div className="atrium" aria-hidden="true" />
        <StageView shape={draft || data.shape} />
        {mini ? <PhoneNav /> : <Header />}
        {(!mini || modeDetail) && <Panels />}
        {!mini && <Dock />}
        {toast && !route && (
          <div role="status" className="toast">
            {toast}
          </div>
        )}
        {route && (
          <Sheet>
            <Dialogs key={route.type === 'brief' ? 'share' : route.type + (route.key || '')} />
            {toast && (
              <div className="inNote" role="status">
                {toast}
              </div>
            )}
          </Sheet>
        )}
      </main>
    </Context.Provider>
  )
}
