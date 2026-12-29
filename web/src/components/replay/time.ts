import type { Replay } from '../../types.ts'

const DAY = 86_400_000

export interface Span {
  start: number
  end: number
}

/** The recording's times are in UTC, but don't say so. */
export const toMoment = (time: string): number => Date.parse(`${time}Z`)

export const clock = (moment: number): string => new Date(moment).toISOString().slice(11, 19)

export const day = (moment: number): string =>
  new Date(moment).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })

export const spanOf = ({ start, end }: Replay): Span => ({
  start: toMoment(start),
  end: toMoment(end),
})

export const isEarlierDay = (moment: number, { end }: Span): boolean =>
  Math.floor(moment / DAY) < Math.floor(end / DAY)

/** An edit can be days older than the recording, and then the time alone would mislead. */
export const timeIn = (moment: number, span: Span): string =>
  isEarlierDay(moment, span) ? day(moment) : clock(moment)

/** Where a moment lies in a span, in percent. */
export function percentOf(moment: number, { start, end }: Span): number {
  return Math.min(100, Math.max(0, (100 * (moment - start)) / (end - start || 1)))
}
