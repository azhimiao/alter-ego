'use client'
import { useEffect, useRef, useState } from 'react'
import { useDesk } from '@/lib/desk'
import { AudioLines, ArrowUp, BookmarkPlus, History, Plus, Loader2 } from 'lucide-react'
import VoiceInput from './VoiceInput'
import { request } from '@/lib/api'
import { Tool } from './Common'

export default function Dock() {
  const { data, profile, submit, pending, announce, open, mode } = useDesk()
  const [line, setLine] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const [sending, run] = useState(false)
  async function handleSubmit() {
    if (!line.trim() || pending || sending) return
    run(true)
    try {
      if (await submit(line.trim())) setLine('')
    } finally {
      run(false)
    }
  }
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        e.key === '/' &&
        !(e.target as HTMLElement).matches('input,textarea,select,[contenteditable]') &&
        !document.querySelector('dialog[open]')
      ) {
        e.preventDefault()
        input.current?.focus()
      }
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  }, [])
  function example(s: string) {
    setLine(s)
    input.current?.focus()
  }
  return (
    <footer className="dock">
      <div className="suggestions">
        <button className="openCompanion" onClick={() => open('companion')}>
          <AudioLines size={16} />
          身心助手
        </button>
        {mode !== 'time' && (
          <button onClick={() => example('白天开会很平静，深夜左肩却又发紧了。')}>左肩发紧</button>
        )}
        {mode !== 'time' && (
          <button onClick={() => example('最近一紧张就胃不舒服，吃完饭后更明显。')}>紧张时胃不舒服</button>
        )}
        {mode === 'time' && (
          <button onClick={() => open('log')}>
            <History size={14} />
            历史日记
          </button>
        )}
        <button onClick={() => open('seal')}>
          <BookmarkPlus size={14} />
          封存此刻
        </button>
      </div>
      <form
        className="inputDock"
        onSubmit={(e) => {
          e.preventDefault()
          void handleSubmit()
        }}
      >
        <Tool label="导入资料" onClick={() => open('upload')}>
          <Plus size={20} />
        </Tool>
        <span className="lineSep" />
        <input
          ref={input}
          type="text"
          aria-label="记录感受或查看身体部位"
          placeholder={sending ? '正在本机识别情境与部位…' : '说说今天的身体感受或心情…'}
          value={line}
          maxLength={800}
          disabled={sending}
          onChange={(e) => setLine(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && e.nativeEvent.isComposing) e.preventDefault()
          }}
        />
        <VoiceInput
          key={profile}
          disabled={sending || pending}
          available={data.settings.speech.available}
          onError={announce}
          onTranscript={(s) => {
            setLine((old) => (old + (old ? '，' : '') + s).slice(0, 800))
            input.current?.focus()
            announce('已填入识别文字，请核对部位和数字后发送。')
          }}
          transcribe={async (wav) => (await request<{ transcript: string }>('voice', wav)).transcript}
        />
        <button
          type="submit"
          className="send"
          disabled={pending || sending || !line.trim()}
          aria-label="发送记录"
          title="发送记录"
        >
          {sending ? <Loader2 size={20} className="spin" /> : <ArrowUp size={22} />}
        </button>
      </form>
    </footer>
  )
}
