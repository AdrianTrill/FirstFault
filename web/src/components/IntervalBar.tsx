import { percent } from '../format.ts'
import type { Interval } from '../types.ts'
import { useSeen } from '../useSeen.ts'

interface Props {
  label: string
  value: Interval
  strong?: boolean
}

/** A score as a bar, with its 95% interval as a line on top. */
export function IntervalBar({ label, value, strong }: Props) {
  const [bar, seen] = useSeen<HTMLDivElement>()
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className={strong ? 'font-semibold text-slate-900' : ''}>{label}</span>
        <span className="text-sm whitespace-nowrap text-slate-500 tabular-nums">
          <b className="text-lg text-slate-900">{percent(value.mean)}</b> ({percent(value.low)} to{' '}
          {percent(value.high)})
        </span>
      </div>
      <div ref={bar} className="relative mt-1.5 h-5 overflow-hidden rounded-md bg-slate-200/70">
        <div
          className={`h-full origin-left rounded-md transition-transform duration-700 ease-settle ${strong ? 'bg-indigo-600' : 'bg-slate-400'} ${seen ? '' : 'scale-x-0'}`}
          style={{ width: percent(value.mean) }}
        />
        <div
          className={`absolute top-1/2 h-0.5 -translate-y-1/2 bg-slate-950 transition-opacity delay-500 duration-300 ${seen ? '' : 'opacity-0'}`}
          style={{ left: percent(value.low), width: percent(value.high - value.low) }}
        />
      </div>
    </div>
  )
}
