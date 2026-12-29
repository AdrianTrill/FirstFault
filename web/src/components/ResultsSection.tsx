import { percent, signed } from '../format.ts'
import type { IncidentScores, Interval, Lead, Results } from '../types.ts'
import { IntervalBar } from './IntervalBar.tsx'
import { ScoreCell } from './ScoreCell.tsx'

const LABELS: Record<string, string> = {
  baseline: 'Standard agent',
  'baseline-with-rule': 'Standard agent, given the rule',
  'with-rule': "FirstFault's tools and rule, in one conversation",
  firstfault: 'FirstFault, with its four steps',
}

function Points({ value }: { value: Interval }) {
  return (
    <td className="px-1 py-1 whitespace-nowrap">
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
    <table className="mt-4 w-full text-sm">
      <thead>
        <tr className="text-left align-bottom text-xs text-slate-500">
          <th className="font-normal">Part of the lead</th>
          <th className="px-1 font-normal">Points</th>
          <th className="px-1 font-normal">Doubtful matches as wrong</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ label, points }, index) => {
          const strictly = doubted[index]
          return (
            <tr key={label} className="border-t border-slate-200">
              <th scope="row" className="py-1 pr-2 text-left font-normal">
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

function IncidentTable({ incidents }: { incidents: IncidentScores[] }) {
  return (
    <table className="text-sm">
      <thead>
        <tr className="text-left text-xs text-slate-500">
          <th className="pr-4 font-normal">Incident</th>
          <th className="px-1 font-normal">Standard</th>
          <th className="px-1 font-normal">+ rule</th>
          <th className="px-1 font-normal">FirstFault</th>
        </tr>
      </thead>
      <tbody>
        {incidents.map(({ incident, baseline, baseline_with_rule, firstfault }) => (
          <tr key={incident}>
            <th scope="row" className="pr-2 text-left font-normal whitespace-nowrap">
              {incident.replace('Scenario-', 'No. ')}
            </th>
            <ScoreCell value={baseline} />
            <ScoreCell value={baseline_with_rule} />
            <ScoreCell value={firstfault} />
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function ResultsSection({ results }: { results: Results }) {
  const half = Math.ceil(results.incidents.length / 2)
  return (
    <section id="results" className="border-y border-slate-200 bg-slate-50">
      <div className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="text-3xl font-bold text-slate-900">Results on ITBench-AA</h2>
        <p className="mt-2 max-w-3xl">
          Average score on {results.incidents.length} locked incidents, three runs each, with 95%
          intervals. A run scores 0 if it misses a root cause, otherwise the share of its answers
          that are real root causes.
        </p>
        <div className="mt-8 grid gap-12 lg:grid-cols-2">
          <div>
            <h3 className="font-semibold text-slate-900">Where the lead comes from</h3>
            <div className="mt-3 space-y-4">
              {results.agents.map(({ agent, score }) => (
                <IntervalBar
                  key={agent}
                  label={LABELS[agent] ?? agent}
                  value={score}
                  strong={agent === 'firstfault'}
                />
              ))}
            </div>
            <ShareTable lead={results.lead} strict={results.strict_lead} />
            <p className="mt-4 text-sm">
              The plan compared the first and the last agent. The two in between were added
              afterwards, to find out what the lead is made of. The four steps made FirstFault
              worse, so version 2 works through a checklist in one conversation. It scores{' '}
              {percent(results.version_2)} here, but it was built after seeing these incidents. In
              its fair test, the{' '}
              <a className="underline" href="#second-benchmark">
                second benchmark
              </a>
              , all agents tie.
            </p>
            <p className="mt-2 text-sm">
              A model matches the answers to the expected ones. A second check confirms{' '}
              {results.confirmed_names} of {results.names} matches. The last column counts all
              others as wrong.
            </p>
            <h3 className="mt-10 font-semibold text-slate-900">Why one rule matters so much</h3>
            <p className="mt-1 text-sm">
              The rule says that when a setting is edited and services restart within the same
              minute, the edited object is the root cause, not the services. It was written after
              seeing the answers to the 12 development incidents.
            </p>
            <p className="mt-2 text-sm">
              It helps even where nothing was edited. In ten incidents, a chaos experiment caused
              the failure. The standard agent was wrong in 15 of 30 runs, but in 14 of these its own
              explanation blames the experiment. It just names the damaged service as the root
              cause. With the rule, it was wrong in 7. So the benchmark partly tests naming, not
              only investigating.
            </p>
          </div>
          <div>
            <h3 className="font-semibold text-slate-900">Every incident of the final test</h3>
            <div className="mt-3 flex flex-wrap gap-x-6">
              <IncidentTable incidents={results.incidents.slice(0, half)} />
              <IncidentTable incidents={results.incidents.slice(half)} />
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
