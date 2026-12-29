const FAIRNESS = [
  ['Same model for every agent', 'Only the tools, the instructions and the workflow differ.'],
  [
    'Locked incidents',
    'The 28 test incidents were not downloaded until the code was frozen and tagged. The 108 test cases of the second benchmark stayed closed until their own freeze.',
  ],
  ['No answers in reach', 'Tests try to reach the answers and the internet, and fail.'],
  ['One turn limit', 'Every agent gets at most 100 turns, for all its steps together.'],
]

export function Method() {
  return (
    <section id="method" className="mx-auto max-w-6xl px-4 py-14">
      <h2 className="text-3xl font-bold text-slate-900">How the test stays fair</h2>
      <dl className="mt-6 grid gap-6 sm:grid-cols-2">
        {FAIRNESS.map(([title, text]) => (
          <div key={title}>
            <dt className="font-semibold text-slate-900">{title}</dt>
            <dd className="mt-1">{text}</dd>
          </div>
        ))}
      </dl>
      <footer className="mt-14 border-t border-slate-200 pt-6 text-sm text-slate-500">
        Incident data:{' '}
        <a
          className="underline"
          href="https://huggingface.co/datasets/ArtificialAnalysis/ITBench-AA"
        >
          ITBench-AA
        </a>{' '}
        by Artificial Analysis, based on IBM's{' '}
        <a className="underline" href="https://github.com/itbench-hub/ITBench">
          ITBench
        </a>
        , licensed under{' '}
        <a className="underline" href="https://creativecommons.org/licenses/by/4.0/">
          CC BY 4.0
        </a>
        . Excerpts were shortened and rearranged for this page.
      </footer>
    </section>
  )
}
