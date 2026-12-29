import type { Entry, Replay } from '../../types.ts'
import { Details } from '../Details.tsx'
import { Icon, type IconName } from '../Icon.tsx'
import type { Scene } from './script.ts'
import { headline } from './text.ts'
import { clock, toMoment } from './time.ts'

const NEWEST = 9

const SOURCES: Record<Entry['source'], { label: string; icon: IconName; tone: string }> = {
  change: { label: 'changes', icon: 'pencil', tone: 'text-indigo-300' },
  alert: { label: 'alerts', icon: 'bell', tone: 'text-rose-300' },
  event: { label: 'events', icon: 'flag', tone: 'text-sky-300' },
  health: { label: 'shifts in health', icon: 'pulse', tone: 'text-amber-300' },
}

interface Props {
  replay: Replay
  scene: Scene
  onOpen: () => void
}

export function Facts({ replay: { timeline, raw_rows }, scene, onOpen }: Props) {
  const seen = timeline.filter(({ start }) => toMoment(start) <= scene.now)
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.6fr]">
      <div>
        <h3 className="text-xl font-semibold text-white">Code collects the facts</h3>
        <p className="mt-2 text-pretty">
          Plain code turns {raw_rows.toLocaleString('en')} rows of raw data into {timeline.length}{' '}
          dated facts and a graph of what depends on what. The model hasn’t been asked anything yet.
        </p>
        <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-3">
          {Object.entries(SOURCES).map(([source, { label, icon, tone }]) => {
            const count = seen.filter((entry) => entry.source === source).length
            return (
              <div key={source} className="flex flex-row-reverse items-center justify-end gap-2">
                <dt className="text-sm">{label}</dt>
                <dd className="flex items-center gap-2 text-lg font-semibold text-white tabular-nums">
                  <Icon name={icon} className={`size-5 ${tone}`} />
                  <span aria-hidden="true" className="count-up" style={{ '--count': count }} />
                  <span className="sr-only">{count}</span>
                </dd>
              </div>
            )
          })}
        </dl>
      </div>
      <div className="min-w-0">
        <ol className="flex h-64 flex-col justify-end overflow-hidden rounded-xl border border-white/10 bg-slate-950 p-3 font-mono text-xs">
          {seen.slice(-NEWEST).map(({ start, source, ref, text }) => (
            <li key={`${ref}${text}`} className="flex animate-rise items-center gap-3 py-1">
              <time className="text-slate-400 tabular-nums">{clock(toMoment(start))}</time>
              <Icon name={SOURCES[source].icon} className={`size-3.5 ${SOURCES[source].tone}`} />
              <span className="sr-only">{source}</span>
              <span className="truncate text-slate-200" translate="no">
                {headline(text)}
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-3">
          <Details
            label={`Read all ${timeline.length} facts`}
            title={`All ${timeline.length} facts`}
            onOpen={onOpen}
          >
            <ol className="space-y-3" translate="no">
              {timeline.map(({ start, source, ref, text }) => (
                <li key={`${ref}${text}`} className="flex gap-3">
                  <time className="pt-0.5 font-mono text-xs text-slate-400">
                    {clock(toMoment(start))}
                  </time>
                  <Icon name={SOURCES[source].icon} className={`mt-0.5 ${SOURCES[source].tone}`} />
                  <span className="min-w-0 wrap-anywhere">
                    <span className="sr-only">{source}: </span>
                    {text.replace('->', '→')}
                  </span>
                </li>
              ))}
            </ol>
          </Details>
        </div>
      </div>
    </div>
  )
}
