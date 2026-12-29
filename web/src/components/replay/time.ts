import type { Replay } from '../../types.ts'

const MINUTE = 60_000

export interface Span {
  start: number
  end: number
}

/** The recording's times are in UTC, but don't say so. */
export const toMoment = (time: string): number => Date.parse(`${time}Z`)

export const clock = (moment: number): string => new Date(moment).toISOString().slice(11, 19)

/** The part of the recording that the replay shows: from the first alert to the last measurement. */
export function recordedSpan({ timeline, nodes }: Replay): Span {
  const alerts = timeline.filter(({ source }) => source === 'alert').map(({ start }) => start)
  const measured = nodes.flatMap(({ vitals }) => vitals.signal?.points.map(([time]) => time) ?? [])
  const start = Math.min(...alerts.map(toMoment))
  return {
    start: Math.floor(start / MINUTE) * MINUTE,
    end: Math.max(...measured.map(toMoment)),
  }
}

/** Where a moment lies in a span, in percent. */
export function percentOf(moment: number, { start, end }: Span): number {
  return Math.min(100, Math.max(0, (100 * (moment - start)) / (end - start)))
}
