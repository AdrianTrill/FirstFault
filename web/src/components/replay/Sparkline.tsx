import type { Signal, Vitals } from '../../types.ts'
import { percentOf, type Span, toMoment } from './time.ts'

const MINUTE = 60_000

interface Props {
  vitals: Vitals
  span: Span
  now: number
}

/** Draw every value as a step, because it holds until the next measurement. */
function outline({ points }: Signal, span: Span): { line: string; area: string } | undefined {
  const shown = points.filter(([time]) => toMoment(time) >= span.start)
  const highest = Math.max(...shown.map(([, value]) => value)) || 1
  const [first, ...rest] = shown.map(([time, value]) => ({
    x: percentOf(toMoment(time), span).toFixed(2),
    y: (96 - (90 * value) / highest).toFixed(1),
  }))
  if (!first) return undefined
  const steps = rest.map(({ x, y }) => `H${x}V${y}`).join('')
  return {
    line: `M${first.x} ${first.y}${steps}`,
    area: `M${first.x} 99V${first.y}${steps}V99Z`,
  }
}

/** The recorded signal up to now, with a tick for every minute with an event, and every edit. */
export function Sparkline({ vitals: { signal, events, edits }, span, now }: Props) {
  const drawing = signal && outline(signal, span)
  const width = percentOf(span.start + MINUTE, span)
  const reached = percentOf(now, span)
  const isShown = (moment: number) => moment >= span.start
  return (
    <div className="relative h-9 overflow-hidden">
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="size-full transition-[clip-path] duration-500 ease-linear"
        style={{ clipPath: `inset(0 ${100 - reached}% 0 0)` }}
      >
        <path d="M0 99H100" stroke="currentColor" strokeOpacity="0.3" />
        {events
          .map(toMoment)
          .filter(isShown)
          .map((moment) => (
            <rect
              key={moment}
              x={percentOf(moment, span)}
              y={signal ? 78 : 22}
              width={width * 0.7}
              height={signal ? 20 : 76}
              fill="currentColor"
              opacity="0.7"
            />
          ))}
        {drawing && (
          <>
            <path d={drawing.area} fill="currentColor" opacity="0.12" />
            <path
              d={drawing.line}
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              vectorEffect="non-scaling-stroke"
            />
          </>
        )}
        {edits
          .map(toMoment)
          .filter(isShown)
          .map((moment) => (
            <path
              key={moment}
              d={`M${percentOf(moment, span)} 0V99`}
              className="stroke-indigo-300"
              strokeWidth="2"
              strokeDasharray="4 3"
              vectorEffect="non-scaling-stroke"
            />
          ))}
      </svg>
      <div
        className="absolute inset-0 transition-transform duration-500 ease-linear"
        style={{ transform: `translateX(${reached}%)` }}
      >
        <div className="h-full w-px bg-white/50" />
      </div>
    </div>
  )
}
