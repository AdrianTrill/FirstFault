import type { CSSProperties } from 'react'
import { percent } from '../format.ts'

// From here on, white is easier to read than dark text.
const DARK = 0.82

interface Props {
  value: number
  /** Classes and styles that let the cell appear. */
  className?: string
  style?: CSSProperties
}

/** A table cell that is darker the higher the score. */
export function ScoreCell({ value, className = '', style }: Props) {
  return (
    <td className="p-0.5">
      <span
        className={`flex h-8 min-w-8.5 items-center justify-center rounded text-xs font-semibold tabular-nums ${value > DARK ? 'text-white' : 'text-slate-950'} ${className}`}
        style={{ backgroundColor: `rgb(79 70 229 / ${0.06 + 0.94 * value})`, ...style }}
      >
        {percent(value)}
      </span>
    </td>
  )
}
