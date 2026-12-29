import 'react'

declare module 'react' {
  interface CSSProperties {
    /** The number that the count-up and count-clock utilities show. */
    '--count'?: number
    /** When a part of the outage picture turns red, and when it is cleared again. */
    '--fails'?: string
    '--clears'?: string
  }
}
