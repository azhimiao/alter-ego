'use client'
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BookmarkPlus,
  BrainCircuit,
  ChevronDown,
  ChevronRight,
  Database,
  Focus,
  HeartPulse,
  History,
  Info,
  Link2,
  MessageCircleQuestion,
  Moon,
  Orbit,
  PenLine,
  Plus,
  RefreshCcw,
  ScanSearch,
  Split,
  Waves,
  Wind,
} from 'lucide-react'
import { useState, useEffect, useRef } from 'react'
import { useDesk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import { titleOf } from '@/lib/atlas'
import { dateText, shortDate, percent, metrics, type Channel, type Session, type Metric } from '@/lib/types'
import { Evidence, Reference, Tool } from './Common'
import { StructureInfo } from '../scene/ExplorerControls'
import ForkView from '../timeline/ForkView'
import { message } from '@/lib/api'
import { play } from '@/lib/sound'
const keyRoles = {
  initial_trigger: '可能诱因',
  maintaining_factor: '维持因素',
  leverage_node: '核对入口',
  symptom_manifestation: '身体感受',
}
const headings = { home: '当前观察', chain: '身心回路', time: '时间支线', clinical: '医患共看' }

function DailySignals() {
  const { data, open } = useDesk()
  const { summary: r } = data
  const list = (['hr', 'sleep', 'hrv', 'breathing'] as Metric[]).filter((k) => r[k] != null).slice(0, 3)
  if (!list.length)
    return (
      <button className="blankLink" onClick={() => open('upload')}>
        <Database size={18} />
        <span>
          导入穿戴记录或体检报告<small>与这段自述放在一起查看</small>
        </span>
        <ChevronRight size={16} />
      </button>
    )
  const same = new Set(list.map((k) => r.dates[k])).size === 1
  return (
    <div className="signalBlock">
      <div className="rowBetween">
        <h3>近期记录</h3>
        <button className="link" onClick={() => open('series')}>
          时序对照
          <ChevronRight size={14} />
        </button>
      </div>
      <button className="signalReadings" onClick={() => open('series')} aria-label="查看日指标对照">
        {list.map((k) => {
          const Icon = k === 'hr' ? HeartPulse : k === 'sleep' ? Moon : k === 'hrv' ? Activity : Wind
          const units = k === 'hr' ? 'bpm' : metrics[k][1]
          return (
            <div key={k} title={r.dates[k] + ' · ' + r.sources[k]}>
              <span>
                <Icon size={15} />
                {k === 'hr' && r.hrType === 'restingHeartRate' ? '静息心率' : metrics[k][0]}
              </span>
              <strong>
                {r[k]}
                <em>{units}</em>
              </strong>
              {!same && <small>{shortDate(r.dates[k])}</small>}
            </div>
          )
        })}
      </button>
      <div className="origins">
        {same && <span>{dateText(r.dates[list[0]])} · </span>}
        {data.demo ? '模拟数据' : list.every((k) => r.sources[k]?.includes('自述')) ? '本人自述' : '日汇总'}
        {list.includes('hrv') && r.hrvType && r.hrvType !== 'unspecified' ? ' · ' + r.hrvType : ''}
      </div>
    </div>
  )
}
function HomePanel() {
  const { session, data, open, setMode, showDetail } = useDesk()
  const { locate } = useExplorer()
  if (!session)
    return (
      <>
        <div className="subhead">
          <h2>我的分身</h2>
          <Orbit size={21} />
        </div>
        <p className="lead">今天身体或心情有哪些变化？</p>
        <p className="bodyCopy">在下方写一句感受，分身会定位你提到的部位。没有数据的地方会留空。</p>
        <DailySignals />
        <button className="primary w-full" onClick={() => open('shape')}>
          调整分身外观
          <ArrowRight size={17} />
        </button>
      </>
    )
  const o = session.observations
  const id = o.regionIds[0] || ''
  const title = id ? titleOf(id) + (o.symptom ? ' · ' + o.symptom : '') : o.moodCue || o.symptom || '最新自述'
  const dispute = session.challengeHistory.at(-1)
  const insight = dispute ? '已按你的反例调整核对顺序。' : session.assistantReply
  return (
    <>
      <div className="panelCap">
        <span>
          <ScanSearch size={18} />
          当前观察
        </span>
        <Tool label="查找历史记录" onClick={() => open('log')}>
          <History />
        </Tool>
      </div>
      <div className="selectedHeading">
        <h2>{title}</h2>
        {id && (
          <Tool
            label="定位这条记录"
            onClick={() => {
              locate(id, true, o.regionIds)
              showDetail(false)
            }}
          >
            <Focus />
          </Tool>
        )}
      </div>
      <div className="quoteBody">
        <p>“{session.mismatches[0].subjectiveNarrative}”</p>
        <div>
          <Evidence grade="self_report" label={data.demo ? '演示自述' : '本人自述'} />
          <time>{shortDate(o.date)}</time>
        </div>
      </div>
      <div className="observation">
        <p>{insight}</p>
        {Object.keys(o.metrics).length > 0 && !data.imports.some((x) => x.sessionId === session.id) && (
          <button className="link" onClick={() => open('confirm')}>
            核对数值并存入日记录
            <ArrowRight size={14} />
          </button>
        )}
      </div>
      <DailySignals />
      {session.alternatives.length ? (
        <button className="primary wideAction" onClick={() => setMode('chain')}>
          <Orbit size={18} />
          查看身心回路
          <ArrowRight size={17} />
        </button>
      ) : (
        <button className="primary wideAction" onClick={() => open('log')}>
          <History size={18} />
          查看日记
          <ArrowRight size={17} />
        </button>
      )}
    </>
  )
}

function LoopGraph({ session }: { session: Session }) {
  const { trial } = useDesk()
  const [picked, select] = useState('')
  useEffect(() => select(''), [session])
  const current = session.interventions.find((x) => x.id === trial) as
    { remaining?: Record<string, number> } | undefined
  const effect = current?.remaining || {}
  const order = ['trigger', 'mind', 'signal', 'body', 'leverage']
  const positions: Record<string, [number, number]> = {
    trigger: [151, 22],
    mind: [72, 90],
    signal: [230, 90],
    body: [230, 168],
    leverage: [72, 168],
  }
  const paths: Record<string, string> = {
    'trigger-mind': 'M 129 33 Q 74 34 72 65',
    'mind-signal': 'M 135 90 H 165',
    'signal-body': 'M 230 112 V 143',
    'body-leverage': 'M 166 168 H 136',
    'leverage-mind': 'M 72 146 V 115',
    'leverage-body': 'M 136 168 H 166',
    'body-mind': 'M 181 146 L 121 114',
  }
  const node = session.updatedNodes.find((n) => n.id === picked)
  const outgoing = session.updatedEdges.find((e) => e.fromNodeId === picked)
  return (
    <div className="loopGraph">
      <div className="graphArea">
        <svg viewBox="0 0 302 195" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <marker
              id="edgeArrow"
              viewBox="0 0 6 6"
              refX="5.2"
              refY="3"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M0 0 L6 3 L0 6" fill="#9066d8" />
            </marker>
          </defs>
          {session.updatedEdges.map((e) => (
            <path
              key={e.id}
              d={paths[e.id]}
              stroke="#9066d8"
              strokeDasharray="4 3"
              strokeWidth="1.5"
              markerEnd="url(#edgeArrow)"
              fill="none"
            />
          ))}
        </svg>
        {order.map((k) => {
          const n = session.updatedNodes.find((n) => n.id === k)!
          return (
            <button
              key={k}
              aria-pressed={k === picked}
              className={'graphNode ' + n.evidenceGrade + (k === 'trigger' ? ' graphTrigger' : '')}
              style={{ left: (positions[k][0] / 302) * 100 + '%', top: (positions[k][1] / 195) * 100 + '%' }}
              title={n.label}
              onClick={() => select(k === picked ? '' : k)}
            >
              <span>
                {k === 'trigger'
                  ? '初始情境'
                  : k === 'signal'
                    ? '神经层'
                    : k === 'mind'
                      ? '心理层'
                      : k === 'body'
                        ? '生理层'
                        : '核对入口'}
                {effect[k] != null && <em>−{Math.round((1 - effect[k]) * 100)}%</em>}
              </span>
              <b>{n.label}</b>
            </button>
          )
        })}
      </div>
      {node ? (
        <div className="ruleNote">
          <div className="rowBetween">
            <Evidence grade={node.evidenceGrade} value={node.confidence} />
            <span className="tiny">{keyRoles[node.role]}</span>
          </div>
          <p>
            <b>{node.label}</b> · {node.metricDisplay}
          </p>
          {outgoing && <p>{outgoing.mechanismSummary}</p>}
        </div>
      ) : (
        <div className="graphLegend">
          <Evidence grade="self_report" label="自述" />
          <Evidence grade="inferred" label="假设" />
          <Evidence grade="general_mechanism" label="机制" />
        </div>
      )}
    </div>
  )
}
function ChainPanel() {
  const { session: s, open, trial, setTrial, data } = useDesk()
  if (!s)
    return (
      <>
        <div className="subhead">
          <h2>身心回路</h2>
          <Orbit />
        </div>
        <p className="lead">先留下一段自己的记录。</p>
        <p className="bodyCopy">写下发生了什么、当时的感受和身体变化。推演只会引用当前档案的内容。</p>
        <button className="quiet w-full" onClick={() => open('guide')}>
          查看操作示例
        </button>
      </>
    )
  if (!s.alternatives.length)
    return (
      <>
        <div className="subhead">
          <h2>身心回路</h2>
          <Orbit size={21} />
        </div>
        <p className="lead">这条记录先留在日记里</p>
        <p className="bodyCopy">
          没有识别到明确的本人身体感受，因此没有生成回路。想做对照时，可以写下具体感受、出现时间和当时的情境。
        </p>
        <div className="ruleNote">
          <p>“{s.mismatches[0].subjectiveNarrative}”</p>
          <Reference id={s.evidenceIds[0]} />
        </div>
        <button className="quiet w-full" onClick={() => open('log')}>
          回看其他记录
          <ArrowRight size={16} />
        </button>
      </>
    )
  const item = s.alternatives[0],
    change = s.challengeHistory.at(-1)
  const branch = s.interventions.find((x) => x.id === trial)
  return (
    <>
      <div className="subhead">
        <h2>身心回路</h2>
        <Tool label="解释依据与反例" onClick={() => open('sources')}>
          <Info />
        </Tool>
      </div>
      <div className="rowBetween chainCap">
        <Evidence grade="inferred" value={item.confidence} label="核对权重" />
        <Reference id={s.evidenceIds[0]} label="研究依据" />
      </div>
      <p className="mainHypo">{item.hypothesis}</p>
      <LoopGraph session={s} />
      {s.interventions.length ? (
        <div className="experiment">
          <div className="rowBetween">
            <h3>双通道试算</h3>
            {trial && (
              <button className="link" onClick={() => setTrial(null)}>
                <RefreshCcw size={13} />
                还原
              </button>
            )}
          </div>
          <div className="channels">
            {s.interventions.map((i) => {
              const Icon = i.id === 'mind' ? BrainCircuit : Waves
              return (
                <button
                  key={i.id}
                  aria-pressed={trial === i.id}
                  onClick={() => {
                    play('link')
                    setTrial(trial === i.id ? null : (i.id as Channel))
                  }}
                >
                  <Icon size={16} />
                  {i.title}
                </button>
              )
            })}
          </div>
          <p className="hint">
            {branch ? branch.actionDescription : '选一个入口，看看假设中的节点如何联动。'}
          </p>
          {branch && (
            <div className="trialNote">
              {branch.predictedPsychoDelta}　{branch.predictedSomaticDelta}
              <small>将起点强度设低 30% 后的图示，不能预测疗效。</small>
            </div>
          )}
        </div>
      ) : (
        <div className="ruleNote">
          <h3>分开观察</h3>
          <p>当前优先核对独立解释，暂不连接节点或联动试算。</p>
        </div>
      )}
      {change && (
        <p className="correction">
          已修正 · {change.label} {percent(change.before)} → {percent(change.after)}
        </p>
      )}
      <button className="dispute" onClick={() => open('dispute')}>
        <MessageCircleQuestion size={17} />
        我觉得不是这样
      </button>
      <div className="evidenceCompare">
        <h3>自述与记录对照</h3>
        <p>“{s.mismatches[0].subjectiveNarrative}”</p>
        <p className={s.comparable ? 'measuredLine' : ''}>
          {data.demo && s.comparable ? '模拟 · ' : ''}
          {s.mismatches[0].objectiveSignal}
        </p>
        <button className="link" onClick={() => open('sources')}>
          查看其他解释与反例
          <ChevronRight size={14} />
        </button>
      </div>
    </>
  )
}

function TimePanel() {
  const {
    data,
    ghost,
    selectGhost,
    timeMode,
    setTime,
    open,
    forks,
    forkId,
    horizon,
    setHorizon,
    setFork,
    update,
    pending,
    announce,
  } = useDesk()
  const past = timeMode === 'past'
  const c = ghost
  async function follow() {
    if (pending) return
    try {
      await update('follow', { id: forkId, days: horizon })
      open('follow')
    } catch (e) {
      announce(message(e))
    }
  }
  return (
    <>
      <div className="subhead">
        <h2>时间支线</h2>
        <Tool label="封存此刻" onClick={() => open('seal')}>
          <BookmarkPlus />
        </Tool>
      </div>
      <div className="segmented timeMode">
        <button aria-pressed={past} onClick={() => setTime('past')}>
          <History size={15} />
          历史对照
        </button>
        <button aria-pressed={!past} onClick={() => setTime('future')}>
          <Split size={15} />
          平行未来
        </button>
      </div>
      {!past ? (
        <>
          <ForkView
            data={forks}
            horizon={horizon}
            selected={forkId}
            onSelect={setFork}
            onHorizon={setHorizon}
            onSave={follow}
            demo={data.demo}
          />
          {!!data.forecasts.length && (
            <button className="link mt-3" onClick={() => open('follow')}>
              查看支线随访 ({data.forecasts.length}) <ArrowRight size={15} />
            </button>
          )}
        </>
      ) : (
        <>
          {data.checkpoints.length ? (
            <div className="timeline">
              <button className="checkpoint" aria-pressed={!ghost} onClick={() => selectGhost(null)}>
                <i />
                <span>
                  此刻的我<small>{dateText(data.settings.today)}</small>
                </span>
              </button>
              {data.checkpoints.map((v) => (
                <button
                  className="checkpoint past"
                  key={v.id}
                  aria-pressed={c?.id === v.id}
                  onClick={() => selectGhost(v)}
                >
                  <i />
                  <span>
                    {v.title}
                    <small>
                      {dateText(v.date)} · {titleOf(v.regionId)}
                    </small>
                  </span>
                  <ChevronRight size={15} />
                </button>
              ))}
            </div>
          ) : (
            <p className="bodyCopy">封存一次分身和记录，之后就能把那个阶段的自己请回身边。</p>
          )}
          {c && (
            <>
              <div className="comparison">
                <div>
                  <b>跨期对照</b>
                  <b>存档</b>
                  <b>当前</b>
                </div>
                {(['sleep', 'pain', 'stress', 'hr', 'hrv'] as Metric[]).map((k) => {
                  const past = c.summary[k],
                    current = data.summary[k]
                  if (past == null && current == null) return null
                  return (
                    <div
                      key={k}
                      title={'各阶段最后记录 · ' + [c.summary.dates[k], data.summary.dates[k]].join(' / ')}
                    >
                      <span>
                        {metrics[k][0]} <small>{metrics[k][1]}</small>
                      </span>
                      <b>{past ?? '—'}</b>
                      <b>{current ?? '—'}</b>
                    </div>
                  )
                })}
                <p className="hint">各阶段最近一次记录，点详情可核对日期与口径。</p>
              </div>
              <div className="actionRow">
                <button className="quiet" onClick={() => open('archive', c.id)}>
                  存档详情
                </button>
                {c.isSimulatedPersonaAllowed ? (
                  <button className="primary" onClick={() => open('past', c.id)}>
                    模拟对话
                    <ArrowUpRight size={15} />
                  </button>
                ) : (
                  <span className="tiny">未授权模拟对话</span>
                )}
              </div>
            </>
          )}
          <button className="dottedAction" onClick={() => open('seal')}>
            <Plus size={16} />
            封存此刻
          </button>
        </>
      )}
    </>
  )
}
function ClinicalPanel() {
  const { data, open, mini, showDetail } = useDesk()
  const { locate } = useExplorer()
  const r = data.clinical
  return (
    <>
      <div className="subhead">
        <h2>医患共看</h2>
        <Tool label="新增就诊记录" onClick={() => open('visit')}>
          <Plus />
        </Tool>
      </div>
      <p className="tiny clinicalTag">
        {data.demo ? '演示病程' : '个人转录'} · {r.records.length} 次就诊 · {r.versionCount} 份版本
      </p>
      <button className="primary wideAction" onClick={() => open('share')}>
        <Link2 size={17} />
        生成 30 秒就诊摘要
        <ArrowRight size={16} />
      </button>
      {r.records.length > 0 ? (
        <div className="visitList">
          {[...r.records].reverse().map((v) => (
            <div key={v.id}>
              <button className="visit" onClick={() => open('visit', v.rootId)}>
                <div>
                  <small>
                    {dateText(v.date)} · v{v.version}
                  </small>
                  <b>
                    {v.institution} · {v.department}
                  </b>
                  <p>{v.diagnosis}</p>
                </div>
                <ChevronRight size={16} />
              </button>
              {v.regionId && (
                <button
                  className="link"
                  onClick={() => {
                    locate(v.regionId)
                    if (mini) showDetail(false)
                  }}
                >
                  <Focus size={13} />
                  {v.regionLabel}
                </button>
              )}
            </div>
          ))}
        </div>
      ) : (
        <p className="bodyCopy">
          把不同机构的就诊原文放在同一条时间线上。你可以在分享前挑选记录、隐藏原文并设置时限。
        </p>
      )}
      <button className="dottedAction" onClick={() => open('visit')}>
        <PenLine size={15} />
        新增就诊记录
      </button>
      {r.findings.length > 0 && (
        <section className="auditNotes">
          <h3>待核对线索 · {r.findings.length}</h3>
          {r.findings.map((f) => (
            <details key={f.id}>
              <summary>{f.title}</summary>
              <p>{f.detail}</p>
              <p>{f.question}</p>
            </details>
          ))}
        </section>
      )}
      <p className="hint">供诊前整理与复核，文字差异不能说明诊断对错。</p>
    </>
  )
}

export default function Panels() {
  const { mode, modeDetail, showDetail, mini, session, ghost } = useDesk()
  const { view } = useExplorer()
  const inspect = view.focus && (view.picking || (modeDetail && (view.inspect || mode === 'home'))) && !ghost
  const pane = useRef<HTMLElement>(null)
  useEffect(() => {
    if (pane.current) pane.current.scrollTop = 0
  }, [mode, session?.id, inspect, view.focus])
  if (mini && view.picking) return null
  if (mini && !modeDetail)
    return (
      <button
        className="mobileReveal glass"
        onClick={() => showDetail(true)}
        aria-label={view.focus && view.inspect ? titleOf(view.focus) + ' · 结构详情' : undefined}
      >
        <span>
          {mode === 'home' || view.inspect
            ? view.focus
              ? titleOf(view.focus)
              : session
                ? '当前观察'
                : '我的分身'
            : headings[mode]}
        </span>
        <ChevronRight size={15} style={view.inspect ? { transform: 'rotate(-90deg)' } : undefined} />
      </button>
    )
  return (
    <>
      {mini && <div className="mobileShade" onClick={() => showDetail(false)} />}
      <aside
        className={'floatingPanel glass ' + (inspect ? 'structure' : mode) + 'Panel'}
        ref={pane}
        aria-label={inspect ? '结构详情' : headings[mode]}
      >
        {mini && (
          <button className="hideDetails" onClick={() => showDetail(false)}>
            <ChevronDown size={17} />
            收起
          </button>
        )}
        {inspect ? (
          <StructureInfo id={view.focus} />
        ) : mode === 'home' ? (
          <HomePanel />
        ) : mode === 'chain' ? (
          <ChainPanel />
        ) : mode === 'time' ? (
          <TimePanel />
        ) : (
          <ClinicalPanel />
        )}
      </aside>
    </>
  )
}
