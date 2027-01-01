'use client'
import { useEffect, useRef } from 'react'
import { AudioLines, Layers, LayoutGrid, ChevronDown, ChevronRight, ChevronUp, RotateCcw } from 'lucide-react'
import { Mark } from '../hud/Common'
import { useDesk, type Desk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import { titleOf } from '@/lib/atlas'

export function isCompanionDevice() {
  return typeof window !== 'undefined' && location.host === '127.0.0.1:18739'
}

export function useViewport() {
  useEffect(() => {
    const vv = window.visualViewport
    const root = document.documentElement
    let frame = 0
    function update() {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        if (vv && vv.scale > 1.01) return
        root.style.setProperty('--ae-vh', Math.round(vv?.height || window.innerHeight) + 'px')
        root.style.setProperty('--ae-top', Math.round(vv?.offsetTop || 0) + 'px')
        const el = document.activeElement
        if (
          vv &&
          el instanceof HTMLElement &&
          el.matches('dialog.detailSheet input,dialog.detailSheet textarea,aside.catalog input')
        ) {
          const box = el.getBoundingClientRect(),
            body = el.closest('.sheetBody')?.getBoundingClientRect()
          if (
            box.top < Math.max(vv.offsetTop, body?.top || 0) ||
            box.bottom > Math.min(vv.offsetTop + vv.height, body?.bottom ?? Infinity)
          )
            el.scrollIntoView({ block: 'center', behavior: 'instant' })
        }
      })
    }
    update()
    window.addEventListener('resize', update)
    vv?.addEventListener('resize', update)
    vv?.addEventListener('scroll', update)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('resize', update)
      vv?.removeEventListener('resize', update)
      vv?.removeEventListener('scroll', update)
    }
  }, [])
}

// One URL-neutral sentinel for local navigation. It never contains the
// conversation, pairing code, selected body part or profile name.
export function useMobileBack(ctx: Desk) {
  const pick = useExplorer((s) => s.view.picking)
  const latest = useRef(ctx)
  latest.current = ctx
  const handling = useRef(false)
  const active = ctx.mini && (!!ctx.route || ctx.modeDetail || pick)
  useEffect(() => {
    function sync() {
      if (active && !history.state?.aeLayer && !handling.current)
        history.pushState({ aeLayer: true }, '', location.href)
      if (!active && history.state?.aeLayer && !handling.current) {
        handling.current = true
        history.back()
      }
    }
    function pop() {
      if (handling.current) {
        handling.current = false
        sync()
        return
      }
      if (!active) return
      const d = latest.current
      const scene = useExplorer.getState()
      if (d.pending || !window.dispatchEvent(new CustomEvent('ae-back', { cancelable: true }))) {
        sync()
        return
      }
      if (d.route) d.back()
      else if (scene.view.picking) {
        if (scene.view.split) scene.home(true)
        scene.set({ picking: false })
      } else d.showDetail(false)
      if (d.hasParent || (d.route && (d.modeDetail || scene.view.picking))) sync()
    }
    window.addEventListener('popstate', pop)
    sync()
    return () => window.removeEventListener('popstate', pop)
  }, [active, ctx.route, ctx.modeDetail, pick])
}

export default function PhoneNav() {
  const { profile, open, mode, setMode, modeDetail, showDetail, session, ghost, route } = useDesk()
  const { view, home, set } = useExplorer()
  const label =
    mode === 'home' || view.inspect
      ? view.focus
        ? titleOf(view.focus)
        : session
          ? '当前观察'
          : '我的分身'
      : ({ chain: '身心回路', time: '时间支线', clinical: '医患共看' } as const)[mode]
  const changed =
    view.zoomed ||
    view.portrait ||
    view.layer !== 'surface' ||
    mode !== 'home' ||
    view.zoom !== 1 ||
    Math.abs(view.turn) > 0.05 ||
    Math.abs(view.pose) > 0.05
  function reset() {
    if (mode !== 'home') {
      setMode('home')
      return
    }
    home(true)
    set({ markers: session?.directorCommand.highlightRegionIds || [] })
    showDetail(false)
  }
  return (
    <>
      <header className="phone-top">
        <button className="phone-brand" aria-label="返回分身大厅" onClick={reset}>
          <Mark />
        </button>
        <button className="phone-account" onClick={() => open('account')}>
          <i className={profile} />
          {isCompanionDevice() ? '临时演示' : profile === 'demo' ? '演示档案' : '个人档案'}
          <ChevronDown size={14} />
        </button>
      </header>
      {!view.picking && !modeDetail && route?.type !== 'shape' && (
        <>
          <div className="phone-status">
            {changed && (
              <button className="phone-reset" onClick={reset} aria-label="回到全身">
                <RotateCcw size={17} />
              </button>
            )}
            <button
              className="mobileReveal"
              onClick={() => showDetail(true)}
              aria-label={view.focus && view.inspect ? label + ' · 结构详情' : label}
            >
              <span>{label}</span>
              {view.inspect ? <ChevronUp size={15} /> : <ChevronRight size={15} />}
            </button>
          </div>
          <nav className="phone-dock" aria-label="主界面">
            <button onClick={() => open('explore')}>
              <Layers />
              <span>{ghost ? '对照' : '探索'}</span>
            </button>
            <button className="phone-talk" onClick={() => open('companion')}>
              <AudioLines />
              <span>身心助手</span>
            </button>
            <button onClick={() => open('more')}>
              <LayoutGrid />
              <span>更多</span>
            </button>
          </nav>
        </>
      )}
    </>
  )
}
