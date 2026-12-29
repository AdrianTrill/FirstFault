import { label, parts, percent } from '../../format.ts'
import type { Replay } from '../../types.ts'
import { Details } from '../Details.tsx'
import { changeOf } from './reading.ts'
import { Rows } from './Rows.tsx'
import { routeOf } from './script.ts'
import { firstSentence } from './text.ts'
import { clock } from './time.ts'

export function Conclusion({ replay, onOpen }: { replay: Replay; onOpen: () => void }) {
  return (
    <div className="grid gap-8 lg:grid-cols-[1.7fr_1fr]">
      <div>
        {replay.root_causes.map(({ name, claim, citations }) => (
          <div key={name}>
            <h3 className="text-xl font-semibold wrap-anywhere text-white">
              <span className="text-rose-300">Root cause:</span>{' '}
              <span translate="no">{parts(name).name}</span>
            </h3>
            <p className="mt-2 text-pretty">{firstSentence(claim)}</p>
            <div className="mt-2">
              <Details label={`Show ${citations.length} cited rows`} title={name} onOpen={onOpen}>
                <p>{claim}</p>
                <Rows replay={replay} refs={citations} />
              </Details>
            </div>
          </div>
        ))}
        <Route replay={replay} />
      </div>
      <StandardAgent answers={replay.standard_agent} onOpen={onOpen} />
    </div>
  )
}

function Route({ replay }: { replay: Replay }) {
  return (
    <>
      <h4 className="mt-6 font-semibold text-white">How the failure travelled</h4>
      <p className="text-sm text-slate-400">When each service’s measurements first jumped</p>
      <ol className="mt-3 grid gap-4 sm:grid-cols-4">
        {routeOf(replay).map(({ id, moment }, index) => {
          const signal = replay.nodes.find((node) => node.id === id)?.vitals.signal
          return (
            <li
              key={id}
              className="animate-rise border-l-2 border-rose-400 pl-3 text-sm sm:border-t-2 sm:border-l-0 sm:pt-3 sm:pl-0"
              style={{ animationDelay: `${index * 80}ms` }}
            >
              <time className="font-mono text-rose-300 tabular-nums">{clock(moment)}</time>
              <p className="font-semibold wrap-anywhere text-white" translate="no">
                {signal ? label(id) : parts(id).kind}
              </p>
              <p className="text-slate-400">
                {signal ? changeOf(signal, moment) : 'The fault begins'}
              </p>
            </li>
          )
        })}
      </ol>
    </>
  )
}

interface AnswersProps {
  answers: Replay['standard_agent']
  onOpen: () => void
}

function StandardAgent({ answers, onOpen }: AnswersProps) {
  const [first] = answers
  if (!first) return null
  return (
    <div className="flex flex-col rounded-xl border border-white/10 bg-slate-950 p-5">
      <h3 className="font-semibold text-white">What the standard agent answered</h3>
      <p className="mt-3 text-2xl font-semibold wrap-anywhere text-white" translate="no">
        {parts(first.names[0] ?? '').name}
      </p>
      <p className="text-sm text-slate-400">
        in all {answers.length} runs, which scores {percent(first.score)}
      </p>
      <p className="mt-4 mb-3 text-sm text-pretty">
        Its explanations blame the same experiment. But it names what was damaged, not what caused
        the damage.
      </p>
      <div className="mt-auto">
        <Details label="Read its answers" title="What the standard agent answered" onOpen={onOpen}>
          {answers.map(({ names, explanation, score }, index) => (
            <section key={index}>
              <h4 className="font-semibold wrap-anywhere text-white">
                Run {index + 1}: {names.join(' and ') || 'no usable answer'} ({percent(score)})
              </h4>
              <p className="mt-1">{explanation}</p>
            </section>
          ))}
        </Details>
      </div>
    </div>
  )
}
