'use client'

import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { LoaderCircle, Mic, MicOff, Square } from 'lucide-react'
import { canRecordVoice, MAX_RECORDING_SECONDS, VoiceRecording } from '../../lib/wav'
import styles from './VoiceInput.module.css'

type Props = {
  onTranscript: (text: string) => void
  onError: (message: string) => void
  disabled: boolean
  available: boolean
  transcribe: (wav: Blob) => Promise<string>
}

const titles = {
  ready: '语音输入',
  requesting: '正在打开麦克风',
  recording: '正在录音',
  transcribing: '正在本机识别',
}
type Phase = keyof typeof titles
type Session = { recording: VoiceRecording; stopping: boolean }

function microphoneError(error: unknown) {
  if (error instanceof DOMException) {
    switch (error.name) {
      case 'NotAllowedError':
      case 'SecurityError':
        return '未获麦克风权限。可在浏览器的网站设置中允许麦克风，或直接打字。'
      case 'NotFoundError':
        return '未找到麦克风。请连接设备后再试，或直接打字。'
      case 'NotReadableError':
        return '麦克风可能正被占用。请关闭其他录音应用后重试，或直接打字。'
    }
  }
  return '无法打开麦克风。请检查设备与浏览器权限，或直接打字。'
}

export default function VoiceInput({ onTranscript, onError, disabled, available, transcribe }: Props) {
  const [phase, setPhase] = useState<Phase | null>(null)
  const [seconds, setSeconds] = useState(0)
  const active = useRef<Session | null>(null)
  const button = useRef<HTMLButtonElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const noteId = useId()
  const open = phase !== null

  const discard = useCallback(() => {
    active.current?.recording.dispose()
    active.current = null
  }, [])

  const close = useCallback(() => {
    discard()
    dialog.current?.close()
    setPhase(null)
  }, [discard])

  useLayoutEffect(() => {
    if (disabled || !available) close()
  }, [disabled, available, close])

  useLayoutEffect(() => {
    const panel = dialog.current
    const trigger = button.current
    if (!open || !panel || !trigger) return
    const position = () => {
      const rect = trigger.getBoundingClientRect()
      const x = rect.left + rect.width / 2 - panel.offsetWidth / 2
      const above = rect.top - panel.offsetHeight - 10
      const y = above >= 12 ? above : rect.bottom + 10
      panel.style.left = Math.max(12, Math.min(x, window.innerWidth - panel.offsetWidth - 12)) + 'px'
      panel.style.top = Math.max(12, Math.min(y, window.innerHeight - panel.offsetHeight - 12)) + 'px'
    }
    const hide = () => {
      if (document.hidden) close()
    }
    panel.showModal()
    position()
    const observer = new ResizeObserver(position)
    observer.observe(panel)
    window.addEventListener('resize', position)
    window.addEventListener('scroll', position, true)
    window.addEventListener('pagehide', close)
    document.addEventListener('visibilitychange', hide)
    return () => {
      discard()
      panel.close()
      observer.disconnect()
      window.removeEventListener('resize', position)
      window.removeEventListener('scroll', position, true)
      window.removeEventListener('pagehide', close)
      document.removeEventListener('visibilitychange', hide)
    }
  }, [open, close, discard])

  useEffect(() => {
    if (phase !== 'recording') return
    const start = performance.now()
    const timer = window.setInterval(() => {
      setSeconds(Math.min(MAX_RECORDING_SECONDS, Math.floor((performance.now() - start) / 1000)))
    }, 250)
    return () => window.clearInterval(timer)
  }, [phase])

  function show() {
    if (!available) return onError('本机语音识别暂不可用，请直接打字。')
    if (!canRecordVoice() || !window.HTMLDialogElement?.prototype.showModal || !window.ResizeObserver) {
      return onError('此页面无法录音。可用新版浏览器打开本机应用，或直接打字。')
    }
    setPhase('ready')
  }

  async function stop(session: Session) {
    if (session !== active.current || session.stopping) return
    session.stopping = true
    setPhase('transcribing')
    try {
      const wav = await session.recording.finish()
      if (session !== active.current) return
      const text = wav ? (await transcribe(wav)).trim() : ''
      // Cancelling a pending local request must never change a later draft.
      if (session !== active.current) return
      close()
      if (text) onTranscript(text)
      else onError('没听清这段话。请再录一次，或直接打字。')
    } catch {
      if (session !== active.current) return
      close()
      onError('本机识别未完成。请再试一次，或直接打字。')
    }
  }

  async function start() {
    if (active.current || disabled || !available) return
    const session: Session = { recording: new VoiceRecording(), stopping: false }
    active.current = session
    setPhase('requesting')
    try {
      await session.recording.start(
        () => {
          void stop(session)
        },
        () => {
          if (session !== active.current || session.stopping) return
          close()
          onError('录音已中断。请检查麦克风后重试，或直接打字。')
        },
      )
      if (session !== active.current || session.stopping) return
      setSeconds(0)
      setPhase('recording')
    } catch (error) {
      if (session !== active.current) return
      close()
      onError(microphoneError(error))
    }
  }

  const recording = phase === 'recording'
  const pending = phase === 'requesting' || phase === 'transcribing'
  const label = available ? '语音输入' : '本机语音识别暂不可用'
  return (
    <>
      <button
        ref={button}
        className={styles.trigger}
        type="button"
        disabled={disabled}
        aria-label={label}
        title={label}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={show}
      >
        {available ? <Mic size={19} aria-hidden /> : <MicOff size={19} aria-hidden />}
      </button>
      {phase &&
        createPortal(
          <dialog
            ref={dialog}
            className={styles.panel}
            aria-labelledby={titleId}
            aria-describedby={noteId}
            onCancel={(event) => {
              event.preventDefault()
              close()
            }}
            onClose={(event) => {
              if (event.currentTarget === dialog.current && !event.currentTarget.open) close()
            }}
            onKeyDown={(event) => event.stopPropagation()}
            onClick={(event) => {
              event.stopPropagation()
              if (event.target === event.currentTarget) close()
            }}
          >
            <div className={styles.content}>
              <div className={styles.header}>
                {pending ? (
                  <LoaderCircle className={styles.spin} size={17} aria-hidden />
                ) : recording ? (
                  <span className={styles.dot} />
                ) : (
                  <Mic size={17} aria-hidden />
                )}
                <strong id={titleId} role="status">
                  {titles[phase]}
                </strong>
                {recording && (
                  <span className={styles.time} role="timer">
                    {seconds} / {MAX_RECORDING_SECONDS} 秒
                  </span>
                )}
              </div>
              <p id={noteId}>
                {phase === 'ready' &&
                  `每次录 1 至 ${MAX_RECORDING_SECONDS} 秒。仅在本机识别，不保存录音。先核对识别的部位、数值和单位，再确认发送。`}
                {phase === 'requesting' && '请在浏览器中允许使用麦克风。'}
                {recording && `说完后停止，满 ${MAX_RECORDING_SECONDS} 秒会自动停止并识别。`}
                {phase === 'transcribing' && '麦克风已关闭。取消后将丢弃识别结果。'}
              </p>
              <div className={styles.actions}>
                <button type="button" className={styles.cancel} onClick={close}>
                  取消
                </button>
                {!pending && (
                  <button
                    type="button"
                    className={styles.primary}
                    onClick={() => {
                      if (recording && active.current) void stop(active.current)
                      else if (phase === 'ready') void start()
                    }}
                  >
                    {recording && <Square size={12} fill="currentColor" aria-hidden />}
                    {recording ? '停止并识别' : '开始录音'}
                  </button>
                )}
              </div>
            </div>
          </dialog>,
          document.body,
        )}
    </>
  )
}
