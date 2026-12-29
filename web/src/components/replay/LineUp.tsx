import { count, duration, parts } from '../../format.ts'
import type { JudgedSuspect, Replay, Step, Verdict } from '../../types.ts'
import { Details } from '../Details.tsx'
import { Rows } from './Rows.tsx'
import type { Scene } from './script.ts'
import { firstSentence } from './text.ts'

const STAMPS: Record<Verdict, { label: string; tone: string }> = {
  root_cause: { label: 'Root cause', tone: 'border-rose-400 bg-rose-600 text-white' },
  symptom: { label: 'Symptom', tone: 'border-slate-400 bg-slate-800 text-slate-200' },
  unrelated: { label: 'Unrelated', tone: 'border-slate-400 bg-slate-800 text-slate-200' },
}

interface Props {
  replay: Replay
  scene: Scene
  onOpen: () => void
}

export function LineUp({ replay, scene, onOpen }: Props) {
  const isJudging = scene.step === 2
  const effort: Step = isJudging ? replay.after_list : replay.before_list
  const kept = replay.root_causes.length
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-xl font-semibold text-white">
          {isJudging
            ? `It rules out all but ${kept === 1 ? 'one' : kept}`
            : 'The model lists its suspects'}
        </h3>
        <p className="text-sm text-slate-400 tabular-nums">
          {count(effort.turns, 'turn')}, {effort.queries} SQL queries, {duration(effort.seconds)}
        </p>
      </div>
      <p className="mt-2 text-pretty">
        {!isJudging
          ? 'After following the evidence, it names up to five. The strongest alternative explanation must be among them.'
          : effort.queries
            ? 'It tries to prove each suspect wrong. It can’t finish before it has said what became of every one.'
            : 'It had tested them before it made the list. It can’t finish before it has said what became of every one.'}
      </p>
      <ol className="mt-6 grid grid-cols-[repeat(auto-fit,minmax(13rem,1fr))] gap-3">
        {replay.suspects.map((suspect, index) => (
          <Suspect
            key={suspect.finding.name}
            suspect={suspect}
            number={index + 1}
            isListed={index < scene.listed}
            isJudged={index >= replay.suspects.length - scene.judged}
            replay={replay}
            onOpen={onOpen}
          />
        ))}
      </ol>
    </div>
  )
}

interface SuspectProps {
  suspect: JudgedSuspect
  number: number
  isListed: boolean
  isJudged: boolean
  replay: Replay
  onOpen: () => void
}

function Suspect({
  suspect: { finding, verdict, reason },
  number,
  isListed,
  isJudged,
  replay,
  onOpen,
}: SuspectProps) {
  const { kind, name } = parts(finding.name)
  const isCause = verdict === 'root_cause'
  const isCleared = isJudged && !isCause
  const isGuilty = isJudged && isCause
  const { label, tone } = STAMPS[verdict]
  const stamp = isCause && !replay.proven ? 'Best lead' : label
  return (
    <li
      className={`flex min-w-0 flex-col rounded-xl border p-4 transition-[opacity,translate,background-color,border-color] duration-500 ease-settle ${
        isListed ? '' : 'translate-y-3 opacity-0'
      } ${
        isGuilty
          ? 'border-rose-400 bg-rose-500/15'
          : isCleared
            ? 'border-dashed border-white/15 bg-transparent'
            : 'border-amber-300/50 bg-amber-300/5'
      }`}
    >
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="flex items-center gap-2">
          <span
            className={`grid size-6 place-items-center rounded-full font-bold text-slate-950 transition-colors duration-500 ${isCleared ? 'bg-slate-500' : 'bg-amber-300'}`}
          >
            {number}
          </span>
          {kind}
        </span>
        {isJudged && (
          <span
            className={`-my-1 -rotate-3 animate-stamp rounded-md border-2 px-1.5 py-0.5 font-bold whitespace-nowrap ${tone}`}
          >
            {stamp}
          </span>
        )}
      </div>
      <h4
        translate="no"
        className={`mt-2 line-clamp-2 text-sm leading-tight font-semibold wrap-anywhere transition-colors duration-500 ${isCleared ? 'text-slate-400' : 'text-white'}`}
      >
        {name}
      </h4>
      <p
        key={String(isJudged)}
        className={`mt-2 mb-3 line-clamp-5 animate-rise text-sm wrap-anywhere ${isCleared ? 'text-slate-400' : ''}`}
      >
        {firstSentence(isJudged ? reason : finding.claim)}
      </p>
      <div className="mt-auto">
        <Details label="Show the evidence" title={finding.name} onOpen={onOpen}>
          <section>
            <h4 className="font-semibold text-white">Why it was a suspect</h4>
            <p className="mt-1">{finding.claim}</p>
          </section>
          <section>
            <h4 className="font-semibold text-white">What became of it: {stamp}</h4>
            <p className="mt-1">{reason}</p>
          </section>
          <Rows replay={replay} refs={finding.citations} />
        </Details>
      </div>
    </li>
  )
}
