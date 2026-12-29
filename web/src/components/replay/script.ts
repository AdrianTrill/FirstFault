import type { GraphNode, Replay, Verdict } from '../../types.ts'
import { type Span, toMoment } from './time.ts'

export const STEPS = ['Facts', 'Suspects', 'Verdicts', 'Cause']

// In ticks. A verdict takes longer to read than a name.
const INCIDENT = 20
const START = 2
const PER_SUSPECT = 2
const PER_VERDICT = 3
const PER_HOP = 3
const TIME_TO_READ = 8

export type Look = 'quiet' | 'warning' | 'suspect' | 'hit' | 'lead' | Verdict

/** What the replay shows at one moment. */
export interface Scene {
  step: number
  /** How far the incident's clock has got. */
  now: number
  listed: number
  /** How many suspects have a verdict, counted from the last one on the list. */
  judged: number
  /** How many entities the failure has reached, counted from the root cause. */
  reached: number
}

export interface Hop {
  id: string
  /** When the failure got there, if its measurements show it. */
  moment: number | undefined
}

/** The way the failure took, from the root cause to the service that users see. */
export function routeOf({ nodes, edges, began }: Replay): Hop[] {
  const carriers = new Set(
    edges.filter((edge) => edge.carried_failure).flatMap(({ source, target }) => [source, target]),
  )
  return nodes
    .filter(({ id, role }) => role === 'root cause' || carriers.has(id))
    .toSorted((a, b) => a.column - b.column)
    .map(({ id, role, vitals }) => {
      const jumped = vitals.signal?.jumped
      const first = role === 'root cause' ? (began ?? jumped) : jumped
      return { id, moment: first ? toMoment(first) : undefined }
    })
}

export function lengthsOf(replay: Replay): number[] {
  const suspects = replay.suspects.length
  return [
    INCIDENT,
    START + PER_SUSPECT * suspects + TIME_TO_READ,
    START + PER_VERDICT * suspects + TIME_TO_READ,
    START + PER_HOP * routeOf(replay).length + TIME_TO_READ,
  ]
}

export function sceneAt(step: number, tick: number, replay: Replay, span: Span): Scene {
  const suspects = replay.suspects.length
  const route = routeOf(replay)
  const shown = (every: number, all: number) =>
    Math.min(all, Math.max(0, Math.floor((tick - START) / every) + 1))
  const reached = step === 3 ? shown(PER_HOP, route.length + 1) : 0
  const recorded = step === 0 ? span.start + (tick / INCIDENT) * (span.end - span.start) : span.end
  // On the last step, the clock goes back and follows the failure.
  const passed = route.slice(0, Math.max(1, reached)).flatMap(({ moment }) => moment ?? [])
  const isFollowing = step === 3 && reached <= route.length && passed.length > 0
  return {
    step,
    now: isFollowing ? Math.max(...passed) : recorded,
    listed: step === 0 ? 0 : step === 1 ? shown(PER_SUSPECT, suspects) : suspects,
    judged: step < 2 ? 0 : step === 2 ? shown(PER_VERDICT, suspects) : suspects,
    reached,
  }
}

/** Where an entity is on the list of suspects, or -1. A root cause counts before its symptoms. */
export function placeOf(id: string, { suspects }: Replay): number {
  const cause = suspects.findIndex(({ node, verdict }) => node === id && verdict === 'root_cause')
  return cause >= 0 ? cause : suspects.findIndex(({ node }) => node === id)
}

export function lookOf(node: GraphNode, replay: Replay, scene: Scene): Look {
  const hop = routeOf(replay).findIndex(({ id }) => id === node.id)
  if (node.role !== 'root cause' && hop >= 0 && hop < scene.reached) return 'hit'
  const index = placeOf(node.id, replay)
  const suspect = replay.suspects[index]
  if (suspect && index >= replay.suspects.length - scene.judged) {
    return suspect.verdict === 'root_cause' && !replay.proven ? 'lead' : suspect.verdict
  }
  if (suspect && index < scene.listed) return 'suspect'
  const { first_warning } = node.vitals
  return first_warning && toMoment(first_warning) <= scene.now ? 'warning' : 'quiet'
}
