import { percent, signed } from '../format.ts'
import type { Results } from '../types.ts'

const REPOSITORY = 'https://github.com/AdrianTrill/FirstFault'

export function Hero({ results }: { results: Results }) {
  const scoreOf = (name: string) =>
    percent(results.agents.find(({ agent }) => agent === name)?.score.mean ?? 0)
  const difference = results.lead.points
  return (
    <header className="border-b border-slate-200 bg-slate-50">
      <div className="mx-auto max-w-6xl px-4 py-16">
        <div className="flex items-baseline justify-between gap-4">
          <p className="font-semibold text-slate-900">FirstFault</p>
          <a className="text-sm underline underline-offset-4" href={REPOSITORY}>
            Code on GitHub
          </a>
        </div>
        <h1 className="mt-10 max-w-3xl text-4xl font-bold text-slate-900 md:text-5xl">
          When a cluster breaks, everything looks guilty. Find what broke first.
        </h1>
        <p className="mt-4 max-w-2xl text-lg">
          An AI agent that finds the root cause of Kubernetes incidents. Code gathers the facts, and
          the model only interprets them. It was measured against the ITBench-AA benchmark's
          standard agent, with the same model on both sides.
        </p>
        <dl className="mt-10 grid gap-6 sm:grid-cols-3">
          <Figure label="Standard agent" value={scoreOf('baseline')} />
          <Figure label="FirstFault" value={scoreOf('firstfault')} strong />
          <Figure
            label={`Difference (95% interval: ${signed(difference.low)} to ${signed(difference.high)})`}
            value={`${signed(difference.mean)} points`}
          />
        </dl>
        <p className="mt-4 text-sm text-slate-500">
          Average score on {results.incidents.length} incidents that stayed locked until the code
          was frozen, three runs each.
        </p>
        <p className="mt-6 max-w-2xl">
          Most of this lead comes from{' '}
          <a className="underline underline-offset-4" href="#results">
            one rule in the instructions
          </a>
          . With that rule, the standard agent scores {scoreOf('baseline-with-rule')}.
        </p>
      </div>
    </header>
  )
}

function Figure({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex flex-col-reverse justify-end">
      <dt className="mt-1 text-sm">{label}</dt>
      <dd className={`text-5xl font-bold ${strong ? 'text-indigo-600' : 'text-slate-900'}`}>
        {value}
      </dd>
    </div>
  )
}
