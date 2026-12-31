const FAIRNESS = [
  ['Same model for every agent', 'Only the tools, the instructions and the workflow differ.'],
  [
    'Locked incidents',
    'The 28 test incidents were not downloaded until the code was frozen and tagged. The 108 cases of the second benchmark and the 17 faults of the rematch also stayed closed until their own freeze.',
  ],
  ['No answers in reach', 'Tests try to reach the answers and the internet, and fail.'],
  [
    'One turn limit',
    'In each test, all agents get equally many turns, for all their steps together.',
  ],
]

export function Method() {
  return (
    <section id="method" className="bg-slate-50 px-4 pt-20 pb-10 sm:px-6 lg:pt-28">
      <div className="mx-auto max-w-7xl">
        <h2 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          How the test stays fair
        </h2>
        <dl className="mt-10 grid gap-x-16 gap-y-8 sm:grid-cols-2">
          {FAIRNESS.map(([title, text]) => (
            <div key={title} className="border-t border-slate-200 pt-4 text-pretty">
              <dt className="font-semibold text-slate-900">{title}</dt>
              <dd className="mt-1">{text}</dd>
            </div>
          ))}
        </dl>
        <footer className="mt-20 border-t border-slate-200 pt-6 text-sm text-pretty text-slate-500">
          Incident data:{' '}
          <a
            className="underline"
            href="https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA"
          >
            ITBench-AA
          </a>{' '}
          by Artificial Analysis, based on IBM’s{' '}
          <a className="underline" href="https://github.com/itbench-hub/ITBench">
            ITBench
          </a>
          , licensed under{' '}
          <a className="underline" href="https://creativecommons.org/licenses/by/4.0/">
            CC BY 4.0
          </a>
          . Excerpts were shortened and rearranged for this page.
        </footer>
      </div>
    </section>
  )
}
