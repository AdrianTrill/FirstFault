import type { Node, NodeProps } from '@xyflow/react'
import { parts } from '../../format.ts'
import { Icon } from '../Icon.tsx'
import { Chip } from './Chip.tsx'
import type { Guess } from './guess.ts'
import { Pick } from './Pick.tsx'
import type { Look } from './script.ts'
import { listed } from './text.ts'

export interface MachineData extends Record<string, unknown> {
  id: string
  look: Look
  number: number | undefined
  /** The names of what runs on it. */
  guests: string[]
  guess: Guess
}

/** The machine lies under everything that runs on it. */
export function Machine({ data }: NodeProps<Node<MachineData, 'machine'>>) {
  const { id, look, number, guests, guess } = data
  const { kind, name } = parts(id)
  const isSuspect = look === 'suspect'
  return (
    <div
      className={`relative flex size-full items-center gap-3 rounded-xl border px-3 text-xs transition-[background-color,border-color,color] duration-500 ${
        isSuspect
          ? 'border-amber-300/80 bg-amber-300/10 text-amber-300'
          : 'border-dashed border-white/20 text-slate-400'
      }`}
    >
      {number !== undefined && (
        <span
          className={`absolute -top-3 -left-3 grid size-7 animate-pop place-items-center rounded-full text-sm font-bold text-slate-950 transition-colors duration-500 ${isSuspect ? 'bg-amber-300' : 'bg-slate-500'}`}
        >
          {number}
        </span>
      )}
      <Icon name="server" />
      <div className="min-w-0 flex-1">
        <p
          translate="no"
          className={`truncate text-sm font-semibold ${isSuspect ? 'text-white' : 'text-slate-300'}`}
        >
          {name}
        </p>
        <p className="truncate">
          {kind}
          {guests.length > 0 && (
            <>
              {' '}
              that runs <span translate="no">{listed(guests)}</span>
            </>
          )}
        </p>
      </div>
      <Chip look={look} />
      <Pick id={id} guess={guess} />
    </div>
  )
}
