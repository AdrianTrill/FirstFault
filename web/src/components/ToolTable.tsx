import type { Match } from '../types.ts'
import { useSeen } from '../useSeen.ts'
import { ScoreCell } from './ScoreCell.tsx'

interface Row {
  name: string
  text: string
  passed: Record<string, number>
}

interface Props {
  /** What the first column holds. */
  title: string
  standings: Match['standings']
  rows: Row[]
}

/** How often each tool solved each case. */
export function ToolTable({ title, standings, rows }: Props) {
  const [table, seen] = useSeen<HTMLTableElement>()
  return (
    <table ref={table} className="w-full max-w-5xl text-sm">
      <thead>
        <tr className="text-left align-bottom text-xs text-slate-500">
          <th scope="col" className="pb-2 font-normal">
            {title}
          </th>
          {standings.map(({ tool, label }) => (
            <th key={tool} scope="col" className="w-15 px-0.5 pb-2 text-center font-normal sm:w-28">
              {label.split(',')[0]}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(({ name, text, passed }, row) => (
          <tr key={name} className="border-t border-slate-200">
            <th scope="row" className="py-2 pr-4 text-left font-normal text-pretty wrap-anywhere">
              {text}
            </th>
            {standings.map(({ tool }) => (
              <ScoreCell
                key={tool}
                value={passed[tool] ?? 0}
                className={`transition-[opacity,scale] duration-300 ease-settle ${seen ? '' : 'scale-75 opacity-0'}`}
                style={{ transitionDelay: `${row * 40}ms` }}
              />
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
