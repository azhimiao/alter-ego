'use client'

import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import { ChevronDown, ChevronLeft, ChevronRight } from 'lucide-react'
import styles from './SeriesView.module.css'

const metrics = {
  sleep: ['睡眠时长', '小时'],
  pain: ['自述疼痛', '分'],
  stress: ['自述压力', '分'],
  mood: ['自述心情', '分'],
  hr: ['心率', '次/分'],
  hrv: ['心率变异性', '毫秒'],
  steps: ['步数', '步'],
  breathing: ['呼吸频率', '次/分'],
} as const
type Metric = keyof typeof metrics
const keys = Object.keys(metrics) as Metric[]
const offsets = new Map([
  [0, '同日'],
  [1, '次日'],
  [2, '2 天后'],
  [3, '3 天后'],
  [7, '7 天后'],
])
const DAY = 86_400_000
const ZOOM_DAYS = 30
const format = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })

export type Row = Partial<Record<Metric, number>> & {
  date: string
  hrType?: 'heartRate' | 'restingHeartRate'
  hrvType?: 'SDNN' | 'RMSSD' | 'unspecified'
  source?: string
  sources?: Record<string, string>
  sampleCounts?: Record<string, number>
}
type Query = { x: string; y: string; lag: number }
export type Pair = Query & {
  n: number
  usable: boolean
  rho: number | null
  lo: number | null
  hi: number | null
  summary: string
  caveat: string
  start: string | null
  end: string | null
  spanDays: number
  gaps: number
  excluded: number
  xSource: string | null
  ySource: string | null
  xType: string | null
  yType: string | null
  deltaRho: number | null
  trimRho: number | null
  deltaN?: number
  trimN?: number
  blockDays: number | null
  replicates: number
  dates: string[]
  counterDates: string[]
}
export type Analysis = { lead: Pair | null; pairs: Pair[]; notes: string[] }
export type SeriesViewProps = {
  rows: Row[]
  analysis: Analysis | null
  demo: boolean
  onCompare: (x: string, y: string, lag: number) => Promise<Pair>
}

// UTC day numbers preserve the recorded calendar date through DST and travel.
const day = (date: string) => Date.parse(date + 'T00:00:00Z') / DAY
const iso = (date: number) => new Date(date * DAY).toISOString().slice(0, 10)
const tick = (value: number) =>
  value >= 10_000 && value % 100 === 0 ? format.format(value / 10_000) + '万' : format.format(value)
const coefficient = (value: number | null) => (value == null ? '未计算' : value.toFixed(2).replace('-', '−'))
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const same = (a: Query, b: Query) => a.x === b.x && a.y === b.y && a.lag === b.lag

function method(key: Metric, type?: string | null) {
  if (key === 'hrv') return !type || type === 'unspecified' ? '口径未注明' : type
  if (key === 'hr') {
    if (type === 'restingHeartRate') return '静息心率'
    if (type === 'heartRate') return '日均心率'
  }
  return ''
}

function getDefault(rows: Row[], analysis: Analysis | null): Query {
  if (analysis?.lead) return analysis.lead
  // Prefer coverage to effect size when no pair has enough support.
  const best = analysis?.pairs.reduce<Pair | null>((a, b) => (!a || b.n > a.n ? b : a), null)
  if (best?.n) return best
  const recorded = keys.filter((key) => rows.some((row) => Number.isFinite(row[key])))
  return {
    x: recorded[0] ?? 'sleep',
    y: recorded[1] ?? recorded[0] ?? 'pain',
    lag: recorded.length > 1 ? 0 : 1,
  }
}

type Result = { rows: Row[]; query: Query; attempt: number; pair: Pair | null }

function useComparison({ rows, analysis, onCompare }: SeriesViewProps, query: Query) {
  const [result, setResult] = useState<Result | null>(null)
  const [attempt, setAttempt] = useState(0)
  const { x, y, lag } = query
  const preset =
    analysis?.lead && same(analysis.lead, query)
      ? analysis.lead
      : analysis?.pairs.find((pair) => same(pair, query))
  const compare = useRef(onCompare)
  useEffect(() => {
    compare.current = onCompare
  }, [onCompare])
  useEffect(() => {
    if (!rows.length || preset) return
    let active = true
    const finish = (pair: Pair | null) => {
      if (active) setResult({ rows, query: { x, y, lag }, attempt, pair })
    }
    void (async () => {
      try {
        const pair = await compare.current(x, y, lag)
        finish(same(pair, { x, y, lag }) ? pair : null)
      } catch {
        finish(null)
      }
    })()
    return () => {
      active = false
    }
  }, [rows, preset, x, y, lag, attempt])
  const current = result && result.rows === rows && result.attempt === attempt && same(result.query, query)
  return {
    pair: preset ?? (current ? result.pair : undefined),
    retry: () => setAttempt((n) => n + 1),
  }
}

type Point = { date: number; value: number; source: string | undefined; type: string }
type Calendar = Map<number, Row>

function track(calendar: Calendar, key: Metric, lag: number, first: number, last: number) {
  const points: Point[] = []
  let min = Infinity
  let max = -Infinity
  for (const [date, row] of calendar) {
    const value = row[key]
    if (date - lag < first || date - lag > last || value == null || !Number.isFinite(value)) continue
    const type = method(key, key === 'hr' ? row.hrType : row.hrvType)
    points.push({ date: date - lag, value, source: row.sources?.[key] ?? row.source, type })
    min = Math.min(min, value)
    max = Math.max(max, value)
  }
  if (!points.length || metrics[key][1] === '分') return { points, low: 0, high: 10 }
  const step = Math.max(key === 'steps' ? 1 : 0.01, 10 ** Math.floor(Math.log10((max - min || max || 1) / 2)))
  const low = Math.max(0, Math.floor(min / step) * step)
  const high = Math.ceil(max / step) * step
  return {
    points,
    low: low === high ? Math.max(0, low - step) : low,
    high: low === high ? high + step : high,
  }
}

type Track = ReturnType<typeof track>
const position = (date: number, first: number, last: number) =>
  first === last ? 50 : (100 * (date - first)) / (last - first)
const ordinate = (series: Track, value: number) => (100 * (series.high - value)) / (series.high - series.low)

function paths(series: Track, first: number, last: number, included: Set<number>) {
  let line = '',
    filled = '',
    open = ''
  let prev: Point | undefined
  for (const point of series.points) {
    if (point.date < first || point.date > last) continue
    const x = position(point.date, first, last) * 10
    const xy = x.toFixed(2) + ' ' + ordinate(series, point.value).toFixed(2)
    const join =
      prev && prev.date + 1 === point.date && prev.type === point.type && prev.source === point.source
    line += (join ? 'L' : 'M') + xy
    // Zero-length strokes with round caps stay circular at every aspect ratio.
    if (included.has(point.date)) filled += 'M' + xy + 'h0'
    else open += 'M' + xy + 'h0'
    prev = point
  }
  return { line, filled, open }
}

type TraceProps = {
  series: Track
  metric: Metric
  cursor: number
  lag: number
  row: Row | undefined
  first: number
  last: number
  included: Set<number>
}

function Trace({ series, metric, cursor, lag, row, first, last, included }: TraceProps) {
  const graph = useMemo(() => paths(series, first, last, included), [series, first, last, included])
  const [label, unit] = metrics[metric]
  const value = row?.[metric]
  const date = iso(cursor + lag)
  const type = method(metric, metric === 'hr' ? row?.hrType : row?.hrvType)
  const name =
    metric === 'hr' && type ? type : metric === 'hrv' && type !== '口径未注明' ? 'HRV · ' + type : label
  return (
    <div className={styles.trace} data-diary={unit === '分'}>
      <div className={styles.reading}>
        <span>{name}</span>
        <strong>
          {value == null ? (
            '缺测'
          ) : (
            <>
              {format.format(value)} <small>{unit}</small>
            </>
          )}
        </strong>
        <time dateTime={date}>{date}</time>
      </div>
      <div className={styles.axis}>
        {series.points.length > 0 && (
          <>
            <span>{tick(series.high)}</span>
            <span>{tick(series.low)}</span>
          </>
        )}
      </div>
      <div className={styles.plot}>
        <svg className={styles.lines} viewBox="0 0 1000 100" preserveAspectRatio="none">
          <path className={styles.grid} d="M0 0H1000 M0 50H1000 M0 100H1000" />
          <path className={styles.line} d={graph.line} />
          <path className={styles.dots} d={graph.filled} strokeWidth={last - first > 60 ? 2.7 : 5} />
          <path className={styles.unpaired} d={graph.open} />
          <path className={styles.hole} d={graph.open} />
        </svg>
        <svg className={styles.marker}>
          <line
            x1={position(cursor, first, last) + '%'}
            x2={position(cursor, first, last) + '%'}
            y1="-8"
            y2="100%"
          />
          {value != null && (
            <circle
              cx={position(cursor, first, last) + '%'}
              cy={ordinate(series, value) + '%'}
              r="5"
              data-paired={included.has(cursor)}
            />
          )}
        </svg>
        {!series.points.length && <span className={styles.absent}>这段时间没有{label}记录</span>}
      </div>
    </div>
  )
}

function Methods({ pair }: { pair: Pair }) {
  const x = pair.x as Metric,
    y = pair.y as Metric
  return (
    <details className={styles.methods}>
      <summary>
        查看配对方法和数据来源
        <ChevronDown size={16} aria-hidden />
      </summary>
      <div>
        <p>
          按自然日对齐，横轴是上图的日期。下图取{offsets.get(pair.lag)}的记录。
          {[x, y].includes('sleep') && '睡眠计在醒来当天。'}
          {[x, y].includes('mood') && '心情分数越高，表示自述感受越积极。'}
          两图的纵轴各自标度，缺测不补值，来源或口径变化时断开。
        </p>
        <p>
          按两项的来源和测量口径分组，取配对最多的一组。数量相同则取结束日期较晚的一组。
          {x === y && '比较同一指标时，两天的来源和口径须相同。'}
          {pair.start && pair.end && (
            <>
              {pair.start} 至 {pair.end}，
            </>
          )}
          有效配对 {pair.n} 对。{pair.gaps > 0 && <>首尾配对之间有 {pair.gaps} 天未配对。</>}
          {pair.excluded > 0 && <>全期因来源或测量口径不同排除 {pair.excluded} 对。</>}
        </p>
        {([x, y] as const).map((key, i) => (
          <p key={i}>
            {[
              i ? '下图' : '上图',
              metrics[key][0],
              method(key, i ? pair.yType : pair.xType),
              (i ? pair.ySource : pair.xSource) || '来源未注明',
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
        ))}
        <p>
          两项都出现变化且有至少 12 对记录时，用 Spearman 秩相关系数 ρ 比较数值的高低顺序。
          正值表示较高的数值常与较高的数值配对，负值表示较高的数值常与较低的数值配对。
        </p>
        {pair.usable && (
          <p>反例指两项相对各自中位数的高低关系与 ρ 的正负方向相反。恰好等于中位数的记录不计入反例。</p>
        )}
        <p>
          {pair.lo != null && pair.hi != null ? (
            <>
              按连续 {pair.blockDays} 天为一组，保留缺测，有效重抽样 {pair.replicates} 次。范围取第 5 至第 95
              百分位，反映结果波动，不代表置信水平。
            </>
          ) : (
            '至少需要 20 对和足够的连续记录。数据过少、间断过多或重抽样结果缺少变化时，不展示重抽样范围。'
          )}
        </p>
        {pair.usable && (
          <p>
            改用相邻自然日的变化量比较，ρ {coefficient(pair.deltaRho)}
            {pair.deltaN != null && <>（{pair.deltaN} 对）</>}。 仅保留两项都在各自第 5 至第 95
            百分位内的记录，ρ {coefficient(pair.trimRho)}
            {pair.trimN != null && <>（{pair.trimN} 对）</>}。
          </p>
        )}
        <p>共同趋势、活动或选择性记录都可能影响结果。反复比较不同组合，也可能偶然看到关联。</p>
      </div>
    </details>
  )
}

function Comparison({ rows, pair }: { rows: Row[]; pair: Pair }) {
  const { lag } = pair
  const x = pair.x as Metric,
    y = pair.y as Metric
  const hintId = useId()
  const scale = useRef<HTMLDivElement>(null)
  const included = useMemo(() => new Set(pair.dates.map(day)), [pair.dates])
  const counters = useMemo(() => pair.counterDates.map(day), [pair.counterDates])
  const { calendar, start, end, upper, lower } = useMemo(() => {
    const entries = rows
      .map((row) => [day(row.date), row] as const)
      .filter(([d, row]) => Number.isFinite(d) && iso(d) === row.date)
      .sort((a, b) => a[0] - b[0])
    // Match the analysis if two conflicting daily summaries survived ingestion.
    const calendar: Calendar = new Map()
    const conflicts = new Set<number>()
    for (const [date, row] of entries) {
      const previous = calendar.get(date)
      if (
        previous &&
        (previous.hrType !== row.hrType ||
          previous.hrvType !== row.hrvType ||
          previous.source !== row.source ||
          keys.some(
            (key) =>
              previous[key] !== row[key] ||
              previous.sources?.[key] !== row.sources?.[key] ||
              previous.sampleCounts?.[key] !== row.sampleCounts?.[key],
          ))
      )
        conflicts.add(date)
      calendar.set(date, row)
    }
    for (const conflict of conflicts) calendar.delete(conflict)
    const start = entries[0]?.[0] ?? 0
    const end = (entries[entries.length - 1]?.[0] ?? 0) - lag
    return {
      calendar,
      start,
      end,
      upper: track(calendar, x, 0, start, end),
      lower: track(calendar, y, lag, start, end),
    }
  }, [rows, x, y, lag])
  const [selected, setSelected] = useState<number | null>(null)
  const [preview, setPreview] = useState<number | null>(null)
  const [windowStart, setWindowStart] = useState<number | null>(null)
  const lastPair = pair.dates[pair.dates.length - 1]
  const cursor = clamp(preview ?? selected ?? (lastPair ? day(lastPair) : end), start, end)
  const zoom = windowStart != null && end - start >= ZOOM_DAYS
  const first = zoom ? clamp(windowStart, start, end - ZOOM_DAYS + 1) : start
  const last = zoom ? first + ZOOM_DAYS - 1 : end
  const marks =
    last === first
      ? [first]
      : last - first < 4
        ? [first, last]
        : [first, Math.round((first + last) / 2), last]
  const rowX = calendar.get(cursor),
    rowY = calendar.get(cursor + lag)
  const counter = counters.indexOf(cursor)
  const status =
    counter >= 0
      ? '反例 ' + (counter + 1) + ' / ' + counters.length
      : included.has(cursor)
        ? '已纳入比较'
        : rowX?.[x] == null || rowY?.[y] == null
          ? '缺测，未配对'
          : '未纳入比较'
  const describe = (metric: Metric, date: number, value?: number) =>
    iso(date) +
    ' ' +
    metrics[metric][0] +
    (value == null ? '缺测' : format.format(value) + metrics[metric][1])
  const spoken = [describe(x, cursor, rowX?.[x]), describe(y, cursor + lag, rowY?.[y]), status].join('，')

  function select(date: number) {
    const next = clamp(date, start, end)
    setPreview(null)
    setSelected(next)
    if (zoom && (next < first || next > last)) setWindowStart(next - Math.floor(ZOOM_DAYS / 2))
  }

  function point(event: PointerEvent<HTMLDivElement>) {
    const rect = scale.current?.getBoundingClientRect()
    if (!rect?.width || !event.isPrimary) return
    const captured = event.currentTarget.hasPointerCapture(event.pointerId)
    if (!captured && (event.clientX < rect.left - 5 || event.clientX > rect.right + 5)) return
    const fraction = clamp((event.clientX - rect.left) / rect.width, 0, 1)
    const date = first + Math.round(fraction * (last - first))
    if (event.type === 'pointerdown') {
      event.currentTarget.setPointerCapture(event.pointerId)
      event.currentTarget.focus({ preventScroll: true })
      select(date)
    } else if (captured) select(date)
    else if (event.pointerType === 'mouse') setPreview(date)
  }

  function keyDown(event: KeyboardEvent<HTMLDivElement>) {
    const targets: Record<string, number> = {
      ArrowLeft: cursor - 1,
      ArrowRight: cursor + 1,
      ArrowDown: cursor - 1,
      ArrowUp: cursor + 1,
      PageDown: cursor - 7,
      PageUp: cursor + 7,
      Home: start,
      End: end,
    }
    const target = targets[event.key]
    if (typeof target !== 'number') return
    event.preventDefault()
    event.stopPropagation()
    select(target)
  }

  return (
    <>
      {end >= start ? (
        <>
          <div
            className={styles.chart}
            role="slider"
            tabIndex={0}
            aria-label="按日期查看两条记录"
            aria-valuemin={1}
            aria-valuemax={end - start + 1}
            aria-valuenow={cursor - start + 1}
            aria-valuetext={spoken}
            aria-describedby={hintId}
            onKeyDown={keyDown}
            onPointerDown={point}
            onPointerMove={point}
            onPointerLeave={() => setPreview(null)}
          >
            <Trace metric={x} series={upper} row={rowX} lag={0} {...{ cursor, first, last, included }} />
            <Trace metric={y} series={lower} row={rowY} {...{ lag, cursor, first, last, included }} />
            <div className={styles.scale} ref={scale}>
              {marks.map((mark) => (
                <span key={mark}>
                  {last - first >= 365
                    ? iso(mark).slice(0, 7).replace('-', '/')
                    : iso(mark).slice(5).replace('-', '/')}
                </span>
              ))}
            </div>
          </div>
          <div className={styles.navigator}>
            <button
              type="button"
              aria-label="上一日"
              disabled={cursor === start}
              onClick={() => select(cursor - 1)}
            >
              <ChevronLeft size={17} aria-hidden />
            </button>
            <button
              type="button"
              aria-label="下一日"
              disabled={cursor === end}
              onClick={() => select(cursor + 1)}
            >
              <ChevronRight size={17} aria-hidden />
            </button>
            <span className={styles.status} aria-live={preview == null ? 'polite' : 'off'} aria-atomic="true">
              <span className={styles.sr}>{spoken}</span>
              <span aria-hidden>{status}</span>
            </span>
            {end - start >= ZOOM_DAYS && (
              <button
                type="button"
                aria-pressed={zoom}
                onClick={() => setWindowStart(zoom ? null : cursor - Math.floor(ZOOM_DAYS / 2))}
              >
                {zoom ? '看全期' : '放大到 30 天'}
              </button>
            )}
          </div>
          <p className={styles.hint} id={hintId}>
            横轴按上图日期排列。滑动或按方向键查看，点按选定。空心点未纳入，缺测处断开。
            {zoom && '放大后仍按全期统计。'}
          </p>
        </>
      ) : (
        <p className={styles.empty}>记录跨度不足，暂时无法对齐。可缩短间隔或改看同日记录。</p>
      )}
      <div className={styles.finding} aria-live="polite">
        <strong>{pair.summary || '有效配对 ' + pair.n + ' 对'}</strong>
        {pair.lo != null && pair.hi != null && (
          <p>
            全期 ρ 的 90% 重抽样范围为 {coefficient(pair.lo)} 至 {coefficient(pair.hi)}。
          </p>
        )}
        {pair.caveat && <p>{pair.caveat}</p>}
        {counters.length > 0 && (
          <div className={styles.examples}>
            <button
              type="button"
              className={styles.counter}
              onClick={() => select(counters[(counter + 1) % counters.length] ?? cursor)}
            >
              {counter >= 0 && counters.length > 1 ? '查看下一对反例' : '查看反例'}（{counters.length} 对）
              <ChevronRight size={16} aria-hidden />
            </button>
            <span>
              以各自中位数为界，这些配对{(pair.rho ?? 0) < 0 ? '同时偏高或同时偏低' : '一项偏高、另一项偏低'}
              。
            </span>
          </div>
        )}
      </div>
      <Methods pair={pair} />
    </>
  )
}

export default function SeriesView(props: SeriesViewProps) {
  const { rows, analysis, demo } = props
  const initial = useMemo(() => getDefault(rows, analysis), [rows, analysis])
  const [choice, setChoice] = useState<Query | null>(null)
  const query = choice ?? initial
  const { pair, retry } = useComparison(props, query)
  const { x, y, lag } = query
  const menu = (field: 'x' | 'y') => (
    <label className={styles.menu}>
      <select
        aria-label={field === 'x' ? '上图指标' : '下图指标'}
        value={query[field]}
        onChange={(event) => setChoice({ x, y, lag, [field]: event.target.value })}
      >
        {keys.map((key) => (
          <option key={key} value={key} disabled={!lag && key === (field === 'x' ? y : x)}>
            {metrics[key][0]}
          </option>
        ))}
      </select>
      <ChevronDown size={14} aria-hidden />
    </label>
  )

  return (
    <section className={styles.series} aria-label={demo ? '模拟记录比较' : '个人记录比较'}>
      {!rows.length ? (
        <p className={styles.empty}>
          暂无{demo ? '模拟' : '个人'}记录。先按日期记录感受或导入穿戴数据，即可查看两条轨迹。
        </p>
      ) : (
        <>
          <div className={styles.toolbar}>
            <div className={styles.selection}>
              {menu('x')}
              <span>与</span>
              <label className={styles.menu}>
                <select
                  aria-label="下图日期与上图的间隔"
                  value={lag}
                  onChange={(event) => setChoice({ x, y, lag: Number(event.target.value) })}
                >
                  {Array.from(offsets, ([value, label]) => (
                    <option key={value} value={value} disabled={!value && x === y}>
                      {label}
                    </option>
                  ))}
                </select>
                <ChevronDown size={14} aria-hidden />
              </label>
              {menu('y')}
            </div>
            {demo && <span className={styles.demo}>模拟记录</span>}
          </div>
          {pair === undefined ? (
            <p className={styles.empty} role="status">
              正在按日期配对…
            </p>
          ) : !pair ? (
            <div className={styles.empty} role="alert">
              无法读取这组比较。
              <button type="button" onClick={retry}>
                重试
              </button>
            </div>
          ) : (
            <Comparison key={[x, y, lag].join('.')} rows={rows} pair={pair} />
          )}
        </>
      )}
    </section>
  )
}
