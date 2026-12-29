import { label } from '../../format.ts'
import type { Hop, Scene } from './script.ts'
import { clock, day, isEarlierDay, type Span } from './time.ts'

const DAY = 86_400_000

function captionOf({ step, now, reached }: Scene, route: Hop[], span: Span): string {
  if (step === 0) return 'The incident as it was recorded'
  if (step < 3 || reached > route.length) return 'The recording ends'
  const when = isEarlierDay(now, span) ? `, on ${day(now)}` : ''
  if (reached < 2) return `The fault begins${when}`
  return `It reaches ${label(route[reached - 1]?.id ?? '')}`
}

interface Props {
  scene: Scene
  route: Hop[]
  span: Span
  isLarge: boolean
}

/** Runs through the incident first, and later follows the failure. */
export function IncidentClock({ scene, route, span, isLarge }: Props) {
  return (
    <>
      <p
        className={`font-semibold tracking-tight text-white tabular-nums ${isLarge ? '-ml-0.5 text-5xl' : 'text-3xl'}`}
      >
        <span
          aria-hidden="true"
          className="count-clock"
          style={{ '--count': Math.floor((scene.now % DAY) / 1000) }}
        />
        <span className="sr-only">{clock(scene.now)}</span>
      </p>
      <p className="mt-1 text-sm text-slate-400">{captionOf(scene, route, span)}</p>
    </>
  )
}
