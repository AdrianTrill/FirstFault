/** How many calls each service is away from the one that breaks first. */
const SERVICES = [
  { x: 60, y: 176, away: 0 },
  { x: 150, y: 96, away: 1 },
  { x: 158, y: 228, away: 1 },
  { x: 92, y: 40, away: 2 },
  { x: 238, y: 52, away: 2 },
  { x: 246, y: 156, away: 2 },
  { x: 240, y: 278, away: 2 },
  { x: 112, y: 304, away: 2 },
  { x: 330, y: 98, away: 3 },
  { x: 336, y: 212, away: 3 },
  { x: 330, y: 312, away: 3 },
  { x: 414, y: 48, away: 4 },
  { x: 422, y: 154, away: 4 },
  { x: 418, y: 262, away: 4 },
]
const CALLS = [
  [0, 1],
  [0, 2],
  [1, 3],
  [1, 4],
  [1, 5],
  [2, 5],
  [2, 6],
  [2, 7],
  [4, 8],
  [5, 8],
  [5, 9],
  [6, 9],
  [6, 10],
  [8, 11],
  [8, 12],
  [9, 12],
  [9, 13],
  [10, 13],
] as const
const FARTHEST = 4

/** In milliseconds: the failure spreads outwards, then the search works its way back. */
const failsAt = (away: number): number => 900 + 320 * away
const clearedAt = (away: number): number => 2700 + 300 * (FARTHEST - away)

/** The headline as a picture: everything turns red, and only what broke first stays red. */
export function Outage({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 460 350" fill="none" aria-hidden="true" className={className}>
      {CALLS.map(([from, to]) => {
        const [a, b] = [SERVICES[from], SERVICES[to]]
        if (!a || !b) return null
        const path = `M${a.x} ${a.y}L${b.x} ${b.y}`
        const times = {
          '--fails': `${failsAt(b.away) - 250}ms`,
          '--clears': `${clearedAt(b.away)}ms`,
        }
        return (
          <g key={path}>
            <path d={path} className="stroke-white/15" strokeWidth="1.5" />
            <path
              d={path}
              pathLength="1"
              className="animate-outage-link stroke-rose-500"
              strokeWidth="2"
              style={times}
            />
          </g>
        )
      })}
      {SERVICES.map(({ x, y, away }) => {
        const times = { '--fails': `${failsAt(away)}ms`, '--clears': `${clearedAt(away)}ms` }
        return (
          <g key={`${x},${y}`}>
            <circle
              cx={x}
              cy={y}
              r="13"
              className="fill-slate-900 stroke-white/30"
              strokeWidth="1.5"
            />
            <circle
              cx={x}
              cy={y}
              r="14"
              className={`fill-rose-500 ${away ? 'animate-outage' : 'animate-outage-origin'}`}
              style={times}
            />
          </g>
        )
      })}
      <circle
        cx={SERVICES[0]?.x}
        cy={SERVICES[0]?.y}
        r="14"
        className="origin-center animate-found stroke-rose-400 transform-fill"
        strokeWidth="2"
      />
    </svg>
  )
}
