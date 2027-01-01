'use client'

import { useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronDown, CloudOff, LoaderCircle, Plus, ScanLine, X } from 'lucide-react'
import styles from './PhotoFit.module.css'

export type Section = { level: number; width: number; depth: number | null }
export type FitResult = {
  sections: Section[]
  warnings: string[]
  front: string
  side: string | null
}

export type PhotoFitProps = {
  value: Section[]
  onApply: (sections: Section[]) => void
  onPreview: (front: File, side: File | null) => Promise<FitResult>
  demo: boolean
  onSample?: () => Promise<FitResult>
}

type View = 'front' | 'side'
type LocalPhoto = { file: File; url: string; size: string }
const names = { front: '正面', side: '侧面' }
const locations: Record<number, string> = {
  94: '头部',
  82: '肩部',
  73: '胸部',
  62: '腰部',
  53: '髋部',
  42: '大腿',
  20: '小腿',
}
const formats = 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp'

function ratio(n: number | null) {
  return n == null ? '—' : (100 * n).toFixed(1) + '%'
}

function issue(file: File) {
  if (!file.size) return '文件为空，请重新选择。'
  if (file.size > 20 * 1024 * 1024) return '单张照片不能超过 20 MiB。'
  if (
    !/\.(jpe?g|png|webp)$/i.test(file.name) ||
    (file.type && !/^image\/(jpeg|png|webp)$/i.test(file.type))
  ) {
    return '请选择 JPG、PNG 或 WebP 照片。'
  }
  return ''
}

/** Original, synthetic pose guides. No photo or image service is required. */
function Guide({ view }: { view: View }) {
  return (
    <svg aria-hidden="true" width="48" height="68" viewBox="0 0 48 68" fill="none">
      <path d="M2 12V3h10m24 0h10v9M2 56v9h10m24 0h10v-9" stroke="#7caac8" strokeWidth="1.2" />
      {view === 'front' ? (
        <>
          <ellipse cx="24" cy="9" rx="3.75" ry="4.6" fill="currentColor" />
          <path
            d="M21 13.2q3 1.8 6 0l.8 2 4 1q1 .4 1.8 2.2l6.2 16q.8 2-1 2.4-1.4.3-2-1L31 23.7 30 29q2 8 .6 15l1.9 15.2 2.4 2.2q.5 1.4-1.5 1.4H29L24 39l-5 23.8h-4.4q-2 0-1.5-1.4l2.4-2.2L17.4 44Q16 37 18 29l-1-5.3-5.8 12.1q-.6 1.3-2 1-1.8-.4-1-2.4l6.2-16q.8-1.8 1.8-2.2l4-1Z"
            fill="currentColor"
          />
        </>
      ) : (
        <>
          <path
            d="M18.5 7q2-4 6-2 2 1 2 4l1.4 2H26l-.6 2.3-2 .2v2.2l4 2 11 1.2q3 .4 2.5 2.6-.3 1-2.5 1H27l.8 4.5-1.4 4.4 1 6-1.8 11-.7 10.8 4 2q1.7 1.5-1 1.7h-7l-1-13.2-3.3-12.5 1.5-7.2-.5-9.8 2-5.7-.2-2.3Q17 10 18.5 7"
            fill="currentColor"
          />
          <path d="m20 22 7 .5" stroke="#edf7fe" strokeLinecap="round" strokeWidth="1.2" />
        </>
      )}
    </svg>
  )
}

function Picker({
  view,
  photo,
  locked,
  choose,
}: {
  view: View
  photo?: LocalPhoto
  locked: boolean
  choose: (files: FileList | null) => void
}) {
  const [dragging, setDragging] = useState(false)
  const title = names[view] + '全身照'
  return (
    <div className={styles.pick} data-over={dragging} data-filled={!!photo}>
      <label
        onDragOver={(e) => {
          e.preventDefault()
          if (!locked) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          if (!locked) choose(e.dataTransfer.files)
        }}
      >
        <input
          type="file"
          accept={formats}
          disabled={locked}
          aria-label={title}
          onChange={(e) => {
            choose(e.currentTarget.files)
            e.currentTarget.value = ''
          }}
        />
        {photo ? <img src={photo.url} alt={title + '本机预览'} /> : <Guide view={view} />}
        <span>
          <b>
            {names[view]}
            {view === 'side' ? ' · 可选' : ' · 必选'}
          </b>
          <small>
            {photo ? (
              photo.size
            ) : (
              <>
                <Plus aria-hidden size={14} />
                选择照片
              </>
            )}
          </small>
        </span>
      </label>
      {photo && (
        <button type="button" disabled={locked} aria-label={'移除' + title} onClick={() => choose(null)}>
          <X size={15} />
        </button>
      )}
    </div>
  )
}

function Measurements({ sections }: { sections: Section[] }) {
  return (
    <details className={styles.measurements}>
      <summary>
        查看 {sections.length} 处比例 <ChevronDown size={14} />
      </summary>
      <table>
        <caption>各截面的宽度和厚度占身高的比例</caption>
        <thead>
          <tr>
            <th scope="col">位置</th>
            <th scope="col">正面宽度</th>
            <th scope="col">侧面厚度</th>
          </tr>
        </thead>
        <tbody>
          {sections.map((s) => (
            <tr key={s.level}>
              <th scope="row">{locations[Math.round(s.level * 100)] ?? ratio(s.level)}</th>
              <td>{ratio(s.width)}</td>
              <td>{ratio(s.depth)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>正面腿宽取左右单腿的平均值。表中是照片轮廓的估计值，不是实际身体尺寸。</p>
    </details>
  )
}

function check(result: FitResult) {
  const valid = (value: number) => Number.isFinite(value) && value > 0 && value < 1
  const mask = (value: string) => /^data:image\/png;base64,[A-Za-z0-9+/]+=*$/.test(value)
  return (
    result &&
    Array.isArray(result.sections) &&
    result.sections.length === 7 &&
    new Set(result.sections.map((s) => s.level)).size === 7 &&
    result.sections.every(
      (s) =>
        valid(s.level) &&
        valid(s.width) &&
        (result.side ? s.depth !== null && valid(s.depth) : s.depth === null),
    ) &&
    mask(result.front) &&
    (!result.side || mask(result.side)) &&
    Array.isArray(result.warnings)
  )
}

export default function PhotoFit({ value, onApply, onPreview, demo, onSample }: PhotoFitProps) {
  const [photos, setPhotos] = useState<Partial<Record<View, LocalPhoto>>>({})
  const [reading, setReading] = useState({ front: false, side: false })
  const [granted, consent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [problem, error] = useState('')
  const [result, setResult] = useState<FitResult | null>(null)
  const [synthetic, markSample] = useState(false)
  const [replace, editing] = useState(false)
  const [applied, markApplied] = useState(false)
  const ids = useRef({ front: 0, side: 0, job: 0 })
  const urls = useRef(new Map<View, string>())
  const intro = useId()

  useEffect(() => {
    const active = urls.current
    const jobs = ids.current
    return () => {
      jobs.job++
      jobs.front++
      jobs.side++
      active.forEach((url) => URL.revokeObjectURL(url))
      active.clear()
    }
  }, [])

  function release(view: View) {
    ids.current[view]++
    const url = urls.current.get(view)
    if (url) URL.revokeObjectURL(url)
    urls.current.delete(view)
    setPhotos((prev) => ({ ...prev, [view]: undefined }))
    setReading((prev) => ({ ...prev, [view]: false }))
  }

  function choose(view: View, files: FileList | null) {
    if (busy || files?.length === 0) return
    release(view)
    error('')
    consent(false)
    if (!files) return
    const file = files[0]
    const message = files.length === 1 ? issue(file) : '每个角度只能选择一张照片。'
    if (message) {
      error(names[view] + '照 · ' + message)
      return
    }

    const seq = ids.current[view]
    const url = URL.createObjectURL(file)
    urls.current.set(view, url)
    setReading((prev) => ({ ...prev, [view]: true }))
    const img = new Image()
    const fail = (why: string) => {
      if (seq !== ids.current[view]) return
      release(view)
      error(names[view] + '照 · ' + why)
    }
    img.onerror = () => fail('无法读取照片，请换一张清晰的静态图片。')
    img.onload = () => {
      if (seq !== ids.current[view]) return
      const { naturalWidth: w, naturalHeight: h } = img
      if (w < 240 || h < 480) return fail('照片至少要宽 240 像素、高 480 像素。')
      if (w * h > 32000000) return fail('照片超过 3200 万像素，请缩小后重试。')
      if (Math.max(w, h) > 16384 || w > 1.3 * h || w < 0.23 * h)
        return fail('请用竖幅全身照，避免过宽或过窄，单边最多 16384 像素。')
      setPhotos((prev) => ({ ...prev, [view]: { file, url, size: w + ' × ' + h } }))
      setReading((prev) => ({ ...prev, [view]: false }))
    }
    img.src = url
  }

  const checking = reading.front || reading.side
  const ready = !!photos.front && granted && !busy && !checking

  async function preview(sample: boolean) {
    if (busy || checking || (sample ? !demo || !onSample : !ready)) return
    const id = ++ids.current.job
    setBusy(true)
    error('')
    try {
      const fit = sample ? await onSample!() : await onPreview(photos.front!.file, photos.side?.file ?? null)
      if (id !== ids.current.job) return
      if (!check(fit)) throw new Error('没有取得可用轮廓，请检查取景后重试。')
      setResult(fit)
      markSample(sample)
      consent(false)
      release('front')
      release('side')
    } catch (e) {
      if (id === ids.current.job)
        error(e instanceof Error && e.message ? e.message : '未能提取轮廓，请按拍摄说明重试。')
    } finally {
      if (id === ids.current.job) setBusy(false)
    }
  }

  function resetEditor() {
    ids.current.job++
    release('front')
    release('side')
    setResult(null)
    consent(false)
    editing(false)
    error('')
  }

  const summary = !result && value.length > 0 && !replace
  const sections = result?.sections || value
  const hasDepth = sections.some((s) => s.depth != null)

  return (
    <section className={styles.fit} aria-labelledby={intro}>
      <div className={styles.title}>
        <h3 id={intro}>
          <ScanLine size={17} />
          照片拟合
        </h3>
        {summary && (
          <button type="button" onClick={() => editing(true)}>
            重新拟合
          </button>
        )}
        {!summary && value.length > 0 && (
          <button type="button" disabled={busy} onClick={resetEditor}>
            保留原比例
          </button>
        )}
        {demo && onSample && !result && !value.length && !photos.front && !photos.side && (
          <button type="button" disabled={busy || checking} onClick={() => void preview(true)}>
            试用合成样例
          </button>
        )}
      </div>
      {summary || result ? (
        <>
          <div className={styles.summary} role="status">
            {result && (
              <div className={styles.masks}>
                <img src={result.front} alt="正面轮廓" />
                {result.side && <img src={result.side} alt="侧面轮廓" />}
              </div>
            )}
            <div>
              <b>
                {summary ? (
                  <>
                    <Check size={15} />
                    {applied ? '已应用到草案' : '已使用照片比例'}
                  </>
                ) : synthetic ? (
                  '合成样例轮廓'
                ) : (
                  '核对全身轮廓'
                )}
              </b>
              {summary && (
                <p>{hasDepth ? '宽度和厚度分别取自正面与侧面。' : '只有正面照，厚度沿用参考模型。'}</p>
              )}
              {result && <p>请检查头脚和四肢是否完整。相邻截面会平滑过渡，超出模型范围的比例会受限。</p>}
              {result && !hasDepth && !result.warnings.some((w) => w.includes('厚度')) && (
                <p>只有正面照，厚度沿用参考模型。</p>
              )}
              {summary && applied && <p>点击「保存外观」后写入档案。</p>}
            </div>
          </div>
          {result && result.warnings.length > 0 && (
            <div className={styles.warnings}>
              {result.warnings.map((warning, i) => (
                <p key={i}>{warning}</p>
              ))}
            </div>
          )}
          <div className={styles.tools}>
            <Measurements sections={sections} />
            {summary && (
              <button
                type="button"
                className={styles.clear}
                onClick={() => {
                  onApply([])
                  markApplied(false)
                }}
              >
                清除拟合
              </button>
            )}
          </div>
          {result && (
            <div className={styles.actions}>
              <button type="button" className="quiet" onClick={() => setResult(null)}>
                重选照片
              </button>
              <button
                type="button"
                className="primary"
                onClick={() => {
                  onApply(result.sections)
                  markApplied(true)
                  resetEditor()
                }}
              >
                应用到分身
              </button>
            </div>
          )}
        </>
      ) : (
        <>
          <p className={styles.prompt}>穿合身衣物，单人全身入镜。头脚留边，双臂与躯干留出空隙。</p>
          <div className={styles.pair}>
            {(['front', 'side'] as const).map((view) => (
              <Picker
                key={view}
                view={view}
                photo={photos[view]}
                locked={busy}
                choose={(files) => choose(view, files)}
              />
            ))}
          </div>
          <details className={styles.tips}>
            <summary>
              拍摄说明 <ChevronDown size={14} />
              <span>单张 ≤ 20 MiB</span>
            </summary>
            <p>选对比明显的纯色背景，镜头放在腰高并保持水平。身体居中，约占画面高度的八成。</p>
            <p>
              正面双脚与肩同宽。侧面保持同一机位，双臂前伸，露出腰髋轮廓。只有正面照时，厚度沿用参考模型。
            </p>
            <p>支持 JPG、PNG、WebP 静态竖幅。至少 240 × 480 像素，上限 3200 万像素。</p>
          </details>
          {problem && (
            <p role="alert" className={styles.problem}>
              {problem}
            </p>
          )}
          <label className={styles.consent}>
            <input
              type="checkbox"
              checked={granted}
              disabled={busy || checking || !photos.front}
              onChange={(event) => consent(event.target.checked)}
            />
            <span>我同意在本机处理本人着装照片</span>
          </label>
          <button
            type="button"
            className={styles.run}
            disabled={!ready}
            aria-busy={busy}
            onClick={() => void preview(false)}
          >
            {busy ? <LoaderCircle size={16} className="spin" /> : <ScanLine size={16} />}
            {busy ? '正在本机提取轮廓…' : checking ? '正在读取照片…' : '提取轮廓'}
          </button>
        </>
      )}
      <p className={styles.privacy}>
        <CloudOff aria-hidden size={14} />
        <span>仅保存比例，原图不入档。不重建脸部或器官，不作医学测量。</span>
      </p>
    </section>
  )
}
