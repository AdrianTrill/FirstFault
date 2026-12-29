/** What a visitor thinks broke first. */
export interface Guess {
  /** The card they picked: null if they skipped the question, undefined before it was asked. */
  id: string | null | undefined
  /** True while the replay waits for an answer. */
  isOpen: boolean
  pick: (id: string | null) => void
}
