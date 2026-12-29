import { count, label } from '../../format.ts'
import type { Replay } from '../../types.ts'
import { placeOf, routeOf } from './script.ts'
import { firstSentence } from './text.ts'
import { type Span, timeIn, toMoment } from './time.ts'

function roughly(milliseconds: number): string {
  const seconds = Math.round(milliseconds / 1000)
  return seconds < 60 ? count(seconds, 'second') : count(Math.round(seconds / 60), 'minute')
}

function answerTo(id: string, replay: Replay, span: Span): string {
  const { nodes, suspects, standard_agent } = replay
  const isStandardAnswer = standard_agent.every(
    ({ names }) => names.length === 1 && names[0] === id,
  )
  if (nodes.find((node) => node.id === id)?.role === 'root cause') {
    return 'You found it. The standard agent didn’t, in any of its runs.'
  }
  const moment = routeOf(replay).find((hop) => hop.id === id)?.moment
  if (moment) {
    const company = isStandardAnswer ? ', and so did the standard agent in every run' : ''
    const later = replay.began ? `, ${roughly(moment - toMoment(replay.began))} after it began` : ''
    return `You picked a victim${company}. The failure only got there at ${timeIn(moment, span)}${later}.`
  }
  const suspect = suspects[placeOf(id, replay)]
  return `It played no part. ${suspect ? firstSentence(suspect.reason) : ''}`
}

interface Props {
  id: string
  replay: Replay
  span: Span
}

/** Tells visitors how their guess turned out. */
export function YourPick({ id, replay, span }: Props) {
  return (
    <div className="animate-rise border-l-4 border-indigo-400 pl-4">
      <h3 className="font-semibold text-white">
        <span className="text-indigo-300">Your pick:</span> <span translate="no">{label(id)}</span>
      </h3>
      <p className="mt-1 text-pretty">{answerTo(id, replay, span)}</p>
    </div>
  )
}
