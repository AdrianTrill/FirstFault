import type { Replay } from '../../types.ts'

const LONGEST = 420

/** The rows that a claim cites, as they are in the database. */
export function Rows({ replay, refs }: { replay: Replay; refs: string[] }) {
  return (
    <section>
      <h4 className="font-semibold text-white">{refs.length} cited rows</h4>
      <ul className="mt-2 space-y-2" translate="no">
        {refs.map((ref) => {
          const row = replay.rows[ref] ?? ''
          const fields = row.slice(0, LONGEST).split(/ (?=[a-z_0-9]+=)/)
          return (
            <li key={ref} className="rounded-lg bg-slate-950 p-3 font-mono text-xs wrap-anywhere">
              <b className="mr-3 text-indigo-300">{ref}</b>
              {fields.map((field, index) => {
                const [name, ...value] = field.split('=')
                return (
                  <span key={index} className="mr-3 inline-block">
                    <span className="text-slate-400">{name}</span>{' '}
                    <span className="text-slate-200">{value.join('=')}</span>
                  </span>
                )
              })}
              {row.length > LONGEST && '…'}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
