'use client'

import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Archive, ArrowLeft, Check, ChevronDown, LockKeyhole, Plus } from 'lucide-react'
import styles from './ProtocolView.module.css'

export type ProtocolInput = {
  title: string
  x: string
  y: string
  lag: 0 | 1 | 2
  direction: 'positive' | 'negative'
  days: 14 | 30 | 60 | 90
}

export type Plan = ProtocolInput & { id: string; start: string; createdAt: string }
export type Result = {
  status: 'scheduled' | 'active' | 'complete' | 'insufficient'
  start: string
  end: string
  totalPairs: number
  observedPairs: number
  summary: string
  detail: string
  pair: {
    n: number
    usable: boolean
    rho: number | null
    lo: number | null
    hi: number | null
    caveat: string
    xType?: string | null
    yType?: string | null
    xSource?: string | null
    ySource?: string | null
  } | null
}

type Entry = Plan & { result: Result; archived: boolean }
type Props = {
  plans: Entry[]
  demo: boolean
  onCreate: (input: ProtocolInput) => Promise<void>
  onArchive: (id: string) => Promise<void>
}

const metrics: Record<string, string> = {
  sleep: '睡眠时长',
  pain: '自述疼痛',
  stress: '自述压力',
  mood: '自述心情',
  steps: '步数',
  hr: '心率',
  hrv: '心率变异性',
  breathing: '呼吸频率',
}
const timing = ['当天', '次日', '两天后'] as const
const durations = [14, 30, 60, 90] as const
const statuses = { scheduled: '待开始', active: '记录中', complete: '已到期', insufficient: '资料不足' }
const presets = [
  { name: '睡眠与疼痛', x: 'sleep', y: 'pain', lag: 0, direction: 'negative' },
  { name: '压力与次日睡眠', x: 'stress', y: 'sleep', lag: 1, direction: 'negative' },
  { name: '步数与心情', x: 'steps', y: 'mood', lag: 0, direction: 'positive' },
] as const

function hypothesis({ x, y, direction, lag }: ProtocolInput) {
  const first = x === 'sleep' ? '睡眠时间较长' : x === 'steps' ? '步数较多' : `${metrics[x]}较高`
  const second = y === 'sleep' ? ['长', '短'] : y === 'steps' ? ['多', '少'] : ['高', '低']
  return `${first}时，${timing[lag]}的${metrics[y]}预计较${second[direction === 'positive' ? 0 : 1]}。`
}

function format(value: number) {
  return Math.abs(value) < 0.005 ? '0.00' : value.toFixed(2).replace('-', '−')
}

function measurement(metric: string, method?: string | null) {
  if (metric === 'hr') {
    if (method === 'restingHeartRate') return '静息心率'
    if (method === 'heartRate') return '日均心率'
    return '心率口径未注明'
  }
  if (metric === 'hrv') return method === 'RMSSD' || method === 'SDNN' ? `HRV（${method}）` : 'HRV 口径未注明'
  return null
}

function Registration({ busy, submit }: { busy: boolean; submit: (input: ProtocolInput) => void }) {
  const [draft, setDraft] = useState<ProtocolInput>({
    title: '',
    x: 'sleep',
    y: 'pain',
    lag: 0,
    direction: 'negative',
    days: 30,
  })
  const { x, y, lag, direction, days, title } = draft
  const sameDay = x === y && lag === 0
  const defaultTitle = `${metrics[x]}与${timing[lag]}${metrics[y]}的关联`
  const group = useId()
  const update = (patch: Partial<ProtocolInput>) => setDraft((prev) => ({ ...prev, ...patch }))

  function register(event: FormEvent) {
    event.preventDefault()
    if (!busy && !sameDay) submit({ ...draft, title: title.trim() || defaultTitle })
  }

  return (
    <form onSubmit={register} aria-label="登记单人观察计划">
      <fieldset className={styles.form} disabled={busy}>
        <div className={styles.presets} role="group" aria-label="从示例开始，可自行调整">
          <span>可选示例</span>
          {presets.map((p) => (
            <button
              key={p.name}
              type="button"
              aria-pressed={x === p.x && y === p.y && lag === p.lag && direction === p.direction}
              onClick={() => update({ x: p.x, y: p.y, lag: p.lag, direction: p.direction })}
            >
              {p.name}
            </button>
          ))}
        </div>
        <div className={styles.fields}>
          {(['x', 'y'] as const).map((key) => (
            <label key={key}>
              {key === 'x' ? '第一项' : '第二项'}
              <select value={draft[key]} onChange={(event) => update({ [key]: event.target.value })}>
                {Object.entries(metrics).map(([value, label]) => (
                  <option value={value} key={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <label>
            第二项取哪天
            <select
              value={lag}
              onChange={(event) => update({ lag: Number(event.target.value) as ProtocolInput['lag'] })}
            >
              {timing.map((label, index) => (
                <option key={label} value={index}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            预期方向
            <select
              value={direction}
              onChange={(event) => update({ direction: event.target.value as ProtocolInput['direction'] })}
            >
              <option value="positive">同向变化</option>
              <option value="negative">反向变化</option>
            </select>
          </label>
        </div>
        <div aria-live="polite">
          {sameDay ? (
            <p className={styles.warning}>同一项不能和当天的自己比较。请换一项，或改选次日、两天后。</p>
          ) : (
            <p className={styles.hypothesis}>
              <strong>我的假设</strong>
              {hypothesis(draft)}
            </p>
          )}
          <p className={styles.note}>
            {lag > 0 && '按日历日期配对，缺失日不顺延。'}
            {[x, y].includes('sleep') && '睡眠按醒来的日期记录。'}
            {[x, y].includes('mood') && '心情分数越高表示越积极。'}
            {[x, y].includes('hrv') && '心率变异性（HRV）需使用相同测量口径。'}
          </p>
        </div>
        <div className={styles.settings}>
          <label>
            计划名称 <small>选填，最多 80 字</small>
            <input
              type="text"
              placeholder={defaultTitle}
              maxLength={80}
              value={title}
              onChange={(event) => update({ title: event.target.value })}
            />
          </label>
          <fieldset className={styles.duration}>
            <legend>观察天数</legend>
            <div>
              {durations.map((n) => (
                <label key={n}>
                  <input
                    type="radio"
                    name={group}
                    checked={days === n}
                    onChange={() => update({ days: n })}
                  />
                  <span>{n} 天</span>
                </label>
              ))}
            </div>
          </fieldset>
        </div>
        <div className={styles.commit}>
          <div>
            <p aria-live="polite">
              明天开始，最多可配成 <b>{days - lag}</b> 对。结束次日查看结果。
            </p>
            <p className={styles.note}>至少要有 12 对同口径记录，且两项都有变化。登记后不能修改原假设。</p>
          </div>
          <button className={styles.primary} type="submit" disabled={sameDay || busy}>
            <LockKeyhole size={15} aria-hidden />
            {busy ? '登记中…' : '登记并锁定'}
          </button>
        </div>
      </fieldset>
    </form>
  )
}

function Evidence({ detail, lag }: Pick<Result, 'detail'> & Pick<Plan, 'lag'>) {
  // Only the protocol's text lists exceptions to the planned direction.
  // Pair.counterDates concerns the observed sign and may be completely different.
  const dates = detail.match(/（起始日 (\d{4}-\d{2}-\d{2}(?:、\d{4}-\d{2}-\d{2})*)）/)
  if (!dates) return <p>{detail}</p>
  const starts = dates[1].split('、')
  return (
    <>
      <p>{detail.replace(dates[0], '')}</p>
      <details className={styles.exceptions}>
        <summary>
          查看 {starts.length} 对反例的日期
          <ChevronDown size={15} aria-hidden />
        </summary>
        <p className={styles.note}>
          {lag === 0 ? '两项取同一天。' : '左边是第一项的日期，右边是第二项的日期。'}
        </p>
        <ul>
          {starts.map((day) => (
            <li key={day}>
              <time dateTime={day}>{day}</time>
              {lag > 0 && (
                <> → {new Date(Date.parse(day + 'T00:00:00Z') + lag * 86400000).toISOString().slice(0, 10)}</>
              )}
            </li>
          ))}
        </ul>
      </details>
    </>
  )
}

function PlanDetails({ plan }: { plan: Entry }) {
  const { result } = plan
  // During observation only coverage is shown, even if a response contains a pair.
  const finished = result.status === 'complete' || result.status === 'insufficient'
  const pair = finished ? result.pair : null
  const methods =
    pair &&
    [
      [pair.xSource, measurement(plan.x, pair.xType)].filter(Boolean).join(' · '),
      [pair.ySource, measurement(plan.y, pair.yType)].filter(Boolean).join(' · '),
    ]
      .map((method, i) => method && `${i ? '第二项' : '第一项'} · ${method}`)
      .filter(Boolean)
      .join('　')
  return (
    <div className={styles.readout}>
      <p className={styles.hypothesis}>
        <strong>登记假设</strong>
        {hypothesis(plan)}
      </p>
      <div className={styles.coverage}>
        <span>
          {result.start} 至 {result.end} · {plan.days} 天
        </span>
        <span>
          已配对{' '}
          <b>
            {result.observedPairs} / {result.totalPairs}
          </b>
        </span>
      </div>
      <progress aria-label="记录配对进度" value={result.observedPairs} max={result.totalPairs} />
      <h4>{result.summary}</h4>
      {pair?.usable && pair.rho != null && (
        <div className={styles.stats}>
          <span>
            Spearman 秩相关 ρ <b>{format(pair.rho)}</b>
          </span>
          <span>
            纳入 <b>{pair.n}</b> 对
          </span>
          {pair.lo != null && pair.hi != null && (
            <span>
              分块重抽样中间 90%{' '}
              <b>
                {format(pair.lo)} 至 {format(pair.hi)}
              </b>
            </span>
          )}
        </div>
      )}
      {methods && <p className={styles.note}>{methods}</p>}
      <Evidence detail={result.detail} lag={plan.lag} />
      {finished && (
        <p className={styles.note}>
          {pair?.caveat.replace(/观察记录不能说明因果。$/, '')}
          {pair?.lo != null && pair.hi != null && '重抽样范围仅展示波动。'}
          补录或更正观察期内的记录可能改变结果。
        </p>
      )}
    </div>
  )
}

function PlanRow({
  plan,
  expanded,
  toggle,
  busy,
  archive,
}: {
  plan: Entry
  expanded: boolean
  toggle: () => void
  busy: boolean
  archive: () => void
}) {
  const [confirm, setConfirm] = useState(false)
  const contentId = useId()
  const { status } = plan.result
  return (
    <article className={styles.row}>
      <h3>
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls={contentId}
          disabled={busy}
          onClick={() => {
            setConfirm(false)
            toggle()
          }}
        >
          <span data-status={status}>{statuses[status]}</span>
          <span>{plan.title}</span>
          <ChevronDown size={16} aria-hidden />
        </button>
      </h3>
      <div id={contentId} hidden={!expanded}>
        {expanded && <PlanDetails plan={plan} />}
        <div className={styles.meta}>
          <span>
            <LockKeyhole size={13} aria-hidden />
            {plan.createdAt.slice(0, 10)} 登记 · 原假设已锁定
          </span>
          {plan.archived ? (
            <span>已归档</span>
          ) : confirm ? (
            <div>
              <span>归档后仍可查看</span>
              <button type="button" disabled={busy} onClick={() => setConfirm(false)}>
                取消
              </button>
              <button type="button" disabled={busy} onClick={archive}>
                {busy ? '归档中…' : '确认归档'}
              </button>
            </div>
          ) : (
            <button type="button" disabled={busy} onClick={() => setConfirm(true)}>
              <Archive size={14} aria-hidden />
              归档
            </button>
          )}
        </div>
      </div>
    </article>
  )
}

function ProtocolPanel({ plans, demo, onCreate, onArchive }: Props) {
  const [view, setView] = useState<'new' | 'current' | 'archive' | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const feedback = useRef<HTMLParagraphElement>(null)
  const currentCount = plans.filter((plan) => !plan.archived).length
  const archiveCount = plans.length - currentCount
  const mode = view ?? (currentCount ? 'current' : archiveCount ? 'archive' : 'new')
  const visible = plans
    .filter((plan) => plan.archived === (mode === 'archive'))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  const activeId = selected === '' || visible.some((plan) => plan.id === selected) ? selected : visible[0]?.id

  useEffect(() => {
    if (notice || error) feedback.current?.focus()
  }, [notice, error])

  function navigate(next: typeof view) {
    setView(next)
    setSelected(null)
    setError('')
    setNotice('')
  }

  async function save(input: ProtocolInput | string) {
    setBusy(true)
    setNotice('')
    setError('')
    try {
      if (typeof input === 'string') {
        await onArchive(input)
        navigate(currentCount > 1 ? 'current' : 'archive')
        setNotice('计划已移入归档。')
      } else {
        await onCreate(input)
        navigate('current')
        setNotice('已登记。明天起记录两项指标，观察期结束后再看结果。')
      }
    } catch (reason) {
      setError(reason instanceof Error && reason.message ? reason.message : '未能保存计划，请重试。')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className={styles.root} aria-label="单人观察计划" aria-busy={busy}>
      <div className={styles.toolbar}>
        {mode === 'new' ? (
          <>
            <h3>今天登记，明天开始</h3>
            {plans.length > 0 && (
              <button type="button" disabled={busy} onClick={() => navigate(null)}>
                <ArrowLeft size={15} aria-hidden />
                返回计划
              </button>
            )}
          </>
        ) : (
          <>
            <button
              type="button"
              disabled={busy}
              aria-pressed={mode === 'current'}
              onClick={() => navigate('current')}
            >
              计划 {currentCount}
            </button>
            <button
              type="button"
              disabled={busy}
              aria-pressed={mode === 'archive'}
              onClick={() => navigate('archive')}
            >
              已归档 {archiveCount}
            </button>
            <button type="button" className={styles.primary} disabled={busy} onClick={() => navigate('new')}>
              <Plus size={16} aria-hidden />
              新建计划
            </button>
          </>
        )}
      </div>
      <p className={styles.intro}>
        {demo && <strong>模拟档案</strong>}只观察日常变化，不安排干预。关联不等于因果。
      </p>
      {notice && (
        <p ref={feedback} tabIndex={-1} role="status" className={styles.notice}>
          <Check size={16} aria-hidden />
          {notice}
        </p>
      )}
      {mode === 'new' ? (
        <Registration busy={busy} submit={save} />
      ) : (
        <>
          {visible.length === 0 && (
            <p className={styles.empty}>
              {mode === 'archive' ? '还没有归档的计划。' : '没有未归档的计划。可以新建一项观察。'}
            </p>
          )}
          {visible.map((plan) => (
            <PlanRow
              key={plan.id}
              plan={plan}
              expanded={activeId === plan.id}
              busy={busy}
              toggle={() => setSelected(activeId === plan.id ? '' : plan.id)}
              archive={() => save(plan.id)}
            />
          ))}
        </>
      )}
      {error && (
        <p ref={feedback} tabIndex={-1} className={styles.warning} role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

export default function ProtocolView(props: Props) {
  return <ProtocolPanel key={props.demo ? 'demo' : 'personal'} {...props} />
}
