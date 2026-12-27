import { percent, signed } from '../format.ts'
import type { Interval, Results } from '../types.ts'

function IntervalBar({ label, value, look }: { label: string; value: Interval; look: string }) {
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span>{label}</span>
        <span className="font-semibold text-slate-900">
          {percent(value.mean)} ({percent(value.low)} to {percent(value.high)})
        </span>
      </div>
      <div className="relative mt-1 h-5 rounded bg-slate-100">
        <div className={`h-full rounded ${look}`} style={{ width: percent(value.mean) }} />
        <div
          className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-slate-900"
          style={{ left: percent(value.low), width: percent(value.high - value.low) }}
        />
      </div>
    </div>
  )
}

const range = ({ mean, low, high }: Interval): string =>
  `${Math.round(mean * 100)} points (${signed(low)} to ${signed(high)})`

function Cell({ value }: { value: number }) {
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

function Groups({ groups }: { groups: Results['groups'] }) {
  return (
    <table className="mt-3 w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-slate-500">
          <th className="font-normal">Incidents</th>
          <th className="px-1 font-normal">Standard</th>
          <th className="px-1 font-normal">FirstFault</th>
        </tr>
      </thead>
      <tbody>
        {groups.map(({ label, incidents, baseline, firstfault }) => (
          <tr key={label}>
            <th scope="row" className="pr-2 text-left font-normal">
              {label} ({incidents})
            </th>
            <Cell value={baseline} />
            <Cell value={firstfault} />
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function IncidentTable({ incidents }: { incidents: Results['incidents'] }) {
  return (
    <table className="text-sm">
      <thead>
        <tr className="text-left text-xs text-slate-500">
          <th className="pr-4 font-normal">Incident</th>
          <th className="px-1 font-normal">Standard</th>
          <th className="px-1 font-normal">FirstFault</th>
        </tr>
      </thead>
      <tbody>
        {incidents.map(({ incident, baseline, firstfault }) => (
          <tr key={incident}>
            <th scope="row" className="pr-2 text-left font-normal whitespace-nowrap">
              {incident}
            </th>
            <Cell value={baseline} />
            <Cell value={firstfault} />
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
        <h2 className="text-3xl font-bold text-slate-900">Results</h2>
        <div className="mt-8 grid gap-12 lg:grid-cols-2">
          <div>
            <h3 className="font-semibold text-slate-900">Final test, 95% intervals</h3>
            <div className="mt-3 space-y-4">
              <IntervalBar label="Standard agent" value={results.baseline} look="bg-slate-400" />
              <IntervalBar label="FirstFault" value={results.firstfault} look="bg-indigo-600" />
            </div>
            <p className="mt-3 text-sm">
              A model matches the answers to the expected ones. A second check confirms{' '}
              {results.confirmed_names} of {results.names} matches. The others are all in FirstFault's
              favour, and a few are debatable. Even with all of them counted as wrong, FirstFault leads
              by {range(results.worst_case)}.
            </p>
            <h3 className="mt-10 font-semibold text-slate-900">How much comes from one rule</h3>
            <p className="mt-1 text-sm">
              FirstFault is told that when a setting is edited and services restart within the same
              minute, the edited object is the root cause. That rule was written after seeing the
              answers to the development incidents, so its effect is shown apart.
            </p>
            <Groups groups={results.groups} />
            <p className="mt-3 text-sm">
              With every unconfirmed match counted as wrong, the lead on the other incidents shrinks
              to {range(results.worst_case_others)}, which could be chance.
            </p>
            <h3 className="mt-10 font-semibold text-slate-900">What each part adds</h3>
            <p className="mt-1 text-sm">
              Measured on the 12 development incidents, which FirstFault was tuned on. The tools and
              the rule explain the gain. Listing and testing suspects scores no better than one plain
              conversation.
            </p>
            <ul className="mt-3 space-y-2">
              {results.steps.map(({ label, score }) => (
                <li key={label} className="text-sm">
                  <div className="flex justify-between">
                    <span>{label}</span>
                    <span className="font-semibold text-slate-900">{percent(score)}</span>
                  </div>
                  <div className="mt-1 h-2 rounded bg-slate-200">
                    <div
                      className="h-full rounded bg-indigo-600"
                      style={{ width: percent(score) }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="font-semibold text-slate-900">Every incident of the final test</h3>
            <p className="mt-1 text-sm">
              Average of three runs. A run scores 0 if it misses a root cause, otherwise the share of
              its answers that are real root causes.
            </p>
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
