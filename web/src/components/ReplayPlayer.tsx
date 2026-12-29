import { useEffect, useState } from 'react'
import { duration, parts } from '../format.ts'
import type { Replay } from '../types.ts'
import { ServiceGraph } from './ServiceGraph.tsx'
import { StepPanel } from './StepPanel.tsx'
import { Timeline } from './Timeline.tsx'

const PHASES = ['Collect the facts', 'List suspects', 'Rule them out', 'Name the root cause']
const SECONDS_PER_PHASE = 7

/** Read the time of the first row that the root cause cites, in the timeline's own format. */
function firstEvidence(replay: Replay): string | undefined {
  const times = replay.root_causes
    .flatMap(({ citations }) => citations)
    .flatMap(
      (ref) =>
        /\btime=(\S+) (\S+)/
          .exec(replay.rows[ref] ?? '')
          ?.slice(1)
          .join('T') ?? [],
    )
  return times.sort()[0]
}

export function ReplayPlayer({ replay }: { replay: Replay }) {
  const [phase, setPhase] = useState(0)
  const [playing, setPlaying] = useState(false)
  const last = PHASES.length - 1

  useEffect(() => {
    if (!playing) return
    const timer = setTimeout(() => {
      setPhase(Math.min(phase + 1, last))
      if (phase + 1 >= last) setPlaying(false)
    }, SECONDS_PER_PHASE * 1000)
    return () => clearTimeout(timer)
  }, [playing, phase, last])

  const go = (next: number) => {
    setPlaying(false)
    setPhase(next)
  }
  const play = () => {
    if (phase === last) setPhase(0)
    setPlaying(!playing)
  }
  const suspects = replay.suspects.map(({ finding }) => finding.name)
  const affected = replay.edges
    .filter((edge) => edge.carried_failure)
    .flatMap(({ source, target }) => [source, target])
  const highlight = [[], suspects, suspects, affected][phase]?.map((id) => parts(id).name) ?? []
  const moment = phase === 0 ? undefined : firstEvidence(replay)

  return (
    <section id="replay" className="mx-auto max-w-6xl px-4 py-14">
      <h2 className="text-3xl font-bold text-slate-900">Watch one investigation</h2>
      <p className="mt-2 max-w-3xl">
        This is a real run of FirstFault 2 on {replay.incident} from ITBench-AA, chosen because it
        is easy to follow. It took {duration(replay.seconds)}.
      </p>
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={play}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-700"
        >
          {playing ? 'Pause' : phase === last ? 'Play again' : 'Play'}
        </button>
        {PHASES.map((label, index) => (
          <button
            key={label}
            type="button"
            aria-current={index === phase ? 'step' : undefined}
            onClick={() => go(index)}
            className={`rounded-lg border px-3 py-2 text-sm ${
              index === phase
                ? 'border-indigo-600 bg-indigo-600 font-semibold text-white'
                : 'border-slate-300 hover:border-slate-500'
            }`}
          >
            {index + 1}. {label}
          </button>
        ))}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <div className="min-w-0 space-y-5 lg:col-span-3">
          <ServiceGraph replay={replay} phase={phase} />
          <StepPanel replay={replay} phase={phase} />
        </div>
        <div className="min-w-0 lg:col-span-2">
          <Timeline entries={replay.timeline} highlight={highlight} moment={moment} />
        </div>
      </div>
    </section>
  )
}
