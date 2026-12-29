import { percent, REPOSITORY, signed } from '../format.ts'
import type { Results } from '../types.ts'
import { Film } from './Film.tsx'
import { Icon } from './Icon.tsx'
import { Outage } from './Outage.tsx'

const SECTIONS = [
  { href: '#replay', label: 'Replay' },
  { href: '#results', label: 'Results' },
  { href: '#try', label: 'Try it' },
]

export function Hero({ results }: { results: Results }) {
  const scoreOf = (name: string) =>
    percent(results.agents.find(({ agent }) => agent === name)?.score.mean ?? 0)
  const difference = results.lead.points
  return (
    <header className="overflow-hidden bg-slate-950 px-4 text-slate-300 [color-scheme:dark] sm:px-6">
      <div className="mx-auto max-w-7xl">
        <div className="flex h-20 items-center justify-between gap-4 text-sm">
          <p className="text-base font-semibold text-white" translate="no">
            FirstFault
          </p>
          <nav aria-label="Page" className="flex items-center gap-6">
            {SECTIONS.map(({ href, label }) => (
              <a
                key={href}
                href={href}
                className="hidden py-2 transition-colors duration-150 hover:text-white sm:block"
              >
                {label}
              </a>
            ))}
            <a
              href={REPOSITORY}
              className="inline-flex min-h-11 items-center rounded-full border border-white/20 px-4 font-medium text-white transition-colors duration-150 hover:border-white/40 hover:bg-white/10 sm:min-h-9"
            >
              Code on GitHub
            </a>
          </nav>
        </div>
        <div className="grid items-center gap-x-12 pt-6 lg:grid-cols-[1.35fr_1fr] lg:pt-12">
          <div>
            <h1 className="text-4xl font-bold tracking-tight text-balance text-white sm:text-5xl lg:text-6xl">
              When a cluster breaks, everything looks guilty. Find what broke first.
            </h1>
            <p className="mt-6 max-w-2xl text-lg text-pretty">
              FirstFault is an AI agent that finds the root cause of Kubernetes incidents. Code
              gathers the facts, the model only interprets them, and a public benchmark checks the
              answers.
            </p>
            <div className="mt-8 flex flex-wrap gap-3 text-sm font-semibold">
              <a
                href="#play"
                className="inline-flex min-h-12 items-center gap-2 rounded-full bg-white pr-6 pl-5 text-slate-950 transition-[background-color,scale] duration-150 hover:bg-indigo-100 active:scale-97"
              >
                <Icon name="play" className="size-5 text-indigo-600" />
                Start the replay
              </a>
              <Film className="inline-flex min-h-12 items-center rounded-full border border-white/20 px-6 text-white transition-[background-color,border-color,scale] duration-150 hover:border-white/40 hover:bg-white/10 active:scale-97" />
            </div>
          </div>
          <Outage className="mx-auto mt-10 w-full max-w-sm lg:mt-0 lg:max-w-none" />
        </div>
        <dl className="mt-10 grid grid-cols-3 gap-4 border-t border-white/10 pt-8 sm:gap-8 lg:mt-14">
          <Figure label="Standard agent" value={scoreOf('baseline')} />
          <Figure label="FirstFault" value={scoreOf('firstfault')} strong />
          <Figure
            label={`points ahead (95% interval: ${signed(difference.low)} to ${signed(difference.high)})`}
            value={signed(difference.mean)}
          />
        </dl>
        <p className="mt-8 max-w-3xl text-pretty">
          <span className="text-slate-400">
            Average score on {results.incidents.length} incidents of ITBench-AA that stayed locked
            until the code was frozen, with the same model on both sides and three runs each.
          </span>{' '}
          Most of this lead comes from{' '}
          <a className="text-white underline underline-offset-4" href="#results">
            one rule in the instructions
          </a>
          , and in some incidents,{' '}
          <a className="text-white underline underline-offset-4" href="#flaw">
            the benchmark itself is wrong
          </a>
          . On the {results.sound.incidents} incidents with a sound answer, it’s{' '}
          {percent(results.sound.baseline)} against {percent(results.sound.firstfault)}.
        </p>
      </div>
    </header>
  )
}

function Figure({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex flex-col-reverse justify-end">
      <dt className="mt-1 text-xs text-slate-400 sm:text-sm">{label}</dt>
      <dd
        className={`text-4xl font-bold tracking-tight tabular-nums sm:text-5xl ${strong ? 'text-indigo-300' : 'text-white'}`}
      >
        {value}
      </dd>
    </div>
  )
}
