'use client'
import { useEffect, useRef, useState } from 'react'
import { useDesk } from '@/lib/desk'
import { Mark, Tool } from './Common'
import { useExplorer } from '@/lib/explorer'
import type { Mode } from '@/lib/types'
import { play, soundSetting, soundEnabled } from '@/lib/sound'
import {
  BookOpen,
  Check,
  ChevronDown,
  FlaskConical,
  FolderOpen,
  GitFork,
  Maximize,
  Minimize,
  ScanFace,
  Settings2,
  ShieldPlus,
  UserRound,
  Volume2,
  VolumeX,
  Orbit,
} from 'lucide-react'
const tabs = [
  ['home', '分身大厅', ScanFace],
  ['chain', '身心回路', Orbit],
  ['time', '时间支线', GitFork],
  ['clinical', '医患共看', ShieldPlus],
] as const
export default function Header() {
  const { profile, data, mode, setMode, open, switchProfile, pending, announce, showDetail } = useDesk()
  const [list, toggle] = useState(false)
  const [sound, muted] = useState(true)
  const [maximized, max] = useState(false)
  const el = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const value = soundEnabled()
    soundSetting(value)
    muted(value)
    const changed = () => max(!!document.fullscreenElement)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [])
  useEffect(() => {
    if (!list) return
    const outside = (e: PointerEvent) => {
      if (!el.current?.contains(e.target as Node)) toggle(false)
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') toggle(false)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', key)
    }
  }, [list])
  async function expand() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
    } catch {
      announce('当前浏览器无法切换全屏。')
    }
  }
  function go(t: Mode) {
    if (t === 'home' && mode === 'home') {
      useExplorer.getState().home(true)
      showDetail(false)
    } else setMode(t)
  }
  return (
    <header className="topRail">
      <div className="headerIdentity">
        <button className="brandLink" onClick={() => go('home')} aria-label="返回分身大厅">
          <Mark />
        </button>
        <div ref={el} className="profileMenu">
          <button
            disabled={pending}
            aria-expanded={list}
            className="profileSwitch"
            onClick={() => toggle(!list)}
          >
            <i className={data.demo ? 'demoLamp' : 'personLamp'} />
            {data.demo ? '演示档案' : '个人档案'}
            <ChevronDown size={13} />
          </button>
          {list && (
            <div className="pop profileList">
              <p>选择本机档案</p>
              {(window.location.host === '127.0.0.1:18739'
                ? (['demo'] as const)
                : (['demo', 'personal'] as const)
              ).map((p) => (
                <button
                  key={p}
                  onClick={() => {
                    toggle(false)
                    if (profile !== p) switchProfile(p)
                  }}
                >
                  {p === 'demo' ? <FlaskConical size={17} /> : <UserRound size={17} />}
                  <span>
                    {p === 'demo' ? '演示档案' : '个人档案'}
                    <small>{p === 'demo' ? '模拟数据，可重置' : '保存自己的记录'}</small>
                  </span>
                  {p === profile && <Check size={16} />}
                </button>
              ))}
              <button
                onClick={() => {
                  toggle(false)
                  open('settings')
                }}
              >
                <Settings2 size={17} />
                本机与档案
              </button>
            </div>
          )}
        </div>
      </div>
      <nav className="modes" aria-label="主界面">
        {tabs.map(([key, title, Icon]) => (
          <button
            key={key}
            onClick={() => go(key)}
            aria-current={mode === key ? 'page' : undefined}
            type="button"
          >
            <Icon size={18} />
            <span>{title}</span>
          </button>
        ))}
      </nav>
      <div className="mainTools">
        <button className="dataButton" onClick={() => open('storage')} aria-label="我的资料">
          <FolderOpen size={18} />
          <span>资料</span>
        </button>
        <button className="dataButton" onClick={() => open('study')} aria-label="研究室">
          <BookOpen size={18} />
          <span>研究室</span>
        </button>
        <span className="lineSep" />
        <Tool
          label={sound ? '关闭音效' : '打开音效'}
          className="soundControl"
          aria-pressed={sound}
          onClick={() => {
            soundSetting(!sound)
            muted(!sound)
            if (!sound) play('tap')
          }}
        >
          {sound ? <Volume2 /> : <VolumeX />}
        </Tool>
        <Tool label={maximized ? '退出全屏' : '全屏'} className="expandControl" onClick={expand}>
          {maximized ? <Minimize /> : <Maximize />}
        </Tool>
        <Tool label="设置" onClick={() => open('settings')}>
          <Settings2 />
        </Tool>
      </div>
    </header>
  )
}
