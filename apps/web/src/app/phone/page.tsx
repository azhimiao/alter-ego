'use client'
import { useEffect, useState, type FormEvent } from 'react'
import { ArrowRight, Cable, LoaderCircle } from 'lucide-react'
import { Mark } from '@/components/hud/Common'
import { request, message } from '@/lib/api'
import './pairing.css'

export default function Pairing() {
  const [code, edit] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, fail] = useState('')
  useEffect(() => {
    // Activity recreation while the demo is still open.
    const ctrl = new AbortController()
    if (location.host === '127.0.0.1:18739')
      request('demo/state', undefined, ctrl.signal)
        .then(() => location.replace('/'))
        .catch(() => {})
    return () => ctrl.abort()
  }, [])
  async function pair(e: FormEvent) {
    e.preventDefault()
    if (!/^\d{8}$/.test(code) || busy) return
    setBusy(true)
    fail('')
    try {
      await request('phone/pair', { code })
      try {
        localStorage.setItem('ae-last-profile', 'demo')
      } catch {}
      location.replace('/')
    } catch (err) {
      fail(message(err))
      setBusy(false)
    }
  }
  return (
    <main className="pair-entry">
      <form onSubmit={pair} autoComplete="off">
        <Mark />
        <div className="pair-mark">
          <Cable size={42} strokeWidth={1.45} />
        </div>
        <h1>连接电脑上的分身</h1>
        <p>
          用 USB 连接你的电脑，运行<span>「连接安卓手机.cmd」</span>，输入电脑上显示的 8 位配对码。
        </p>
        <input
          aria-label="配对码"
          placeholder="00000000"
          value={code}
          inputMode="numeric"
          maxLength={8}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            edit(e.currentTarget.value.replace(/\D/g, '').slice(0, 8))
            fail('')
          }}
        />
        {err && <p role="alert">{err}</p>}
        <button disabled={busy || code.length !== 8}>
          连接演示档案{busy ? <LoaderCircle className="spin" /> : <ArrowRight size={20} />}
        </button>
        <small>仅供临时演示。请使用合成资料，结束电脑端连接后会清除本次演示档案。</small>
      </form>
    </main>
  )
}
