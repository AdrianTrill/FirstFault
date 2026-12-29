import { label } from '../../format.ts'
import type { Guess } from './guess.ts'

/** Lets visitors pick a card while the question is open, and then marks the one they picked. */
export function Pick({ id, guess }: { id: string; guess: Guess }) {
  if (guess.isOpen) {
    return (
      <button
        type="button"
        aria-label={`Pick ${label(id)}`}
        onClick={() => guess.pick(id)}
        className="pointer-events-auto absolute -inset-px animate-invite rounded-xl border-2 border-indigo-400 transition-colors duration-150 hover:bg-indigo-400/20 focus-visible:bg-indigo-400/20 active:bg-indigo-400/30"
      />
    )
  }
  if (guess.id !== id) return null
  return (
    <span className="absolute -bottom-2.5 left-3 animate-pop rounded-full bg-indigo-500 px-2 py-0.5 text-xs font-semibold text-white">
      Your pick
    </span>
  )
}
