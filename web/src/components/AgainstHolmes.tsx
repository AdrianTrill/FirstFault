import { REPOSITORY } from '../format.ts'
import type { Match } from '../types.ts'
import { IntervalBar } from './IntervalBar.tsx'
import { ToolTable } from './ToolTable.tsx'

const CASES =
  'https://github.com/HolmesGPT/holmesgpt/tree/0.50.0/tests/llm/fixtures/test_ask_holmes'
const PLAN = `${REPOSITORY}/releases/tag/frozen-holmesgpt-3`
const DETAILS = `${REPOSITORY}#how-far-to-trust-this`

const points = (value: number): number => Math.abs(Math.round(value * 100))
const seconds = (standings: Match['standings'], tool: string): number =>
  Math.round(standings.find((each) => each.tool === tool)?.seconds ?? 0)

const solvedByAll = ({ passed }: Match['cases'][number]): boolean =>
  Object.values(passed).every((share) => share === 1)

/** The cases that not every tool solved every time, with FirstFault's defeats first. */
function openCases({ cases }: Match) {
  const lead = ({ passed }: Match['cases'][number]) =>
    (passed.firstfault ?? 0) - (passed.holmesgpt ?? 0)
  return cases
    .filter((each) => !solvedByAll(each))
    .toSorted((a, b) => lead(a) - lead(b))
    .map(({ case: name, question, passed }) => ({ name, text: question, passed }))
}

const REASONS = [
  [
    'It stopped reading too early.',
    'It took only the newest 3,000 lines of each log. In six cases, the line that mattered was older. That explains 17 of its 33 failed runs.',
  ],
  [
    'It refused its own answers.',
    'When the model used the wrong form, it wasn’t told what was wrong. So it tried the same again, 226 times in total.',
  ],
  ['It always named a culprit,', 'even if nothing was broken.'],
]

export function AgainstHolmes({ match }: { match: Match }) {
  const { lead, standings, cases } = match
  return (
    <section id="holmesgpt" className="px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          HolmesGPT won, and this is why
        </h2>
        <p className="mt-4 max-w-3xl text-lg text-pretty">
          HolmesGPT is a well-known open-source agent for the same job, with test cases of its own.
          Both tools got the same model and investigated {cases.length} broken clusters, three times
          each. An answer passes if it contains everything that HolmesGPT’s makers expect.
        </p>
        <div className="mt-12 grid gap-x-16 gap-y-12 lg:grid-cols-[1.4fr_1fr]">
          <div className="space-y-4">
            {standings.map(({ tool, label, passed }) => (
              <IntervalBar key={tool} label={label} value={passed} strong={tool === 'firstfault'} />
            ))}
            <p className="pt-2 text-pretty">
              FirstFault 0.1.0 is {points(lead.mean)} points behind ({points(lead.high)} to{' '}
              {points(lead.low)}). It also needs more time: {seconds(standings, 'firstfault')}{' '}
              seconds per case instead of {seconds(standings, 'holmesgpt')}.
            </p>
          </div>
          <div className="space-y-4 text-pretty">
            <h3 className="text-lg font-semibold text-slate-900">Why FirstFault lost</h3>
            {REASONS.map(([what, why]) => (
              <p key={what}>
                <b className="font-semibold text-slate-900">{what}</b> {why}
              </p>
            ))}
            <h3 className="pt-4 text-lg font-semibold text-slate-900">
              What later versions change
            </h3>
            <p>
              They read every line, point out rare errors, suggest a fix, and can say that nothing
              is broken. Afterwards, they investigated the same faults. But they were made after
              seeing answers to these cases, so the last bar is no fair comparison.
            </p>
          </div>
        </div>
        <h3 className="mt-16 text-lg font-semibold text-slate-900">
          The cases that caused trouble
        </h3>
        <p className="mt-1 mb-6 text-pretty">
          How often each tool solved a case. All three solved the other{' '}
          {cases.filter(solvedByAll).length} cases every time.
        </p>
        <ToolTable title="Question" standings={standings} rows={openCases(match)} />
        <p className="mt-6 max-w-4xl text-sm text-pretty text-slate-500">
          It is HolmesGPT’s home ground, because its makers wrote these{' '}
          <a className="underline" href={CASES}>
            cases
          </a>
          . They and the prompt of the judge come from HolmesGPT 0.50.0, licensed under Apache 2.0.
          A model judges the answers, and the{' '}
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
