'use client'
import { useState, useRef } from 'react'
import {
  ArrowUp,
  Check,
  Scan,
  ScanFace,
  Slice,
  ChevronRight,
  RotateCcw,
  Search,
  UserRound,
  Layers,
  NotepadText,
  Orbit,
  FolderOpen,
  ShieldPlus,
  GitFork,
  BookOpen,
  Settings2,
  BookmarkPlus,
  VolumeX,
  Volume2,
  History,
  Plus,
  Minus,
  LoaderCircle,
  FlaskConical,
  HelpCircle,
  type LucideIcon,
} from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import { layers, type Layer, type AnatomyView } from '@/lib/atlas'
import { soundSetting, soundEnabled, play } from '@/lib/sound'
import VoiceInput from '../hud/VoiceInput'
import { request } from '@/lib/api'
import { isCompanionDevice } from './PhoneNav'

function Row({
  icon: Icon,
  title,
  go,
  sub,
  label,
  checked,
  disabled = false,
}: {
  icon: LucideIcon
  title: string
  sub?: string
  label?: string
  go: () => void
  checked?: boolean
  disabled?: boolean
}) {
  return (
    <button
      className="pm-row"
      onClick={go}
      disabled={disabled}
      aria-label={label || title}
      aria-pressed={checked}
    >
      <Icon />
      <span>
        {title}
        {sub && <small>{sub}</small>}
      </span>
      {checked === undefined ? <ChevronRight /> : checked ? <Check /> : null}
    </button>
  )
}

function Explore() {
  const { close, open, ghost, selectGhost, showDetail, mode, setMode } = useDesk()
  const { view, set, layer, orient, scale, home } = useExplorer()
  function finish() {
    showDetail(false)
    close()
  }
  function show(tab: AnatomyView['catalogTab']) {
    if (mode === 'time') setMode('home')
    set({ picking: true, catalogTab: tab, portrait: false, inspect: false })
    finish()
  }
  const togglePortrait = () => {
    if (mode !== 'home') setMode('home')
    if (view.layer !== 'surface' || view.zoomed) home(true)
    set({
      portrait: !view.portrait,
      direction: 'front',
      pose: 0,
      turn: view.portrait ? 0 : -0.12,
      panX: 0,
      panY: 0,
      zoom: 1,
      seq: view.seq + 1,
    })
    finish()
  }
  return (
    <div className="pm">
      {ghost ? (
        <Row
          icon={History}
          title="结束历史对照"
          go={() => {
            selectGhost(null)
            finish()
          }}
        />
      ) : (
        <>
          <div className="pm-layers" aria-label="透视图层">
            {(Object.keys(layers) as Layer[]).map((k) => (
              <button
                key={k}
                aria-pressed={view.layer === k}
                onClick={() => {
                  if (view.zoomed || view.isolate) {
                    home(true)
                  }
                  layer(k)
                  finish()
                }}
              >
                <img draggable={false} alt="" src={'/space/layer-' + k + '.webp'} />
                {layers[k]}
              </button>
            ))}
          </div>
          <Row title="结构目录" label="打开解剖目录" icon={Search} go={() => show('parts')} />
          <Row title="剖切工具" icon={Slice} go={() => show('cut')} />
          <Row title="系统显隐" icon={Layers} go={() => show('display')} />
          <Row title="照片建模" label="照片建模与分身外观" icon={ScanFace} go={() => open('shape')} />
          <div className="pm-segment" aria-label="分身动作">
            {(['rest', 'open', 'reach'] as const).map((pose, i) => (
              <button
                key={pose}
                aria-pressed={view.layer === 'surface' && (view.gesture || 'rest') === pose}
                onClick={() => {
                  if (mode !== 'home') setMode('home')
                  if (view.layer !== 'surface' || view.zoomed || view.systems.length) home(true)
                  set({ gesture: pose })
                  finish()
                }}
              >
                {['自然', '展臂', '抬手'][i]}
              </button>
            ))}
          </div>
        </>
      )}
      <div className="pm-lens">
        {!ghost && (
          <button className="pm-shot" onClick={togglePortrait}>
            <UserRound />
            {view.portrait ? '全身视角' : '上身特写'}
          </button>
        )}
        <button
          aria-label="缩小"
          onClick={() => {
            scale(0.8)
            finish()
          }}
        >
          <Minus />
        </button>
        <button
          aria-label="复位视角"
          onClick={() => {
            home()
            set({ markers: view.markers })
            finish()
          }}
        >
          <Scan />
        </button>
        <button
          aria-label="放大"
          onClick={() => {
            scale(1.23)
            finish()
          }}
        >
          <Plus />
        </button>
        <button
          aria-label="旋转到背面或正面"
          onClick={() => {
            orient(view.direction === 'back' ? 'front' : 'back')
            finish()
          }}
        >
          <RotateCcw />
        </button>
      </div>
      <p>拖动旋转，双指缩放。点选身体查看对应部位。</p>
    </div>
  )
}

function Account() {
  const { open, profile, switchProfile, close, pending } = useDesk()
  const [sound, enable] = useState(soundEnabled)
  const usb = isCompanionDevice()
  return (
    <div className="pm">
      {usb ? (
        <p>安卓临时演示只用合成资料。关闭电脑端连接程序后，本次档案会清除。请勿在演示中输入个人健康信息。</p>
      ) : (
        (['demo', 'personal'] as const).map((p) => (
          <Row
            title={p === 'demo' ? '演示档案' : '个人档案'}
            key={p}
            icon={p === 'demo' ? FlaskConical : UserRound}
            sub={p === 'demo' ? '独立的合成记录，可重置' : '资料保存在这台电脑'}
            disabled={pending}
            checked={profile === p}
            go={() => {
              close()
              switchProfile(p)
            }}
          />
        ))
      )}
      <Row
        icon={sound ? Volume2 : VolumeX}
        title={sound ? '关闭音效' : '打开音效'}
        go={() => {
          enable(!sound)
          soundSetting(!sound)
          if (!sound) play('tap')
        }}
      />
      <Row icon={Settings2} title="设置" go={() => open('settings')} />
      <Row icon={HelpCircle} title="操作指南" go={() => open('guide')} />
    </div>
  )
}

function Quick() {
  const [line, edit] = useState(''),
    [error, fail] = useState(''),
    [busy, wait] = useState(false)
  const field = useRef<HTMLTextAreaElement>(null)
  const { profile, data, submit, pending } = useDesk()
  async function save() {
    if (!line.trim() || busy || pending) return
    wait(true)
    fail('')
    try {
      if (!(await submit(line.trim()))) fail('未能提交，文字仍保留在这里。')
    } finally {
      wait(false)
    }
  }
  return (
    <div className="pm pm-quick">
      <textarea
        data-initial
        ref={field}
        aria-label="记录感受或查看身体部位"
        placeholder="写下感受，或输入想看的身体部位…"
        value={line}
        rows={4}
        maxLength={800}
        onChange={(e) => edit(e.target.value)}
      />
      <p>自述会直接写入{profile === 'demo' ? '演示' : '个人'}档案。只想聊聊时，请用身心助手。</p>
      {error && <p role="alert">{error}</p>}
      <div className="pm-actions">
        <VoiceInput
          disabled={pending || busy}
          available={data.settings.speech.available}
          onError={fail}
          onTranscript={(s) => {
            edit((old) => (old + s).slice(0, 800))
            field.current?.focus()
          }}
          transcribe={async (wav) => (await request<{ transcript: string }>('voice', wav)).transcript}
        />
        <button className="primary" disabled={!line.trim() || busy || pending} onClick={save}>
          {busy ? <LoaderCircle className="spin" /> : <ArrowUp />}发送记录
        </button>
      </div>
    </div>
  )
}

export default function PhoneMenus() {
  const { open, route, close, setMode } = useDesk()
  if (route?.type === 'explore') return <Explore />
  if (route?.type === 'account') return <Account />
  if (route?.type === 'quick') return <Quick />
  return (
    <div className="pm pm-more">
      <Row
        icon={Orbit}
        title="身心回路"
        go={() => {
          close()
          setMode('chain')
        }}
      />
      <Row
        icon={GitFork}
        title="时间支线"
        go={() => {
          close()
          setMode('time')
        }}
      />
      <Row
        icon={ShieldPlus}
        title="医患共看"
        go={() => {
          close()
          setMode('clinical')
        }}
      />
      <div className="pm-rule" />
      <Row icon={NotepadText} title="记录感受" go={() => open('quick')} />
      <Row icon={History} title="历史日记" go={() => open('log')} />
      <Row icon={BookmarkPlus} title="封存此刻" go={() => open('seal')} />
      <div className="pm-rule" />
      <Row icon={FolderOpen} title="我的资料" go={() => open('storage')} />
      <Row icon={BookOpen} title="研究室" go={() => open('study')} />
      <Row icon={Settings2} title="设置" go={() => open('settings')} />
    </div>
  )
}
