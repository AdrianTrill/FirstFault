import { type KeyboardEvent, useRef } from 'react'
import { Icon } from '../Icon.tsx'
import type { Guess } from './guess.ts'
import { STEPS } from './script.ts'
import { type Player, TICK } from './usePlayer.ts'

interface Props {
  player: Player
  lengths: number[]
  /** The id of the part of the page that shows the chosen step. */
  panel: string
  guess: Guess
}

const MOVES: Record<string, (step: number) => number> = {
  ArrowRight: (step) => (step + 1) % STEPS.length,
  ArrowLeft: (step) => (step + STEPS.length - 1) % STEPS.length,
  Home: () => 0,
  End: () => STEPS.length - 1,
}

export function Transport({ player, lengths, panel, guess }: Props) {
  const tabs = useRef<HTMLDivElement>(null)
  const { step, tick, running, over, waiting } = player

  const moveWithKeys = (event: KeyboardEvent) => {
    const move = MOVES[event.key]
    if (!move) return
    event.preventDefault()
    const next = move(step)
    player.select(next)
    tabs.current?.querySelectorAll('button')[next]?.focus()
  }

  return (
    <div className="sticky top-0 z-10 -mx-4 rounded-t-3xl bg-slate-950/80 px-4 py-4 backdrop-blur-md sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={waiting ? () => guess.pick(null) : player.toggle}
          className="inline-flex size-11 shrink-0 items-center justify-center gap-2 rounded-full bg-white text-sm font-semibold text-slate-950 transition-[background-color,scale] duration-150 hover:bg-indigo-100 active:scale-97 sm:w-32"
        >
          <Icon name={running ? 'pause' : over ? 'replay' : 'play'} />
          <span className="sr-only sm:not-sr-only">
            {running ? 'Pause' : over ? 'Replay' : 'Play'}
          </span>
        </button>
        <div
          ref={tabs}
          role="tablist"
          aria-label="Steps of the investigation"
          onKeyDown={moveWithKeys}
          className="grid flex-1 grid-cols-4 gap-2 sm:gap-3"
        >
          {STEPS.map((label, index) => {
            const done = index < step ? 1 : index > step ? 0 : tick / (lengths[index] ?? 1)
            const isChosen = index === step
            return (
              <button
                key={label}
                type="button"
                role="tab"
                id={`${panel}-tab-${index}`}
                aria-selected={isChosen}
                aria-controls={panel}
                tabIndex={isChosen ? 0 : -1}
                onClick={() => player.select(index)}
                className={`group min-h-11 rounded-md text-left text-xs transition-colors duration-200 sm:text-sm ${isChosen ? 'font-semibold text-white' : 'text-slate-400 hover:text-white'}`}
              >
                <span className="block h-1 overflow-hidden rounded-full bg-white/15 transition-colors duration-200 group-hover:bg-white/25">
                  <span
                    className="block size-full origin-left rounded-full bg-indigo-400 transition-transform ease-linear"
                    style={{ transform: `scaleX(${done})`, transitionDuration: `${TICK}ms` }}
                  />
                </span>
                <span className="mt-2 block">
                  <span className="mr-1.5 hidden text-slate-400 tabular-nums sm:inline">
                    {index + 1}
                  </span>
                  {label}
                </span>
              </button>
            )
          })}
        </div>
      </div>
      <Question guess={guess} />
    </div>
  )
}

function Question({ guess }: { guess: Guess }) {
  return (
    <div
      inert={!guess.isOpen}
      className={`grid transition-[grid-template-rows,opacity] duration-300 ease-settle ${guess.isOpen ? 'grid-rows-[1fr]' : 'grid-rows-[0fr] opacity-0'}`}
    >
      <div className="overflow-hidden">
        <div className="mt-4 flex items-center justify-between gap-4 rounded-xl bg-indigo-500/25 py-1.5 pr-1.5 pl-4">
          <p className="text-sm text-indigo-100 sm:text-base">
            <b className="font-semibold text-white">What broke first?</b> Pick a card.
          </p>
          <button
            type="button"
            onClick={() => guess.pick(null)}
            className="min-h-11 rounded-lg px-4 text-sm font-medium text-white transition-colors duration-150 hover:bg-white/10 sm:min-h-9"
          >
            Skip
          </button>
        </div>
      </div>
    </div>
  )
}
