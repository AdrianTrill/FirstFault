/** Drawn on a grid of 20 by 20. */
const PATHS = {
  play: 'M6.5 4.2v11.6l9-5.8z',
  pause: 'M7 4.5v11M13 4.5v11',
  replay: 'M4 10a6 6 0 1 0 2-4.5M6 2.5v3.2h3.2',
  close: 'M5 5l10 10M15 5L5 15',
  arrow: 'M4 10h12M11 5l5 5-5 5',
  warning: 'M10 3.5l7 12.5H3zM10 8.5v3.2M10 13.8v.1',
  cross: 'M6 6l8 8M14 6l-8 8',
  passedOn: 'M5 4v5a3 3 0 0 0 3 3h7M11.5 8.5L15 12l-3.5 3.5',
  target: 'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14M10 7.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5',
  eye: 'M2.5 10S5 5 10 5s7.5 5 7.5 5-2.5 5-7.5 5-7.5-5-7.5-5M10 8a2 2 0 1 0 0 4 2 2 0 0 0 0-4',
  bolt: 'M11 2.5L4.5 11.5H9l-.5 6L15.5 8H11z',
  box: 'M10 2.8l6.5 3.6v7.2L10 17.2l-6.5-3.6V6.4zM3.7 6.5L10 10l6.3-3.5M10 10v7',
  server: 'M3.5 4h13v5h-13zM3.5 11h13v5h-13zM6.5 6.5v.1M6.5 13.5v.1',
  pencil: 'M4 16l.8-3.4L13.2 4.2l2.6 2.6L7.4 15.2z',
  pulse: 'M2.5 10.5H6l2-5.5 3.5 10 2-4.5h4',
  flag: 'M5.5 17V3.5M5.5 4h9l-2 3 2 3h-9',
  bell: 'M5 13.5V9a5 5 0 0 1 10 0v4.5l1 1H4zM8.5 16.8h3',
  file: 'M5.5 3h6l3.5 3.5V17h-9.5zM11.5 3v3.5H15M8 10.5h4M8 13.5h4',
  network:
    'M10 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4M4.5 17a2 2 0 1 0 0-4 2 2 0 0 0 0 4M15.5 17a2 2 0 1 0 0-4 2 2 0 0 0 0 4M10 7v3M4.5 13v-3h11v3',
  copy: 'M7 7h9v9H7zM4 13V4h9',
  check: 'M4 10.5l4 4 8-9',
} as const

export type IconName = keyof typeof PATHS

/** Decoration only: whatever it shows must also be said in words next to it. */
export function Icon({ name, className = 'size-4' }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill={name === 'play' ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <path d={PATHS[name]} />
    </svg>
  )
}
