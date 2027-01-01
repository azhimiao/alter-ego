'use client'
import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  ChevronRight,
  ClipboardList,
  Database,
  FileUp,
  History,
  ImagePlus,
  MapPin,
  PersonStanding,
} from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import {
  dateText,
  metrics,
  timeText,
  type Metric,
  type Preview,
  type RecordNote,
  type Report,
  type Session,
} from '@/lib/types'
import { regions, titleOf } from '@/lib/atlas'
import { message } from '@/lib/api'
import PhotoCompare from '../data/PhotoCompare'
import ImportPanel from '../data/ImportPanel'
import { Loading } from './Common'

function Storage() {
  const { data, open } = useDesk()
  return (
    <div className="stack">
      <div className="noteBar">
        <Database size={20} />
        <div>
          <b>{data.demo ? '演示档案 · 只用于试玩' : '个人档案 · 仅本机保存'}</b>
          <p>
            {data.rows.length} 天指标 · {data.events.length} 条日记 · {data.reports.length} 份报告 ·{' '}
            {data.photos.length} 张照片
          </p>
          {data.demo && <p>导入自己的资料前，请先在左上角切换至个人档案。</p>}
        </div>
      </div>
      <div className="bigLinks">
        <button onClick={() => open('upload')}>
          <FileUp />
          <span>
            导入资料<small>穿戴数据、Apple 健康、PDF 或报告图片</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('log')}>
          <History />
          <span>
            日记与反例<small>按日期、关键词或身体部位回看原话</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('reports')}>
          <ClipboardList />
          <span>
            报告与指标<small>查看原始行、识别方式，定位相关结构</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('photos')}>
          <ImagePlus />
          <span>
            照片对照<small>本人授权后添加，支持跨期手动对齐</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('shape')}>
          <PersonStanding />
          <span>
            照片建模与外观<small>用着装全身照拟合分身，调整体型并导出三维外形</small>
          </span>
          <ChevronRight />
        </button>
      </div>
      {data.imports.length > 0 && (
        <details className="explain">
          <summary>最近写入 · {data.imports.length} 批</summary>
          {[...data.imports].reverse().map((b) => (
            <p key={b.id}>
              {timeText(b.at)} · {b.source} · {b.added} 项{' '}
              {b.skipped ? ' · 跳过重复 ' + b.skipped + ' 项' : ''}
            </p>
          ))}
        </details>
      )}
      <button className="link" onClick={() => open('settings')}>
        本机保护、导出和清空档案
        <ArrowRight size={15} />
      </button>
    </div>
  )
}

function Confirm() {
  const { session: s, data, close, pending, update, announce } = useDesk()
  const [date, set] = useState(s?.observations.date || data.settings.today)
  const [allow, replace] = useState(false)
  const [error, fail] = useState('')
  const amounts = s?.observations.metrics
  const keys = (Object.keys(metrics) as Metric[]).filter((k) => amounts?.[k] != null)
  const localPain = !!s?.observations.regionIds.length && keys.includes('pain')
  const [selected, choose] = useState(() => keys.filter((k) => !localPain || k !== 'pain'))
  if (!s || !amounts) return null
  const existing = data.rows.find((r) => r.date === date)
  const overlap = selected.filter((k) => existing?.[k] != null)
  async function save() {
    try {
      const v = await update<{ added: number; skipped: number }>('confirm-metrics', {
        token: s!.id,
        date,
        selectedMetrics: selected,
        globalPain: localPain && selected.includes('pain'),
        replace: allow,
      })
      close()
      announce('已存入 ' + v.added + ' 项自述数值' + (v.skipped ? '，保留 ' + v.skipped + ' 项原记录' : ''))
    } catch (e) {
      fail(message(e))
    }
  }
  return (
    <div className="stack">
      <p>“{s.mismatches[0].subjectiveNarrative}”</p>
      <label className="controlLabel">
        记录日期 · 睡眠以醒来日为准
        <input
          className="field"
          type="date"
          value={date}
          max={data.settings.today}
          onChange={(e) => {
            set(e.target.value)
            replace(false)
          }}
        />
      </label>
      <div className="selectRecords metricChecks">
        {keys.map((k) => (
          <label className="checkText" key={k}>
            <input
              type="checkbox"
              checked={selected.includes(k)}
              onChange={(e) => {
                choose((prev) => (e.target.checked ? [...prev, k] : prev.filter((v) => v !== k)))
                replace(false)
              }}
            />
            <span>
              {localPain && k === 'pain' ? '确认这是全身疼痛自评' : metrics[k][0]}
              {k === 'hrv' && amounts.hrvType ? ' · ' + amounts.hrvType : ''}
              {k === 'hr' && amounts.hrType === 'restingHeartRate' ? ' · 静息' : ''}
              {existing?.[k] != null && (
                <small>
                  已有 {existing[k]} {metrics[k][1]}
                </small>
              )}
            </span>
            <b>
              {amounts[k]} {metrics[k][1]}
            </b>
          </label>
        ))}
      </div>
      {localPain && (
        <p className="noteBar amber">
          原话含具体部位。局部评分会留在日记里，如果只描述该部位，请保持全身疼痛不勾选。
        </p>
      )}
      <p className="hint">
        只写入勾选的项目，并注明来源为本人自述。同一条日记只能确认一次。识别有误的数值可另写一条记录。
      </p>
      {overlap.length > 0 && (
        <label className="checkText">
          <input type="checkbox" checked={allow} onChange={(e) => replace(e.target.checked)} />
          允许覆盖 {overlap.length} 项重叠的记录
        </label>
      )}
      {error && <p className="failure">{error}</p>}
      <div className="actionRow">
        <button onClick={close} className="quiet">
          仅保留原话
        </button>
        <button
          className="primary"
          onClick={save}
          disabled={!date || pending || !selected.length || (!allow && overlap.length === selected.length)}
        >
          确认记录
        </button>
      </div>
    </div>
  )
}
function Reports() {
  const { data, open, read, close, setMode } = useDesk()
  const [chosen, choose] = useState(data.reports.at(-1)?.id || '')
  const [detail, set] = useState<Report | null>(null)
  const [err, error] = useState('')
  useEffect(() => {
    if (!chosen) return
    let active = true
    set(null)
    error('')
    read<Report>('reports/' + chosen)
      .then((r) => {
        if (active) set(r)
      })
      .catch((e) => {
        if (active) error(message(e))
      })
    return () => {
      active = false
    }
  }, [read, chosen])
  if (!chosen)
    return (
      <div className="stack">
        <p>还没有确认过报告。导入后核对原文和单位，再选择要关联的指标。</p>
        <button className="primary" onClick={() => open('upload')}>
          导入报告
        </button>
      </div>
    )
  return (
    <div className="stack">
      <label className="controlLabel">
        选择报告
        <select className="field" value={chosen} onChange={(e) => choose(e.target.value)}>
          {[...data.reports].reverse().map((r, i) => (
            <option key={r.id} value={r.id}>
              {r.date} · {r.source} · {data.reports.length - i}
            </option>
          ))}
        </select>
      </label>
      {err ? (
        <p className="failure">{err}</p>
      ) : !detail ? (
        <Loading />
      ) : (
        <>
          <p className="hint">以下指标均经导入时选择。器官仅作结构导航，不能从实验室指标确定病灶。</p>
          {detail.markers.map((m, i) => (
            <div className="reportLine" key={i}>
              <div>
                <b>
                  {m.name}　{m.value} {m.unit}
                </b>
                <small>
                  {m.source}
                  {m.method && !m.source.includes(m.method) ? ' · ' + m.method : ''}
                </small>
                <p>{m.line}</p>
              </div>
              {m.regionId && (
                <button
                  className="quiet"
                  onClick={() => {
                    setMode('home')
                    useExplorer.getState().locate(m.regionId)
                    close()
                  }}
                >
                  <MapPin size={14} />
                  {titleOf(m.regionId)}
                </button>
              )}
            </div>
          ))}
          <details className="explain">
            <summary>识别原文</summary>
            <p className="plainText">{detail.text || '此报告没有可读取原文。'}</p>
          </details>
        </>
      )}
    </div>
  )
}
function Journal() {
  const { data, open, read, close, setMode, selectSession } = useDesk()
  const [term, query] = useState('')
  const [found, set] = useState<RecordNote[]>([])
  const [date, day] = useState('')
  const [err, error] = useState('')
  const [loading, busy] = useState(false)
  const [limit, more] = useState(32)
  useEffect(() => {
    let active = true
    if (!term.trim()) {
      set([])
      return
    }
    const t = setTimeout(async () => {
      try {
        const result = await read<RecordNote[]>('search', { question: term })
        if (active) set(result)
      } catch (e) {
        if (active) error(message(e))
      }
    }, 180)
    return () => {
      active = false
      clearTimeout(t)
    }
  }, [term, read])
  const all = [...data.events].reverse().filter((v) => !date || v.date === date)
  const hits = term.trim()
    ? all.filter(
        (v) =>
          (v.text + (v.regionId ? titleOf(v.regionId) : '')).includes(term.trim()) ||
          found.some((f) => f.id === v.id),
      )
    : all
  async function choose(e: RecordNote) {
    if (loading) return
    busy(true)
    try {
      if (e.sessionId) {
        const s = await read<Session>('sessions/' + e.sessionId)
        setMode('chain')
        selectSession(s)
        useExplorer
          .getState()
          .set({ markers: s.observations.regionIds, layer: s.directorCommand.activeXRayLayer })
      } else {
        setMode('home')
        if (e.regionId) useExplorer.getState().locate(e.regionId)
      }
      close()
    } catch (e) {
      error(message(e))
    } finally {
      busy(false)
    }
  }
  return (
    <div className="stack">
      <div className="searchBar">
        <input
          data-initial
          className="field"
          type="search"
          placeholder="关键词、感受或身体部位"
          aria-label="检索原话"
          maxLength={300}
          value={term}
          onChange={(e) => query(e.target.value)}
        />
        <input
          type="date"
          aria-label="按日期筛选"
          className="field"
          value={date}
          onChange={(e) => day(e.target.value)}
        />
      </div>
      <p className="hint">
        共 {hits.length} 条{term && '，包含词义相近的结果'}
        。点击自述可回看当时的解释，随笔只保留原文。
      </p>
      {!!err && <p className="failure">{err}</p>}
      {!hits.length && <p>没有匹配的日记。可以换个词，或清空日期限制。</p>}
      <div className="linkList">
        {hits.slice(0, limit).map((e) =>
          e.kind === 'reflection' ? (
            <article className="ae-reflection" key={e.id}>
              <small>
                {dateText(e.date)} · 随笔 · {e.source}
              </small>
              <p>{e.text}</p>
            </article>
          ) : (
            <button key={e.id} disabled={loading} onClick={() => choose(e)}>
              <span>
                <small>
                  {dateText(e.date)} · {e.kind === 'challenge' ? '反例' : '自述'}
                  {e.regionId ? ' · ' + titleOf(e.regionId) : ''}
                  {e.source?.includes('身心助手') ? ' · 本人确认' : ''}
                </small>
                {e.text}
              </span>
              <ChevronRight size={15} />
            </button>
          ),
        )}
      </div>
      {limit < hits.length && (
        <button className="quiet" onClick={() => more((n) => n + 32)}>
          查看更多
        </button>
      )}
      <button className="link" onClick={() => open('series')}>
        查看逐日指标
        <ArrowUpRight size={15} />
      </button>
    </div>
  )
}
export default function DataDialogs() {
  const { data, route, open, update, read, announce, close, setMode } = useDesk()
  const choices = useMemo(() => regions(data.shape.sex), [data.shape.sex])
  switch (route?.type) {
    case 'upload':
      return (
        <ImportPanel
          demo={data.demo}
          existingDates={data.rows.map((r) => r.date)}
          onPhotos={() => open('photos')}
          onPreview={(file) => {
            const body = new FormData()
            body.set('file', file)
            body.set('revision', String(data.revision))
            return read<Preview>('imports/preview', body)
          }}
          onCommit={async (token, replace, selected, date) => {
            const b = await update<{ added: number; kind: string; skipped?: number }>('imports/commit', {
              token,
              replace,
              selected,
              date,
            })
            close()
            open(b.kind === 'report' ? 'reports' : 'series')
            announce('已写入 ' + b.added + ' 项' + (b.skipped ? '，保留重复项 ' + b.skipped + ' 个' : ''))
          }}
        />
      )
    case 'photos':
      return (
        <PhotoCompare
          photos={data.photos}
          regions={choices}
          onUpload={async (file, date, regionId) => {
            const form = new FormData()
            form.set('file', file)
            form.set('date', date)
            form.set('regionId', regionId)
            form.set('consent', 'true')
            await update('photos', form)
          }}
          onDelete={async (id) => {
            await update('photos/' + id + '/remove')
          }}
          onFocus={(id) => {
            close()
            setMode('home')
            useExplorer.getState().locate(id)
          }}
        />
      )
    case 'reports':
      return <Reports />
    case 'log':
      return <Journal />
    case 'confirm':
      return <Confirm />
    default:
      return <Storage />
  }
}
