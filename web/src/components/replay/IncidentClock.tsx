import { label } from '../../format.ts'
import type { Hop, Scene } from './script.ts'
import { clock } from './time.ts'

const DAY = 86_400_000

function captionOf({ step, reached }: Scene, route: Hop[]): string {
  if (step === 0) return 'The incident as it was recorded'
  if (step < 3 || reached > route.length) return 'The recording ends'
  if (reached < 2) return 'The fault begins'
  return `It reaches ${label(route[reached - 1]?.id ?? '')}`
}

interface Props {
  scene: Scene
  route: Hop[]
  isLarge: boolean
}

/** Runs through the incident first, and later follows the failure. */
export function IncidentClock({ scene, route, isLarge }: Props) {
  return (
    <>
      <p
        className={`font-semibold tracking-tight text-white tabular-nums ${isLarge ? '-ml-1 text-6xl' : 'text-3xl'}`}
      >
        <span
          aria-hidden="true"
          className="count-clock"
          style={{ '--count': Math.floor((scene.now % DAY) / 1000) }}
        />
        <span className="sr-only">{clock(scene.now)}</span>
      </p>
      <p className="mt-1 text-sm text-slate-400">{captionOf(scene, route)}</p>
    </>
  )
}
