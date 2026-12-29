import type { Signal } from '../../types.ts'
import { toMoment } from './time.ts'

const toNumber = ({ measure }: Signal, value: number): string =>
  measure === 'CPU' ? value.toFixed(2) : String(value / 1000)

/** The last value up to a moment, in units that are easy to read. */
export function readingAt(signal: Signal, moment: number): string {
  const value = signal.points.findLast(([time]) => toMoment(time) <= moment)?.[1]
  if (value === undefined) return ''
  return `${toNumber(signal, value)}\u00a0${signal.measure === 'CPU' ? 'cores' : 's'}`
}

/** What a signal usually was before a moment, and what it is then. */
export function changeOf(signal: Signal, moment: number): string {
  const before = signal.points.filter(([time]) => toMoment(time) < moment).map(([, value]) => value)
  const usual = before.toSorted((a, b) => a - b)[Math.floor(before.length / 2)] ?? 0
  return `${signal.measure} ${toNumber(signal, usual)} → ${readingAt(signal, moment)}`
}
