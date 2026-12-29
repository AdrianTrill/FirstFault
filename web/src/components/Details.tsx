import { type ReactNode, useId, useRef } from 'react'
import { Icon } from './Icon.tsx'

interface Props {
  label: string
  title: string
  children: ReactNode
  onOpen: () => void
}

/** A button that opens the full story in a dialog, so the page itself stays short. */
export function Details({ label, title, children, onOpen }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useId()
  const open = () => {
    onOpen()
    dialog.current?.showModal()
  }
  return (
    <>
      <button
        type="button"
        onClick={open}
        className="-mx-2 inline-flex min-h-11 scroll-mt-24 sm:min-h-8 items-center gap-1 rounded-md px-2 text-left text-xs font-medium text-indigo-300 transition-colors duration-150 hover:bg-white/10 hover:text-white"
      >
        {label}
        <Icon name="arrow" className="size-3.5" />
      </button>
      <dialog
        ref={dialog}
        aria-labelledby={heading}
        onClick={(event) => event.target === dialog.current && dialog.current.close()}
        className="m-auto w-full max-w-2xl scale-97 overflow-hidden rounded-2xl border border-white/15 bg-slate-900 p-0 text-slate-300 opacity-0 shadow-2xl transition-[opacity,scale,display,overlay] transition-discrete duration-200 ease-settle [color-scheme:dark] backdrop:bg-slate-950/70 max-sm:mb-0 max-sm:rounded-b-none open:scale-100 open:opacity-100 starting:open:scale-97 starting:open:opacity-0"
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
        <div className="max-h-[70dvh] space-y-6 overflow-y-auto overscroll-contain p-5 text-sm">
          {children}
        </div>
      </dialog>
    </>
  )
}
