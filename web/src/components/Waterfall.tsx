import { percent, signed } from '../format.ts'
import type { Lead, Results } from '../types.ts'
import { useSeen } from '../useSeen.ts'

const LABELS: Record<string, string> = {
  baseline: 'Standard agent',
  'baseline-with-rule': 'Plus the rule about edits',
  'with-rule': 'Plus FirstFault’s tools, timeline and other instructions',
  firstfault: 'Plus four separate steps: this is FirstFault',
}

interface Props {
  agents: Results['agents']
  lead: Lead
}

/** Each bar starts from the one above, so the coloured part is what that change added or lost. */
export function Waterfall({ agents, lead }: Props) {
  const [chart, seen] = useSeen<HTMLOListElement>()
  return (
    <ol ref={chart} className="space-y-6">
      {agents.map(({ agent, score }, index) => {
        const before = agents[index - 1]?.score.mean ?? 0
        const change = lead.shares[index - 1]?.points
        const isLoss = score.mean < before
        const delay = { transitionDelay: `${index * 350}ms` }
        return (
          <li key={agent}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <p className={isLoss ? 'font-semibold text-slate-900' : ''}>{LABELS[agent]}</p>
              <p className="ml-auto text-sm text-slate-500 tabular-nums">
                {change && (
                  <>
                    <b className={isLoss ? 'text-rose-700' : 'text-indigo-700'}>
                      {signed(change.mean)} points
                    </b>{' '}
                    ({signed(change.low)} to {signed(change.high)})
                  </>
                )}
                <b className="ml-4 text-lg text-slate-900">{percent(score.mean)}</b>
              </p>
            </div>
            <div className="relative mt-2 h-7 overflow-hidden rounded-md bg-slate-200/70">
              <div
                className={`absolute inset-y-0 left-0 origin-left bg-slate-400 transition-transform duration-500 ease-settle ${seen ? '' : 'scale-x-0'}`}
                style={{
                  width: percent(change ? Math.min(before, score.mean) : score.mean),
                  ...delay,
                }}
              />
              {change && (
                <div
                  className={`absolute inset-y-0 transition-transform duration-500 ease-settle ${isLoss ? 'origin-right bg-stripes' : 'origin-left bg-indigo-600'} ${seen ? '' : 'scale-x-0'}`}
                  style={{
                    left: percent(Math.min(before, score.mean)),
                    width: percent(Math.abs(score.mean - before)),
                    transitionDelay: `${index * 350 + 300}ms`,
                  }}
                />
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
