'use client'

import { useId, useState } from 'react'
import { CalendarPlus, ChevronDown, MoveHorizontal } from 'lucide-react'
import styles from './ForkView.module.css'

export type Horizon = 14 | 90
export type ForkId = 'base' | 'mind' | 'body'
export type ForkPoint = {
  day: number
  date: string
  pain: number
  stress: number
  sleep: number
  low: number
  high: number
}
export type Fork = {
  id: ForkId
  title: string
  assumption: string
  channel: 'combined' | 'psychological' | 'physiological'
  days: Horizon
  points: ForkPoint[]
  summary: string
  warning: string
}
type Backtest = {
  day: number
  n: number
  mae: number | null
  baselineMae: number | null
  q90?: number | null
}
export type Fit = {
  status: 'fitted' | 'qualitative'
  reason: string
  asOf: string | null
  spanDays: number
  pairs: number
  recentComplete?: number
  backtestN: number
  mae: number | null
  baselineMae: number | null
  beatsBaseline: boolean | null
  validatedDays: number
  method: string
  warning: string
  backtest: Backtest[]
}
export type ForkData = { forks: Fork[]; fit: Fit }
type ForkViewProps = {
  data?: ForkData | null
  horizon: Horizon
  selected: ForkId
  onHorizon: (days: Horizon) => void
  onSelect: (id: ForkId) => void
  onSave: () => void
  demo: boolean
}

const ids: ForkId[] = ['base', 'mind', 'body']
const letters = { base: 'A', mind: 'B', body: 'C' }
const branches = {
  base: 'M12 66 C36 66 23 22 56 22',
  mind: 'M12 66 H56',
  body: 'M12 66 C36 66 23 110 56 110',
}
const score = (value: number) => value.toFixed(2)

function Routes({
  forks,
  selected,
  onSelect,
  point,
}: {
  forks: Fork[]
  selected: ForkId
  onSelect: ForkViewProps['onSelect']
  point?: ForkPoint
}) {
  return (
    <div className={styles.routes} role="group" aria-label="选择试算支线">
      {forks.map((fork, i) => (
        <button
          key={fork.id}
          type="button"
          className={styles.route}
          aria-pressed={selected === fork.id}
          onClick={() => onSelect(fork.id)}
        >
          <svg
            className={styles.branchMap}
            viewBox={`0 ${44 * i} 56 44`}
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path d={branches[fork.id]} className={styles.trail} />
            <path d={branches[fork.id]} className={styles.hit} />
          </svg>
          <span className={styles.letter}>{letters[fork.id]}</span>
          <span>{fork.title}</span>
          {point && (
            <strong>
              {score(fork.points[point.day - 1].pain)} <small>分</small>
            </strong>
          )}
        </button>
      ))}
    </div>
  )
}

function Timeline({
  fork,
  point,
  validatedDays,
  onDay,
}: {
  fork: Fork
  point: ForkPoint
  validatedDays: number
  onDay: (day: number) => void
}) {
  const uid = useId()
  const x = (day: number) => ((day - 1) / (fork.days - 1)) * 100
  const y = (value: number) => 100 - value * 10
  const coords = (p: ForkPoint, key: 'pain' | 'low' | 'high') => `${x(p.day)},${y(p[key])}`
  // The full-scale fallback beyond the backtest window carries no information.
  // Show that portion separately so it cannot look like a calibrated error band.
  const known = fork.points.slice(0, validatedDays)
  const band = [...known.map((p) => coords(p, 'high')), ...known.map((p) => coords(p, 'low')).reverse()].join(
    ' ',
  )
  const boundary = Math.max(0, Math.min(100, x(validatedDays + 0.5)))
  const cursor = `${x(point.day)}%`
  const pastLimit = point.day > validatedDays
  const source = fork.id === 'base' ? '误差参考' : '借用 A 误差带'
  const range = pastLimit ? '超出回测范围' : `${source} ${score(point.low)}–${score(point.high)} 分`

  return (
    <div className={styles.timeline}>
      <div className={styles.plot}>
        {[10, 5, 0].map((tick) => (
          <span aria-hidden="true" key={tick} className={styles.tick} style={{ top: `${y(tick)}%` }}>
            {tick}
          </span>
        ))}
        <svg width="100%" height="100%" aria-hidden="true">
          <defs>
            <pattern id={uid} patternUnits="userSpaceOnUse" width="6" height="6">
              <path d="M0 6L6 0" stroke="#7c3aed" strokeOpacity=".15" />
            </pattern>
          </defs>
          <rect x={`${boundary}%`} width={`${100 - boundary}%`} height="100%" fill={`url(#${uid})`} />
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" overflow="visible">
            {band && <polygon points={band} fill="#7c3aed" fillOpacity=".14" />}
            <polyline
              points={fork.points.map((p) => coords(p, 'pain')).join(' ')}
              fill="none"
              stroke="#7c3aed"
              strokeWidth="2"
              strokeDasharray="5 4"
              strokeLinecap="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          <line x1={cursor} x2={cursor} y2="100%" stroke="#7c3aed" strokeOpacity=".45" />
          {!pastLimit && (
            <line
              x1={cursor}
              x2={cursor}
              y1={`${y(point.low)}%`}
              y2={`${y(point.high)}%`}
              stroke="#7c3aed"
              strokeWidth="2"
            />
          )}
          <circle cx={cursor} cy={`${y(point.pain)}%`} r="9" fill="#7c3aed" opacity=".16" />
          <circle cx={cursor} cy={`${y(point.pain)}%`} r="5" fill="#7c3aed" stroke="white" strokeWidth="2" />
        </svg>
        <input
          className={styles.seek}
          type="range"
          min="1"
          max={fork.days}
          value={point.day}
          onChange={(event) => onDay(event.currentTarget.valueAsNumber)}
          aria-label="查看各支线每日试算"
          aria-valuetext={`第 ${point.day} 天，${point.date}，${fork.title}，疼痛自评 ${score(point.pain)} 分，${range}`}
        />
      </div>
      <div className={styles.timeAxis} aria-hidden="true">
        <span>第 1 天</span>
        <span>
          <MoveHorizontal size={14} /> 拖动查看
        </span>
        <span>第 {fork.days} 天</span>
      </div>
      <div className={styles.range}>
        <span className={pastLimit ? styles.hatched : styles.shaded} />
        {pastLimit ? '仅作外推，参考范围为全量表 0–10 分' : range}
        {!pastLimit && validatedDays < fork.days && <span className={styles.limit}>斜纹为外推</span>}
      </div>
    </div>
  )
}

function Method({ fit, fork, day }: { fit: Fit; fork: Fork; day: number }) {
  const tested = fit.backtest.find((test) => test.day === day)
  return (
    <details className={styles.method}>
      <summary>
        <span>
          {fit.mae == null ? '样本要求与试算方法' : `A 次日回测 · 平均误差 ${fit.mae.toFixed(3)} 分`}
        </span>
        {fit.beatsBaseline === false && <span className={styles.caution}>未优于基准</span>}
        <ChevronDown aria-hidden="true" size={16} />
      </summary>
      <p>
        {fit.method}。{fit.asOf && `截至 ${fit.asOf}，`}
        {fit.pairs} 对相邻日样本覆盖 {fit.spanDays} 天。
      </p>
      {fit.status === 'qualitative' && (
        <p>
          最近 90 天需有至少 35 对相邻日样本，覆盖至少 49 天。近 14 天需有 7
          天完整记录，包括最新一天。还需至少 8 次可核对的次日回测。
        </p>
      )}
      {fit.mae != null && fit.baselineMae != null && (
        <p>
          在 {fit.backtestN}{' '}
          个历史起点试算次日疼痛，与当天自评对照，取差值的绝对值再平均。直接沿用前日自评的基准误差为{' '}
          {fit.baselineMae.toFixed(3)} 分。
        </p>
      )}
      {fit.status === 'fitted' && (
        <>
          {day > 1 && tested && (
            <p>
              A 支线第 {day} 天有 {tested.n} 个历史起点。
              {day <= fit.validatedDays && tested.mae != null && `平均绝对误差 ${tested.mae.toFixed(3)} 分。`}
            </p>
          )}
          <p>
            前 {fit.validatedDays} 天各有至少 8 个历史起点。浅紫带取 A 支线各天绝对误差的第 90
            百分位，以截至当天的最大值为半宽，限于 0–10 分。不能当作置信区间。
          </p>
          <p>{fit.reason}</p>
          <p>
            {fork.assumption}
            {fork.summary}
          </p>
        </>
      )}
      {fork.warning && <p>{fork.warning}</p>}
      {fit.warning && <p>{fit.warning}</p>}
    </details>
  )
}

function Comparison({
  data: { forks, fit },
  selected,
  onSelect,
  horizon,
  onSave,
}: {
  data: ForkData
} & Pick<ForkViewProps, 'selected' | 'onSelect' | 'horizon' | 'onSave'>) {
  const [day, setDay] = useState<number>(horizon)
  const fork = forks.find((item) => item.id === selected)
  if (!fork || forks.length !== ids.length || !ids.every((id) => forks.some((item) => item.id === id))) {
    return <p role="status">缺少支线数据，暂时无法对照。</p>
  }
  const sorted = [...forks].sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id))
  const ready =
    fit.status === 'fitted' &&
    forks.every(
      (item) =>
        item.points.length === horizon &&
        item.points.every(
          (p, i) =>
            p.day === i + 1 &&
            p.date === sorted[0].points[i]?.date &&
            [p.pain, p.stress, p.sleep, p.low, p.high].every(Number.isFinite),
        ),
    )
  const point = ready ? fork.points[day - 1] : undefined
  const baseline = sorted[0].points[day - 1]
  const sameInputs =
    point && selected !== 'base' && point.stress === baseline.stress && point.sleep === baseline.sleep

  return (
    <>
      {point ? (
        <div className={styles.caption}>
          <span>疼痛自评 · 0–10 分</span>
          <span>
            第 {day} 天 · {point.date}
          </span>
        </div>
      ) : (
        <div className={styles.empty} role="status">
          <strong>仅比较假设</strong>
          <p>{fit.status === 'qualitative' ? fit.reason : '试算序列不完整，暂不显示数值或保存随访。'}</p>
        </div>
      )}
      <Routes forks={sorted} selected={selected} onSelect={onSelect} point={point} />
      {point ? (
        <>
          <div className={styles.assumption} aria-live="polite">
            <strong>{letters[selected]} 设定</strong>
            <span>压力自评 {score(point.stress)} 分</span>
            <span>睡眠 {score(point.sleep)} 小时</span>
          </div>
          {sameInputs && <p className={styles.note}>{fork.assumption}</p>}
          <Timeline fork={fork} point={point} validatedDays={fit.validatedDays} onDay={setDay} />
          {day === 1 && <p className={styles.note}>首日按最新记录试算，第二天起比较设定。</p>}
        </>
      ) : (
        <div aria-live="polite">
          <p>{fork.assumption}</p>
          {fit.status === 'qualitative' && <p className={styles.note}>{fork.summary}</p>}
        </div>
      )}
      {(point || fit.status === 'qualitative') && <Method fit={fit} fork={fork} day={day} />}
      <p className={styles.note}>支线差异仅供比较假设，不能据此判断疗效。</p>
      {point && (
        <button type="button" className={styles.save} onClick={onSave}>
          <CalendarPlus size={16} aria-hidden="true" />
          保存 {letters[selected]} 支线待随访 · {horizon} 天
        </button>
      )}
    </>
  )
}

export default function ForkView(props: ForkViewProps) {
  const { data, horizon, onHorizon, demo } = props
  const loading = !data || data.forks.some((fork) => fork.days !== horizon)
  return (
    <div className={styles.root}>
      <div className={styles.toolbar}>
        <span className={styles.badge}>{demo ? '试算 · 模拟数据' : '情景试算'}</span>
        <div role="group" aria-label="试算时长" className={styles.duration}>
          {([14, 90] as const).map((days) => (
            <button type="button" key={days} aria-pressed={days === horizon} onClick={() => onHorizon(days)}>
              {days} 天
            </button>
          ))}
        </div>
      </div>
      {loading ? (
        <p role="status" className={styles.note}>
          等待 {horizon} 天试算数据…
        </p>
      ) : (
        <Comparison key={`${horizon}-${data.fit.asOf}`} {...props} data={data} />
      )}
    </div>
  )
}
