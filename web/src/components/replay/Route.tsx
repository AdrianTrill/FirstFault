import { label, parts } from '../../format.ts'
import type { Replay } from '../../types.ts'
import { changeOf } from './reading.ts'
import { type Hop, routeOf } from './script.ts'
import { type Span, timeIn } from './time.ts'

/** The way from the root cause to what users see, with the time of every stop. */
export function Route({ replay, span }: { replay: Replay; span: Span }) {
  const route = routeOf(replay)
  if (route.length < 2) return null
  return (
    <div>
      <h4 className="font-semibold text-white">How the failure travelled</h4>
      <p className="text-sm text-slate-400">When each service’s measurements first jumped</p>
      <ol className="mt-3 grid gap-4 sm:grid-cols-[repeat(auto-fit,minmax(9rem,1fr))]">
        {route.map((hop, index) => (
          <Stop key={hop.id} hop={hop} index={index} replay={replay} span={span} />
        ))}
      </ol>
    </div>
  )
}

interface StopProps {
  hop: Hop
  index: number
  replay: Replay
  span: Span
}

function Stop({ hop: { id, moment }, index, replay, span }: StopProps) {
  const node = replay.nodes.find((candidate) => candidate.id === id)
  const signal = node?.vitals.signal
  const isStart = node?.role === 'root cause'
  const change = signal && moment ? changeOf(signal, moment) : 'No jump in what was measured'
  return (
    <li
      className="animate-rise border-l-2 border-rose-400 pl-3 text-sm sm:border-t-2 sm:border-l-0 sm:pt-3 sm:pl-0"
      style={{ animationDelay: `${index * 80}ms` }}
    >
      {moment && (
        <time className="font-mono text-rose-300 tabular-nums">{timeIn(moment, span)}</time>
      )}
      <p className="font-semibold wrap-anywhere text-white" translate="no">
        {isStart && !signal ? parts(id).kind : label(id)}
      </p>
      <p className="text-slate-400">{isStart ? 'The fault begins' : change}</p>
    </li>
  )
}
