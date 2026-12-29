import { useState } from 'react'
import { duration, label, percent } from '../format.ts'
import type { Replay, Step, Verdict } from '../types.ts'

const VERDICTS: Record<Verdict, { label: string; look: string }> = {
  root_cause: { label: 'Root cause', look: 'bg-rose-600 text-white' },
  symptom: { label: 'Only a symptom', look: 'bg-slate-200 text-slate-700' },
  unrelated: { label: 'Unrelated', look: 'bg-slate-200 text-slate-700' },
}

/** The model writes long paragraphs, so show the start and leave the rest to a click. */
function Prose({ text }: { text: string }) {
  const [open, setOpen] = useState(false)
  if (text.length < 320) return <p className="mt-1 text-sm">{text}</p>
  return (
    <div className="mt-1 text-sm">
      <p className={open ? '' : 'line-clamp-4'}>{text}</p>
      <button type="button" className="mt-1 underline" onClick={() => setOpen(!open)}>
        {open ? 'Show less' : 'Show all'}
      </button>
    </div>
  )
}

function Effort({ step }: { step: Step }) {
  return (
    <span className="text-xs text-slate-500">
      {step.turns} turns, {step.queries} SQL queries, {duration(step.seconds)}
    </span>
  )
}

function Citations({ replay, refs }: { replay: Replay; refs: string[] }) {
  return (
    <details className="mt-1 text-xs text-slate-500">
      <summary className="cursor-pointer select-none">{refs.length} cited rows</summary>
      <ul className="mt-1 space-y-1">
        {refs.map((ref) => (
          <li key={ref} className="break-words font-mono">
            <b>{ref}</b> {(replay.rows[ref] ?? '').slice(0, 260)}
          </li>
        ))}
      </ul>
    </details>
  )
}

function Facts({ replay }: { replay: Replay }) {
  const changes = replay.timeline.filter((entry) => entry.source === 'change').length
  return (
    <p>
      Plain code turns gigabytes of raw data into {replay.timeline.length} dated facts, including{' '}
      {changes} changes to the cluster. It also builds the dependency graph. The model hasn't been
      asked anything yet.
    </p>
  )
}

function Suspects({ replay }: { replay: Replay }) {
  return (
    <div className="space-y-3">
      <p>
        The model follows the evidence, then lists its suspects. The list must include the strongest
        alternative explanation. <Effort step={replay.before_list} />
      </p>
      {replay.suspects.map(({ finding }) => (
        <article key={finding.name} className="rounded-lg border border-amber-300 bg-amber-50 p-3">
          <h4 className="font-semibold break-words text-slate-900">{finding.name}</h4>
          <Prose text={finding.claim} />
          <Citations replay={replay} refs={finding.citations} />
        </article>
      ))}
    </div>
  )
}

function Verdicts({ replay }: { replay: Replay }) {
  return (
    <div className="space-y-3">
      <p>
        The model tries to prove each suspect wrong. It can't finish before it has said what became
        of every one. <Effort step={replay.after_list} />
      </p>
      {replay.suspects.map(({ finding, verdict, reason }) => (
        <article key={finding.name} className="rounded-lg border border-slate-200 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded px-2 py-0.5 text-xs ${VERDICTS[verdict].look}`}>
              {VERDICTS[verdict].label}
            </span>
            <h4 className="font-semibold break-words text-slate-900">{finding.name}</h4>
          </div>
          <Prose text={reason} />
        </article>
      ))}
    </div>
  )
}

function Decision({ replay }: { replay: Replay }) {
  const columns = new Map(replay.nodes.map(({ id, column }) => [id, column]))
  const fromCauseToEffect = replay.edges
    .filter((edge) => edge.carried_failure)
    .toSorted((a, b) => (columns.get(a.target) ?? 0) - (columns.get(b.target) ?? 0))
  return (
    <div className="space-y-3">
      {replay.root_causes.map((cause) => (
        <article key={cause.name} className="rounded-lg border-2 border-rose-600 p-3">
          <h4 className="font-semibold break-words text-rose-700">{cause.name}</h4>
          <Prose text={cause.claim} />
          <Citations replay={replay} refs={cause.citations} />
        </article>
      ))}
      <div>
        <h4 className="font-semibold text-slate-900">How the failure travelled</h4>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
          {fromCauseToEffect.map(({ source, target, why }) => (
            <li key={`${source}>${target}`}>
              <b>{label(source)}</b> {why.replace(/ \(.*?\)/, '').replace(/\bit\b/, label(target))}
            </li>
          ))}
        </ul>
      </div>
      <div>
        <h4 className="font-semibold text-slate-900">What the standard agent answered</h4>
        <p className="mt-1 text-sm">
          It played this incident {replay.standard_agent.length} times. Its explanations blame the
          same cause, but it names what was damaged.
        </p>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
          {replay.standard_agent.map(({ names, explanation, score }, index) => (
            <li key={index} className="break-words">
              <b>{names.join(' and ') || 'No usable answer'}</b> ({percent(score)})
              <Prose text={explanation} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

const PANELS = [Facts, Suspects, Verdicts, Decision]

export function StepPanel({ replay, phase }: { replay: Replay; phase: number }) {
  const Panel = PANELS[phase] ?? Facts
  return (
    <div aria-live="polite">
      <Panel replay={replay} />
    </div>
  )
}
