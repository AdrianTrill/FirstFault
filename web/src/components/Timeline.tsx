import { useEffect, useRef } from 'react'
import { clock } from '../format.ts'
import type { Entry } from '../types.ts'

const SOURCES: Record<Entry['source'], string> = {
  change: 'bg-indigo-100 text-indigo-800',
  alert: 'bg-rose-100 text-rose-800',
  event: 'bg-slate-100 text-slate-700',
  health: 'bg-amber-100 text-amber-900',
}

interface Props {
  entries: Entry[]
  highlight: string[]
  /** The time of the first evidence, once the replay has got that far. */
  moment: string | undefined
}

export function Timeline({ entries, highlight, moment }: Props) {
  const list = useRef<HTMLOListElement>(null)
  const start = moment ? entries.findIndex((entry) => entry.start >= moment) : 0
  const isLit = (entry: Entry) => highlight.some((name) => entry.text.includes(name))

  useEffect(() => {
    const row = list.current?.children[start]
    if (list.current && row instanceof HTMLElement) {
      list.current.scrollTop = row.offsetTop - list.current.offsetTop
    }
  }, [start])

  return (
    <ol
      ref={list}
      tabIndex={0}
      aria-label="Incident timeline"
      className="h-96 overflow-y-auto rounded-xl border border-slate-200 bg-white p-2 text-sm lg:h-[38rem]"
    >
      {entries.map((entry) => (
        <li
          key={`${entry.ref}${entry.text}`}
          className={`flex gap-2 rounded-md px-2 py-1.5 transition-opacity ${
            isLit(entry)
              ? 'bg-amber-50 ring-1 ring-amber-300'
              : highlight.length
                ? 'opacity-50'
                : ''
          }`}
        >
          <time className="shrink-0 pt-0.5 font-mono text-xs text-slate-500">
            {clock(entry.start)}
          </time>
          <div className="min-w-0">
            <span className={`mr-1.5 rounded px-1.5 py-0.5 text-xs ${SOURCES[entry.source]}`}>
              {entry.source}
            </span>
            <span className="break-words">{entry.text}</span>
          </div>
        </li>
      ))}
    </ol>
  )
}
