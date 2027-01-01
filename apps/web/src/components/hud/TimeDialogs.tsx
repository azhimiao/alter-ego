'use client'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, BookmarkPlus, ChevronRight, LockKeyhole, ShieldCheck } from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { type CheckpointDetail, type Notice, type Metric, metrics, dateText } from '@/lib/types'
import { useExplorer } from '@/lib/explorer'
import { titleOf } from '@/lib/atlas'
import { message } from '@/lib/api'
import { play } from '@/lib/sound'
import { Loading } from './Common'

function SealView() {
  const { data, update, close, announce, pending } = useDesk()
  const { view } = useExplorer()
  const [title, change] = useState('')
  const [persona, allow] = useState(false)
  const [err, error] = useState('')
  const id = view.focus || view.markers[0] || ''
  async function submit() {
    if (pending || !title.trim()) return
    try {
      await update('checkpoints', { title, persona, regionId: id })
      close()
      play('seal')
      announce('已封存。可在「时间支线」中与现在对照。')
    } catch (e) {
      error(message(e))
    }
  }
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault()
        void submit()
      }}
    >
      <div className="noteBar amber">
        <BookmarkPlus size={21} />
        <div>
          <b>
            {dateText(data.settings.today)} · {titleOf(id)}
          </b>
          <p>保存分身外观、最近记录、日记与当前版本的就诊资料。之后的修改不会写回这份存档。</p>
        </div>
      </div>
      <label className="controlLabel">
        给这个阶段起个名字
        <input
          className="field"
          data-initial
          maxLength={80}
          value={title}
          onChange={(e) => change(e.target.value)}
          placeholder="例如，搬家后的第一个月"
        />
      </label>
      <label className="checkText">
        <input type="checkbox" checked={persona} onChange={(e) => allow(e.target.checked)} />
        <span>
          允许用这份存档模拟对话
          <small>只引用封存时已有的记录。模拟内容单独标记，不会写回历史。</small>
        </span>
      </label>
      {err && <p className="failure">{err}</p>}
      <button className="primary" disabled={pending || !title.trim()}>
        封存当前状态
      </button>
    </form>
  )
}
function Archive({ id }: { id: string }) {
  const { read, open } = useDesk()
  const [c, set] = useState<CheckpointDetail | null>(null)
  const [err, error] = useState('')
  useEffect(() => {
    let active = true
    read<CheckpointDetail>('checkpoints/' + id)
      .then((v) => {
        if (active) set(v)
      })
      .catch((e) => error(message(e)))
    return () => {
      active = false
    }
  }, [read, id])
  if (err) return <p className="failure">{err}</p>
  if (!c) return <Loading />
  return (
    <div className="stack">
      <div className="noteBar amber">
        <ShieldCheck size={20} />
        <div>
          <b>{c.title}</b>
          <p>
            {dateText(c.date)} · {titleOf(c.regionId)} · {c.shape.sex === 'female' ? '女性' : '男性'}参考分身
          </p>
        </div>
      </div>
      <div className="simpleFacts">
        {(Object.keys(metrics) as Metric[])
          .filter((k) => c.summary[k] != null)
          .map((k) => (
            <div key={k}>
              <b>{metrics[k][0]}</b>
              <small>
                {dateText(c.summary.dates[k])} · {c.summary.sources[k]}
              </small>
              <span>
                {c.summary[k]} {metrics[k][1]}
                {k === 'hrv' ? ' ' + c.summary.hrvType : ''}
              </span>
            </div>
          ))}
      </div>
      <details className="explain">
        <summary>日记 · {c.eventCount} 条</summary>
        {[...c.events].reverse().map((e) => (
          <p key={e.id}>
            {dateText(e.date)}　{e.text}
          </p>
        ))}
      </details>
      <details className="explain">
        <summary>就诊版本 · {c.recordCount} 条</summary>
        {[...c.clinicalRecords].reverse().map((r) => (
          <p key={r.id}>
            {dateText(r.date)}　{r.institution} · v{r.version}　{r.diagnosis}
          </p>
        ))}
      </details>
      <details className="explain">
        <summary>完整性校验通过</summary>
        <p>SHA-256 · v{c.snapshotVersion}</p>
        <code>{c.immutableHash}</code>
        <p>链式校验用于发现内容变化，不能提供第三方时间戳公证。整档清空也会删除这份存档。</p>
      </details>
      {c.isSimulatedPersonaAllowed && (
        <button className="primary" onClick={() => open('past', id)}>
          和这个阶段的自己对话
          <ArrowRight size={16} />
        </button>
      )}
    </div>
  )
}
type Answer = {
  reply: string
  asOf: string
  label: string
  references: { id: string; date: string; text: string }[]
}
function Past({ id }: { id: string }) {
  const { data, read, alert } = useDesk()
  const c = data.checkpoints.find((c) => c.id === id)
  const [text, write] = useState('')
  const [conversation, add] = useState<{ q: string; a: Answer }[]>([])
  const [err, error] = useState('')
  const [busy, pending] = useState(false)
  const transcript = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = transcript.current
    if (el) el.scrollTo(0, el.scrollHeight)
  }, [conversation])
  async function send(q: string) {
    if (busy || !q.trim()) return
    pending(true)
    error('')
    try {
      const a = await read<Answer | { notice: Notice }>('checkpoints/' + id + '/talk', { question: q })
      if ('notice' in a) {
        alert(a.notice)
        return
      }
      add((old) => [...old, { q, a }])
      write('')
    } catch (e) {
      error(message(e))
    } finally {
      pending(false)
    }
  }
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault()
        void send(text)
      }}
    >
      <div className="noteBar amber">
        <LockKeyhole size={20} />
        <div>
          <b>基于历史记录的模拟推演，非原始实录</b>
          <p>
            存档「{c?.title}」· 截至 {c?.date}。依据当时资料检索和重述。关闭后本次模拟对话会清空。
          </p>
        </div>
      </div>
      <div ref={transcript} className="transcript">
        {!conversation.length && <p className="hint">可以问问那时的睡眠、心情或具体发生过的事。</p>}
        {conversation.map(({ q, a }, i) => (
          <div key={i}>
            <strong>{q}</strong>
            <p>{a.reply}</p>
            {a.references.length > 0 && (
              <details>
                <summary>查看所用日记</summary>
                {a.references.map((r) => (
                  <p key={r.id}>
                    {dateText(r.date)} · {r.text}
                  </p>
                ))}
              </details>
            )}
          </div>
        ))}
      </div>
      <div className="filterRow">
        {['当时睡得怎么样？', '那时左肩还会紧吗？', '那时压力是多少？'].map((t) => (
          <button key={t} type="button" disabled={busy} onClick={() => send(t)}>
            {t}
          </button>
        ))}
      </div>
      <div className="actionRow">
        <input
          className="field"
          data-initial
          aria-label="询问过去的自己"
          maxLength={800}
          value={text}
          onChange={(e) => write(e.target.value)}
          placeholder="想问那时的自己…"
        />
        <button className="primary" disabled={busy || !text.trim()}>
          询问
        </button>
      </div>
      {err && <p className="failure">{err}</p>}
    </form>
  )
}
function Follow() {
  const { data, setTime, setMode, close } = useDesk()
  return (
    <div className="stack">
      <p>只比较登记后已经结束、来源一致的日期。差值衡量这次情景与实际记录的距离，不能用来判断干预有效。</p>
      {!data.forecasts.length && (
        <p className="noteBar">还没有保存过支线。先在平行未来中选择一个情景，再登记随访。</p>
      )}
      {data.forecasts.map((f) => (
        <div key={f.id} className="hypoRow">
          <div className="rowBetween">
            <b>{f.title}</b>
            <span className="tiny">
              {f.count} / {f.days} 天
            </span>
          </div>
          <p>{f.assumption}</p>
          <p>
            {dateText(f.registered)} 登记 · 截至 {dateText(f.end)}
          </p>
          <p>
            {f.mae == null ? '等待后续全身疼痛自评' : '与后续全身疼痛自评的平均绝对差为 ' + f.mae + ' 分'}
          </p>
        </div>
      ))}
      <button
        className="quiet"
        onClick={() => {
          setMode('time')
          setTime('future')
          close()
        }}
      >
        查看平行未来
        <ChevronRight size={15} />
      </button>
    </div>
  )
}
export default function TimeDialogs() {
  const { route } = useDesk()
  if (route?.type === 'seal') return <SealView />
  if (route?.type === 'past') return <Past id={route.key || ''} />
  if (route?.type === 'archive') return <Archive id={route.key || ''} />
  return <Follow />
}
