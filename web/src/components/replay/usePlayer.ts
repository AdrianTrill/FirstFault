import { useCallback, useEffect, useState } from 'react'

/** How often the replay moves on, in milliseconds. CSS transitions fill the time in between. */
export const TICK = 500

export interface Player {
  step: number
  tick: number
  running: boolean
  over: boolean
  /** False until someone plays the replay or picks a step. */
  touched: boolean
  /** True while it waits at the end of a step. */
  waiting: boolean
  toggle: () => void
  pause: () => void
  select: (step: number) => void
  startOver: () => void
}

/**
 * Plays steps of the given lengths in ticks. It never starts by itself. It waits at the end of the
 * step `waitAfter` for as long as that is set.
 */
export function usePlayer(lengths: number[], firstStep: number, waitAfter?: number): Player {
  const lengthOf = (step: number) => lengths[step] ?? 0
  const [{ step, tick }, setPosition] = useState({ step: firstStep, tick: lengthOf(firstStep) })
  const [playing, setPlaying] = useState(false)
  const [touched, setTouched] = useState(false)
  const finished = tick >= lengthOf(step)
  const over = finished && step === lengths.length - 1
  const waiting = playing && finished && step === waitAfter
  const running = playing && !over && !waiting

  useEffect(() => {
    if (!running) return
    const next = finished ? { step: step + 1, tick: 0 } : { step, tick: tick + 1 }
    const timer = setTimeout(() => setPosition(next), TICK)
    return () => clearTimeout(timer)
  }, [running, finished, step, tick])

  const startOver = useCallback(() => {
    setTouched(true)
    setPlaying(true)
    setPosition({ step: 0, tick: 0 })
  }, [])

  return {
    step,
    tick,
    running,
    over,
    touched,
    waiting,
    startOver,
    toggle: () => {
      setTouched(true)
      setPlaying(!running)
      if (!running && finished) setPosition({ step: over ? 0 : step, tick: 0 })
    },
    // While it waits, nothing moves. Reading something meanwhile shouldn't end the wait.
    pause: () => setPlaying(waiting),
    select: (chosen) => {
      setTouched(true)
      setPlaying(false)
      setPosition({ step: chosen, tick: lengthOf(chosen) })
    },
  }
}
