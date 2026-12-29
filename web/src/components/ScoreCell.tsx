import { percent } from '../format.ts'

/** A table cell that is darker the higher the score. */
export function ScoreCell({ value }: { value: number }) {
  return (
    <td className="p-1">
      <span
        className="flex h-7 w-12 items-center justify-center rounded text-xs font-semibold"
        style={{
          backgroundColor: `rgb(79 70 229 / ${0.06 + 0.94 * value})`,
          color: value > 0.5 ? 'white' : '#334155',
        }}
      >
        {percent(value)}
      </span>
    </td>
  )
}
