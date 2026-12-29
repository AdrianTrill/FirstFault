import { percent, REPOSITORY, signed } from '../format.ts'
import type { Comparison, Results } from '../types.ts'
import { useSeen } from '../useSeen.ts'
import { DeadFlag } from './DeadFlag.tsx'

/** What is wrong with some of the benchmark's answers, and what that leaves of the lead. */
export function Flaw({ results }: { results: Results }) {
  const { incidents, flaws, as_scored, corrected, sound } = results
  const dead = Object.values(flaws).filter(({ kind }) => kind === 'never loaded').length
  return (
    <section id="flaw" className="px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <h2 className="max-w-3xl text-3xl font-bold tracking-tight text-balance text-slate-900 sm:text-4xl">
          Some of the benchmark’s answers are wrong, and its own agent noticed
        </h2>
        <p className="mt-4 max-w-3xl text-lg text-pretty">
          In {dead} of the {incidents.length} incidents, the benchmark blames a feature flag that
          somebody switched on. But the flag never took effect. Its server reads the settings only
          when it starts, and nobody restarted it. The outage came from restarting another service.
          The standard agent worked this out in 5 of its 24 runs there, and got zero points each
          time.
        </p>
        <div className="mt-12">
          <DeadFlag />
        </div>
        <div className="mt-14 grid gap-x-16 gap-y-10 lg:grid-cols-[1.4fr_1fr]">
          <div>
            <h3 className="mb-6 text-lg font-semibold text-slate-900">What is left of the lead</h3>
            <ul className="space-y-7">
              <Compared
                label={`All ${as_scored.incidents} incidents, as scored`}
                part={as_scored}
              />
              <Compared label={`With those ${dead} answers corrected`} part={corrected} />
              <Compared
                label={`Only the ${sound.incidents} incidents with a sound answer`}
                part={sound}
              />
            </ul>
          </div>
          <div className="space-y-4 text-pretty">
            <h3 className="mb-6 text-lg font-semibold text-slate-900">So who is better?</h3>
            <p>
              FirstFault’s rule was learned from the benchmark’s answers, so it learned their
              mistake too. If the restarted services were the answer in these {dead} incidents, the
              lead would be gone.
            </p>
            <p>
              Where the expected answer fits the data, FirstFault is far ahead. Five more answers
              don’t fit: three causes were never recorded, one network policy allows all traffic,
              and one answer leaves out a second broken service.
            </p>
            <p>
              Code finds these cases without looking at any score. All of this was found after the
              test, and is{' '}
              <a
                className="underline underline-offset-4"
                href="https://github.com/itbench-hub/ITBench/issues/1735"
              >
                reported to the authors
              </a>
              . On your own cluster, FirstFault doesn’t use the rule.
            </p>
            <a
              className="inline-flex min-h-11 items-center font-medium text-indigo-700 underline underline-offset-4"
              href={`${REPOSITORY}#what-is-wrong-with-some-of-the-answers`}
            >
              All cases, and how to check them
            </a>
          </div>
        </div>
      </div>
    </section>
  )
}

function Compared({ label, part }: { label: string; part: Comparison }) {
  const [row, seen] = useSeen<HTMLLIElement>()
  const { lead } = part
  const bars = [
    { agent: 'Standard agent', score: part.baseline, colour: 'bg-slate-400' },
    { agent: 'FirstFault', score: part.firstfault, colour: 'bg-indigo-600' },
  ]
  return (
    <li ref={row}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="font-medium text-slate-900">{label}</p>
        <p className="text-sm text-slate-500 tabular-nums">
          <b className={lead.mean < 0 ? 'text-rose-700' : 'text-indigo-700'}>
            {signed(lead.mean)} points
          </b>{' '}
          ({signed(lead.low)} to {signed(lead.high)})
        </p>
      </div>
      <dl className="mt-2 space-y-1">
        {bars.map(({ agent, score, colour }) => (
          <div key={agent} className="grid grid-cols-[7rem_1fr_3rem] items-center gap-3 text-sm">
            <dt className="text-slate-500">{agent}</dt>
            <dd className="contents">
              <span aria-hidden="true" className="h-5 overflow-hidden rounded bg-slate-100">
                <span
                  className={`block h-full origin-left rounded transition-transform duration-700 ease-settle ${colour} ${seen ? '' : 'scale-x-0'}`}
                  style={{ width: percent(score) }}
                />
              </span>
              <b className="text-right text-slate-900 tabular-nums">{percent(score)}</b>
            </dd>
          </div>
        ))}
      </dl>
    </li>
  )
}
