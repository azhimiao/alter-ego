'use client'
import { useMemo, useState } from 'react'
import { ArrowUpRight, Check, Copy, Eye, Link2, ShieldCheck } from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { type DoctorBrief, timeText, dateText } from '@/lib/types'
import { useExplorer } from '@/lib/explorer'
import { regions } from '@/lib/atlas'
import { message } from '@/lib/api'
import RecordEditor from '../clinical/RecordEditor'
import DoctorView from '../clinical/DoctorView'
import { ReadOnlyScene } from '../scene/StageView'

type Result = { id: string; token: string; expiresAt: string }
function SharePanel() {
  const usb = window.location.host === '127.0.0.1:18739'
  const { data, open, pending, read, update, preview, announce } = useDesk()
  const { view } = useExplorer()
  const [selected, select] = useState(data.clinical.records.map((r) => r.rootId))
  const [region, setRegion] = useState(
    view.focus || view.markers[0] || data.clinical.records.at(-1)?.regionId || '',
  )
  const [redacted, redact] = useState(true)
  const [series, include] = useState(true)
  const [minutes, ttl] = useState(30)
  const [issued, issue] = useState<Result | null>(null)
  const [granted, consent] = useState(false)
  const [error, fail] = useState('')
  const [busy, work] = useState(false)
  const [copied, copy] = useState(false)
  const payload = { regionId: region, roots: selected, redacted, includeSeries: series }
  const options = useMemo(() => regions(data.shape.sex), [data.shape.sex])
  const url = issued ? location.origin + '/view/#share=' + issued.token : ''
  async function create(live: boolean) {
    work(true)
    fail('')
    try {
      if (live) {
        const grant = await update<Result>('clinical/share', { ...payload, minutes })
        issue(grant)
        consent(false)
      } else {
        const doc = await read<DoctorBrief>('clinical/preview', payload)
        consent(false)
        preview(doc)
        open('brief')
      }
    } catch (e) {
      fail(message(e))
    } finally {
      work(false)
    }
  }
  async function revoke(id: string) {
    fail('')
    try {
      await update('clinical/revoke/' + id)
      if (issued?.id === id) issue(null)
      announce('已撤销只读访问')
    } catch (e) {
      fail(message(e))
    }
  }
  async function copyLink() {
    try {
      await navigator.clipboard.writeText(url)
      copy(true)
      setTimeout(() => copy(false), 2200)
    } catch {
      fail('复制受限，请选中链接后手动复制。')
    }
  }
  return (
    <div className="stack">
      <div className="noteBar">
        <ShieldCheck size={19} />
        <div>
          <b>仅在这台电脑上共看</b>
          <p>
            链接指向
            127.0.0.1，适合在本机另一个浏览器打开。关闭启动器会断开访问。需要带走资料，可以预览后打印或导出。
          </p>
        </div>
      </div>
      {!issued ? (
        <form
          className="stack"
          onChange={() => consent(false)}
          onSubmit={(e) => {
            e.preventDefault()
            if (!usb && granted) void create(true)
          }}
        >
          <label className="controlLabel">
            主诉空间定位
            <select className="field" value={region} onChange={(e) => setRegion(e.target.value)}>
              <option value="">不指定部位</option>
              {options.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>
          {data.clinical.records.length > 0 && (
            <section className="textSection">
              <h3>选择就诊 · 最新版本</h3>
              <div className="selectRecords">
                {[...data.clinical.records].reverse().map((r) => (
                  <label key={r.id} className="checkText">
                    <input
                      type="checkbox"
                      checked={selected.includes(r.rootId)}
                      onChange={(e) =>
                        select(
                          e.target.checked
                            ? [...selected, r.rootId]
                            : selected.filter((id) => id !== r.rootId),
                        )
                      }
                    />
                    <span>
                      {dateText(r.date)} · {r.institution}
                      <small>
                        {r.department} · v{r.version}
                      </small>
                    </span>
                  </label>
                ))}
              </div>
            </section>
          )}
          <label className="checkText">
            <input type="checkbox" checked={series} onChange={(e) => include(e.target.checked)} />
            <span>
              包含最近 28 个日历日的指标
              <small>同时计算就诊前后各 14 日的汇总。全身疼痛与局部评分分开。</small>
            </span>
          </label>
          <label className="checkText">
            <input type="checkbox" checked={redacted} onChange={(e) => redact(e.target.checked)} />
            <span>
              隐藏机构名称和转录原文
              <small>
                {redacted
                  ? '仍保留就诊日期、部位和所选日指标，有被识别的可能。'
                  : '完整版包含诊断、处方、依据和备注，可能含身份信息。'}
              </small>
            </span>
          </label>
          {usb ? (
            <p className="hint">手机临时演示仅供预览，不生成共享链接。</p>
          ) : (
            <>
              <label className="controlLabel">
                授权时长
                <select className="field" value={minutes} onChange={(e) => ttl(Number(e.target.value))}>
                  {[5, 15, 30, 60, 1440].map((m) => (
                    <option key={m} value={m}>
                      {m < 60 ? m + ' 分钟' : m / 60 + ' 小时'}
                    </option>
                  ))}
                </select>
              </label>
              <label className="checkText">
                <input
                  type="checkbox"
                  checked={granted}
                  onChange={(e) => {
                    e.stopPropagation()
                    consent(e.target.checked)
                  }}
                />
                <span>
                  我同意创建所选资料的只读快照
                  <small>持有本机链接者可阅读、打印和下载。撤销不能收回已导出的副本。</small>
                </span>
              </label>
            </>
          )}
          <div className="actionRow">
            <button className="quiet" disabled={pending || busy} type="button" onClick={() => create(false)}>
              <Eye size={15} />
              预览医生视图
            </button>
            {!usb && (
              <button type="submit" className="primary" disabled={!granted || pending || busy}>
                <Link2 size={15} />
                生成只读链接
              </button>
            )}
          </div>
        </form>
      ) : (
        <div className="stack">
          <b>授权至 {timeText(issued.expiresAt)}</b>
          <input
            readOnly
            className="field"
            aria-label="本机只读链接"
            onFocus={(e) => e.target.select()}
            value={url}
          />
          <div className="actionRow">
            <button className="quiet" onClick={copyLink}>
              {copied ? <Check size={15} /> : <Copy size={15} />}
              {copied ? '已复制' : '复制链接'}
            </button>
            <a className="primary" rel="noreferrer" target="_blank" href={url}>
              打开只读页
              <ArrowUpRight size={15} />
            </a>
          </div>
          <p className="hint">完整链接仅在本次显示，关闭后仍能撤销授权。</p>
        </div>
      )}
      {error && <p className="failure">{error}</p>}
      {data.shares.length > 0 && (
        <section className="textSection">
          <h3>可撤销的授权</h3>
          {data.shares.map((g) => (
            <div key={g.id} className="shareRow">
              <div>
                <b>
                  {g.redacted ? '隐藏原文' : '完整转录'} · {timeText(g.expiresAt)} 前
                </b>
                <small>创建于 {timeText(g.createdAt)}</small>
              </div>
              <button className="link warn" disabled={pending} onClick={() => revoke(g.id)}>
                撤销
              </button>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
export default function ClinicalDialogs() {
  const { data, route, brief, update, announce, close } = useDesk()
  const { view } = useExplorer()
  const choices = useMemo(() => regions(data.shape.sex), [data.shape.sex])
  if (route?.type === 'visit')
    return (
      <RecordEditor
        records={data.records}
        rootId={route.key || null}
        regions={choices}
        initialRegion={view.focus || view.markers[0] || ''}
        onSave={async (input) => {
          await update('clinical/entries', input)
          close()
          announce('已保存本次转录，原有版本保留。')
        }}
      />
    )
  const viewing = route?.type === 'brief' && !!brief
  return (
    <>
      <div hidden={viewing}>
        <SharePanel />
      </div>
      {viewing && brief && (
        <div className="previewBrief">
          <DoctorView brief={brief} expiresAt={null} preview scene={<ReadOnlyScene brief={brief} />} />
        </div>
      )}
    </>
  )
}
