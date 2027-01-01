'use client'

import { useEffect, useId, useMemo, useRef, useState } from 'react'
import {
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  FileUp,
  Images,
  Info,
  LoaderCircle,
  MonitorCheck,
  TriangleAlert,
  Watch,
} from 'lucide-react'
import styles from './ImportPanel.module.css'

export type Row = {
  date: string
  hr?: number
  hrv?: number
  sleep?: number
  stress?: number
  pain?: number
  steps?: number
  mood?: number
  breathing?: number
  hrvType?: string
  hrType?: string
  source?: string
  sources?: Record<string, string>
  sampleCounts?: Record<string, number>
}

export type Preview = {
  token: string
  kind: 'series' | 'report' | 'photo'
  rows: Row[]
  text: string
  markers: {
    name: string
    value: string
    unit: string
    regionId: string
    source: string
    line: string
    method: string
  }[]
  warnings: string[]
  source: string
  isSynthetic?: boolean
}

type Props = {
  onPreview: (file: File) => Promise<Preview>
  onCommit: (token: string, replace: boolean, selected: number[], date: string) => Promise<void>
  onPhotos: () => void
  demo: boolean
  existingDates: string[]
}

type View =
  | { step: 'pick' }
  | { step: 'read'; name: string }
  | { step: 'review'; name: string; data: Preview }
  | { step: 'done'; name: string; message: string }

const limits: Record<string, number> = {
  csv: 32,
  tsv: 32,
  json: 12,
  xml: 64,
  zip: 64,
  pdf: 20,
  jpg: 20,
  jpeg: 20,
  png: 20,
  webp: 20,
  bmp: 20,
  tif: 20,
  tiff: 20,
}
const accept = Object.keys(limits)
  .map((ext) => `.${ext}`)
  .join(',')
const daysPerPage = 5
const firstDay = '1900-01-01'
const regionNames = new Map([
  ['heart', '心脏'],
  ['lungs', '肺'],
  ['kidneys', '肾脏'],
  ['liver', '肝脏'],
  ['stomach', '胃'],
])

function localToday() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

function dateIssue(date: string) {
  if (!date) return '请选择报告日期。'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date > localToday()) return '报告日期不能晚于今天。'
  if (date < firstDay) return '报告日期不能早于 1900 年 1 月 1 日。'
  return ''
}

function FilePicker({ read, onPhotos }: { read: (files: FileList) => void; onPhotos: Props['onPhotos'] }) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  return (
    <>
      <input
        hidden
        type="file"
        ref={fileInput}
        accept={accept}
        aria-label="本地资料文件"
        onChange={(event) => {
          const input = event.currentTarget
          if (input.files?.length) read(input.files)
          input.value = ''
        }}
      />
      <button
        type="button"
        className={styles.drop}
        data-dragging={dragging}
        aria-label="选择本地文件"
        onClick={() => fileInput.current?.click()}
        onDragOver={(event) => {
          event.preventDefault()
          event.dataTransfer.dropEffect = 'copy'
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault()
          setDragging(false)
          read(event.dataTransfer.files)
        }}
      >
        <FileUp size={31} strokeWidth={1.6} aria-hidden />
        <strong>{dragging ? '松开文件以预览' : '选择文件或拖到这里'}</strong>
        <span>每次一份，预览并确认后才会写入档案</span>
      </button>
      <div className={styles.formats}>
        <div>
          <Watch size={20} aria-hidden />
          <div>
            <strong>穿戴与日记录</strong>
            <p>CSV / TSV、JSON、Apple 健康 XML 或 ZIP</p>
          </div>
          <a href="/api/sample/series" download>
            <Download size={15} aria-hidden />
            数据样例
          </a>
        </div>
        <div>
          <FileText size={20} aria-hidden />
          <div>
            <strong>体检报告</strong>
            <p>PDF 或报告图片，支持本机文字识别（OCR）</p>
          </div>
          <a href="/api/sample/report" download>
            <Download size={15} aria-hidden />
            报告样例
          </a>
        </div>
      </div>
      <details className={styles.details}>
        <summary>文件大小与格式要求</summary>
        <p>
          CSV / TSV 最大 32 MiB，JSON 最大 12 MiB。Apple 健康 XML 或 ZIP 最大 64 MiB，压缩包内的导出 XML 最大
          256 MiB。
        </p>
        <p>
          PDF 最多 20 页。支持 JPG、PNG、WebP、BMP 和 TIFF 静态图片，最多 3600 万像素。报告文件最大 20 MiB。
        </p>
      </details>
      <button type="button" className={styles.photoLink} onClick={onPhotos}>
        <Images size={20} aria-hidden />
        对比不同时期的体态或皮肤照片
        <ArrowRight size={17} aria-hidden />
      </button>
    </>
  )
}

function DailyMetrics({ row }: { row: Row }) {
  const hrv = row.hrvType && row.hrvType !== 'unspecified' ? `HRV (${row.hrvType})` : 'HRV'
  const hr = row.hrType === 'restingHeartRate' ? '静息心率' : row.hrType === 'heartRate' ? '日均心率' : '心率'
  const values: [string, number | undefined, string][] = [
    ['睡眠', row.sleep, '小时'],
    [hr, row.hr, '次/分'],
    [hrv, row.hrv, 'ms'],
    ['呼吸', row.breathing, '次/分'],
    ['步数', row.steps, '步'],
    ['自述压力', row.stress, '/10'],
    ['自述疼痛', row.pain, '/10'],
    ['自述心情', row.mood, '/10'],
  ]
  return (
    <div className={styles.metrics}>
      {values.map(([label, value, unit]) =>
        value == null ? null : (
          <span key={label}>
            {label} <b>{value}</b> {unit}
          </span>
        ),
      )}
    </div>
  )
}

function SeriesReview({
  rows,
  previous,
  replace,
  setReplace,
}: {
  rows: Row[]
  previous: Set<string>
  replace: boolean
  setReplace: (value: boolean) => void
}) {
  const groupId = useId()
  const [onlyOverlap, setOnlyOverlap] = useState(false)
  const [page, setPage] = useState(0)
  const sorted = useMemo(() => [...rows].sort((a, b) => b.date.localeCompare(a.date)), [rows])
  const overlap = useMemo(() => sorted.filter((row) => previous.has(row.date)), [previous, sorted])
  const visible = onlyOverlap && overlap.length ? overlap : sorted
  const pageCount = Math.ceil(visible.length / daysPerPage)
  const current = Math.min(page, pageCount - 1)
  const start = current * daysPerPage
  const choices = useMemo(
    () =>
      pageCount > 10 &&
      Array.from({ length: pageCount }, (_, index) => (
        <option key={index} value={index}>
          第 {index + 1} 页 · {visible[index * daysPerPage].date}
        </option>
      )),
    [pageCount, visible],
  )

  return (
    <>
      <div className={styles.summary}>
        <strong>{rows.length} 天记录</strong>
        <span>
          {sorted[sorted.length - 1].date}
          {sorted.length > 1 && ` 至 ${sorted[0].date}`}
        </span>
      </div>
      {overlap.length > 0 && (
        <fieldset className={styles.merge}>
          <legend>重叠 {overlap.length} 天，如何处理同一天的重复指标？</legend>
          <label>
            <input type="radio" name={groupId} checked={!replace} onChange={() => setReplace(false)} />
            保留原值，只补缺项
          </label>
          <label>
            <input type="radio" name={groupId} checked={replace} onChange={() => setReplace(true)} />
            用文件值覆盖重复指标
          </label>
        </fieldset>
      )}
      <div className={styles.tableScroll} key={start + ':' + onlyOverlap} tabIndex={0}>
        <table className={styles.table} aria-label="按日期预览导入数据">
          <thead>
            <tr>
              <th scope="col">日期</th>
              <th scope="col">文件中的指标</th>
            </tr>
          </thead>
          <tbody>
            {visible.slice(start, start + daysPerPage).map((row) => (
              <tr key={row.date}>
                <th scope="row">
                  {row.date}
                  {previous.has(row.date) && <span>已有记录</span>}
                </th>
                <td>
                  <DailyMetrics row={row} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className={styles.paging}>
        {overlap.length > 0 && overlap.length < rows.length && (
          <label>
            <input
              type="checkbox"
              checked={onlyOverlap}
              onChange={(event) => {
                setOnlyOverlap(event.target.checked)
                setPage(0)
              }}
            />
            只看重叠日期
          </label>
        )}
        {pageCount > 1 && (
          <div>
            <button
              type="button"
              aria-label="上一页"
              disabled={current === 0}
              onClick={() => setPage(current - 1)}
            >
              <ChevronLeft size={17} aria-hidden />
            </button>
            {choices ? (
              <select
                aria-label="跳转到预览页"
                value={current}
                onChange={(event) => setPage(Number(event.target.value))}
              >
                {choices}
              </select>
            ) : (
              <span aria-live="polite">
                {current + 1} / {pageCount}
              </span>
            )}
            <button
              type="button"
              aria-label="下一页"
              disabled={current + 1 === pageCount}
              onClick={() => setPage(current + 1)}
            >
              <ChevronRight size={17} aria-hidden />
            </button>
          </div>
        )}
      </div>
      {onlyOverlap && overlap.length > 0 && overlap.length < rows.length && (
        <p className={styles.explanation} role="status">
          筛选仅影响预览，确认后将导入文件中的全部 {rows.length} 天记录。
        </p>
      )}
    </>
  )
}

function ReportReview({
  data,
  date,
  setDate,
  selected,
  toggle,
}: {
  data: Preview
  date: string
  setDate: (value: string) => void
  selected: number[]
  toggle: (index: number) => void
}) {
  const today = localToday()
  const dateId = useId()
  const issue = dateIssue(date)
  return (
    <>
      <div className={styles.date}>
        <label htmlFor={dateId}>报告日期</label>
        <input
          type="date"
          id={dateId}
          required
          min={firstDay}
          max={today}
          value={date}
          aria-invalid={!!(date && issue)}
          aria-describedby={issue ? dateId + '-message' : undefined}
          onChange={(event) => setDate(event.target.value)}
        />
        <button type="button" onClick={() => setDate(localToday())}>
          今天
        </button>
      </div>
      {issue && (
        <p id={dateId + '-message'} className={date ? styles.error : styles.explanation} role="status">
          {issue}
        </p>
      )}
      <p className={styles.explanation}>
        {data.markers.length
          ? '请对照原件核对名称、数值和单位。保存时会保留提取的原文，只关联你勾选的指标。部位链接仅用于导航。'
          : '未提取到可关联的指标。核对后仍可保存提取的原文。'}
      </p>
      {data.markers.length > 0 && (
        <fieldset className={styles.markers}>
          <legend>
            核对后勾选{' '}
            <span aria-live="polite">
              已选 {selected.length} / {data.markers.length} 项
            </span>
          </legend>
          <div>
            {data.markers.map((marker, index) => (
              <label key={index}>
                <input type="checkbox" checked={selected.includes(index)} onChange={() => toggle(index)} />
                <span>
                  <strong>
                    {marker.name}{' '}
                    <b>
                      {marker.value} {marker.unit}
                    </b>
                  </strong>
                  <small>
                    {marker.source || marker.method}
                    {regionNames.has(marker.regionId) && ` · 可定位到${regionNames.get(marker.regionId)}`}
                  </small>
                  <span>{marker.line}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <details className={styles.details} open={!data.markers.length}>
        <summary>查看提取的原文</summary>
        <pre tabIndex={0}>{data.text}</pre>
      </details>
    </>
  )
}

function ImportSession({ demo, existingDates, onPreview, onCommit, onPhotos }: Props) {
  const [view, setView] = useState<View>({ step: 'pick' })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [replace, setReplace] = useState(false)
  const [date, setDate] = useState('')
  const [selected, setSelected] = useState<number[]>([])
  const request = useRef(0)
  const saveLock = useRef(false)
  const status = useRef<HTMLDivElement>(null)
  const previous = useMemo(() => new Set(existingDates), [existingDates])
  const profile = demo ? '演示档案' : '个人档案'

  useEffect(() => {
    if (view.step === 'review' || view.step === 'done') status.current?.focus()
  }, [view.step])

  function reset() {
    request.current++
    setView({ step: 'pick' })
    setError('')
    setReplace(false)
    setDate('')
    setSelected([])
  }

  async function read(files: FileList) {
    if (files.length !== 1) return setError('请一次选择一个文件。')
    const file = files[0]
    const extension = file.name.match(/\.([a-z0-9]+)$/i)?.[1].toLowerCase()
    const maxSize = extension && limits[extension]
    if (typeof maxSize !== 'number') return setError('不支持此文件格式。请查看下方的文件要求。')
    if (!file.size) return setError('这个文件是空的，请重新选择。')
    if (file.size > maxSize * 1024 * 1024) return setError(`文件过大，请选择不超过 ${maxSize} MiB 的文件。`)
    const id = ++request.current
    setError('')
    setView({ step: 'read', name: file.name })
    try {
      const data = await onPreview(file)
      if (id !== request.current) return
      if (data.isSynthetic && !demo) throw new Error('这份模拟样例仅供演示使用。请切换到演示档案后再导入。')
      if (data.kind === 'series') {
        if (!data.rows.length) throw new Error('没有可导入的日期和指标，请核对文件。')
        const today = localToday()
        const invalid = data.rows.find((row) => row.date < firstDay || row.date > today)
        if (invalid) throw new Error(`${invalid.date} 超出可导入范围，请使用 1900 年 1 月 1 日至今天的记录。`)
      }
      setView({ step: 'review', name: file.name, data })
    } catch (reason) {
      if (id !== request.current) return
      setView({ step: 'pick' })
      setError((reason instanceof Error && reason.message) || '无法预览文件，请核对格式后重试。')
    }
  }

  const data = view.step === 'review' ? view.data : undefined
  const isReport = data?.kind === 'report'
  const overwrite = !!(replace && data?.kind === 'series' && data.rows.some((row) => previous.has(row.date)))

  async function save() {
    if (view.step !== 'review' || !data || data.kind === 'photo' || saveLock.current) return
    if (isReport && dateIssue(date)) return
    saveLock.current = true
    setSaving(true)
    setError('')
    try {
      await onCommit(data.token, overwrite, isReport ? selected : [], isReport ? date : localToday())
      const message = isReport
        ? `已保存 ${date} 的报告原文${selected.length ? `，关联 ${selected.length} 项指标` : ''}。`
        : '日记录已按所选方式合并。'
      setView({ step: 'done', name: view.name, message })
    } catch (reason) {
      setError((reason instanceof Error && reason.message) || '保存失败，请重试。')
    } finally {
      saveLock.current = false
      setSaving(false)
    }
  }

  return (
    <div className={styles.panel}>
      <div className={styles.profile}>
        <MonitorCheck size={18} aria-hidden />
        <strong>本机处理 · {profile}</strong>
        <span>
          {demo ? '请使用模拟资料，个人档案不受影响。' : '仅写入个人档案，模拟样例请在演示档案中导入。'}
        </span>
      </div>
      {view.step === 'read' && (
        <div className={styles.state} role="status">
          <LoaderCircle size={28} className={styles.spinner} aria-hidden />
          <strong>正在本机读取文件</strong>
          <span>{view.name}</span>
          <p>较大的导出文件和扫描报告可能需要一些时间。</p>
          <button type="button" className={styles.secondary} onClick={reset}>
            返回选择
          </button>
        </div>
      )}
      {view.step === 'done' && (
        <div className={styles.state} role="status" ref={status} tabIndex={-1}>
          <Check size={28} aria-hidden />
          <strong>已写入{profile}</strong>
          <span>{view.name}</span>
          <p>{view.message}</p>
          <button type="button" className={styles.secondary} onClick={reset}>
            继续导入
          </button>
        </div>
      )}
      {view.step === 'review' && data && (
        <>
          <div className={styles.file} role="status" ref={status} tabIndex={-1}>
            <strong>{view.name}</strong>
            <span>{data.source && data.source !== view.name && `${data.source} · `}预览，尚未写入</span>
          </div>
          {data.warnings.length > 0 && (
            <div className={styles.warning}>
              <Info size={16} aria-hidden />
              <div>
                {data.warnings[0]}
                {data.warnings.length > 1 && (
                  <details>
                    <summary>另有 {data.warnings.length - 1} 条提醒</summary>
                    <ul>
                      {data.warnings.slice(1).map((warning, index) => (
                        <li key={index}>{warning}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            </div>
          )}
          <fieldset disabled={saving} className={styles.review}>
            {data.kind === 'series' && (
              <SeriesReview rows={data.rows} previous={previous} replace={replace} setReplace={setReplace} />
            )}
            {isReport && (
              <ReportReview
                data={data}
                date={date}
                setDate={setDate}
                selected={selected}
                toggle={(index) =>
                  setSelected((items) =>
                    items.includes(index)
                      ? items.filter((item) => item !== index)
                      : [...items, index].sort((a, b) => a - b),
                  )
                }
              />
            )}
            {data.kind === 'photo' && (
              <p className={styles.explanation}>
                未识别到报告文字。可前往照片对比，重新选择照片并确认保存。若这是报告，请换一张清晰的图片。
              </p>
            )}
          </fieldset>
        </>
      )}
      {error && (
        <div role="alert" className={styles.error}>
          <TriangleAlert size={17} aria-hidden />
          {error}
        </div>
      )}
      {view.step === 'pick' && <FilePicker read={read} onPhotos={onPhotos} />}
      {data && (
        <div className={styles.actions}>
          <button type="button" disabled={saving} className={styles.secondary} onClick={reset}>
            重新选择
          </button>
          {data.kind === 'photo' ? (
            <button type="button" className={styles.primary} onClick={onPhotos}>
              前往照片对比
            </button>
          ) : (
            <button
              type="button"
              className={styles.primary}
              disabled={saving || (isReport && !!dateIssue(date))}
              onClick={save}
            >
              {saving
                ? '正在保存…'
                : isReport
                  ? selected.length
                    ? `保存并关联 ${selected.length} 项`
                    : '仅保存原文'
                  : overwrite
                    ? '确认导入并覆盖重复指标'
                    : '确认导入'}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export default function ImportPanel(props: Props) {
  return <ImportSession key={props.demo ? 'demo' : 'personal'} {...props} />
}
