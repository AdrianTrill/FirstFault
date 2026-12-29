import { Handle, type Node, type NodeProps, Position } from '@xyflow/react'
import { parts } from '../../format.ts'
import type { GraphNode } from '../../types.ts'
import { Icon, type IconName } from '../Icon.tsx'
import { Chip } from './Chip.tsx'
import { readingAt } from './reading.ts'
import type { Look, Scene } from './script.ts'
import { Sparkline } from './Sparkline.tsx'
import type { Span } from './time.ts'

export interface EntityData extends Record<string, unknown> {
  node: GraphNode
  look: Look
  /** Its place on the list of suspects. */
  number: number | undefined
  /** When the failure reached it, if it has. */
  hitAt: string | undefined
  scene: Scene
  span: Span
}

const LOOKS: Record<Look, string> = {
  quiet: 'border-white/15 bg-white/5 text-slate-400',
  warning: 'border-rose-400/50 bg-rose-400/5 text-rose-300',
  suspect: 'border-amber-300/80 bg-amber-300/10 text-amber-300',
  unrelated: 'border-dashed border-white/20 bg-transparent text-slate-400',
  symptom: 'border-dashed border-white/30 bg-transparent text-slate-400',
  root_cause: 'border-rose-300 bg-rose-600 text-rose-50 shadow-glow',
  hit: 'border-rose-400 bg-rose-500/20 text-rose-200',
}

const ICONS: Record<string, IconName> = { StressChaos: 'bolt', Node: 'server' }

export function EntityCard({ data }: NodeProps<Node<EntityData, 'entity'>>) {
  const { node, look, number, hitAt, scene, span } = data
  const { kind, name } = parts(node.id)
  const { signal } = node.vitals
  const isFaded = look === 'unrelated' || look === 'symptom'
  return (
    <div
      className={`@container relative flex size-full flex-col rounded-xl border p-3 transition-[background-color,border-color,color,box-shadow] duration-500 ${LOOKS[look]}`}
    >
      {look === 'root_cause' && (
        <span className="absolute -inset-px animate-ring rounded-xl border-2 border-rose-400" />
      )}
      {number !== undefined && (
        <span
          className={`absolute -top-3 -left-3 grid size-7 animate-pop place-items-center rounded-full text-sm font-bold text-slate-950 transition-colors duration-500 ${isFaded ? 'bg-slate-500' : 'bg-amber-300'}`}
        >
          {number}
        </span>
      )}
      <div className="flex h-5 items-center justify-between gap-2 text-xs">
        <span className="flex items-center gap-1.5">
          <Icon name={ICONS[kind] ?? 'box'} />
          <span className={look === 'quiet' ? '' : 'sr-only @min-[180px]:not-sr-only'}>{kind}</span>
        </span>
        <Chip look={look} detail={hitAt} />
      </div>
      <p
        translate="no"
        className={`mt-1.5 line-clamp-2 shrink-0 text-sm leading-tight font-semibold wrap-anywhere ${isFaded ? 'text-slate-400' : 'text-white'}`}
      >
        {name}
      </p>
      <div className="mt-auto">
        <Sparkline vitals={node.vitals} span={span} now={scene.now} />
        <p className="mt-1 flex justify-between text-xs tabular-nums">
          <span>{signal?.measure ?? 'Events'}</span>
          <span>{signal && readingAt(signal, scene.now)}</span>
        </p>
      </div>
      {[Position.Left, Position.Right, Position.Top, Position.Bottom].map((side) => (
        <Handle key={side} id={side} type="source" position={side} className="invisible" />
      ))}
    </div>
  )
}
