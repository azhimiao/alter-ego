'use client'
import { useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  CalendarRange,
  ChevronRight,
  FileSearch,
  FlaskConical,
  GitFork,
  ScanSearch,
  Waypoints,
} from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { dateText, percent, timeText } from '@/lib/types'
import { message } from '@/lib/api'
import research from '@shared/research.json'
import SeriesView, { type Pair } from '../research/SeriesView'
import ProtocolView from '../research/ProtocolView'
import Library from '../research/Library'
import { Evidence } from './Common'

function Explain() {
  const { session: s, data, open } = useDesk()
  if (!s) return <p>先留下一条日记，才能看到这次解释的来源。</p>
  const order = s.evidenceIds.map((id) => research.find((r) => r.id === id)).filter(Boolean)
  const obs = s.observations
  return (
    <div className="stack">
      <section className="noteBar">
        <ScanSearch size={20} />
        <div>
          <b>
            {data.demo ? '模拟自述' : '自述'} · {dateText(obs.date)}
          </b>
          <p>{s.mismatches[0].subjectiveNarrative}</p>
          <p className="hint">
            {[obs.context, obs.moodCue, obs.timeCue, obs.symptom].filter(Boolean).join(' · ') ||
              '保留原话，未提取到明确线索。'}
          </p>
        </div>
      </section>
      <section className="textSection">
        <h3>同一天有哪些记录</h3>
        {s.signals.length ? (
          <div className="tableFrame">
            <table>
              <thead>
                <tr>
                  <th>指标</th>
                  <th>当日</th>
                  <th>此前 14 日中位数</th>
                  <th>来源</th>
                </tr>
              </thead>
              <tbody>
                {s.signals.map((e) => (
                  <tr key={e.key}>
                    <td>{e.label}</td>
                    <td>
                      {e.value} {e.unit}
                    </td>
                    <td>{e.median != null ? e.median + ' (' + e.n + ' 天)' : '不足 4 天'}</td>
                    <td>{e.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>没有同期指标。没有把其他日期的数值补到这里。</p>
        )}
        <p className="hint">
          这是生成解释时的记录快照。日均数据不能说明某一瞬间的情绪或局部肌肉活动。新导入资料可在时序对照里查看。
        </p>
      </section>
      <section className="textSection">
        <h3>竞争解释 · 按核对权重排序</h3>
        {s.alternatives.map((a, i) => (
          <div key={a.id} className="hypoRow">
            <div className="rowBetween">
              <b>
                {i + 1}. {a.title}
              </b>
              <Evidence grade="inferred" label="权重" value={a.confidence} />
            </div>
            <p>{a.hypothesis}</p>
            <small>{a.check}</small>
          </div>
        ))}
        <details className="explain">
          <summary>权重如何计算</summary>
          <p>{s.logic}</p>
          <p>
            试算只改变图上的节点强度。入口强度减少 30%，另一节点的变化按 30% × 该通道权重 × （1 −
            独立解释权重）计算。神经节点取两者平均值。独立解释优先时停用试算。
          </p>
        </details>
        {s.updatedEdges.length > 0 && (
          <details className="explain">
            <summary>逐条查看回路中的假设</summary>
            {s.updatedEdges.map((e) => (
              <div className="hypoRow" key={e.id}>
                <b>
                  {s.updatedNodes.find((n) => n.id === e.fromNodeId)?.label} →{' '}
                  {s.updatedNodes.find((n) => n.id === e.toNodeId)?.label}
                </b>
                <p>{e.mechanismSummary}</p>
                <Evidence grade={e.evidenceGrade} value={e.confidence} label="共用核对权重" />
              </div>
            ))}
          </details>
        )}
        <button className="dispute" onClick={() => open('dispute')}>
          我觉得不是这样
          <ArrowRight size={16} />
        </button>
      </section>
      {s.challengeHistory.length > 0 && (
        <section className="textSection">
          <h3>反驳记录</h3>
          {s.challengeHistory.map((r, i) => (
            <div key={i} className="hypoRow">
              <small>{timeText(r.at)}</small>
              <p>{r.text}</p>
              <b>
                {r.label} {percent(r.before)} → {percent(r.after)}
              </b>
              <p>改为优先核对「{r.replacement}」</p>
            </div>
          ))}
        </section>
      )}
      {s.contextNotes.length > 0 && (
        <div className="textSection">
          <h3>相似记录</h3>
          <p>按日期、部位和词语检索，匹配不代表同一病因。</p>
          {s.contextNotes.map((n) => (
            <div className="hypoRow" key={n.id}>
              <small>
                {dateText(n.date)} · {n.matches.join(' / ')}
              </small>
              <p>{n.text}</p>
            </div>
          ))}
        </div>
      )}
      <section className="textSection">
        <h3>可查阅的研究</h3>
        <p>下面是背景研究。它们不能证明这条个人回路。</p>
        <div className="linkList">
          {order.map(
            (a) =>
              a && (
                <button key={a.id} onClick={() => open('library', a.id)}>
                  <span>
                    {a.zhTitle}
                    <small>
                      {a.authors} · {a.year}
                    </small>
                  </span>
                  <ArrowUpRight size={15} />
                </button>
              ),
          )}
        </div>
        <details className="explain">
          <summary>本次运行方式</summary>
          <p>
            {s.model.used
              ? '本机 ' + s.model.model + ' 为原话提取提供候选片段，用时 ' + s.model.elapsed_ms + ' 毫秒。'
              : s.model.reason === 'synthetic'
                ? '演示首条记录由模拟病例生成，按规则解析。'
                : '本次使用本地规则解析，没有引入额外的模型候选。'}
          </p>
          <p>
            共 {s.trace.length}{' '}
            个处理节点。叙述提取、生理时序、情境分析、竞争解释、回路组织、试算、就诊复核和镜头控制各有独立职责。复核提示共{' '}
            {s.auditCount} 条。
          </p>
        </details>
      </section>
    </div>
  )
}
function Dispute() {
  const { session: s, challenge, pending, back } = useDesk()
  const [text, set] = useState('')
  const [err, fail] = useState('')
  if (!s) return null
  const first = s.alternatives[0]
  async function send() {
    if (!text.trim() || pending) return
    try {
      fail('')
      await challenge(text.trim())
    } catch (e) {
      fail(message(e))
    }
  }
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault()
        void send()
      }}
    >
      <div className="hypoRow exactHypo">
        <span className="rowBetween">
          <b>{first.title}</b>
          <Evidence grade="inferred" label="当前权重" value={first.confidence} />
        </span>
        <p>{first.hypothesis}</p>
      </div>
      <label className="controlLabel">
        哪些地方和你的经历对不上？
        <textarea
          data-initial
          className="field"
          rows={4}
          maxLength={800}
          value={text}
          onChange={(e) => set(e.target.value)}
          placeholder="比如那天没开会也发紧，反而是在背包走了很久以后。"
        />
      </label>
      <p className="hint">原话会保留在这条记录里。反例会降低当前解释的权重，重新排列其余可能性。</p>
      {err && <p className="failure">{err}</p>}
      <div className="actionRow">
        <button className="quiet" type="button" disabled={pending} onClick={back}>
          返回
        </button>
        <button className="primary" disabled={!text.trim() || pending}>
          {pending ? '正在重新核对…' : '提交反例并重算'}
        </button>
      </div>
    </form>
  )
}
export default function ResearchDialogs() {
  const { route, data, open, update, read, setMode, setTime, close } = useDesk()
  if (route?.type === 'series')
    return (
      <SeriesView
        rows={data.rows}
        analysis={data.analysis}
        demo={data.demo}
        onCompare={(x, y, lag) => read<Pair>('pair', { x, y, lag })}
      />
    )
  if (route?.type === 'protocol')
    return (
      <ProtocolView
        plans={data.plans}
        demo={data.demo}
        onCreate={async (draft) => {
          await update('plans', draft)
        }}
        onArchive={async (id) => {
          await update('plans/' + id + '/archive')
        }}
      />
    )
  if (route?.type === 'library') return <Library initialId={route.key} />
  if (route?.type === 'sources') return <Explain />
  if (route?.type === 'dispute') return <Dispute />
  const lead = data.analysis.lead
  return (
    <div className="stack">
      <section className="noteBar">
        <FlaskConical size={22} />
        <div>
          <b>
            {data.demo ? '演示数据' : '个人档案'} · {data.rows.length} 个记录日
          </b>
          <p>{lead?.summary || '导入连续的日记录后，可以核对同一天或相隔几天的变化。'}</p>
          {lead && (
            <p className="hint">
              按预设顺序选择首个可计算组合。睡眠以醒来日归档，次日指下一个日历日。相关不说明因果。
            </p>
          )}
        </div>
      </section>
      <div className="bigLinks">
        <button onClick={() => open('series')}>
          <Waypoints />
          <span>
            个人时序对照<small>选两项记录，查看时间间隔、缺测和反例</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('protocol')}>
          <CalendarRange />
          <span>
            前瞻观察<small>先登记假设，明天开始观察，期满核对方向</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('library')}>
          <BookOpen />
          <span>
            研究文献 · {research.length} 篇<small>研究人群、方法、局限和原文链接</small>
          </span>
          <ChevronRight />
        </button>
        <button
          onClick={() => {
            setMode('time')
            setTime('future')
            close()
          }}
        >
          <GitFork />
          <span>
            平行未来与回测<small>用已有记录比较 14 天和 90 天的三个情景</small>
          </span>
          <ChevronRight />
        </button>
        <button onClick={() => open('follow')}>
          <FileSearch />
          <span>
            支线随访<small>检查已保存的假设与后续观察值的距离</small>
          </span>
          <ChevronRight />
        </button>
      </div>
      <div className="graphLegend">
        <Evidence grade="measured" label="实测或导入" />
        <Evidence grade="self_report" label="自述" />
        <Evidence grade="inferred" label="推演" />
        <Evidence grade="general_mechanism" label="机制" />
      </div>
    </div>
  )
}
