'use client'
import { useEffect, useState } from 'react'
import { request } from '@/lib/api'
import type { DoctorBrief } from '@/lib/types'
import { Mark, Loading } from '@/components/hud/Common'
import { ReadOnlyScene } from '@/components/scene/StageView'
import DoctorView from '@/components/clinical/DoctorView'
import { LockKeyhole } from 'lucide-react'

type Snapshot = { brief: DoctorBrief; expiresAt: string }
export default function SharedView() {
  const [doc, update] = useState<Snapshot | null>(null)
  const [status, setStatus] = useState<'loading' | 'ok' | 'locked' | 'offline'>('loading')
  useEffect(() => {
    let active = true,
      busy = false,
      expiration: number | undefined,
      generation = 0
    const current = () => new URLSearchParams(location.hash.slice(1)).get('share')
    function hide() {
      setStatus('locked')
      update(null)
    }
    async function check() {
      const call = generation,
        token = current()
      if (!token) return hide()
      if (busy) return
      busy = true
      try {
        const view = await request<Snapshot>('shared', { ticket: token })
        if (!active || call !== generation || token !== current()) return
        const wait = Date.parse(view.expiresAt) - Date.now()
        if (wait <= 0) return hide()
        clearTimeout(expiration)
        expiration = window.setTimeout(hide, wait)
        update((old) => (old?.expiresAt === view.expiresAt ? old : view))
        setStatus('ok')
      } catch (e) {
        if (active && call === generation) {
          update(null)
          setStatus((e as { status?: number }).status === 0 ? 'offline' : 'locked')
        }
      } finally {
        if (call === generation) busy = false
      }
    }
    function change() {
      generation += 1
      busy = false
      clearTimeout(expiration)
      update(null)
      setStatus('loading')
      void check()
    }
    void check()
    const t = setInterval(check, 5000)
    window.addEventListener('focus', check)
    window.addEventListener('hashchange', change)
    return () => {
      active = false
      clearTimeout(expiration)
      clearInterval(t)
      window.removeEventListener('focus', check)
      window.removeEventListener('hashchange', change)
    }
  }, [])
  if (!doc)
    return (
      <div className="entrance">
        <Mark />
        {status === 'loading' ? (
          <Loading>正在核对只读授权</Loading>
        ) : (
          <div className="entryCard glass">
            <LockKeyhole size={22} />
            <h1>{status === 'offline' ? '本机服务已断开' : '只读授权不可用'}</h1>
            <p>
              {status === 'offline'
                ? '启动器重新运行后，仍在有效期内的摘要会自动恢复。'
                : '链接已过期、被撤销或不完整。请联系档案持有人。'}
            </p>
          </div>
        )}
      </div>
    )
  return (
    <main className="sharedPage">
      <DoctorView
        brief={doc.brief}
        scene={<ReadOnlyScene brief={doc.brief} />}
        expiresAt={doc.expiresAt}
        preview={false}
      />
    </main>
  )
}
