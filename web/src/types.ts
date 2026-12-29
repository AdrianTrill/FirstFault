export type Role = 'root cause' | 'suspect' | 'failing' | 'between'

export interface Entry {
  start: string
  end: string | null
  source: 'change' | 'alert' | 'event' | 'health'
  ref: string
  text: string
}

export interface Step {
  seconds: number
  turns: number
  queries: number
}

export interface Finding {
  name: string
  claim: string
  citations: string[]
}

export type Verdict = 'root_cause' | 'symptom' | 'unrelated'

export interface JudgedSuspect {
  finding: Finding
  verdict: Verdict
  reason: string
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
  carried_failure: boolean
}

export interface Replay {
  incident: string
  seconds: number
  timeline: Entry[]
  before_list: Step
  after_list: Step
  suspects: JudgedSuspect[]
  root_causes: Finding[]
  nodes: GraphNode[]
  edges: GraphEdge[]
  rows: Record<string, string>
  standard_agent: { names: string[]; explanation: string; score: number }[]
}

export interface Interval {
  mean: number
  low: number
  high: number
}

/** How far FirstFault is ahead of the standard agent, and what brings it there. */
export interface Lead {
  points: Interval
  shares: { label: string; points: Interval }[]
}

export interface IncidentScores {
  incident: string
  baseline: number
  baseline_with_rule: number
  firstfault: number
}

export interface Results {
  agents: { agent: string; score: Interval }[]
  lead: Lead
  /** The same, with every doubtful match counted as wrong. */
  strict_lead: Lead
  names: number
  confirmed_names: number
  incidents: IncidentScores[]
  version_2: number
}

/** An agent's result on the second benchmark. */
export interface Player {
  agent: string
  label: string
  cases: number
  first_right: Interval
  among_first: number
  by_set: Record<string, number>
  turns: number
  minutes: number
  public_cost_usd: number
  lead: Interval | null
}
