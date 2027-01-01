import { REPOSITORY } from '../format.ts'
import type { Rematch as Result } from '../types.ts'
import { IntervalBar } from './IntervalBar.tsx'
import { ToolTable } from './ToolTable.tsx'

const SREGYM = 'https://github.com/SREGym/SREGym'
const RECORDINGS = 'https://huggingface.co/datasets/AdrianTrill/broken-kubernetes-clusters'
const PLAN = `${REPOSITORY}/releases/tag/frozen-sregym`
const DETAILS = `${REPOSITORY}#how-far-to-trust-the-rematch`

const points = (value: number): string => String(Math.round(value * 100)).replace('-', '−')

const REASONS = [
  [
    'Only the running program knew.',
    'Somebody had given a cache a password while it was running. HolmesGPT asked the cache itself, with a command inside its container. FirstFault only reads, so all it could say was that nobody gets in.',
  ],
  [
    'It missed what the application counts itself.',
    'Repeated requests kept an overload going, and the application counted them. FirstFault blamed the limit instead.',
  ],
  [
    'Its rival had broken something.',
    'Three runs of HolmesGPT crashed a message queue with their commands. FirstFault saw that and took it for a second fault. Played once more, but apart, both tools found the real one every time.',
  ],
]

/** What both tools did inside the clusters of the match, counted in their transcripts. */
const COMMANDS = [
  ['0', 'FirstFault', 'It only reads the cluster.'],
  [
    '267',
    'HolmesGPT',
    'They explained one fault that FirstFault could not. But three runs at once also crashed a message queue.',
  ],
]

/** The second match against HolmesGPT, on faults that neither tool's makers wrote. */
export function Rematch({ rematch: { standings, lead, faults } }: { rematch: Result }) {
  return (
    <section id="rematch" className="bg-slate-50 px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          The rematch: HolmesGPT stays ahead
        </h2>
        <p className="mt-4 max-w-3xl text-lg text-pretty">
          SREGym is a benchmark by university researchers that breaks applications in a running
          cluster. FirstFault practised on other faults of it and was frozen. Then both tools played
          all {faults.length} faults of the standard set, three times each, at the same moment on
          the same broken cluster, with the same model.
        </p>
        <div className="mt-12 grid gap-x-16 gap-y-12 lg:grid-cols-[1.4fr_1fr]">
          <div className="space-y-4">
            {standings.map(({ tool, label, passed }) => (
              <IntervalBar key={tool} label={label} value={passed} strong={tool === 'firstfault'} />
            ))}
            <p className="pt-2 text-pretty">
              HolmesGPT is {points(-lead.mean)} points ahead of the version that played (
              {points(-lead.high)} to {points(-lead.low)}). With so few faults, that can still be
              chance, so it counts as a draw. But FirstFault did not win.
            </p>
            <figure className="pt-8">
              <figcaption className="text-lg font-semibold text-slate-900">
                Commands run inside containers
              </figcaption>
              <dl className="mt-4 grid gap-x-10 gap-y-6 sm:grid-cols-[1fr_1.6fr]">
                {COMMANDS.map(([count, tool, what]) => (
                  <div key={tool} className="border-t border-slate-300 pt-4">
                    <dt className="font-semibold text-slate-900">{tool}</dt>
                    <dd className="mt-1 text-4xl font-bold tracking-tight text-slate-900 tabular-nums">
                      {count}
                    </dd>
                    <dd className="mt-2 text-pretty">{what}</dd>
                  </div>
                ))}
              </dl>
            </figure>
          </div>
          <div className="space-y-4 text-pretty">
            <h3 className="text-lg font-semibold text-slate-900">Why FirstFault lost points</h3>
            {REASONS.map(([what, why]) => (
              <p key={what}>
                <b className="font-semibold text-slate-900">{what}</b> {why}
              </p>
            ))}
            <h3 className="pt-4 text-lg font-semibold text-slate-900">What version 0.3 changes</h3>
            <p>
              It reads the numbers that applications keep about themselves, notices repeated
              requests, and names the command that would settle an open question. Afterwards, it
              investigated{' '}
              <a className="underline" href={RECORDINGS}>
                recordings of the same faults
              </a>
              , and is about level with HolmesGPT. But it was made after seeing them, so its bar is
              no fair comparison.
            </p>
          </div>
        </div>
        <h3 className="mt-16 text-lg font-semibold text-slate-900">Every fault of the match</h3>
        <p className="mt-1 mb-6 text-pretty">In how many of its three runs each tool found it.</p>
        <ToolTable
          title="What was broken"
          standings={standings}
          rows={faults.map(({ fault, what, passed }) => ({ name: fault, text: what, passed }))}
        />
        <p className="mt-6 max-w-4xl text-sm text-pretty text-slate-500">
          The faults and the judge come from{' '}
          <a className="underline" href={SREGYM}>
            SREGym
          </a>
          , licensed under MIT. HolmesGPT is one of its official agents. The{' '}
          <a className="underline" href={PLAN}>
            plan
          </a>{' '}
          was public before the first run.{' '}
          <a className="underline" href={DETAILS}>
            How far to trust this
          </a>
        </p>
      </div>
    </section>
  )
}
