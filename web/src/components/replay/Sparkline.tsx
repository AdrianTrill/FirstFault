import type { Signal, Vitals } from '../../types.ts'
import { percentOf, type Span, toMoment } from './time.ts'

const MINUTE = 60_000

interface Props {
  vitals: Vitals
  span: Span
  now: number
}

/** Draw every value as a step, because it holds until the next measurement. */
function outline({ points }: Signal, span: Span): { line: string; area: string } {
  const top = Math.max(...points.map(([, value]) => value))
  const places = points.map(([time, value]) => ({
    x: percentOf(toMoment(time), span).toFixed(2),
    y: (96 - (90 * value) / top).toFixed(1),
  }))
  const steps = places.map(({ x, y }) => `H${x}V${y}`).join('')
  const start = `M${places[0]?.x} `
  return { line: `${start}${places[0]?.y}${steps}`, area: `${start}99${steps}V99Z` }
}

/** The recorded signal up to now, above a tick for every minute with an event. */
export function Sparkline({ vitals: { signal, events }, span, now }: Props) {
  const drawing = signal && outline(signal, span)
  const width = percentOf(span.start + MINUTE, span)
  const reached = percentOf(now, span)
  return (
    <div className="relative h-9 overflow-hidden">
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="size-full transition-[clip-path] duration-500 ease-linear"
        style={{ clipPath: `inset(0 ${100 - reached}% 0 0)` }}
      >
        <path d="M0 99H100" stroke="currentColor" strokeOpacity="0.3" />
        {events.map(toMoment).map((moment) => (
          <rect
            key={moment}
            x={percentOf(moment, span)}
            y={signal ? 78 : 22}
            width={moment < span.start ? 0 : width * 0.7}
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
