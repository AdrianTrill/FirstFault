import { type ReactNode, type RefObject, useId } from 'react'
import { Icon } from './Icon.tsx'

interface Props {
  dialog: RefObject<HTMLDialogElement | null>
  title: string
  children: ReactNode
  /** Its largest width, as a class. */
  size?: string
  onClose?: () => void
}

export function Dialog({ dialog, title, children, size = 'max-w-2xl', onClose }: Props) {
  const heading = useId()
  return (
    <dialog
      ref={dialog}
      aria-labelledby={heading}
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
      className={`m-auto w-full scale-97 overflow-hidden rounded-2xl border border-white/15 bg-slate-900 p-0 text-slate-300 opacity-0 shadow-2xl transition-[opacity,scale,display,overlay] transition-discrete duration-200 ease-settle [color-scheme:dark] backdrop:bg-slate-950/70 max-sm:mb-0 max-sm:rounded-b-none open:scale-100 open:opacity-100 starting:open:scale-97 starting:open:opacity-0 ${size}`}
    >
      <div className="flex items-start justify-between gap-4 border-b border-white/10 p-5">
        <h3 id={heading} className="text-lg font-semibold wrap-anywhere text-white">
          {title}
        </h3>
        <form method="dialog">
          <button
            aria-label="Close"
            className="-m-2 grid size-11 place-items-center rounded-full transition-colors duration-150 hover:bg-white/10 hover:text-white"
          >
            <Icon name="close" className="size-5" />
          </button>
        </form>
      </div>
      {children}
    </dialog>
  )
}
