import { count, parts, percent } from '../../format.ts'
import type { Replay } from '../../types.ts'
import { Details } from '../Details.tsx'
import type { Guess } from './guess.ts'
import { Rows } from './Rows.tsx'
import { Route } from './Route.tsx'
import { firstSentence } from './text.ts'
import type { Span } from './time.ts'
import { YourPick } from './YourPick.tsx'

interface Props {
  replay: Replay
  span: Span
  guessed: Guess['id']
  onOpen: () => void
}

export function Conclusion({ replay, span, guessed, onOpen }: Props) {
  const isCompared = replay.standard_agent.length > 0
  return (
    <div className={`grid gap-8 ${isCompared ? 'lg:grid-cols-[1.7fr_1fr]' : ''}`}>
      <div className="space-y-6">
        {guessed && <YourPick id={guessed} replay={replay} span={span} />}
        {replay.root_causes.map(({ name, claim, citations }) => (
          <div key={name}>
            <h3 className="text-xl font-semibold wrap-anywhere text-white">
              <span className="text-rose-300">{replay.proven ? 'Root cause:' : 'Best lead:'}</span>{' '}
              <span translate="no">{parts(name).name}</span>
            </h3>
            <p className="mt-2 max-w-3xl text-pretty">{firstSentence(claim)}</p>
            <div className="mt-2">
              <Details
                label={`Show ${count(citations.length, 'cited row')}`}
                title={name}
                onOpen={onOpen}
              >
                <p>{claim}</p>
                <Rows replay={replay} refs={citations} />
              </Details>
            </div>
          </div>
        ))}
        <Route replay={replay} span={span} />
      </div>
      {isCompared && <StandardAgent answers={replay.standard_agent} onOpen={onOpen} />}
    </div>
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
    <div className="flex flex-col self-start rounded-xl border border-white/10 bg-slate-950 p-5">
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
