import { duration } from '../format.ts'
import type { Replay } from '../types.ts'

/** How much work a run was. */
export function Figures({ replay: { seconds, before_list, after_list } }: { replay: Replay }) {
  const figures = [
    { label: 'the run took', value: duration(seconds) },
    { label: 'turns', value: before_list.turns + after_list.turns },
    { label: 'SQL queries', value: before_list.queries + after_list.queries },
  ]
  return (
    <dl className="flex gap-8 text-sm text-slate-400">
      {figures.map(({ label, value }) => (
        <div key={label} className="flex flex-col-reverse">
          <dt>{label}</dt>
          <dd className="text-xl font-semibold text-white tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  )
}
