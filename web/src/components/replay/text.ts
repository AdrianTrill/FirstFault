/** Cut a fact down to its headline. The details follow after the first colon. */
export const headline = (text: string): string => (text.split(': ')[0] ?? text).replace('->', '→')

/** The model writes long paragraphs. Its first sentence says what matters. */
export function firstSentence(text: string): string {
  const [sentence = ''] = text
    .replace(/^Alternative explanation: /, '')
    .split(/(?<=[.!?])\s+(?=[A-Z])/)
  return sentence.charAt(0).toUpperCase() + sentence.slice(1)
}
