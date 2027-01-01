'use client'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { useEffect, useRef } from 'react'
import { ChevronLeft, X, ArrowUpRight, Loader2 } from 'lucide-react'
import { useDesk, routes } from '@/lib/desk'
import { percent } from '@/lib/types'
import type { EvidenceGrade } from '@shared/src/twin-state'

export function Mark({ small = false }: { small?: boolean }) {
  return (
    <div className={'brand' + (small ? ' compact' : '')}>
      <svg viewBox="0 0 50 50" fill="none" width="40" height="40" aria-hidden="true">
        <ellipse
          cx="25"
          cy="25"
          rx="11.5"
          ry="22.3"
          transform="rotate(33 25 25)"
          stroke="#1488c5"
          strokeWidth="2.9"
        />
        <ellipse
          cx="25"
          cy="25"
          rx="11.5"
          ry="22.3"
          transform="rotate(-33 25 25)"
          stroke="#204569"
          strokeWidth="2.9"
        />
        <path d="M14.1 41 Q11.3 33.5 20 20.3" stroke="#3da9e3" strokeWidth="2.9" strokeLinecap="round" />
        <circle cx="25" cy="25" r="3.15" fill="#169fd6" />
      </svg>
      <span>ALTER EGO</span>
    </div>
  )
}
export function Tool({
  label,
  className = '',
  children,
  ...attrs
}: { label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" aria-label={label} title={label} className={'tool ' + className} {...attrs}>
      {children}
    </button>
  )
}
export function Evidence({ grade, value, label }: { grade: EvidenceGrade; value?: number; label?: string }) {
  const labels: Record<EvidenceGrade, string> = {
    measured: '实测信号',
    inferred: '推演假设',
    general_mechanism: '通用机制',
    self_report: '本人自述',
    record: '记录',
  }
  return (
    <span className={'evidence ' + grade}>
      <i />
      {label || labels[grade]}
      {grade === 'inferred' && value !== undefined ? ' · ' + percent(value) : ''}
    </span>
  )
}
export function Reference({ id, label = '查阅研究' }: { id?: string; label?: string }) {
  const { open } = useDesk()
  return (
    <button className="link" onClick={() => open('library', id)}>
      {label}
      <ArrowUpRight size={14} />
    </button>
  )
}
export function Loading({ children = '正在读取本机档案' }: { children?: ReactNode }) {
  return (
    <div role="status" className="busyState">
      <Loader2 className="spin" size={20} />
      {children}
    </div>
  )
}

export function Sheet({ children }: { children: ReactNode }) {
  const { route, hasParent, close, back, pending } = useDesk()
  const dialog = useRef<HTMLDialogElement>(null)
  const content = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    return () => el.close()
  }, [])
  useEffect(() => {
    if (content.current) content.current.scrollTop = 0
    const id = requestAnimationFrame(() => {
      const input = dialog.current?.querySelector<HTMLElement>('[data-initial]')
      if (input) input.focus()
      else dialog.current?.focus()
    })
    return () => cancelAnimationFrame(id)
  }, [route])
  if (!route) return null
  const width =
    (
      {
        companion: 650,
        library: 982,
        protocol: 916,
        series: 930,
        photos: 896,
        brief: 1190,
        visit: 715,
        upload: 810,
        log: 732,
        study: 745,
        archive: 710,
        reports: 775,
        shape: 475,
        alert: 540,
        dispute: 516,
        past: 655,
        storage: 650,
        settings: 568,
        share: 660,
        legal: 700,
        guide: 685,
      } as Record<string, number>
    )[route.type] || 605
  return (
    <dialog
      ref={dialog}
      aria-labelledby="sheet-title"
      className={
        'sheet sheet-' +
        route.type +
        (['explore', 'more', 'quick', 'account', 'companion'].includes(route.type) ? '' : ' detailSheet')
      }
      style={{ width }}
      tabIndex={-1}
      onCancel={(e) => {
        e.preventDefault()
        if (!pending && window.dispatchEvent(new CustomEvent('ae-back', { cancelable: true }))) back()
      }}
      onClick={(e) => {
        if (e.target === dialog.current && !pending) {
          const b = dialog.current.getBoundingClientRect()
          if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) back()
        }
      }}
    >
      <div className="sheetTitle">
        {hasParent && (
          <Tool label="返回上一页" disabled={pending} onClick={back}>
            <ChevronLeft size={20} />
          </Tool>
        )}
        <h2 id="sheet-title">{routes[route.type]}</h2>
        <Tool label="关闭窗口" disabled={pending} onClick={close}>
          <X size={20} />
        </Tool>
      </div>
      <div className="sheetBody" ref={content}>
        {children}
      </div>
    </dialog>
  )
}
