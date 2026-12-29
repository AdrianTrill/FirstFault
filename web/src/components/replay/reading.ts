import type { Signal } from '../../types.ts'
import { toMoment } from './time.ts'

const UNITS: Record<Signal['measure'], { unit: string; toNumber: (value: number) => string }> = {
  'p95 latency': { unit: 's', toNumber: (value) => String(value / 1000) },
  CPU: { unit: 'cores', toNumber: (value) => value.toFixed(2) },
  'errors logged': { unit: 'a minute', toNumber: String },
}

/** The last value up to a moment, in units that are easy to read. */
export function readingAt({ measure, points }: Signal, moment: number): string {
  const value = points.findLast(([time]) => toMoment(time) <= moment)?.[1]
  const { unit, toNumber } = UNITS[measure]
  return value === undefined ? '' : `${toNumber(value)}\u00a0${unit}`
}

/** What a signal usually was before a moment, and what it is then. */
export function changeOf(signal: Signal, moment: number): string {
  const before = signal.points.filter(([time]) => toMoment(time) < moment).map(([, value]) => value)
  const usual = before.toSorted((a, b) => a - b)[Math.floor(before.length / 2)] ?? 0
  const { toNumber } = UNITS[signal.measure]
  return `${signal.measure} ${toNumber(usual)} → ${readingAt(signal, moment)}`
}
