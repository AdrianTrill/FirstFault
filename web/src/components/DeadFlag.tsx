import type { ReactNode } from 'react'
import { useSeen } from '../useSeen.ts'

/** One incident in which the benchmark blames an edit that nothing ever read. */
export function DeadFlag() {
  const [figure, seen] = useSeen<HTMLElement>()
  const grow = `origin-left transition-transform duration-1000 ease-settle ${seen ? '' : 'scale-x-0'}`
  const appear = `transition-opacity duration-500 ${seen ? '' : 'opacity-0'}`
  return (
    <figure
      ref={figure}
      className="rounded-3xl bg-slate-950 p-5 text-slate-300 [color-scheme:dark] sm:p-8 lg:p-10"
    >
      <figcaption className="text-sm text-slate-400">Scenario 7, from 17:17 to 18:00</figcaption>
      <div className="mt-6 space-y-5">
        <Lane name="flagd-config" role="the settings">
          <p
            className={`relative ml-auto w-fit rounded-lg bg-indigo-400 px-3 py-1.5 font-semibold text-slate-950 sm:mr-[27%] ${appear}`}
            style={{ transitionDelay: '900ms' }}
          >
            17:48 “payment fails”: off → 100%
            <span
              aria-hidden="true"
              className="absolute top-full right-3 mt-0.5 text-lg leading-none text-rose-400"
            >
              ✕
            </span>
          </p>
        </Lane>
        <Lane name="flagd" role="the flag server">
          <p className={`rounded-lg bg-slate-800 px-3 py-2.5 ${grow}`}>
            Started at 17:17, and reads its settings only then
          </p>
        </Lane>
        <Lane name="payment" role="the service">
          <div className="flex gap-1">
            <p
              className={`flex-[73] rounded-lg bg-emerald-950 px-3 py-2.5 text-emerald-200 ${grow}`}
            >
              Calls work
            </p>
            <p
              className={`rounded-lg bg-rose-600 px-3 py-2.5 font-semibold text-white ${appear}`}
              style={{ transitionDelay: '1200ms' }}
            >
              Restart
            </p>
            <p
              className={`flex-[20] rounded-lg bg-emerald-950 px-3 py-2.5 text-center font-semibold whitespace-nowrap text-emerald-200 ${appear}`}
              style={{ transitionDelay: '1500ms' }}
            >
              0 errors
            </p>
          </div>
        </Lane>
      </div>
      <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <Answer
          who="The benchmark expects"
          what="the edit of flagd-config"
          score="100%"
          tone="text-indigo-300"
        >
          FirstFault’s rule says the same, although FirstFault notes: “… the new value never
          actually took effect on charges …”
        </Answer>
        <Answer
          who="The standard agent answers"
          what="the restart of payment"
          score="0%"
          tone="text-rose-300"
        >
          “… no runtime effect (flagd was not restarted and all charges succeed from 17:50 onward)
          …”
        </Answer>
      </div>
    </figure>
  )
}

function Lane({ name, role, children }: { name: string; role: string; children: ReactNode }) {
  return (
    <div className="grid items-center gap-x-6 gap-y-1.5 text-sm sm:grid-cols-[8rem_1fr]">
      <p className="flex items-baseline gap-2 sm:block">
        <span className="font-semibold text-white" translate="no">
          {name}
        </span>
        <span className="text-xs text-slate-400 sm:block">{role}</span>
      </p>
      {children}
    </div>
  )
}

interface AnswerProps {
  who: string
  what: string
  score: string
  tone: string
  children: ReactNode
}

function Answer({ who, what, score, tone, children }: AnswerProps) {
  return (
    <div className="rounded-2xl border border-white/10 bg-slate-900 p-5">
      <div className="flex items-start justify-between gap-4">
        <p className="text-sm text-slate-400">
          {who} <span className="block text-lg font-semibold text-white">{what}</span>
        </p>
        <p className={`text-3xl font-bold tracking-tight tabular-nums ${tone}`}>{score}</p>
      </div>
      <p className="mt-3 text-sm text-pretty">{children}</p>
    </div>
  )
}
