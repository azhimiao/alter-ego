'use client'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  AudioLines,
  BookOpenCheck,
  Check,
  ChevronLeft,
  ChevronRight,
  Focus,
  LoaderCircle,
  NotebookPen,
  SlidersHorizontal,
} from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import { message, request } from '@/lib/api'
import type { Notice, Session } from '@/lib/types'
import { titleOf } from '@/lib/atlas'
import VoiceInput from '../hud/VoiceInput'
import { isCompanionDevice } from '../mobile/PhoneNav'
import { emptyThread, type Pair, type Reply, type Thread, type Mode } from './types'
import './assistant.css'

const modes = { listen: '先听我说', explore: '一起梳理', steps: '想想办法' }
const cues = { feeling: '心情', body: '身体', context: '情境', need: '需要' }
type View = 'chat' | 'review' | 'settings' | 'clear'

// The thin contours move as a single breathing figure. No microphone data
// is read by this illustration.
function Breath() {
  return (
    <div className="ae-orbit" aria-hidden="true">
      <svg viewBox="0 0 244 186" fill="none">
        <defs>
          <linearGradient id="thread" x1=".2" y1="0" x2=".85" y2=".9">
            <stop stopColor="#559ccb" />
            <stop offset=".54" stopColor="#057ab3" />
            <stop offset="1" stopColor="#43b9c2" />
          </linearGradient>
          <radialGradient id="light" cx=".35" cy=".28" r=".76">
            <stop stopColor="#f6fdff" />
            <stop offset=".49" stopColor="#a1dff5" />
            <stop offset=".84" stopColor="#4fa3cd" />
            <stop offset="1" stopColor="#daeffa" />
          </radialGradient>
        </defs>
        <g transform="translate(122 93)" stroke="url(#thread)">
          {Array.from({ length: 24 }, (_, i) => (
            <ellipse
              key={i}
              rx={36 + i * 0.77}
              ry={77 - i * 0.43}
              transform={'rotate(' + (i * 7.5 + 8) + ')'}
              opacity={0.32 + Math.sin(i * 0.55) * 0.17}
              strokeWidth=".85"
            />
          ))}
          <circle r="28" fill="#f3fbff" stroke="#fff" opacity=".72" />
          <circle r="21" fill="url(#light)" stroke="#fff" />
          <circle cx="58" cy="-38" r="4" stroke="#fff" fill="#48accb" />
        </g>
      </svg>
    </div>
  )
}

function Responses({ pair, locate }: { pair: Pair; locate: (id: string) => void }) {
  const { reply, engine, regionId, metrics, user } = pair
  return (
    <div className="ae-exchange">
      <p className="ae-user">{user}</p>
      <div className="ae-source">
        <AudioLines size={19} />
        {engine === '本机规则' ? engine : 'Qwen3 · 本机辅助选择'}
      </div>
      <p className="ae-reply">{reply}</p>
      {metrics !== undefined && (
        <details className="ae-data">
          <summary>
            {metrics.length ? '本轮参考的身体记录 · ' + metrics.length + ' 项' : '近七天没有可用的身体记录'}
          </summary>
          {metrics.map((m) => (
            <div key={m.label}>
              <span>
                {m.label}{' '}
                <b>
                  {m.value} {m.unit}
                </b>
              </span>
              <small>
                {m.date} · {m.source}
              </small>
            </div>
          ))}
        </details>
      )}
      {regionId && (
        <button className="ae-locate" onClick={() => locate(regionId)}>
          <Focus size={17} />
          在分身上看{titleOf(regionId)}
          <ChevronRight size={15} />
        </button>
      )}
    </div>
  )
}

function Modes({ mode, set }: { mode: Mode; set: (m: Mode) => void }) {
  return (
    <div className="ae-modes" role="group" aria-label="对话方式">
      {(Object.keys(modes) as Mode[]).map((m) => (
        <button key={m} aria-pressed={mode === m} onClick={() => set(m)}>
          {modes[m]}
        </button>
      ))}
    </div>
  )
}

export default function Assistant() {
  const {
    data,
    read,
    update,
    conversation,
    pending,
    alert,
    open,
    close,
    announce,
    setMode,
    selectSession,
    mini,
  } = useDesk()
  const usb = isCompanionDevice()
  const archive = usb ? '临时演示' : data.demo ? '演示档案' : '个人档案'
  const [thread, render] = useState<Thread>(() => conversation.current || emptyThread())
  const { pairs, line, mode, useContext, firstUnsaved } = thread
  const [view, show] = useState<View>('chat')
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  const [note, write] = useState('')
  const [picked, pick] = useState<number[]>([])
  const [edited, manual] = useState(false)
  const [stress, rateStress] = useState('')
  const [mood, rateMood] = useState('')
  const ratings = [
    stress !== '' ? '压力自评' + stress + '分' : '',
    mood !== '' ? '心情自评' + mood + '分' : '',
  ]
    .filter(Boolean)
    .join('，')
  const confirmed = [note.trim(), ratings].filter(Boolean).join('\n')
  const field = useRef<HTMLTextAreaElement>(null)
  const log = useRef<HTMLDivElement>(null)
  const alive = useRef(true)
  const last = pairs.at(-1)
  const reviewable = pairs.slice(firstUnsaved).filter((t) => !t.noRecord && t.notes.length > 0)
  const hasTurn = pairs.slice(firstUnsaved).some((t) => !t.noRecord)
  const saving = pending || busy
  const [outgoing, think] = useState('')
  function commit(patch: Partial<Thread>) {
    conversation.current = { ...thread, ...patch }
    render(conversation.current)
  }
  function page(v: View) {
    fail('')
    show(v)
  }
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])
  useEffect(() => {
    const back = (e: Event) => {
      if (pending) {
        e.preventDefault()
        return
      }
      if (view === 'chat') return
      e.preventDefault()
      page(view === 'clear' ? 'settings' : 'chat')
    }
    window.addEventListener('ae-back', back)
    return () => window.removeEventListener('ae-back', back)
  }, [view, pending])
  useEffect(() => {
    const area = field.current
    if (!area) return
    area.style.height = 'auto'
    area.style.height = Math.min(112, area.scrollHeight) + 'px'
  }, [line, view])
  useEffect(() => {
    const box = log.current
    if (!box || view !== 'chat') return
    const latest = () => {
      box.scrollTop = box.scrollHeight
    }
    latest()
    const observer = new ResizeObserver(latest)
    observer.observe(box)
    return () => observer.disconnect()
  }, [view, last?.id, outgoing])
  async function send(suggestion?: string) {
    const text = (suggestion || line).trim()
    if (!text || saving) return
    const selected = (Object.keys(modes) as Mode[]).find((k) => modes[k] === text)
    const nextMode = selected || mode
    const lastPrivate = pairs.reduce((cut, p, i) => (p.noRecord ? i + 1 : cut), 0)
    const history = pairs
      .slice(lastPrivate)
      .slice(-8)
      .map(({ user, reply }) => ({ user, reply }))
    wait(true)
    think(text)
    fail('')
    try {
      const res = await read<Reply | { notice: Notice }>('companion/turn', {
        text,
        history,
        mode: nextMode,
        useContext,
        sex: data.shape.sex,
      })
      if (!alive.current) return
      if ('notice' in res) {
        commit({ line: '', firstUnsaved: pairs.length })
        alert(res.notice)
        return
      }
      const next = [...pairs, { ...res, user: text, id: (last?.id || 0) + 1 }]
      const offset = Math.max(0, next.length - 40)
      commit({
        line: suggestion ? line : '',
        pairs: next.slice(offset),
        mode: nextMode,
        firstUnsaved:
          res.noRecord || text === '换个话题' ? next.length - offset : Math.max(0, firstUnsaved - offset),
      })
    } catch (e) {
      if (alive.current) fail(message(e))
    } finally {
      if (alive.current) {
        wait(false)
        think('')
      }
    }
  }
  function locate(id: string) {
    close()
    setMode('home')
    useExplorer.getState().locate(id)
  }
  function review() {
    // Keep each original turn intact. This retains negations and qualifiers
    // next to the phrases they qualify, even after a multi-turn discussion.
    let next = ''
    const ids: number[] = []
    for (const item of reviewable.slice().reverse()) {
      const joined = item.user + (next ? '\n' + next : '')
      if (joined.length > 800) break
      next = joined
      ids.push(item.id)
    }
    write(next)
    pick(ids)
    manual(false)
    rateStress('')
    rateMood('')
    page('review')
  }
  function chooseClip(id: number) {
    const ids = picked.includes(id) ? picked.filter((v) => v !== id) : [...picked, id]
    write(
      reviewable
        .filter((t) => ids.includes(t.id))
        .map((t) => t.user)
        .join('\n'),
    )
    pick(ids)
  }
  async function save() {
    if (!note.trim() || confirmed.length > 800 || saving) return
    wait(true)
    fail('')
    try {
      const result = await update<Session | { journalOnly: true } | { notice: Notice }>('companion/note', {
        text: confirmed,
        consent: true,
      })
      if ('notice' in result) {
        alert(result.notice)
        return
      }
      commit({ firstUnsaved: pairs.length })
      close()
      if ('journalOnly' in result) {
        announce('已写入' + archive + '的日记')
        return
      }
      setMode('home')
      selectSession(result)
      const ids = result.directorCommand.highlightRegionIds
      const scene = useExplorer.getState()
      scene.home(true)
      if (ids[0]) scene.locate(ids[0], true, ids)
      if (Object.keys(result.observations.metrics).length > 0) open('confirm')
      else
        announce('已写入' + archive + ' · ' + (ids[0] ? titleOf(ids[0]) + ' · ' : '') + '可在身心回路中对照')
    } catch (e) {
      fail(message(e))
    } finally {
      wait(false)
    }
  }
  const chat = view === 'chat'
  return (
    <div className={'ae-assistant ae-' + view}>
      <div className="ae-head">
        <button
          aria-label={chat ? '返回分身' : '返回上一级'}
          disabled={pending}
          onClick={() => (chat ? close() : page(view === 'clear' ? 'settings' : 'chat'))}
        >
          <ChevronLeft size={24} />
        </button>
        <div>
          <strong>
            {{ chat: '身心助手', review: '整理记录', settings: '对话设置', clear: '清空对话' }[view]}
          </strong>
          <small>
            {chat ? '本机 AI · ' : ''}
            {archive}
          </small>
        </div>
        {chat && (
          <>
            <button disabled={saving || !hasTurn} onClick={review} aria-label="整理记录" className="ae-book">
              <NotebookPen size={18} />
              <span>整理记录</span>
            </button>
            <button aria-label="对话设置" disabled={saving} onClick={() => page('settings')}>
              <SlidersHorizontal size={20} />
            </button>
          </>
        )}
      </div>
      {chat ? (
        <>
          <div className="ae-log" ref={log} role="log" aria-label="临时对话" aria-live="polite">
            {!pairs.length && !busy ? (
              <div className="ae-welcome">
                <Breath />
                <h2>今天，想从哪儿说起？</h2>
                <p>
                  一件放不下的事，或是身体的一点变化。
                  <br />
                  慢慢说，我在听。
                </p>
                <Modes mode={mode} set={(m) => commit({ mode: m })} />
              </div>
            ) : (
              <>
                {pairs.map((t) => (
                  <Responses pair={t} key={t.id} locate={locate} />
                ))}
                {outgoing ? (
                  <div role="status" className="ae-exchange">
                    <p className="ae-user">{outgoing}</p>
                    <div className="ae-source">
                      <LoaderCircle className="spin" size={16} />
                      正在听你说…
                    </div>
                  </div>
                ) : (
                  last && (
                    <div className="ae-intents">
                      {last.suggestions.map((t) => (
                        <button key={t} onClick={() => send(t)}>
                          {t}
                        </button>
                      ))}
                    </div>
                  )
                )}
              </>
            )}
          </div>
          <div className="ae-foot">
            {error && <p role="alert">{error}</p>}
            {useContext && (
              <button className="ae-active" onClick={() => page('settings')} disabled={saving}>
                已允许参考近七天身体记录
                <ChevronRight size={16} />
              </button>
            )}
            <div className="ae-input">
              <VoiceInput
                disabled={saving}
                available={data.settings.speech.available}
                onError={fail}
                onTranscript={(s) => {
                  commit({ line: (line + s).slice(0, 800) })
                  field.current?.focus()
                }}
                transcribe={async (wav) => (await request<{ transcript: string }>('voice', wav)).transcript}
              />
              <textarea
                ref={field}
                rows={1}
                maxLength={800}
                aria-label="告诉身心助手"
                placeholder="说说此刻的感受…"
                value={outgoing ? '' : line}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => commit({ line: e.target.value })}
                readOnly={saving}
                onKeyDown={(e) => {
                  if (
                    e.key === 'Enter' &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing &&
                    (!mini || e.ctrlKey || e.metaKey)
                  ) {
                    e.preventDefault()
                    send()
                  }
                }}
              />
              <button
                className="ae-send"
                aria-label="发送消息"
                onClick={() => send()}
                disabled={!line.trim() || saving}
              >
                {busy ? <LoaderCircle size={20} className="spin" /> : <ArrowUp size={23} />}
              </button>
            </div>
            <p className="ae-hint">
              {usb ? '仅输入合成资料' : '聊天不会自动保存'} · AI 陪伴，不能替代专业咨询
            </p>
          </div>
        </>
      ) : view === 'settings' ? (
        <div className="ae-page">
          <h3>你希望我怎样陪你？</h3>
          <Modes mode={mode} set={(m) => commit({ mode: m })} />
          <div className="ae-row">
            <span>结合身体记录</span>
            <button
              role="switch"
              aria-checked={useContext}
              aria-label="结合身体记录"
              onClick={() => commit({ useContext: !useContext })}
            >
              <i />
            </button>
          </div>
          <p>
            开启后，每轮可以参考{archive}
            近七天内最新的睡眠、心率、心率变异性和步数。读数会标明日期和来源，一起出现的变化不能证明因果关系。
          </p>
          <h3>哪些内容会留下？</h3>
          <p>
            对话暂存在当前页面，最多 40 轮，回复最多参考最近 8
            轮。刷新或切换档案会清空。只有点「整理记录」并确认的文字才写进日记。
          </p>
          <h3>关于身心助手</h3>
          <p>
            本机规则整理你提到的情境、感受和身体位置，Qwen3
            可辅助挑选回应。这里不提供心理诊断、治疗或急救服务。
          </p>
          <button className="ae-clear" onClick={() => page('clear')}>
            清空对话
          </button>
        </div>
      ) : view === 'clear' ? (
        <div className="ae-page">
          <h3>清空本次对话？</h3>
          <p>聊天内容和草稿将从本页移除，身体记录授权也会关闭。已确认的日记会保留。</p>
          <button
            className="ae-confirm"
            onClick={() => {
              commit(emptyThread())
              write('')
              page('chat')
            }}
          >
            确认清空
          </button>
          <button className="ae-cancel" onClick={() => page('settings')}>
            取消
          </button>
        </div>
      ) : (
        <>
          <div className="ae-page">
            <h3>想留下哪些感受？</h3>
            <p>
              {!reviewable.length
                ? '这次没有提取出明确线索。你可以自己写一段想留下的文字。'
                : edited
                  ? '已改用手动编辑。请直接修改日记，保留你认可的部分。'
                  : '点选可移除或加回整段原话。请检查下方文字，删去不想保留的内容。'}
            </p>
            {reviewable.length > 0 && picked.length < reviewable.length && !edited && (
              <p>
                已选 {picked.length} / {reviewable.length} 段，最多 800 字。
              </p>
            )}
            {reviewable.map((t) => {
              const selected = picked.includes(t.id)
              const clipped = t.notes.filter((n, i, a) => a.findIndex((v) => v.quote === n.quote) === i)
              return edited ? null : (
                <button
                  key={t.id}
                  className="ae-select"
                  aria-pressed={selected}
                  disabled={!selected && note.length + t.user.length + (note ? 1 : 0) > 800}
                  onClick={() => chooseClip(t.id)}
                >
                  <i>{selected && <Check size={15} />}</i>
                  <span>
                    {clipped.map((c, i) => (
                      <span key={i}>
                        <small>{cues[c.kind]}</small>
                        {c.quote}
                      </span>
                    ))}
                  </span>
                </button>
              )
            })}
            <label htmlFor="ae-writing">写入{archive}的文字</label>
            <textarea
              id="ae-writing"
              maxLength={800}
              rows={5}
              value={note}
              onChange={(e) => {
                write(e.target.value)
                manual(true)
              }}
              autoComplete="off"
              spellCheck={false}
            />
            <details className="ae-rating">
              <summary>
                补充当时的感受评分 <span>选填</span>
              </summary>
              <p>
                按你自己的感受选 0 至 10
                分。压力越大，压力分越高。心情越积极，心情分越高。已有评分时无需重复填写。
              </p>
              <div>
                {(['压力', '心情'] as const).map((name, i) => (
                  <label key={name}>
                    {name}
                    <select
                      value={i ? mood : stress}
                      onChange={(e) => (i ? rateMood : rateStress)(e.target.value)}
                    >
                      <option value="">不填</option>
                      {Array.from({ length: 11 }, (_, n) => (
                        <option key={n} value={n}>
                          {n} 分
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            </details>
            {ratings && <p className="ae-addendum">日记末尾将加上「{ratings}」</p>}
            {confirmed.length > 800 && (
              <p role="alert">超出 {confirmed.length - 800} 字，请精简原话或移除评分。</p>
            )}
            <p>确认后，自述可用于分身定位和身心回路分析。助手的回复不会写入。自述数值需要另行核对。</p>
          </div>
          <div className="ae-foot">
            {error && <p role="alert">{error}</p>}
            <button
              className="ae-confirm"
              disabled={!note.trim() || confirmed.length > 800 || saving}
              onClick={save}
            >
              {saving ? <LoaderCircle className="spin" /> : <BookOpenCheck size={20} />}确认写入日记
            </button>
            <button disabled={saving} className="ae-cancel" onClick={() => page('chat')}>
              取消
            </button>
          </div>
        </>
      )}
    </div>
  )
}
