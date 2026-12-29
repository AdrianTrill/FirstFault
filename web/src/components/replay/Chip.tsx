import { Icon, type IconName } from '../Icon.tsx'
import type { Look } from './script.ts'

const CHIPS: Partial<Record<Look, { label: string; icon: IconName; tone: string }>> = {
  warning: { label: 'Warning', icon: 'warning', tone: 'bg-rose-400/15 text-rose-200' },
  suspect: { label: 'Suspect', icon: 'eye', tone: 'bg-amber-300/15 text-amber-200' },
  unrelated: { label: 'Unrelated', icon: 'cross', tone: 'bg-white/10 text-slate-300' },
  symptom: { label: 'Symptom', icon: 'passedOn', tone: 'bg-white/10 text-slate-300' },
  root_cause: { label: 'Root cause', icon: 'target', tone: 'bg-white text-rose-700' },
  lead: { label: 'Best lead', icon: 'target', tone: 'bg-white text-rose-700' },
  hit: { label: 'Hit', icon: 'pulse', tone: 'bg-rose-400/15 text-rose-200' },
}

/** Says in words what the colour of a card means. */
export function Chip({ look, detail }: { look: Look; detail?: string }) {
  const chip = CHIPS[look]
  if (!chip) return null
  return (
    <span
      key={look}
      className={`inline-flex shrink-0 animate-pop items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${chip.tone}`}
    >
      <Icon name={chip.icon} className="size-3.5" />
      <span className={detail ? 'sr-only @min-[180px]:not-sr-only' : ''}>{chip.label}</span>
      {detail}
    </span>
  )
}
