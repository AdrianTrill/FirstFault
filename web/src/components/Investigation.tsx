import { useEffect } from 'react'
import { parts, REPOSITORY } from '../format.ts'
import type { Edit, Page } from '../types.ts'
import { Figures } from './Figures.tsx'
import { listed, withoutRows } from './replay/text.ts'
import { clock, day, isEarlierDay, type Span, spanOf, timeIn, toMoment } from './replay/time.ts'
import { Stage } from './replay/Stage.tsx'

/** The page that every investigation of your own cluster ends with. */
export function Investigation({ page: { problem, source, replay } }: { page: Page }) {
  const causes = listed(replay.root_causes.map(({ name }) => parts(name).name))
  const span = spanOf(replay)
  useEffect(() => {
    document.title = `${causes} – FirstFault`
  }, [causes])

  return (
    <div className="min-h-dvh bg-slate-950 px-4 text-slate-300 [color-scheme:dark] sm:px-6">
      <div className="mx-auto max-w-7xl">
        <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 py-6 text-sm">
          <p className="text-base font-semibold text-white" translate="no">
            FirstFault
          </p>
          <p className="text-slate-400">
            <span translate="no">{source}</span>, {day(span.end)}, {clock(span.start).slice(0, 5)}{' '}
            to {clock(span.end).slice(0, 5)} UTC
          </p>
        </header>
        <main>
          <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-8 pt-6 pb-10">
            <div className="max-w-3xl min-w-0">
              {problem && <p className="text-lg text-slate-400">“{problem}”</p>}
              <h1 className="mt-2 text-3xl font-bold tracking-tight wrap-anywhere text-white sm:text-5xl">
                <span className="text-rose-300">
                  {replay.proven ? 'Root cause:' : 'Best lead:'}
                </span>{' '}
                <span translate="no">{causes}</span>
              </h1>
              {!replay.proven && (
                <p className="mt-3 font-medium text-amber-200">The evidence doesn’t prove it.</p>
              )}
              {replay.summary && (
                <p className="mt-4 text-xl font-medium text-pretty wrap-anywhere text-white">
                  {withoutRows(replay.summary)}
                </p>
              )}
              {replay.root_causes.map(({ name, claim }) => (
                <p key={name} className="mt-4 text-lg text-pretty wrap-anywhere">
                  {withoutRows(claim)}
                </p>
              ))}
              {replay.edits.map((edit) => (
                <Change key={`${edit.time}${edit.field}`} edit={edit} span={span} />
              ))}
              {!replay.proven && replay.check && (
                <p className="mt-6 text-pretty wrap-anywhere">
                  <b className="font-semibold text-white">How to make sure:</b>{' '}
                  {withoutRows(replay.check)}
                </p>
              )}
              {replay.fix && (
                <p className="mt-6 text-pretty wrap-anywhere">
                  <b className="font-semibold text-white">Possible fix, not tried:</b>{' '}
                  {withoutRows(replay.fix)}
                </p>
              )}
            </div>
            <Figures replay={replay} />
          </div>
          <h2 className="sr-only">How it got there</h2>
          <Stage replay={replay} />
        </main>
        <footer className="max-w-3xl py-10 text-sm text-pretty text-slate-400">
          This page holds data from the cluster, so think before you share it. It works offline, and
          it sends nothing anywhere. Made with{' '}
          <a href={REPOSITORY} className="text-white underline underline-offset-4">
            FirstFault
          </a>
          , which can be wrong: check the cited rows.
        </footer>
      </div>
    </div>
  )
}

/** The setting's own name is easier to read than its whole path. */
const nameOf = (field: string): string =>
  /env\[(.+?)\]/.exec(field)?.[1] ?? field.replace(/^spec\.(template\.spec\.)?/, '')

function Change({
  edit: { time, entity, field, old, new: now },
  span,
}: {
  edit: Edit
  span: Span
}) {
  const moment = toMoment(time)
  return (
    <figure className="mt-6 overflow-hidden rounded-xl border border-white/10 bg-panel">
      <figcaption className="border-b border-white/10 px-4 py-2.5 text-sm text-slate-400">
        Changed {isEarlierDay(moment, span) ? 'on' : 'at'}{' '}
        <time className="text-white tabular-nums">{timeIn(moment, span)}</time>:{' '}
        <b className="font-semibold text-white" translate="no">
          {nameOf(field)}
        </b>{' '}
        in <span translate="no">{entity}</span>
      </figcaption>
      <div className="font-mono text-sm wrap-anywhere whitespace-pre-wrap" translate="no">
        <Value sign="−" label="Before" text={old} tone="bg-rose-500/10 text-rose-200" />
        <Value sign="+" label="After" text={now} tone="bg-emerald-500/10 text-emerald-200" />
      </div>
    </figure>
  )
}

interface ValueProps {
  sign: string
  label: string
  text: string
  tone: string
}

function Value({ sign, label, text, tone }: ValueProps) {
  return (
    <p className={`flex gap-3 px-4 py-1.5 ${tone}`}>
      <span aria-hidden="true">{sign}</span>
      <span className="sr-only">{label}: </span>
      <span>{text || '(empty)'}</span>
    </p>
  )
}
