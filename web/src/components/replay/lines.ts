import type { GraphEdge } from '../../types.ts'
import type { Place } from './layout.ts'

export type Side = 'left' | 'right' | 'top' | 'bottom'

/** Leads from a cause to its effect. */
export interface Line {
  edge: GraphEdge
  leaves: Side
  arrives: Side
}

interface Point {
  x: number
  y: number
}

/** Only what leads to the failure gets a line, and only if no other card is in its way. */
export function linesBetween(
  cards: Place[],
  route: string[],
  edges: GraphEdge[],
  isWide: boolean,
): Line[] {
  return edges.flatMap((edge) => {
    const cause = cards.find(({ node }) => node.id === edge.target)
    const effect = cards.find(({ node }) => node.id === edge.source)
    if (!cause || !effect || !route.includes(edge.source)) return []
    const isBelow = !route.includes(edge.target)
    // On a phone, the cards next to the route are too close for a line.
    if (isBelow && !isWide) return []
    const [leaves, arrives]: [Side, Side] = !isWide
      ? ['bottom', 'top']
      : isBelow
        ? ['top', 'bottom']
        : ['right', 'left']
    const [from, to] = [middleOf(cause, leaves), middleOf(effect, arrives)]
    const others = cards.filter((card) => card !== cause && card !== effect)
    return others.some((card) => liesBetween(card, from, to)) ? [] : [{ edge, leaves, arrives }]
  })
}

function middleOf({ x, y, width, height }: Place, side: Side): Point {
  return {
    x: side === 'left' ? x : side === 'right' ? x + width : x + width / 2,
    y: side === 'top' ? y : side === 'bottom' ? y + height : y + height / 2,
  }
}

function liesBetween({ x, y, width, height }: Place, from: Point, to: Point): boolean {
  const points = Array.from({ length: 50 }, (_, index) => ({
    x: from.x + (index / 49) * (to.x - from.x),
    y: from.y + (index / 49) * (to.y - from.y),
  }))
  return points.some((p) => p.x > x && p.x < x + width && p.y > y && p.y < y + height)
}

const NAMES = [
  { pattern: /targeted/, name: 'targets' },
  { pattern: /created/, name: 'creates' },
  { pattern: /calls it/, name: 'is called by' },
  { pattern: /configured with/, name: 'is used by' },
  { pattern: /mounts|reads/, name: 'configures' },
  { pattern: /stores data/, name: 'stores data for' },
  { pattern: /limited/, name: 'limits' },
  { pattern: /sends traffic/, name: 'is behind' },
  { pattern: /runs on/, name: 'runs' },
]

/** The graph says why an effect depends on its cause. The line runs the other way. */
export const nameOf = ({ why }: GraphEdge): string =>
  NAMES.find(({ pattern }) => pattern.test(why))?.name ?? ''
