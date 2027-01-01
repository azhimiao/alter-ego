'use client'

import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { ArrowUp, ArrowUpRight, Check, ChevronDown, Copy, Search, X } from 'lucide-react'
import papers from '../../../../../packages/shared-schema/research.json'
import styles from './Library.module.css'

type Paper = (typeof papers)[number]
type LibraryProps = { initialTopic?: string; initialId?: string }

const topics: Record<string, string> = {
  pain: '疼痛',
  sleep: '睡眠',
  mood: '情绪',
  stress: '压力',
  hrv: '心率变异性 HRV',
  neural: '神经生理',
  interoception: '内感受',
  gut: '肠脑互动',
  head: '头痛',
  activity: '身体活动',
  methods: '研究方法',
  vr: '虚拟现实 VR',
  safety: '风险与安全',
}

const normalize = (value: string) => value.normalize('NFKC').toLowerCase().trim()
const topicName = (key: string) => topics[key] ?? key
const index = papers.map((paper) => ({
  paper,
  text: normalize(
    [
      paper.id,
      paper.zhTitle,
      paper.title,
      paper.authors,
      paper.year,
      paper.journal,
      paper.grade,
      paper.design,
      paper.sample,
      paper.finding,
      paper.limit,
      paper.application,
      paper.doi,
      paper.url,
      ...paper.topics,
      ...paper.topics.map(topicName),
    ].join(' '),
  ),
}))

function Citation({ paper }: { paper: Paper }) {
  const [state, setState] = useState<'idle' | 'copied' | 'manual'>('idle')
  const manual = useRef<HTMLTextAreaElement>(null)
  const doiUrl = paper.doi ? `https://doi.org/${paper.doi}` : ''
  const title = /[.?!]$/.test(paper.title) ? paper.title : paper.title + '.'
  const citation = `${paper.authors} (${paper.year}). ${title} ${paper.journal}. ${doiUrl || paper.url}`

  useEffect(() => {
    if (state === 'manual') manual.current?.select()
    if (state !== 'copied') return
    const timer = window.setTimeout(() => setState('idle'), 2500)
    return () => window.clearTimeout(timer)
  }, [state])

  async function copyCitation() {
    try {
      await navigator.clipboard.writeText(citation)
      setState('copied')
    } catch {
      setState('manual')
    }
  }

  return (
    <div className={styles.citation}>
      <p className={styles.original} lang="en">
        {paper.title}
      </p>
      <p className={styles.byline}>
        {paper.authors} · <cite>{paper.journal}</cite> · {paper.year}
      </p>
      <div className={styles.actions}>
        {doiUrl && (
          <a href={doiUrl} target="_blank" rel="noopener noreferrer" title="在新标签页打开 DOI">
            <span>DOI {paper.doi}</span>
            <ArrowUpRight size={14} aria-hidden />
          </a>
        )}
        {paper.url && paper.url !== doiUrl && (
          <a href={paper.url} target="_blank" rel="noopener noreferrer" title="在新标签页查看文献来源">
            {paper.url.startsWith('https://pubmed.ncbi.nlm.nih.gov/') ? 'PubMed' : '文献来源'}
            <ArrowUpRight size={14} aria-hidden />
          </a>
        )}
        <button type="button" onClick={copyCitation} aria-live="polite">
          {state === 'copied' ? (
            <>
              <Check size={14} aria-hidden />
              已复制
            </>
          ) : (
            <>
              <Copy size={14} aria-hidden />
              复制引文
            </>
          )}
        </button>
      </div>
      {state === 'manual' && (
        <label className={styles.manual}>
          无法直接写入剪贴板，请手动复制下方引文。
          <textarea
            ref={manual}
            readOnly
            rows={4}
            value={citation}
            onFocus={(event) => event.target.select()}
          />
        </label>
      )}
    </div>
  )
}

function LibraryBrowser({ initialTopic = '', initialId = '' }: LibraryProps) {
  const start = papers.find((paper) => paper.id === initialId)
  // A direct citation takes precedence over a conflicting topic filter.
  const [topic, setTopic] = useState(
    papers.some((paper) => paper.topics.includes(initialTopic)) &&
      (!start || start.topics.includes(initialTopic))
      ? initialTopic
      : '',
  )
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(initialId)
  const search = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const panelId = useId()
  const terms = normalize(query).split(/\s+/).filter(Boolean)
  const results = index
    .filter(
      ({ paper, text }) =>
        (!topic || paper.topics.includes(topic)) && terms.every((word) => text.includes(word)),
    )
    .map(({ paper }) => paper)
  const active = results.find((paper) => paper.id === selected) ?? results[0]

  // Keep an incoming citation in view without scrolling the enclosing dialog.
  useEffect(() => {
    const container = list.current
    const item = container?.querySelector<HTMLElement>('[aria-selected="true"]')
    if (!container || !item) return
    const bottom = item.offsetTop + item.offsetHeight
    if (item.offsetTop < container.scrollTop) container.scrollTop = item.offsetTop
    else if (bottom > container.scrollTop + container.clientHeight)
      container.scrollTop = bottom - container.clientHeight
  }, [active?.id, query, topic])

  function navigate(event: KeyboardEvent<HTMLDivElement>) {
    if (!active) return
    const current = results.indexOf(active)
    let next: number
    switch (event.key) {
      case 'ArrowDown':
        next = (current + 1) % results.length
        break
      case 'ArrowUp':
        next = (current + results.length - 1) % results.length
        break
      case 'Home':
        next = 0
        break
      case 'End':
        next = results.length - 1
        break
      default:
        return
    }
    event.preventDefault()
    setSelected(results[next].id)
    event.currentTarget.querySelectorAll('button')[next]?.focus({ preventScroll: true })
  }

  return (
    <div className={styles.library}>
      <div className={styles.grid}>
        <div className={styles.filters}>
          <div className={styles.search}>
            <Search size={16} aria-hidden />
            <input
              ref={search}
              type="search"
              autoComplete="off"
              aria-label="搜索文献，可用空格分隔多个关键词"
              placeholder="搜关键词、作者或 DOI"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
            {query && (
              <button
                type="button"
                aria-label="清空搜索"
                onClick={() => {
                  setQuery('')
                  search.current?.focus()
                }}
              >
                <X size={16} aria-hidden />
              </button>
            )}
          </div>
          <div className={styles.controls}>
            <div className={styles.topic}>
              <select
                aria-label="筛选研究主题"
                value={topic}
                onChange={(event) => setTopic(event.target.value)}
              >
                <option value="">全部主题</option>
                {Object.entries(topics).map(([key, name]) => (
                  <option key={key} value={key}>
                    {name}
                  </option>
                ))}
              </select>
              <ChevronDown size={15} aria-hidden />
            </div>
            <span role="status">
              {results.length} / {papers.length} 篇
            </span>
          </div>
          {!start && initialId && selected === initialId && (
            <p role="status">未找到指定文献，已列出其他条目。</p>
          )}
        </div>
        {active ? (
          <>
            <div
              ref={list}
              className={styles.list}
              role="tablist"
              aria-label="文献列表"
              aria-orientation="vertical"
              onKeyDown={navigate}
            >
              {results.map((paper) => (
                <button
                  key={paper.id}
                  id={`${panelId}-${paper.id}`}
                  type="button"
                  role="tab"
                  aria-controls={panelId}
                  aria-selected={paper === active}
                  tabIndex={paper === active ? 0 : -1}
                  onClick={() => setSelected(paper.id)}
                >
                  <span>{paper.zhTitle}</span>
                  <small>
                    {paper.year} · {paper.grade}
                  </small>
                </button>
              ))}
            </div>
            <article
              className={styles.reader}
              key={active.id}
              id={panelId}
              role="tabpanel"
              aria-labelledby={`${panelId}-${active.id}`}
              tabIndex={0}
            >
              <p className={styles.context}>{active.topics.map(topicName).join(' · ')}</p>
              <h3>{active.zhTitle}</h3>
              <Citation paper={active} />
              <dl className={styles.details}>
                <dt>研究设计</dt>
                <dd>
                  {active.grade} · {active.design}
                </dd>
                <dt>研究样本</dt>
                <dd>{active.sample}</dd>
                <dt>主要发现</dt>
                <dd>{active.finding}</dd>
                <dt>研究局限</dt>
                <dd>{active.limit}</dd>
                <dt>应用边界</dt>
                <dd>{active.application}</dd>
              </dl>
              <p className={styles.note}>
                请结合研究设计、样本和局限理解这些发现。单凭文献无法作出个人诊断。
              </p>
              <button
                className={styles.back}
                type="button"
                onClick={() => list.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus()}
              >
                <ArrowUp size={15} aria-hidden />
                返回文献列表
              </button>
            </article>
          </>
        ) : (
          <div className={styles.empty}>
            <h3>没有匹配的文献</h3>
            <p>试试更短的关键词，或改选其他主题。</p>
            <button
              type="button"
              onClick={() => {
                setQuery('')
                setTopic('')
                search.current?.focus()
              }}
            >
              查看全部文献
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

export default function Library(props: LibraryProps) {
  return <LibraryBrowser key={JSON.stringify([props.initialId, props.initialTopic])} {...props} />
}
