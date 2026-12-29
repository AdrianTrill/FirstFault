import type { IncidentScores, Results } from '../types.ts'
import { useSeen } from '../useSeen.ts'
import { ScoreCell } from './ScoreCell.tsx'

const AGENTS = [
  { key: 'baseline', label: 'Standard agent' },
  { key: 'baseline_with_rule', label: 'Plus the rule' },
  { key: 'firstfault', label: 'FirstFault' },
] as const

interface Props {
  incidents: IncidentScores[]
  flaws: Results['flaws']
}

/** One column per incident. The ones that the standard agent solves best come first. */
export function IncidentTable({ incidents, flaws }: Props) {
  const [table, seen] = useSeen<HTMLTableElement>()
  const sorted = incidents.toSorted(
    (a, b) =>
      b.baseline - a.baseline ||
      b.baseline_with_rule - a.baseline_with_rule ||
      b.firstfault - a.firstfault,
  )
  return (
    <div
      role="region"
      aria-label="Score of every incident"
      tabIndex={0}
      className="-mx-4 overflow-x-auto px-4 pb-2 sm:-mx-6 sm:px-6"
    >
      <table ref={table} className="w-full min-w-6xl text-sm">
        <thead>
          <tr className="text-xs text-slate-500 tabular-nums">
            <th scope="col" className="pb-1 text-left font-normal">
              Incident
            </th>
            {sorted.map(({ incident }) => (
              <th key={incident} scope="col" className="pb-1 font-normal">
                {incident.replace('Scenario-', '')}
                {flaws[incident] && <span className="text-rose-700">*</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {AGENTS.map(({ key, label }, row) => (
            <tr key={key}>
              <th
                scope="row"
                className={`pr-4 text-left whitespace-nowrap ${key === 'firstfault' ? 'text-slate-900' : 'font-normal'}`}
              >
                {label}
              </th>
              {sorted.map((scores, column) => (
                <ScoreCell
                  key={scores.incident}
                  value={scores[key]}
                  className={`transition-[opacity,scale] duration-300 ease-settle ${seen ? '' : 'scale-75 opacity-0'}`}
                  style={{ transitionDelay: `${row * 350 + column * 15}ms` }}
                />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
