import { percent } from '../format.ts'
import type { Interval } from '../types.ts'

interface Props {
  label: string
  value: Interval
  strong?: boolean
}

/** A score as a bar, with its 95% interval as a line on top. */
export function IntervalBar({ label, value, strong }: Props) {
  return (
    <div>
      <div className="flex justify-between gap-3 text-sm">
        <span>{label}</span>
        <span className="font-semibold whitespace-nowrap text-slate-900">
          {percent(value.mean)}{' '}
          <span className="font-normal text-slate-500">
            ({percent(value.low)} to {percent(value.high)})
          </span>
        </span>
      </div>
      <div className="relative mt-1 h-5 rounded bg-slate-200">
        <div
          className={`h-full rounded ${strong ? 'bg-indigo-600' : 'bg-slate-400'}`}
          style={{ width: percent(value.mean) }}
        />
        <div
          className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-slate-900"
          style={{ left: percent(value.low), width: percent(value.high - value.low) }}
        />
      </div>
    </div>
  )
}
