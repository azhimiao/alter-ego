'use client'

import { useId, useState, type ReactNode } from 'react'
import { ChevronDown, Download, LockKeyhole, MapPin, Printer } from 'lucide-react'
import type { ClinicalAuditEntry } from '../../../../../packages/shared-schema/src/twin-state'
import styles from './DoctorView.module.css'

type Metric = 'sleep' | 'hr' | 'hrv' | 'breathing' | 'steps' | 'pain' | 'stress' | 'mood'
type DailyRow = Partial<Record<Metric, number>> & {
  date: string
  hrType?: 'heartRate' | 'restingHeartRate'
  hrvType?: 'SDNN' | 'RMSSD' | 'unspecified'
}
type Visit = ClinicalAuditEntry & {
  rootId: string
  regionId: string
  regionLabel: string
  version: number
  timestamp: string
  note: string
  source: string
  symptomScore?: number
  context?: string
}
type Finding = {
  id: string
  kind: 'institution' | 'symptom' | 'manual'
  recordIds: string[]
  regionId: string
  regionLabel: string
  title: string
  detail: string
  question: string
}
export type DoctorBrief = {
  redacted: boolean
  demo: boolean
  region: { regionId: string; label: string }
  summary: string
  source: string
  records: Visit[]
  versionCount: number
  findings: Finding[]
  rows: DailyRow[]
  method: string
  limits: string
}
type DoctorViewProps = {
  brief: DoctorBrief
  scene: ReactNode
  expiresAt: string | null
  preview: boolean
}

// Use the same allowlist for rendering and downloading. Never serialize the
// outer share response, the URL, or new private fields added by the caller.
function visibleBrief(brief: DoctorBrief): DoctorBrief {
  const { demo, region, summary, source, versionCount, method, limits } = brief
  const redacted = brief.redacted !== false
  return {
    redacted,
    demo,
    summary,
    source,
    versionCount,
    method,
    limits,
    region: { regionId: region.regionId, label: region.label },
    records: brief.records.map((visit) => ({
      id: visit.id,
      rootId: visit.rootId,
      regionId: visit.regionId,
      regionLabel: visit.regionLabel,
      date: visit.date,
      version: visit.version,
      institution: redacted && !/^机构 [A-Z]+$/.test(visit.institution) ? '' : visit.institution,
      longitudinalStatus: visit.longitudinalStatus,
      source,
      symptomScore: visit.symptomScore,
      context: visit.context,
      timestamp: redacted ? '' : visit.timestamp,
      department: redacted ? '' : visit.department,
      diagnosis: redacted ? '' : visit.diagnosis,
      evidenceAtTime: redacted ? [] : visit.evidenceAtTime,
      prescriptionOrPlan: redacted ? '' : visit.prescriptionOrPlan,
      note: redacted ? '' : visit.note,
      divergenceNote: redacted ? undefined : visit.divergenceNote,
    })),
    findings: brief.findings.map(
      ({ id, kind, recordIds, regionId, regionLabel, title, detail, question }) => ({
        id,
        kind,
        recordIds,
        regionId,
        regionLabel,
        title,
        detail,
        question,
      }),
    ),
    rows: brief.rows.map(
      ({ date, hr, hrType, hrv, hrvType, sleep, stress, pain, steps, mood, breathing }) => ({
        date,
        hr,
        hrType,
        hrv,
        hrvType,
        sleep,
        stress,
        pain,
        steps,
        mood,
        breathing,
      }),
    ),
  }
}

function formatTime(iso: string) {
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return '时间未提供'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
    timeZoneName: 'shortOffset',
  }).format(date)
}

function More({ label, children }: { label: string; children: ReactNode }) {
  const [expanded, setExpanded] = useState(false)
  const id = useId()
  return (
    <>
      <button
        type="button"
        className={styles.more}
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        aria-controls={id}
      >
        {expanded ? '收起' : '展开'}
        {label}
        <ChevronDown size={15} aria-hidden />
      </button>
      <div id={id} className={expanded ? undefined : styles.collapsed}>
        {children}
      </div>
    </>
  )
}

const status = {
  aligned: '未人工标记',
  diverging_needs_review: '持有人待核对',
  resolved: '已复核',
}

function Timeline({ records, redacted, demo }: Pick<DoctorBrief, 'records' | 'redacted' | 'demo'>) {
  return (
    <ol className={styles.timeline}>
      {records.map((visit) => (
        <li key={visit.id}>
          <div className={styles.visitHeader}>
            <time dateTime={visit.date}>{visit.date}</time>
            <strong>
              {visit.institution || '机构未提供'} {visit.department}
            </strong>
            <span>
              第 {visit.version} 版 · {status[visit.longitudinalStatus]}
            </span>
          </div>
          <p className={styles.region}>
            {visit.regionLabel}
            {visit.symptomScore != null && <> · 该部位疼痛自评 {visit.symptomScore}/10</>}
          </p>
          {!redacted && (
            <dl className={styles.facts}>
              <dt>{demo ? '模拟结论' : '诊断转录'}</dt>
              <dd>{visit.diagnosis || '未提供'}</dd>
              <dt>当时依据</dt>
              <dd>{visit.evidenceAtTime.join('\n') || '未提供'}</dd>
              <dt>原处方或计划</dt>
              <dd>{visit.prescriptionOrPlan || '未提供'}</dd>
              {visit.note && (
                <>
                  <dt>备注</dt>
                  <dd>{visit.note}</dd>
                </>
              )}
              {visit.divergenceNote && (
                <>
                  <dt>复核说明</dt>
                  <dd>{visit.divergenceNote}</dd>
                </>
              )}
              {visit.timestamp && (
                <>
                  <dt>转录时间</dt>
                  <dd>
                    <time dateTime={visit.timestamp}>{formatTime(visit.timestamp)}</time>
                  </dd>
                </>
              )}
            </dl>
          )}
          {visit.context && <p className={styles.context}>{visit.context}</p>}
        </li>
      ))}
    </ol>
  )
}

const metrics: { key: Metric; label: string; unit: string; self?: boolean }[] = [
  { key: 'sleep', label: '睡眠', unit: '小时' },
  { key: 'hr', label: '心率', unit: '次/分' },
  { key: 'hrv', label: 'HRV', unit: 'ms' },
  { key: 'breathing', label: '呼吸频率', unit: '次/分' },
  { key: 'steps', label: '步数', unit: '步' },
  { key: 'pain', label: '全身疼痛', unit: '/10', self: true },
  { key: 'stress', label: '压力', unit: '/10', self: true },
  { key: 'mood', label: '心情', unit: '/10', self: true },
]

function metricLabel(metric: (typeof metrics)[number], row: DailyRow) {
  if (metric.key === 'hr') {
    if (row.hrType === 'restingHeartRate') return '静息心率'
    if (!row.hrType) return '心率（类型未注）'
  }
  if (metric.key === 'hrv') {
    return row.hrvType && row.hrvType !== 'unspecified' ? 'HRV · ' + row.hrvType : 'HRV（类型未注）'
  }
  return metric.self ? metric.label + '自评' : metric.label
}

type Sample = { date: string; value: number }
type Series = { label: string; unit: string; samples: Sample[] }
const day = (date: string) => Date.parse(date) / 86_400_000

function Trend({ samples, end, unit, label }: Series & { end: number }) {
  const values = samples.map((sample) => sample.value)
  const low = Math.min(...values),
    high = Math.max(...values)
  const last = samples[samples.length - 1]
  const points = samples.map(({ date, value }) => ({
    x: 2 + (27 + day(date) - end) * 4,
    y: low === high ? 13 : 23 - (20 * (value - low)) / (high - low),
  }))
  return (
    <li>
      <span>{label}</span>
      <svg viewBox="0 0 112 26" aria-hidden="true" focusable="false">
        {points.map(({ x, y }, i) => {
          const previous = points[i - 1]
          return (
            <g key={x}>
              {previous && x - previous.x === 4 && (
                <line
                  x1={previous.x}
                  y1={previous.y}
                  x2={x}
                  y2={y}
                  stroke="currentColor"
                  strokeWidth="1.25"
                />
              )}
              <circle cx={x} cy={y} r="1.45" fill="currentColor" />
            </g>
          )
        })}
      </svg>
      <span>
        <span className={styles.srOnly}>末次记录</span>
        <strong>{last.value}</strong> {unit}
        <small>{last.date}</small>
      </span>
      <span>
        <span className={styles.srOnly}>范围</span>
        {low === high ? low : low + '–' + high} {unit}
        <small>{samples.length} 天有值</small>
      </span>
    </li>
  )
}

function DailySection({ rows, demo }: Pick<DoctorBrief, 'rows' | 'demo'>) {
  if (!rows.length) return null
  const sorted = [...rows].sort((a, b) => a.date.localeCompare(b.date))
  const end = day(sorted[sorted.length - 1].date)
  const series = metrics.flatMap((metric) => {
    const groups = new Map<string, Sample[]>()
    for (const row of sorted) {
      const value = row[metric.key]
      if (value == null || !Number.isFinite(value)) continue
      const label = metricLabel(metric, row)
      if (!groups.has(label)) groups.set(label, [])
      groups.get(label)!.push({ date: row.date, value })
    }
    return Array.from(groups, ([label, samples]) => ({ label, samples, unit: metric.unit }))
  })
  if (!series.length) return null
  return (
    <section className={styles.section}>
      <h2>近 28 日记录</h2>
      <p className={styles.fine}>
        {demo ? '全部数值为模拟。' : '未附采集来源，无法核实哪些数值来自设备实测。'}
        各行按自身范围绘制，缺失日期留空。
        {sorted.some((row) => row.pain != null) && '全身疼痛与就诊时的局部疼痛分开记录。'}
        {sorted.some((row) => row.mood != null) && '心情分数越高，自评越积极。'}
      </p>
      <div className={styles.trendHead} aria-hidden>
        <span>指标</span>
        <span>逐日变化</span>
        <span>末次记录</span>
        <span>范围</span>
      </div>
      <ul className={styles.trends} aria-label="各指标末次记录与取值范围">
        {series.map((group) => (
          <Trend key={group.label} {...group} end={end} />
        ))}
      </ul>
      <More label="逐日数值">
        <table className={styles.daily} aria-label="逐日数值，空白表示缺失">
          <thead>
            <tr>
              <th scope="col">日期</th>
              {series.map(({ label, unit }) => (
                <th key={label} scope="col">
                  {label}
                  <br />
                  {unit}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((row) => (
              <tr key={row.date}>
                <th scope="row">{row.date}</th>
                {series.map(({ label, samples, unit }) => {
                  const sample = samples.find((value) => value.date === row.date)
                  return (
                    <td key={label}>
                      {sample && (
                        <>
                          <span>{label} </span>
                          {sample.value}
                          <span>{unit}</span>
                        </>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </More>
    </section>
  )
}

export default function DoctorView({ brief, scene, expiresAt, preview }: DoctorViewProps) {
  const [message, setMessage] = useState('')
  const snapshot = visibleBrief(brief)
  const { redacted, demo, region, records, findings } = snapshot
  const latestFirst = [...records].reverse()

  function download() {
    try {
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(snapshot, null, 2)], { type: 'application/json' }),
      )
      try {
        const link = document.createElement('a')
        link.href = url
        link.download = 'alter-ego-brief' + (demo ? '-demo' : '') + (redacted ? '-redacted' : '') + '.json'
        link.click()
        setMessage('已请求下载，请妥善保管离线副本。')
      } finally {
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      }
    } catch {
      setMessage('导出未成功，请检查浏览器下载权限后重试。')
    }
  }

  const byId = new Map(records.map((record) => [record.id, record]))
  const reviews = findings.map((finding) => {
    const references = finding.recordIds
      .map((id) => byId.get(id))
      .filter((record): record is Visit => !!record)
    return (
      <article key={finding.id} className={styles.finding} data-kind={finding.kind}>
        <h3>
          {finding.title}{' '}
          <span>
            · {finding.regionLabel} · {finding.kind === 'manual' ? '人工标记' : '规则比对'}
          </span>
        </h3>
        <p>{finding.detail}</p>
        {finding.question && <p className={styles.question}>{finding.question}</p>}
        {references.length > 0 && (
          <p className={styles.fine}>
            依据　{references.map((v) => [v.date, v.institution].filter(Boolean).join(' ')).join('、')}
          </p>
        )}
      </article>
    )
  })

  return (
    <div className={styles.sheet} role="region" aria-label="只读就诊摘要" tabIndex={0}>
      <div className={styles.page}>
        <header className={styles.header}>
          <div>
            <div className={styles.title}>
              <span className={styles.brand}>ALTER EGO</span>
              <h1>就诊摘要</h1>
              <span className={styles.lock}>
                <LockKeyhole size={14} aria-hidden />
                {preview ? '只读预览' : '只读'}
              </span>
            </div>
            <div className={styles.meta}>
              <strong>{demo ? '模拟数据' : '个人转录'}</strong>
              <span>{redacted ? '已脱敏' : '未脱敏'}</span>
              {expiresAt && <time dateTime={expiresAt}>{formatTime(expiresAt)} 到期</time>}
            </div>
          </div>
          {(typeof window === 'undefined' || window.location.host !== '127.0.0.1:18739') && (
            <div className={styles.tools}>
              <div className={styles.actions}>
                <button type="button" onClick={() => window.print()}>
                  <Printer size={16} aria-hidden />
                  打印摘要
                </button>
                <button type="button" onClick={download}>
                  <Download size={16} aria-hidden />
                  导出 JSON
                </button>
              </div>
              <p role="status">{message || '打印时请关闭页眉和页脚，避免附带链接。'}</p>
            </div>
          )}
        </header>

        <div className={styles.layout}>
          <aside className={styles.locator}>
            <div className={styles.position}>
              <MapPin size={17} aria-hidden />
              主诉定位 <strong>{region.label}</strong>
            </div>
            <div className={styles.stage}>{scene}</div>
            <p className={styles.fine}>部位仅供定位，不能据此判定病灶。</p>
          </aside>
          <div className={styles.report}>
            <div className={styles.overview}>
              <p>{snapshot.summary}</p>
              <p className={styles.fine}>
                {demo ? '演示档案中的就诊、数值和线索均为模拟。' : '就诊记录由个人转录，未经医院签章核验。'}
                线索仅供核对，不能代替临床判断。
              </p>
            </div>
            {reviews.length > 0 && (
              <section className={styles.section}>
                <h2>待复核线索</h2>
                {reviews[0]}
                {reviews.length > 1 && (
                  <More label={`其余 ${reviews.length - 1} 条线索`}>{reviews.slice(1)}</More>
                )}
              </section>
            )}
            {records.length > 0 && (
              <section className={styles.section}>
                <h2>
                  就诊时间线 <span>共 {snapshot.versionCount} 版 · 仅列各次最新版，最近在前</span>
                </h2>
                {redacted && (
                  <p className={styles.fine}>机构已使用代号，诊断、依据、处方和备注原文已隐藏。</p>
                )}
                <Timeline records={latestFirst.slice(0, 3)} redacted={redacted} demo={demo} />
                {records.length > 3 && (
                  <More label={`更早的 ${records.length - 3} 次就诊`}>
                    <Timeline records={latestFirst.slice(3)} redacted={redacted} demo={demo} />
                  </More>
                )}
              </section>
            )}
            <DailySection rows={snapshot.rows} demo={demo} />
            <section className={styles.section}>
              <h2>复核方法与局限</h2>
              <p>{snapshot.method}</p>
              <p>{snapshot.limits}</p>
              <p className={styles.fine}>纸质和下载副本不会随分享链接失效，请妥善保管。</p>
            </section>
          </div>
        </div>
      </div>
    </div>
  )
}
