export type Role = 'root cause' | 'suspect' | 'failing' | 'between'

export interface Entry {
  start: string
  end: string | null
  source: 'change' | 'alert' | 'event' | 'health'
  ref: string
  text: string
}

export interface Step {
  name: string
  seconds: number
  turns: number
  queries: string[]
}

export interface Finding {
  name: string
  claim: string
  citations: string[]
}

export interface Verdict {
  verdict: 'root_cause' | 'symptom' | 'unrelated'
  reasoning: string
  caused_by: string
}

export interface TestedSuspect {
  suspect: Finding
  verdict: Verdict | null
  step: Step | null
}

export interface GraphNode {
  id: string
  role: Role
  column: number
}

export interface GraphEdge {
  source: string
  target: string
  why: string
}

export interface Replay {
  incident: string
  seconds: number
  timeline: Entry[]
  listing: Step
  tests: TestedSuspect[]
  decision: Step
  root_causes: Finding[]
  nodes: GraphNode[]
  edges: GraphEdge[]
  rows: Record<string, string>
  standard_agent: { names: string[]; score: number }[]
}

export interface Interval {
  mean: number
  low: number
  high: number
}

export interface AgentSummary {
  agent: string
  runs: number
  score: number
  finished: number
  turns: number
  minutes: number
  public_cost_usd: number
}

export interface GroupResult {
  label: string
  incidents: number
  baseline: number
  firstfault: number
  difference: Interval
}

export interface Results {
  baseline: Interval
  firstfault: Interval
  difference: Interval
  names: number
  confirmed_names: number
  worst_case: Interval
  worst_case_others: Interval
  agents: AgentSummary[]
  groups: GroupResult[]
  incidents: { incident: string; baseline: number; firstfault: number }[]
  steps: { label: string; score: number }[]
}
