import type { ClinicalAuditEntry, OrchestratorResponse, TwinCheckpoint } from '@shared/src/twin-state'
import type { Shape } from './atlas'
import type { Analysis, Row } from '@/components/research/SeriesView'
import type { Plan, Result } from '@/components/research/ProtocolView'
import type { DoctorBrief } from '@/components/clinical/DoctorView'
import type { Preview } from '@/components/data/ImportPanel'
export type { Analysis, Row, DoctorBrief, Preview }
export type Profile = 'demo' | 'personal'
export type Mode = 'home' | 'chain' | 'time' | 'clinical'
export type Channel = 'mind' | 'body'
export type Metric = 'hr' | 'hrv' | 'sleep' | 'steps' | 'breathing' | 'pain' | 'stress' | 'mood'
export type Summary = Partial<Record<Metric, number>> & {
  hrType?: string
  hrvType?: string
  dates: Record<string, string>
  sources: Record<string, string>
}
export type RecordNote = {
  id: string
  text: string
  date: string
  kind: string
  timestamp: string
  regionId: string
  sessionId?: string
  source?: string
}
export type Checkpoint = Omit<TwinCheckpoint, 'clinicalRecords'> & {
  date: string
  shape: Shape
  summary: Summary
  regionId: string
  eventCount: number
  recordCount: number
  parentHash: string
  demo: boolean
}
export type Visit = ClinicalAuditEntry & {
  rootId: string
  version: number
  regionId: string
  note: string
  source: string
  timestamp: string
  symptomScore?: number
  context?: string
}
export type CheckpointDetail = Checkpoint & {
  events: RecordNote[]
  clinicalRecords: Visit[]
  reportRefs: string[]
}
export type Notice = {
  kind: 'urgent' | 'crisis'
  message: string
  title: string
  url: string
  source: string
}
export type Signal = {
  key: Metric
  label: string
  grade: string
  date: string
  unit: string
  source: string
  value: number
  median?: number
  n: number
  delta?: number
}
export type Candidate = {
  id: string
  title: string
  hypothesis: string
  check: string
  confidence: number
  score: number
}
export type Session = OrchestratorResponse & {
  id: string
  createdAt: string
  trace: string[]
  auditCount: number
  observations: {
    regionIds: string[]
    symptom: string
    context: string
    moodCue: string
    timeCue: string
    date: string
    intent: 'sense' | 'question' | 'explore'
    metrics: Partial<Record<Metric, number>> & { hrType?: string; hrvType?: string }
    needsSide: boolean
    negated: string[]
  }
  evidenceIds: string[]
  signals: Signal[]
  comparable: boolean
  logic: string
  contextNotes: (RecordNote & { score: number; matches: string[] })[]
  alternatives: Candidate[]
  question: string
  challengeHistory: {
    at: string
    text: string
    label: string
    before: number
    after: number
    replacement: string
  }[]
  model: { model?: string; reason?: string; used: boolean; elapsed_ms?: number }
}
export type SummaryGrant = { id: string; expiresAt: string; createdAt: string; redacted: boolean }
export type Report = {
  id: string
  date: string
  source: string
  markers: Preview['markers']
  warnings: string[]
  text?: string
}
export type State = {
  demo: boolean
  revision: number
  shape: Shape
  summary: Summary
  analysis: Analysis
  createdAt: string
  events: RecordNote[]
  current: Session | null
  rows: Row[]
  reports: Report[]
  photos: { id: string; date: string; regionId: string; url: string }[]
  sessions: { id: string; date: string; text: string; challenges: number }[]
  imports: {
    id: string
    kind: string
    sessionId?: string
    added: number
    skipped?: number
    at: string
    source: string
    days?: number
  }[]
  records: Visit[]
  shares: SummaryGrant[]
  clinical: Pick<DoctorBrief, 'versionCount' | 'records' | 'findings' | 'method' | 'limits'>
  checkpoints: Checkpoint[]
  plans: (Plan & { archived: boolean; result: Result })[]
  forecasts: {
    id: string
    registered: string
    title: string
    days: number
    count: number
    dates: string[]
    mae: number | null
    end: string
    assumption: string
  }[]
  settings: {
    today: string
    speech: { available: boolean; engine: string; model: string; reason: string }
    llm: { enabled: boolean; available: boolean; loaded: boolean; model: string }
    protection: string
  }
}
export const metrics: Record<Metric, [string, string]> = {
  hr: ['心率', '次/分'],
  hrv: ['HRV', 'ms'],
  sleep: ['总睡眠', '小时'],
  pain: ['全身疼痛', '/10'],
  stress: ['压力', '/10'],
  mood: ['积极情绪', '/10'],
  steps: ['步数', '步'],
  breathing: ['呼吸', '次/分'],
}
export const dateText = (s: string) => s?.slice(0, 10).replaceAll('-', '.') || '暂无日期'
export const shortDate = (s: string) => s?.slice(5, 10).replace('-', '月') + '日'
export const timeText = (s: string) =>
  new Date(s).toLocaleString('zh-CN', {
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
export const percent = (n: number) => Math.round(n * 100) + '%'
