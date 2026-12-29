import { percent, signed } from '../format.ts'
import type { Interval, Lead, Results } from '../types.ts'
import { IncidentTable } from './IncidentTable.tsx'
import { Waterfall } from './Waterfall.tsx'

function Points({ value }: { value: Interval }) {
  return (
    <td className="px-1 py-1.5 tabular-nums sm:whitespace-nowrap">
      <b className="text-slate-900">{signed(value.mean)}</b>{' '}
      <span className="text-xs text-slate-500">
        ({signed(value.low)} to {signed(value.high)})
      </span>
    </td>
  )
}

function ShareTable({ lead, strict }: { lead: Lead; strict: Lead }) {
  const rows = [...lead.shares, { label: 'Together', points: lead.points }]
  const doubted = [...strict.shares.map(({ points }) => points), strict.points]
  return (
    <table className="mt-3 w-full text-sm">
      <thead>
        <tr className="text-left align-bottom text-xs text-slate-500">
          <th scope="col" className="font-normal">
            Part of the lead
          </th>
          <th scope="col" className="px-1 font-normal">
            Points
          </th>
          <th scope="col" className="px-1 font-normal">
            Doubtful matches as wrong
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ label, points }, index) => {
          const strictly = doubted[index]
          return (
            <tr key={label} className="border-t border-slate-200">
              <th scope="row" className="py-1.5 pr-2 text-left font-normal">
                {label}
              </th>
              <Points value={points} />
              {strictly && <Points value={strictly} />}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export function ResultsSection({ results }: { results: Results }) {
  const { lead, strict_lead: strict } = results
  return (
    <section id="results" className="bg-slate-50 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          Most of the lead is one rule
        </h2>
        <p className="mt-4 max-w-3xl text-lg text-pretty">
          Average score on {results.incidents.length} locked incidents of ITBench-AA, three runs
          each. A run scores 0 if it misses a root cause, otherwise the share of its answers that
          are real root causes.
        </p>

        <div className="mt-12 grid gap-x-16 gap-y-12 lg:grid-cols-[1.4fr_1fr]">
          <div>
            <h3 className="mb-6 text-lg font-semibold text-slate-900">
              Where the points come from
            </h3>
            <Waterfall agents={results.agents} lead={lead} />
            <details className="group mt-6 text-sm">
              <summary className="inline-flex min-h-11 cursor-pointer items-center font-medium text-indigo-700 underline-offset-4 hover:underline">
                Show all numbers
              </summary>
              <ShareTable lead={lead} strict={strict} />
              <p className="mt-3 text-pretty">
                The ranges are 95% intervals. A model matches the answers to the expected ones. A
                second check confirms {results.confirmed_names} of {results.names} matches. The last
                column counts all others as wrong.
              </p>
            </details>
          </div>
          <div className="space-y-4 text-pretty">
            <h3 className="mb-6 text-lg font-semibold text-slate-900">
              Why one rule matters so much
            </h3>
            <p>
              The rule says that when a setting is edited and services restart within the same
              minute, the edited object is the root cause, not the services. It was written after
              seeing the answers to the 12 development incidents. In{' '}
              <a className="underline underline-offset-4" href="#flaw">
                some incidents, that answer is wrong
              </a>
              .
            </p>
            <p>
              It helps even where nothing was edited. In ten incidents, a chaos experiment caused
              the failure. The standard agent was wrong in 15 of 30 runs, but in 14 of these its own
              explanation blames the experiment. It just names the damaged service as the root
              cause. With the rule, it was wrong in 7. There, the rule teaches it to name what was
              done, not what suffered.
            </p>
            <p>
              The plan compared the first and the last agent. The two in between were added
              afterwards. The four steps made FirstFault worse, so version 2 works through a
              checklist in one conversation. It scores {percent(results.version_2)} here, but it was
              built after seeing these incidents. In its fair test, the{' '}
              <a className="underline underline-offset-4" href="#second-benchmark">
                second benchmark
              </a>
              , all agents tie.
            </p>
          </div>
        </div>

        <h3 className="mt-16 text-lg font-semibold text-slate-900">Every incident of the test</h3>
        <p className="mt-1 mb-2 text-pretty">
          Sorted by the standard agent’s score. The rule fills most of the gaps, and FirstFault’s
          tools fill some more. Nobody finds the last three, because their cause wasn’t recorded.
        </p>
        <p className="mb-3 text-sm">
          <span className="text-rose-700">*</span> The expected answer{' '}
          <a className="underline underline-offset-4" href="#flaw">
            doesn’t fit the data
          </a>
          .
        </p>
        <IncidentTable incidents={results.incidents} flaws={results.flaws} />
      </div>
    </section>
  )
}
