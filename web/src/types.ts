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
  /** Its place in the graph. */
  node: string
  verdict: Verdict
  reason: string
}

export interface Signal {
  measure: 'p95 latency' | 'CPU' | 'errors logged'
  points: [time: string, value: number][]
  /** When it first rose above twice of anything measured before the fault. */
  jumped: string | null
}

/** What was recorded about an entity during the incident. */
export interface Vitals {
  signal: Signal | null
  /** Every minute with an event about it. */
  events: string[]
  /** Every time that someone changed it. */
  edits: string[]
  first_warning: string | null
}

export interface GraphNode {
  id: string
  role: Role
  column: number
  vitals: Vitals
}

export interface GraphEdge {
  source: string
  target: string
  why: string
  carried_failure: boolean
}

/** A change that the root cause cites. */
export interface Edit {
  time: string
  entity: string
  field: string
  old: string
  new: string
}

export interface Replay {
  incident: string
  seconds: number
  /** How much recorded data the timeline sums up. */
  raw_rows: number
  /** The part of the recording that is worth watching. */
  start: string
  end: string
  timeline: Entry[]
  before_list: Step
  after_list: Step
  suspects: JudgedSuspect[]
  root_causes: Finding[]
  /** False if the answer is only the best lead. */
  proven: boolean
  /** Empty in investigations by older versions. */
  summary: string
  /** Which command would show whether an unproven lead is right. */
  check?: string
  /** What the model suggests, if it was asked to. */
  fix: string
  /** When the root cause set in. */
  began: string | null
  edits: Edit[]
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
  /** Incidents whose expected answer doesn't fit the data. */
  flaws: Record<string, { kind: string; explanation: string }>
  as_scored: Comparison
  /** With what the data shows as the answer where a flag never took effect. */
  corrected: Comparison
  /** Only the incidents without a flaw. */
  sound: Comparison
}

/** The standard agent and FirstFault on some of the incidents. */
export interface Comparison {
  incidents: number
  baseline: number
  firstfault: number
  lead: Interval
}

/** The match against HolmesGPT, on HolmesGPT's own test cases. */
export interface Match {
  standings: {
    tool: string
    label: string
    passed: Interval
    always: number
    never: number
    seconds: number
    calls: number
    public_cost_usd: number
  }[]
  lead: Interval
  cases: { case: string; question: string; passed: Record<string, number> }[]
}

/** The rematch against HolmesGPT, on the faults of SREGym. */
export interface Rematch {
  standings: Match['standings']
  lead: Interval
  faults: { fault: string; what: string; passed: Record<string, number> }[]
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

/** One investigation of a user's own cluster. */
export interface Page {
  /** What the person on call said, if anything. */
  problem: string
  /** Where the data comes from, such as the name of the cluster. */
  source: string
  replay: Replay
}
