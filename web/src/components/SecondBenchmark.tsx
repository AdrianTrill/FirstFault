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
    <section id="second-benchmark" className="bg-slate-50 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          A second benchmark: a tie
        </h2>
        <p className="mt-4 max-w-3xl text-lg text-pretty">
          RCAEval injects faults into two other applications and asks in which service they started.
          It has no Kubernetes objects to look at. FirstFault 2 played {cases} cases that had stayed
          locked until it was frozen. The score is how often the first answer is right.
        </p>
        <div className="mt-12 grid gap-x-16 gap-y-12 lg:grid-cols-[1.4fr_1fr]">
          <div className="space-y-4">
            {players.map(({ agent, label, first_right }) => (
              <IntervalBar
                key={agent}
                label={label.replace("'", '’')}
                value={first_right}
                strong={agent === 'firstfault'}
              />
            ))}
          </div>
          <div className="min-w-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left align-bottom text-xs text-slate-500">
                    <th scope="col" className="font-normal">
                      Kind of fault
                    </th>
                    {players.map(({ agent }) => (
                      <th key={agent} scope="col" className="w-16 px-1 text-center font-normal">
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
                      <td key={agent} className="p-1 text-center text-xs tabular-nums">
                        {minutes.toFixed(1)}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="mt-8 text-pretty">
              All three agents with a language model were right every time. So FirstFault 2 also
              works on other systems, but this doesn’t show that it is better. The cases are easy:
              every agent is told when the fault began, and usually one service’s numbers jump at
              that moment.
              {rule &&
                ` Naming the service whose resources grew most, without any model, is already right in ${percent(rule.first_right.mean)} of the cases.`}
            </p>
          </div>
        </div>
        <p className="mt-6 text-sm text-slate-500">
          Data:{' '}
          <a className="underline" href="https://zenodo.org/records/14590730">
            RCAEval
          </a>{' '}
          by Luan Pham and others, licensed under CC BY 4.0. Names are compared exactly, so no model
          judges the answers.
        </p>
      </div>
    </section>
  )
}
