const ROW =
  '(?:alerts|changes|container_usage|events|logs|metrics|objects|service_health|spans):\\d+'
// Rows in brackets, such as (alerts:5, objects:26), alone or after other words. The evidence shows
// them.
const ROWS = new RegExp(`\\s*\\((?:see )?${ROW}[^)]*\\)|[,;]\\s*${ROW}(?=[^(]*\\))`, 'g')
// A sentence can start with the name of a service, which is in small letters.
const NEXT_SENTENCE = /(?<=[.!?])(?<!\b(?:e\.g|i\.e|vs|approx)\.)\s+(?=[A-Za-z])/

/** Cut a fact down to its headline. The details follow after the first colon. */
export const headline = (text: string): string => (text.split(': ')[0] ?? text).replace('->', '→')

export const listed = (names: string[]): string => new Intl.ListFormat('en-GB').format(names)

export const withoutRows = (text: string): string => text.replace(ROWS, '')

/** The model writes long paragraphs. Its first sentence says what matters. */
export function firstSentence(text: string): string {
  const [sentence = ''] = withoutRows(text)
    .replace(/^Alternative explanation: /, '')
    .split(NEXT_SENTENCE)
  return sentence.charAt(0).toUpperCase() + sentence.slice(1)
}
