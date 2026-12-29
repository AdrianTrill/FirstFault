import { type ReactNode, useRef } from 'react'
import { Dialog } from './Dialog.tsx'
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
  const open = () => {
    onOpen()
    dialog.current?.showModal()
  }
  return (
    <>
      <button
        type="button"
        onClick={open}
        className="-mx-2 inline-flex min-h-11 scroll-mt-24 items-center gap-1 rounded-md px-2 text-left text-xs font-medium text-indigo-300 transition-colors duration-150 hover:bg-white/10 hover:text-white sm:min-h-8"
      >
        {label}
        <Icon name="arrow" className="size-3.5" />
      </button>
      <Dialog dialog={dialog} title={title}>
        <div className="max-h-[70dvh] space-y-6 overflow-y-auto overscroll-contain p-5 text-sm">
          {children}
        </div>
      </Dialog>
    </>
  )
}
