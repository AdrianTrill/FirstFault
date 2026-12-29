import { Fragment, useEffect, useState } from 'react'
import { Icon } from './Icon.tsx'

/** A command to paste into a terminal. */
export function Command({ children: command }: { children: string }) {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  return (
    <div className="flex items-center gap-2 rounded-xl bg-slate-900 py-2 pr-2 pl-4 text-slate-100">
      <code translate="no" className="min-w-0 flex-1 py-2 font-mono text-sm wrap-anywhere">
        {/* A line may end after a space or a slash, but not inside "--open". */}
        {command.split(/(?<=[ /])/).map((part, index) => (
          <Fragment key={index}>
            <wbr />
            <span className="sm:whitespace-nowrap">{part.trimEnd()}</span>
            {part.endsWith(' ') && ' '}
          </Fragment>
        ))}
      </code>
      <button
        type="button"
        onClick={() => void navigator.clipboard.writeText(command).then(() => setCopied(true))}
        className="inline-flex size-11 shrink-0 items-center justify-center rounded-lg transition-colors duration-150 hover:bg-white/10 sm:size-10"
      >
        <Icon name={copied ? 'check' : 'copy'} className="size-5" />
        <span className="sr-only">Copy the command</span>
      </button>
      <span aria-live="polite" className="sr-only">
        {copied && 'Copied'}
      </span>
    </div>
  )
}
