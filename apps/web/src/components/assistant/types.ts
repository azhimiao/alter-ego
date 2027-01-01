export type Mode = 'listen' | 'explore' | 'steps'
export type Clip = { kind: 'feeling' | 'body' | 'context' | 'need'; quote: string; regionId?: string }
export type Reading = { label: string; unit: string; date: string; value: number; source: string }
export type Reply = {
  reply: string
  engine: string
  notes: Clip[]
  suggestions: string[]
  metrics?: Reading[]
  regionId?: string
  noRecord?: boolean
}
export type Pair = Reply & { user: string; id: number }
export type Thread = { pairs: Pair[]; mode: Mode; useContext: boolean; line: string; firstUnsaved: number }
export const emptyThread = (): Thread => ({
  pairs: [],
  mode: 'listen',
  useContext: false,
  line: '',
  firstUnsaved: 0,
})
