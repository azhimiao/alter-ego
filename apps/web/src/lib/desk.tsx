'use client'
import { createContext, useContext } from 'react'
import type { State, Profile, Mode, Session, Checkpoint, Channel, Notice, DoctorBrief } from './types'
import type { Horizon, ForkData, ForkId } from '@/components/timeline/ForkView'
import type { Shape } from './atlas'

export type Panel =
  | 'explore'
  | 'more'
  | 'quick'
  | 'account'
  | 'companion'
  | 'settings'
  | 'storage'
  | 'upload'
  | 'reports'
  | 'photos'
  | 'library'
  | 'study'
  | 'series'
  | 'protocol'
  | 'dispute'
  | 'seal'
  | 'archive'
  | 'past'
  | 'visit'
  | 'share'
  | 'log'
  | 'legal'
  | 'confirm'
  | 'follow'
  | 'alert'
  | 'guide'
  | 'shape'
  | 'sources'
  | 'response'
  | 'brief'
export type Route = { type: Panel; key?: string }
export const routes: Record<Panel, string> = {
  explore: '探索分身',
  more: '更多',
  quick: '记录感受',
  account: '我的档案',
  companion: '身心助手',
  settings: '本机与档案',
  storage: '我的资料',
  upload: '导入资料',
  reports: '报告与指标',
  photos: '照片对照',
  library: '研究文献',
  study: '研究室',
  series: '个人时序对照',
  protocol: '前瞻观察',
  dispute: '我觉得不是这样',
  seal: '封存此刻',
  archive: '存档详情',
  past: '与过去的自己对话',
  visit: '就诊记录',
  share: '授权只读摘要',
  log: '记录检索',
  legal: '来源与使用边界',
  confirm: '核对自述数值',
  follow: '支线随访',
  alert: '先关注眼前的安全',
  guide: '操作指南',
  shape: '照片建模与外观',
  sources: '这条解释从哪里来',
  response: '这次的识别结果',
  brief: '医生视图预览',
}
export type Desk = {
  conversation: import('react').MutableRefObject<import('@/components/assistant/types').Thread | null>
  data: State
  profile: Profile
  session: Session | null
  mode: Mode
  setMode: (value: Mode) => void
  pending: boolean
  announce: (message: string) => void
  alert: (n: Notice) => void
  notice: Notice | null
  switchProfile: (id: Profile) => void
  refresh: () => Promise<State>
  submit: (text: string) => Promise<boolean>
  update: <T = unknown>(path: string, payload?: object | FormData) => Promise<T>
  read: <T = unknown>(path: string, payload?: unknown) => Promise<T>
  route: Route | null
  open: (type: Panel, key?: string) => void
  back: () => void
  close: () => void
  hasParent: boolean
  selectSession: (value: Session | null) => void
  challenge: (reason: string) => Promise<void>
  ghost: Checkpoint | null
  selectGhost: (c: Checkpoint | null) => void
  timeMode: 'past' | 'future'
  setTime: (m: 'past' | 'future') => void
  horizon: Horizon
  setHorizon: (d: Horizon) => void
  forkId: ForkId
  setFork: (id: ForkId) => void
  forks: ForkData | null
  trial: Channel | null
  setTrial: (c: Channel | null) => void
  brief: DoctorBrief | null
  preview: (b: DoctorBrief | null) => void
  shapeOverride: (s: Shape | null) => void
  modeDetail: boolean
  showDetail: (on: boolean) => void
  reduce: boolean
  setReduce: (on: boolean) => void
  mini: boolean
}
export const Context = createContext<Desk | null>(null)
export function useDesk() {
  const v = useContext(Context)
  if (!v) throw new Error('Missing desk')
  return v
}
