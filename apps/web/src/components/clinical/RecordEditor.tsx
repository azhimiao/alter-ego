'use client'

import { useId, useRef, useState, type FormEvent } from 'react'
import { FilePenLine, History, Info, Save } from 'lucide-react'
import type { ClinicalAuditEntry } from '../../../../../packages/shared-schema/src/twin-state'
import styles from './RecordEditor.module.css'

type Visit = Pick<
  ClinicalAuditEntry,
  'id' | 'date' | 'institution' | 'department' | 'diagnosis' | 'evidenceAtTime' | 'prescriptionOrPlan'
>
type Entry = Visit &
  Partial<Pick<ClinicalAuditEntry, 'longitudinalStatus' | 'divergenceNote'>> & {
    rootId?: string
    version?: number
    timestamp?: string
    source?: string
    regionId?: string
    symptomScore?: number
    note?: string
  }

type Region = { id: string; label: string }
export type RecordInput = Omit<Visit, 'id'> & {
  rootId: string | null
  regionId: string
  symptomScore?: number
  note: string
}

type Props = {
  records: Entry[]
  rootId: string | null
  regions: Region[]
  initialRegion: string
  onSave: (input: RecordInput) => Promise<void>
}

type Draft = Omit<RecordInput, 'rootId' | 'evidenceAtTime' | 'symptomScore'> & {
  evidenceAtTime: string
  symptomScore: string
}
type Problem = { field?: keyof Draft; message: string }
const labels = {
  date: '就诊日期',
  institution: '医疗机构',
  department: '科室',
  diagnosis: '诊断原文',
  evidenceAtTime: '就诊时的依据',
  prescriptionOrPlan: '原处方或计划',
  regionId: '关联部位',
  symptomScore: '该部位疼痛自评',
  note: '个人备注',
} satisfies Record<keyof Draft, string>
const historyLabels = { ...labels, review: '文字复核', source: '记录来源' }
type HistoryField = keyof typeof historyLabels
const limits = { institution: 80, department: 80, diagnosis: 400, prescriptionOrPlan: 600, note: 600 }
const required = ['date', 'institution', 'department', 'diagnosis'] as const

function localToday() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function recordedAt(value?: string) {
  if (!value || !Number.isFinite(Date.parse(value))) return '录入时间未记载'
  return new Date(value).toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

function toDraft(record?: Entry, initialRegion = ''): Draft {
  return {
    date: record?.date ?? '',
    institution: record?.institution ?? '',
    department: record?.department ?? '',
    diagnosis: record?.diagnosis ?? '',
    evidenceAtTime: record?.evidenceAtTime.join('\n') ?? '',
    prescriptionOrPlan: record?.prescriptionOrPlan ?? '',
    regionId: record ? (record.regionId ?? '') : initialRegion,
    symptomScore: record?.symptomScore?.toString() ?? '',
    note: record?.note ?? '',
  }
}

function historyValues(record: Entry) {
  const status =
    record.longitudinalStatus === 'resolved'
      ? '已复核'
      : record.longitudinalStatus === 'diverging_needs_review'
        ? '待复核'
        : ''
  return {
    ...toDraft(record),
    review: [status, record.divergenceNote].filter(Boolean).join('\n'),
    source: record.source || '个人转录',
  }
}

function bodyOf(draft: Draft) {
  return {
    date: draft.date,
    institution: draft.institution.trim(),
    department: draft.department.trim(),
    diagnosis: draft.diagnosis.trim(),
    evidenceAtTime: draft.evidenceAtTime
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean),
    prescriptionOrPlan: draft.prescriptionOrPlan.trim(),
    regionId: draft.regionId,
    ...(draft.symptomScore.trim() ? { symptomScore: Number(draft.symptomScore) } : {}),
    note: draft.note.trim(),
  }
}

function validate(draft: Draft): Problem | null {
  for (const field of required) {
    if (!draft[field].trim()) return { field, message: `请填写${labels[field]}。` }
  }
  const body = bodyOf(draft)
  const day = new Date(body.date + 'T00:00:00Z')
  if (
    !Number.isFinite(day.getTime()) ||
    day.toISOString().slice(0, 10) !== body.date ||
    day.getUTCFullYear() < 1
  ) {
    return { field: 'date', message: '请填写有效的就诊日期。' }
  }
  if (body.date > localToday()) return { field: 'date', message: '就诊日期不能晚于今天。' }
  // Do not truncate pasted clinical text. Let the person review and shorten it.
  for (const field of Object.keys(limits) as (keyof typeof limits)[]) {
    if (Array.from(body[field]).length > limits[field]) {
      return { field, message: `${labels[field]}最多 ${limits[field]} 字，请核对原文后精简。` }
    }
  }
  if (body.evidenceAtTime.length > 10)
    return { field: 'evidenceAtTime', message: '依据最多 10 条，每行一条。' }
  const longLine = body.evidenceAtTime.findIndex((line) => Array.from(line).length > 300)
  if (longLine !== -1) return { field: 'evidenceAtTime', message: `第 ${longLine + 1} 条依据超过 300 字。` }
  if (body.symptomScore !== undefined) {
    if (!draft.regionId) return { field: 'regionId', message: '请为疼痛自评选择对应部位。' }
    if (!/^(?:\d+(?:\.\d+)?|\.\d+)$/.test(draft.symptomScore.trim()) || body.symptomScore > 10) {
      return { field: 'symptomScore', message: '疼痛自评请填写 0 至 10 之间的数字，未评估可留空。' }
    }
  }
  return null
}

function HistoryView({ versions, regions }: { versions: Entry[]; regions: Region[] }) {
  const [selectedId, select] = useState('')
  const [changesOnly, setChangesOnly] = useState(false)
  const latest = versions[0]
  if (!latest) return null
  const selected = versions.find((record) => record.id === selectedId) ?? latest
  const previous = historyValues(selected)
  const current = historyValues(latest)
  const fields = (Object.keys(historyLabels) as HistoryField[]).filter((field) => {
    if (field === 'review') return previous.review || current.review
    if (field === 'source') return previous.source !== current.source
    return true
  })
  const differences = fields.filter((field) => previous[field] !== current[field])
  const comparing = latest.id !== selected.id
  const visibleFields = comparing && changesOnly && differences.length ? differences : fields
  const regionLabel = (id: string) => regions.find((region) => region.id === id)?.label ?? id

  function value(field: HistoryField, draft: ReturnType<typeof historyValues>) {
    const text = draft[field]
    if (!text) return <span className={styles.muted}>未记录</span>
    if (field === 'regionId') return regionLabel(text)
    if (field === 'symptomScore') {
      const changedSite = differences.includes('regionId') && differences.includes('symptomScore')
      return `${changedSite ? regionLabel(draft.regionId) + ' · ' : ''}${text} / 10 分`
    }
    if (field === 'evidenceAtTime') {
      return (
        <ol>
          {text.split('\n').map((line, index) => (
            <li key={index}>{line}</li>
          ))}
        </ol>
      )
    }
    return text
  }

  return (
    <section className={styles.history} aria-label="只读版本记录">
      <label className={styles.selector}>
        <span>查看版本</span>
        <select
          value={selected.id}
          title="版本号与本地录入时间"
          onChange={(event) => select(event.target.value)}
        >
          {versions.map((record, index) => (
            <option key={record.id} value={record.id}>
              第 {record.version ?? 1} 版{index === 0 ? '（最新）' : ''} · {recordedAt(record.timestamp)}
            </option>
          ))}
        </select>
      </label>
      <div className={styles.metadata}>
        <span>{previous.source} · 只读 · 未经医疗机构签章</span>
        {selected.timestamp && <span title={selected.timestamp}>时间按本地时区显示</span>}
      </div>
      {comparing && (
        <div className={styles.compareBar}>
          <span aria-live="polite">
            与最新第 {latest.version ?? 1} 版相比，{differences.length} 项不同
          </span>
          {differences.length > 0 && (
            <label>
              <input
                type="checkbox"
                checked={changesOnly}
                onChange={(event) => setChangesOnly(event.target.checked)}
              />
              只看差异
            </label>
          )}
        </div>
      )}
      <dl className={styles.details}>
        {visibleFields.map((field) => (
          <div key={field} className={differences.includes(field) ? styles.changed : undefined}>
            <dt>{historyLabels[field]}</dt>
            {differences.includes(field) ? (
              <dd className={styles.comparison}>
                <div>
                  <strong>第 {selected.version ?? 1} 版</strong>
                  {value(field, previous)}
                </div>
                <div>
                  <strong>最新第 {latest.version ?? 1} 版</strong>
                  {value(field, current)}
                </div>
              </dd>
            ) : (
              <dd>{value(field, previous)}</dd>
            )}
          </div>
        ))}
      </dl>
    </section>
  )
}

function Session({
  records,
  versions,
  rootId,
  initialRegion,
  regions,
  onSave,
}: Props & { versions: Entry[] }) {
  const latest = versions[0]
  const [editing, setEditing] = useState(rootId === null)
  const [base, setBase] = useState<Entry | undefined>(latest)
  const [draft, setDraft] = useState(() =>
    toDraft(latest, regions.some((region) => region.id === initialRegion) ? initialRegion : ''),
  )
  const [problem, setProblem] = useState<Problem | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const locked = useRef(false)
  const errorId = useId()
  const stale = base?.id !== latest?.id || base?.version !== latest?.version
  const body = bodyOf(draft)
  const fingerprint = JSON.stringify(body)
  const unchanged = !!base && fingerprint === JSON.stringify(bodyOf(toDraft(base)))
  const unknownRegion = draft.regionId && !regions.some((region) => region.id === draft.regionId)

  function loadLatest() {
    setBase(latest)
    setDraft(toDraft(latest))
    setProblem(null)
  }

  function control(field: keyof Draft) {
    const hasError = problem?.field === field
    return {
      name: field,
      value: draft[field],
      'aria-invalid': hasError,
      'aria-describedby': hasError ? errorId : undefined,
      onChange(event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) {
        const value = event.target.value
        setProblem(null)
        // A score is specific to one anatomical site. Never move it to another.
        setDraft((old) =>
          field === 'regionId' && old.regionId !== value
            ? { ...old, regionId: value, symptomScore: '' }
            : { ...old, [field]: value },
        )
      },
    }
  }

  function error(field: keyof Draft) {
    return (
      problem?.field === field && (
        <span role="alert" id={errorId} className={styles.error}>
          {problem.message}
        </span>
      )
    )
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (locked.current || stale || unchanged) return
    const invalid = validate(draft)
    if (invalid?.field) {
      setProblem(invalid)
      const input = event.currentTarget.elements.namedItem(invalid.field)
      if (input instanceof HTMLElement) input.focus()
      return
    }
    if (
      records.some(
        (record) =>
          (record.rootId || record.id) !== rootId &&
          record.date === body.date &&
          fingerprint === JSON.stringify(bodyOf(toDraft(record))),
      )
    ) {
      setProblem({ message: '已有内容完全相同的就诊记录，请核对后再保存。' })
      return
    }
    locked.current = true
    setSaving(true)
    setProblem(null)
    try {
      await onSave({ rootId, ...body })
      setSaved(true)
    } catch (cause) {
      locked.current = false
      setProblem({
        message:
          cause instanceof Error && cause.message
            ? cause.message
            : '保存失败，请核对后重试。输入内容已保留。',
      })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className={styles.editor}>
      {latest && (
        <div className={styles.modes} role="group" aria-label="记录操作">
          <button type="button" aria-pressed={!editing} onClick={() => setEditing(false)} disabled={saving}>
            <History size={16} aria-hidden />
            版本记录（{versions.length}）
          </button>
          <button
            type="button"
            aria-pressed={editing}
            onClick={() => {
              if (stale && unchanged) loadLatest()
              setEditing(true)
            }}
            disabled={saving || saved}
          >
            <FilePenLine size={16} aria-hidden />
            {unchanged ? '修订最新版' : '继续修订'}
          </button>
        </div>
      )}
      {!editing ? (
        <HistoryView versions={versions} regions={regions} />
      ) : (
        <form
          onSubmit={submit}
          noValidate
          autoComplete="off"
          aria-label={latest ? '追加修订' : '新增就诊记录'}
        >
          <p className={styles.guidance}>
            <Info size={16} aria-hidden />
            <span>
              {base ? `基于第 ${base.version ?? 1} 版修订，保留原记录。` : '请按就诊资料原文填写。'}
              个人转录未经医疗机构签章。<b>*</b> 为必填。
            </span>
          </p>
          <fieldset className={styles.fields} disabled={saving || saved}>
            <div className={styles.visit}>
              <label>
                <span>
                  就诊日期 <b>*</b>
                </span>
                <input {...control('date')} type="date" required max={localToday()} />
                {error('date')}
              </label>
              <label>
                <span>
                  医疗机构 <b>*</b>
                </span>
                <input {...control('institution')} required placeholder="按原件填写全称" />
                {error('institution')}
              </label>
              <label>
                <span>
                  科室 <b>*</b>
                </span>
                <input {...control('department')} required placeholder="就诊科室" />
                {error('department')}
              </label>
            </div>
            <label>
              <span>
                诊断原文 <b>*</b>
              </span>
              <textarea
                {...control('diagnosis')}
                rows={2}
                required
                placeholder="请保留原文中的“考虑”“待排”等表述"
              />
              {error('diagnosis')}
            </label>
            <div className={styles.pair}>
              <label>
                就诊时的依据
                <textarea
                  {...control('evidenceAtTime')}
                  rows={3}
                  placeholder="检查、化验或当时的症状，每行一条"
                />
                {error('evidenceAtTime')}
              </label>
              <label>
                原处方或计划
                <textarea
                  {...control('prescriptionOrPlan')}
                  rows={3}
                  placeholder="核对药名、剂量与单位。原件未载可留空"
                />
                {error('prescriptionOrPlan')}
              </label>
            </div>
            <div className={styles.pair}>
              <label>
                关联部位
                <select {...control('regionId')}>
                  <option value="">不关联部位</option>
                  {unknownRegion && <option value={draft.regionId}>{draft.regionId}（原记录）</option>}
                  {regions.map((region) => (
                    <option key={region.id} value={region.id}>
                      {region.label}
                    </option>
                  ))}
                </select>
                {error('regionId')}
              </label>
              <label>
                <span>
                  该部位疼痛自评 <small>0–10 分</small>
                </span>
                <input
                  {...control('symptomScore')}
                  inputMode="decimal"
                  disabled={!draft.regionId}
                  placeholder={draft.regionId ? '未自评可留空' : '请先选择部位'}
                />
                {error('symptomScore')}
              </label>
            </div>
            <label>
              个人备注
              <textarea
                {...control('note')}
                rows={2}
                placeholder={base ? '可补充修订原因和资料来源' : '可注明资料来源或个人自述'}
              />
              {error('note')}
            </label>
          </fieldset>
          {problem && !problem.field && (
            <p role="alert" className={styles.error}>
              {problem.message}
            </p>
          )}
          {stale && !saving && !saved && (
            <div className={styles.conflict} role="alert">
              <span>已出现新版本，请先核对草稿。重新载入将替换当前输入。</span>
              <button type="button" onClick={loadLatest}>
                载入最新版
              </button>
            </div>
          )}
          <div className={styles.actions}>
            <span role="status">
              {saved
                ? '已保存'
                : unchanged
                  ? '尚未修改'
                  : base
                    ? '保存后将新增一个版本'
                    : '选填项未记录可留空'}
            </span>
            <button type="submit" disabled={saving || saved || unchanged || stale}>
              <Save size={16} aria-hidden />
              {saving
                ? '保存中…'
                : saved
                  ? '已保存'
                  : base
                    ? `保存为第 ${(base.version ?? 1) + 1} 版`
                    : '保存记录'}
            </button>
          </div>
        </form>
      )}
    </div>
  )
}

export default function RecordEditor(props: Props) {
  const { rootId, records } = props
  const versions =
    rootId === null
      ? []
      : records
          .filter((record) => (record.rootId || record.id) === rootId)
          .sort((a, b) => (b.version ?? 1) - (a.version ?? 1))
  if (rootId !== null && !versions.length) {
    return (
      <p className={styles.error} role="alert">
        未找到该记录的版本，请关闭后刷新病程列表。
      </p>
    )
  }
  return <Session key={rootId === null ? 'new' : `record-${rootId}`} {...props} versions={versions} />
}
