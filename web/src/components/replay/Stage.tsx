import { useEffect, useMemo, useState } from 'react'
import type { Replay } from '../../types.ts'
import { Icon } from '../Icon.tsx'
import { Conclusion } from './Conclusion.tsx'
import { Facts } from './Facts.tsx'
import type { Guess } from './guess.ts'
import { LineUp } from './LineUp.tsx'
import { lengthsOf, sceneAt, STEPS } from './script.ts'
import { ServiceGraph } from './ServiceGraph.tsx'
import { spanOf } from './time.ts'
import { Transport } from './Transport.tsx'
import { TICK, usePlayer } from './usePlayer.ts'

const PANEL = 'replay-step'
/** Links to this part of the page also start the replay. */
const PLAY = 'play'

interface Props {
  replay: Replay
  /** Whether to invite visitors to play it and to guess. Otherwise, it opens with the result. */
  isGuided?: boolean
}

export function Stage({ replay, isGuided = false }: Props) {
  const lengths = useMemo(() => lengthsOf(replay), [replay])
  const span = useMemo(() => spanOf(replay), [replay])
  const [picked, setPicked] = useState<Guess['id']>()
  const isAsked = isGuided && picked === undefined
  const player = usePlayer(lengths, isGuided ? 0 : lengths.length - 1, isAsked ? 0 : undefined)
  const { step, tick, touched, waiting, pause, startOver } = player
  const scene = useMemo(() => sceneAt(step, tick, replay, span), [step, tick, replay, span])
  const guess = useMemo(() => ({ id: picked, isOpen: waiting, pick: setPicked }), [picked, waiting])
  const seconds = Math.round((lengths.reduce((sum, length) => sum + length, 0) * TICK) / 1000)

  useEffect(() => {
    const follow = () => {
      if (window.location.hash === `#${PLAY}`) startOver()
    }
    follow()
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [startOver])

  return (
    <div
      id={PLAY}
      // Without scroll anchoring, the question pushes the cards down instead of covering them.
      className="scroll-mt-4 rounded-3xl [overflow-anchor:none] border border-white/10 bg-panel px-4 pb-4 sm:px-6 sm:pb-6 lg:px-8 lg:pb-8"
    >
      <Transport player={player} lengths={lengths} panel={PANEL} guess={guess} />

      <div className="relative mt-8">
        <ServiceGraph replay={replay} scene={scene} span={span} guess={guess} />
        {isGuided && (
          <div
            inert={touched}
            className={`absolute -inset-4 grid place-items-center bg-radial from-slate-950/90 to-slate-950/20 to-75% transition-opacity duration-500 ${touched ? 'opacity-0' : ''}`}
          >
            <button
              type="button"
              onClick={startOver}
              className="flex items-center gap-4 rounded-full bg-white py-3 pr-7 pl-3 text-left font-semibold text-slate-950 shadow-2xl transition-[background-color,scale] duration-200 hover:scale-103 hover:bg-indigo-100 active:scale-97"
            >
              <span className="grid size-12 place-items-center rounded-full bg-indigo-600 text-white">
                <Icon name="play" className="size-6" />
              </span>
              <span>
                Play the investigation
                <span className="block text-sm font-normal text-slate-600">{seconds} seconds</span>
              </span>
            </button>
          </div>
        )}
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
        {step === 3 && <Conclusion replay={replay} span={span} guessed={picked} onOpen={pause} />}
      </div>
      <p aria-live="polite" className="sr-only">
        {waiting
          ? 'What broke first? Pick a card, or skip the question.'
          : touched && `Step ${step + 1} of ${STEPS.length}: ${STEPS[step]}`}
      </p>
    </div>
  )
}
