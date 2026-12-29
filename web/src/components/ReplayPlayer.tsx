import { useMemo } from 'react'
import { duration } from '../format.ts'
import type { Replay } from '../types.ts'
import { Icon } from './Icon.tsx'
import { Conclusion } from './replay/Conclusion.tsx'
import { Facts } from './replay/Facts.tsx'
import { LineUp } from './replay/LineUp.tsx'
import { lengthsOf, sceneAt, STEPS } from './replay/script.ts'
import { ServiceGraph } from './replay/ServiceGraph.tsx'
import { recordedSpan } from './replay/time.ts'
import { Transport } from './replay/Transport.tsx'
import { TICK, usePlayer } from './replay/usePlayer.ts'

const PANEL = 'replay-step'

export function ReplayPlayer({ replay }: { replay: Replay }) {
  const lengths = useMemo(() => lengthsOf(replay), [replay])
  const span = useMemo(() => recordedSpan(replay), [replay])
  const player = usePlayer(lengths)
  const { step, tick, touched, pause } = player
  const scene = useMemo(() => sceneAt(step, tick, replay, span), [step, tick, replay, span])
  const seconds = Math.round((lengths.reduce((sum, length) => sum + length, 0) * TICK) / 1000)
  const { before_list, after_list } = replay

  return (
    <section
      id="replay"
      className="bg-slate-950 px-4 py-20 text-slate-300 [color-scheme:dark] sm:px-6 lg:py-28"
    >
      <div className="mx-auto max-w-7xl">
        <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-6">
          <div className="max-w-2xl">
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Watch one investigation
            </h2>
            <p className="mt-4 text-lg text-pretty">
              A real run of FirstFault 2 on {replay.incident} from ITBench-AA, chosen because it is
              easy to follow. The graph shows what the cluster recorded.
            </p>
          </div>
          <dl className="flex gap-8 text-sm text-slate-400">
            <Fact label="the real run took" value={duration(replay.seconds)} />
            <Fact label="turns" value={String(before_list.turns + after_list.turns)} />
            <Fact label="SQL queries" value={String(before_list.queries + after_list.queries)} />
          </dl>
        </div>

        <div className="mt-10 rounded-3xl border border-white/10 bg-slate-900/50 px-4 pb-4 sm:px-6 sm:pb-6 lg:px-8 lg:pb-8">
          <Transport player={player} lengths={lengths} panel={PANEL} />

          <div className="relative mt-8">
            <ServiceGraph replay={replay} scene={scene} span={span} />
            <div
              inert={touched}
              className={`absolute -inset-4 grid place-items-center bg-radial from-slate-950/90 to-slate-950/20 to-75% transition-opacity duration-500 ${touched ? 'opacity-0' : ''}`}
            >
              <button
                type="button"
                onClick={player.toggle}
                className="flex items-center gap-4 rounded-full bg-white py-3 pr-7 pl-3 text-left font-semibold text-slate-950 shadow-2xl transition-[background-color,scale] duration-200 hover:scale-103 hover:bg-indigo-100 active:scale-97"
              >
                <span className="grid size-12 place-items-center rounded-full bg-indigo-600 text-white">
                  <Icon name="play" className="size-6" />
                </span>
                <span>
                  Play the investigation
                  <span className="block text-sm font-normal text-slate-600">
                    {seconds} seconds
                  </span>
                </span>
              </button>
            </div>
          </div>

          <div
            key={step === 2 ? 1 : step}
            id={PANEL}
            role="tabpanel"
            aria-labelledby={`${PANEL}-tab-${step}`}
            className="mt-8 min-h-84 animate-rise border-t border-white/10 pt-8"
          >
            {step === 0 && <Facts replay={replay} scene={scene} onOpen={pause} />}
            {(step === 1 || step === 2) && <LineUp replay={replay} scene={scene} onOpen={pause} />}
            {step === 3 && <Conclusion replay={replay} onOpen={pause} />}
          </div>
          <p aria-live="polite" className="sr-only">
            {touched && `Step ${step + 1} of ${STEPS.length}: ${STEPS[step]}`}
          </p>
        </div>
      </div>
    </section>
  )
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col-reverse">
      <dt>{label}</dt>
      <dd className="text-xl font-semibold text-white tabular-nums">{value}</dd>
    </div>
  )
}
