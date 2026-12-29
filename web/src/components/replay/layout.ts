import { parts } from '../../format.ts'
import type { GraphNode, Replay } from '../../types.ts'
import { routeOf } from './script.ts'

// Below this width, the names of the links would not fit between the cards.
const WIDE = 1060
const GAP = 44
const LINK = 80
const LARGEST = 228

interface Place {
  node: GraphNode
  x: number
  y: number
  width: number
  height: number
}

export interface Layout {
  places: Place[]
  /** Where the incident's clock has room. */
  clock: { x: number; y: number }
  height: number
  isWide: boolean
}

export const isMachine = (id: string): boolean => parts(id).kind === 'Node'

/**
 * The failure's way is a straight line from cause to effect. The other suspects sit next to it, and
 * the machine lies under everything. On a phone, the line runs from top to bottom.
 */
export function arrange(replay: Replay, width: number): Layout {
  const route = routeOf(replay).map(({ id }) => id)
  const onRoute = route.flatMap((id) => replay.nodes.find((node) => node.id === id) ?? [])
  const beside = replay.nodes.filter(({ id }) => !route.includes(id) && !isMachine(id))
  const machines = replay.nodes.filter(({ id }) => isMachine(id))
  const isWide = width >= WIDE
  const roomy = (width - (onRoute.length - 1) * LINK) / onRoute.length
  const card = isWide
    ? { width: Math.min(LARGEST, roomy), height: 148 }
    : { width: (width - 16) / 2, height: 136 }
  const pitch = isWide ? (width - card.width) / (onRoute.length - 1) : card.height + 32
  const cards = [
    ...onRoute.map((node, index) => ({
      node,
      x: isWide ? index * pitch : 0,
      y: isWide ? 0 : index * pitch,
    })),
    // Between the columns, so the lines from the machine to the first row stay free.
    ...beside.map((node, index) => ({
      node,
      x: isWide ? (index + 1.5) * pitch : card.width + 16,
      y: isWide ? card.height + GAP : index * pitch,
    })),
  ].map((place) => ({ ...place, ...card }))
  const bottom = Math.max(...cards.map(({ y }) => y + card.height)) + (isWide ? GAP : 32)
  const floor = machines.map((node, index) => ({
    node,
    x: 0,
    y: bottom + index * 60,
    width,
    height: 48,
  }))
  return {
    places: [...cards, ...floor],
    clock: isWide
      ? { x: 0, y: card.height + GAP + 24 }
      : { x: card.width + 16, y: beside.length * pitch + 24 },
    height: bottom + machines.length * 60,
    isWide,
  }
}
