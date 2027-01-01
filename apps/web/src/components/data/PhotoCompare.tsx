'use client'

import { useEffect, useId, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import {
  ArrowLeft,
  ChevronsLeftRight,
  Columns2,
  ImageOff,
  ImagePlus,
  LocateFixed,
  Plus,
  RotateCcw,
  ScanLine,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react'
import styles from './PhotoCompare.module.css'

type Photo = { id: string; date: string; regionId: string; url: string }
type Region = { id: string; label: string }
export type PhotoCompareProps = {
  photos: Photo[]
  regions: Region[]
  onUpload: (file: File, date: string, regionId: string) => Promise<void>
  onDelete: (id: string) => Promise<void>
  onFocus: (regionId: string) => void
}

const MAX_SIZE = 20 * 1024 * 1024
const ACCEPT = '.jpeg,.jpg,.png,.webp,.bmp,.tiff,.tif'
const FORMATS = 'JPG、PNG、WebP、BMP、TIFF'

function localToday() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function photoIssue(file: File) {
  if (!file.size) return '文件为空，请重新选择。'
  if (file.size > MAX_SIZE) return '照片超过 20 MiB，请缩小后重新选择。'
  if (!/\.(jpe?g|png|webp|bmp|tiff?)$/i.test(file.name)) return '请选择 ' + FORMATS + ' 静态照片。'
  return ''
}

function formatSize(file: File) {
  if (file.size < 1024) return file.size + ' B'
  if (file.size < 1048576) return Math.ceil(file.size / 1024) + ' KiB'
  return (file.size / 1048576).toFixed(2) + ' MiB'
}

function ImportPhoto({
  region,
  first,
  busy,
  save,
  onDraft,
}: {
  region: Region
  first: boolean
  busy: boolean
  save: (file: File, date: string) => Promise<void>
  onDraft: (selected: boolean) => void
}) {
  const [file, setFile] = useState<File>()
  const [date, setDate] = useState('')
  const [today, setToday] = useState('')
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState('')
  const [dragOver, setDragOver] = useState(false)
  useEffect(() => {
    const localDate = localToday()
    setDate(localDate)
    setToday(localDate)
  }, [])
  useEffect(() => {
    setConsent(false)
  }, [region.id])

  function clearFile() {
    setFile(undefined)
    setConsent(false)
    setError('')
    onDraft(false)
  }

  function selectFile(files: FileList | null) {
    if (busy || !files?.length) return
    const issue = files.length > 1 ? '每次请选择一张照片。' : photoIssue(files[0])
    setError(issue)
    setFile(issue ? undefined : files[0])
    setConsent(false)
    onDraft(!issue)
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !consent || !file || !date || date > localToday()) return
    setError('')
    try {
      await save(file, date)
      clearFile()
    } catch {
      setError('未能导入。请检查本机服务和照片格式，确保每边为 16 至 16384 像素。')
    }
  }

  return (
    <form className={styles.importForm} onSubmit={submit}>
      <label
        className={styles.picker}
        data-drag={dragOver}
        onDragOver={(event) => {
          event.preventDefault()
          if (!busy) setDragOver(true)
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(event) => {
          event.preventDefault()
          setDragOver(false)
          selectFile(event.dataTransfer.files)
        }}
      >
        <input
          type="file"
          aria-label="选择本人照片"
          accept={ACCEPT}
          disabled={busy}
          onChange={(event) => {
            selectFile(event.currentTarget.files)
            event.currentTarget.value = ''
          }}
        />
        <ImagePlus aria-hidden size={31} strokeWidth={1.6} />
        <strong aria-live="polite">{file ? file.name : first ? '选择第一张参考照' : '选择新的对比照'}</strong>
        <span>{file ? formatSize(file) + ' · 点击更换' : '点击选择或拖入照片 · 单张不超过 20 MiB'}</span>
        {!file && <span>{FORMATS}</span>}
      </label>
      <div className={styles.dateRow}>
        <label>
          拍摄日期
          <input
            type="date"
            value={date}
            required
            disabled={busy}
            max={today}
            onFocus={() => setToday(localToday())}
            onChange={(event) => setDate(event.target.value)}
          />
        </label>
        <p>请选择 3600 万像素以内的静态照片。保存时会移除拍摄位置等元数据，画面中的身份信息仍会保留。</p>
      </div>
      <label className={styles.consent}>
        <input
          type="checkbox"
          checked={consent}
          disabled={busy || !file}
          onChange={(event) => setConsent(event.target.checked)}
        />
        我确认这是本人的照片，授权在本机保存并用于对比。
      </label>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      <div className={styles.actions}>
        {file && (
          <button type="button" disabled={busy} onClick={clearFile}>
            清除选择
          </button>
        )}
        <button
          type="submit"
          className={styles.primary}
          disabled={busy || !file || !date || date > today || !consent}
        >
          <ImagePlus aria-hidden size={16} />
          {busy ? '正在导入…' : '导入至' + region.label}
        </button>
      </div>
    </form>
  )
}

const ALIGNMENT = [
  { key: 'x', label: '水平', min: -75, max: 75, unit: '%' },
  { key: 'y', label: '垂直', min: -75, max: 75, unit: '%' },
  { key: 'scale', label: '缩放', min: 50, max: 250, unit: '%' },
  { key: 'rotate', label: '旋转', min: -45, max: 45, unit: '°' },
] as const
const INITIAL = { x: 0, y: 0, scale: 100, rotate: 0 }

function LocalPhoto({ photo, alt, transform }: { photo: Photo; alt: string; transform?: string }) {
  const [failed, setFailed] = useState(false)
  const [src, setSrc] = useState('')
  useEffect(() => {
    // Keep authorized image requests on this origin and out of the image optimizer.
    try {
      const address = new URL(photo.url, window.location.href)
      if (!photo.url || address.origin !== window.location.origin) setFailed(true)
      else setSrc(address.href)
    } catch {
      setFailed(true)
    }
  }, [photo.url])
  if (failed)
    return (
      <span role="alert" className={styles.imageError}>
        <ImageOff aria-hidden size={20} />
        {alt} 加载失败
      </span>
    )
  if (!src) return null
  return (
    <img
      src={src}
      alt={alt}
      draggable={false}
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      style={{ transform }}
    />
  )
}

function Viewer({
  a,
  b,
  region,
  split,
  setSplit,
}: {
  a: Photo
  b?: Photo
  region: Region
  split: boolean
  setSplit: (value: boolean) => void
}) {
  const [position, setPosition] = useState(50)
  const [editing, setEditing] = useState(false)
  const [alignment, setAlignment] = useState(INITIAL)
  const controlsId = useId()
  const { x, y, scale, rotate } = alignment
  const transform = `translate(${x}%, ${y}%) rotate(${rotate}deg) scale(${scale / 100})`
  return (
    <>
      {b && (
        <div className={styles.viewBar}>
          <div role="group" aria-label="对比方式" className={styles.modes}>
            <button type="button" aria-pressed={!split} onClick={() => setSplit(false)}>
              <Columns2 aria-hidden size={15} />
              并排
            </button>
            <button type="button" aria-pressed={split} onClick={() => setSplit(true)}>
              <ScanLine aria-hidden size={15} />
              滑动
            </button>
          </div>
          <button
            type="button"
            aria-expanded={editing}
            aria-controls={controlsId}
            onClick={() => setEditing(!editing)}
          >
            <SlidersHorizontal aria-hidden size={15} />
            {editing ? '收起对齐' : '对齐 B'}
          </button>
        </div>
      )}
      <div className={styles.stage} data-split={split} data-single={!b} data-grid={editing}>
        <div
          className={styles.frame}
          style={split ? { clipPath: `inset(0 ${100 - position}% 0 0)` } : undefined}
        >
          <LocalPhoto key={a.url} photo={a} alt={`A · ${region.label} · ${a.date}`} />
        </div>
        {b && (
          <div className={styles.frame} style={split ? { clipPath: `inset(0 0 0 ${position}%)` } : undefined}>
            <LocalPhoto key={b.url} photo={b} alt={`B · ${region.label} · ${b.date}`} transform={transform} />
          </div>
        )}
        {split && b && (
          <>
            <span className={styles.divider} aria-hidden style={{ left: position + '%' }}>
              <ChevronsLeftRight size={20} />
            </span>
            <input
              className={styles.split}
              type="range"
              min="0"
              max="100"
              value={position}
              aria-label="滑动分割线"
              aria-valuetext={`左侧 A ${position}%，右侧 B ${100 - position}%`}
              onChange={(event) => setPosition(event.target.valueAsNumber)}
            />
          </>
        )}
      </div>
      {b && (
        <div id={controlsId} className={styles.adjust} hidden={!editing}>
          {ALIGNMENT.map(({ key, label, min, max, unit }) => (
            <label key={key}>
              {label}
              <input
                aria-label={'B 照片' + label}
                type="range"
                min={min}
                max={max}
                value={alignment[key]}
                aria-valuetext={alignment[key] + unit}
                onChange={(event) => setAlignment({ ...alignment, [key]: event.target.valueAsNumber })}
              />
              <span>
                {alignment[key]}
                {unit}
              </span>
            </label>
          ))}
        </div>
      )}
      {b && (editing || alignment !== INITIAL) && (
        <div className={styles.viewBar}>
          <span>对齐仅影响本次查看</span>
          <button type="button" onClick={() => setAlignment(INITIAL)}>
            <RotateCcw aria-hidden size={14} />
            重置对齐
          </button>
        </div>
      )}
    </>
  )
}

function Comparison({
  photos,
  region,
  busy,
  remove,
  newId,
}: {
  photos: Photo[]
  region: Region
  busy: boolean
  remove: (id: string) => Promise<void>
  newId?: string
}) {
  const [selection, setSelection] = useState<string[]>([])
  const [split, setSplit] = useState(false)
  const [pendingId, setPendingId] = useState('')
  const [error, setError] = useState(false)
  const a = photos.find((photo) => photo.id === selection[0]) ?? photos[0]
  const b =
    photos.find((photo) => photo.id === (selection[1] ?? newId) && photo.id !== a.id) ??
    photos
      .slice()
      .reverse()
      .find((photo) => photo.id !== a.id)
  const pair = [a, b]
  const pending = pair.find((photo) => photo && photo.id === pendingId)
  const counts = new Map<string, number>()
  const labels = photos.map(({ date }) => {
    const sequence = (counts.get(date) ?? 0) + 1
    counts.set(date, sequence)
    return sequence
  })
  function dateLabel(index: number) {
    const date = photos[index].date
    return counts.get(date) === 1 ? date : `${date} · ${labels[index]}`
  }

  async function confirmDelete() {
    if (!pending || busy) return
    setError(false)
    try {
      await remove(pending.id)
      setPendingId('')
    } catch {
      setError(true)
    }
  }

  return (
    <>
      <div className={styles.dateOptions}>
        {pair.map((photo, index) => {
          if (!photo) return null
          const side = index === 0 ? 'A' : 'B'
          return (
            <div key={side}>
              <div className={styles.photoLabel}>
                <strong>{index === 0 ? 'A · 参考照' : 'B · 对比照'}</strong>
                <button
                  type="button"
                  aria-label={`删除照片 ${side} · ${photo.date}`}
                  disabled={!!pending || busy}
                  onClick={() => {
                    setPendingId(photo.id)
                    setError(false)
                  }}
                >
                  <Trash2 aria-hidden size={15} />
                </button>
              </div>
              <select
                aria-label={side + ' 拍摄日期'}
                value={photo.id}
                disabled={!b || !!pending || busy}
                onChange={(event) => {
                  const id = event.target.value
                  const occupied = id === pair[1 - index]?.id
                  if (occupied && b) setSelection([b.id, a.id])
                  else setSelection(index === 0 ? [id, b?.id ?? ''] : [a.id, id])
                }}
              >
                {photos.map((item, i) => (
                  <option key={item.id} value={item.id}>
                    {dateLabel(i)}
                  </option>
                ))}
              </select>
            </div>
          )
        })}
        {!b && <p>再导入一张同部位的照片，就能对比两次记录。</p>}
      </div>
      {pending && (
        <div role="group" aria-label="确认删除" className={styles.confirm}>
          <p>
            确定删除{region.label}的 {pending.id === a.id ? 'A' : 'B'} 照片（
            {dateLabel(photos.indexOf(pending))}）？删除后无法撤销。
          </p>
          {error && (
            <p role="alert" className={styles.error}>
              删除失败，请检查本机服务后重试。
            </p>
          )}
          <button type="button" autoFocus disabled={busy} onClick={() => setPendingId('')}>
            取消
          </button>
          <button type="button" className={styles.danger} disabled={busy} onClick={confirmDelete}>
            {busy ? '正在删除…' : '确认删除'}
          </button>
        </div>
      )}
      <Viewer
        key={JSON.stringify([a.id, b?.id])}
        a={a}
        b={b}
        region={region}
        split={!!b && split}
        setSplit={setSplit}
      />
    </>
  )
}

export default function PhotoCompare({ photos, regions, onUpload, onDelete, onFocus }: PhotoCompareProps) {
  const [regionId, setRegionId] = useState('')
  const [importing, setImporting] = useState(false)
  const [draft, setDraft] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [added, setAdded] = useState<{ date: string; previous: Set<string> }>()
  const groups = useMemo(() => {
    const byRegion = new Map(
      regions.map((region) => [region.id, { ...region, photos: [] as Photo[], available: true }]),
    )
    for (const photo of photos) {
      if (!byRegion.has(photo.regionId)) {
        // A renamed or unavailable anatomical anchor should not prevent deletion.
        byRegion.set(photo.regionId, {
          id: photo.regionId,
          label: '未关联部位',
          photos: [],
          available: false,
        })
      }
      byRegion.get(photo.regionId)!.photos.push(photo)
    }
    for (const group of byRegion.values()) {
      group.photos.sort((left, right) => left.date.localeCompare(right.date))
    }
    return Array.from(byRegion.values()).sort(
      (left, right) => Number(!!right.photos.length) - Number(!!left.photos.length),
    )
  }, [regions, photos])
  const region = groups.find((group) => group.id === regionId) ?? groups[0]
  if (!region)
    return (
      <p role="status" className={styles.hint}>
        暂无可关联的分身部位，请先加载解剖目录。
      </p>
    )
  const showImport = (importing || region.photos.length === 0) && region.available
  const newPhoto =
    added && region.photos.find((photo) => photo.date === added.date && !added.previous.has(photo.id))

  async function save(file: File, date: string) {
    setBusy(true)
    setMessage('')
    try {
      await onUpload(file, date, region.id)
      setAdded({ date, previous: new Set(region.photos.map((photo) => photo.id)) })
      setRegionId(region.id)
      setMessage('照片已导入。')
      setImporting(false)
    } finally {
      setBusy(false)
    }
  }

  async function remove(id: string) {
    setBusy(true)
    setMessage('')
    try {
      await onDelete(id)
      setAdded(undefined)
      setRegionId(region.id)
      setMessage('照片已删除。')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className={styles.root} aria-label="体态与皮肤照片对比" aria-busy={busy}>
      <div className={styles.toolbar}>
        <label>
          拍摄部位
          <select
            value={region.id}
            disabled={busy}
            onChange={(event) => {
              setRegionId(event.target.value)
              const available = groups.some((group) => group.id === event.target.value && group.available)
              setImporting(available && draft)
              if (!available) setDraft(false)
              setAdded(undefined)
              setMessage('')
            }}
          >
            {groups.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
                {item.photos.length ? ' · ' + item.photos.length + ' 张' : ''}
              </option>
            ))}
          </select>
        </label>
        <button type="button" disabled={busy || !region.available} onClick={() => onFocus(region.id)}>
          <LocateFixed aria-hidden size={16} />
          分身定位
        </button>
        {!!region.photos.length && region.available && (
          <button
            type="button"
            className={importing ? undefined : styles.primary}
            disabled={busy}
            onClick={() => {
              setImporting(!importing)
              setDraft(false)
              setMessage('')
            }}
          >
            {importing ? <ArrowLeft aria-hidden size={16} /> : <Plus aria-hidden size={16} />}
            {importing ? '返回查看' : '导入照片'}
          </button>
        )}
      </div>
      <p className={styles.hint}>对比时请尽量保持光线、拍摄角度和距离一致。照片仅供个人观察，不用于诊断。</p>
      {message && (
        <p role="status" className={styles.message}>
          {message}
        </p>
      )}
      {showImport ? (
        <ImportPhoto
          region={region}
          first={!region.photos.length}
          busy={busy}
          save={save}
          onDraft={setDraft}
        />
      ) : (
        <Comparison
          key={region.id}
          photos={region.photos}
          region={region}
          busy={busy}
          remove={remove}
          newId={newPhoto?.id}
        />
      )}
    </section>
  )
}
