import type { Ref } from 'react'
import { Icon } from './Icon.tsx'

interface Props {
  label: string
  detail: string
  onClick: () => void
  ref?: Ref<HTMLButtonElement>
}

/** Lies over whatever it starts, so that nobody has to look for a small button. */
export function BigPlay({ label, detail, onClick, ref }: Props) {
  return (
    <button
      ref={ref}
      type="button"
      onClick={onClick}
      className="flex items-center gap-4 rounded-full bg-white py-3 pr-7 pl-3 text-left font-semibold text-slate-950 shadow-2xl transition-[background-color,scale] duration-200 hover:scale-103 hover:bg-indigo-100 active:scale-97"
    >
      <span className="grid size-12 place-items-center rounded-full bg-indigo-600 text-white">
        <Icon name="play" className="size-6" />
      </span>
      <span>
        {label}
        <span className="block text-sm font-normal text-slate-600">{detail}</span>
      </span>
    </button>
  )
}
