import { percent } from '../format.ts'
import type { Player } from '../types.ts'
import { IntervalBar } from './IntervalBar.tsx'
import { ScoreCell } from './ScoreCell.tsx'

const SETS: Record<string, string> = {
  're2-ob': 'Online Boutique, resources',
  're2-tt': 'Train Ticket, resources',
  're3-ob': 'Online Boutique, code',
  're3-tt': 'Train Ticket, code',
}

const SHORT: Record<string, string> = {
  baro: 'BARO',
  growth: 'One rule',
  standard: 'ITBench',
  reference: 'RCAEval',
  firstfault: 'FirstFault',
}

export function SecondBenchmark({ players }: { players: Player[] }) {
  const cases = players[0]?.cases ?? 0
  const rule = players.find(({ agent }) => agent === 'growth')
  return (
    <section id="second-benchmark" className="mx-auto max-w-6xl px-4 py-14">
      <h2 className="text-3xl font-bold text-slate-900">A second benchmark: a tie</h2>
      <p className="mt-2 max-w-3xl">
        RCAEval injects faults into two other applications and asks in which service they started.
        It has no Kubernetes objects to look at. FirstFault 2 played {cases} cases that had stayed
        locked until it was frozen. The score is how often the first answer is right.
      </p>
      <div className="mt-8 grid gap-12 lg:grid-cols-2">
        <div className="space-y-4">
          {players.map(({ agent, label, first_right }) => (
            <IntervalBar
              key={agent}
              label={label}
              value={first_right}
              strong={agent === 'firstfault'}
            />
          ))}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left align-bottom text-xs text-slate-500">
                <th className="font-normal">Kind of fault</th>
                {players.map(({ agent }) => (
                  <th key={agent} className="px-1 font-normal">
                    {SHORT[agent]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(SETS).map(([set, name]) => (
                <tr key={set}>
                  <th scope="row" className="py-1 pr-2 text-left font-normal">
                    {name}
                  </th>
                  {players.map(({ agent, by_set }) => (
                    <ScoreCell key={agent} value={by_set[set] ?? 0} />
                  ))}
                </tr>
              ))}
              <tr>
                <th scope="row" className="py-1 pr-2 text-left font-normal">
                  Minutes per case
                </th>
                {players.map(({ agent, minutes }) => (
                  <td key={agent} className="p-1 text-xs">
                    {minutes.toFixed(1)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p className="mt-8 max-w-3xl">
        All three agents with a language model were right every time. So FirstFault 2 also works on
        other systems, but this doesn't show that it is better. The cases are easy: every agent is
        told when the fault began, and usually one service's numbers jump at that moment.
        {rule &&
          ` Naming the service whose resources grew most, without any model, is already right in ${percent(rule.first_right.mean)} of the cases.`}
      </p>
      <p className="mt-6 text-sm text-slate-500">
        Data:{' '}
        <a className="underline" href="https://zenodo.org/records/14590730">
          RCAEval
        </a>{' '}
        by Luan Pham and others, licensed under CC BY 4.0. Names are compared exactly, so no model
        judges the answers.
      </p>
    </section>
  )
}
