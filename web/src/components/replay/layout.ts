import { parts } from '../../format.ts'
import type { GraphNode, Replay } from '../../types.ts'
import { type Line, linesBetween } from './lines.ts'
import { routeOf } from './script.ts'

// Below this width, there is no room for the clock next to the cards.
const WIDE = 900
const SMALLEST = 205
const LARGEST = 228
// Room for the name of a link, if possible.
const LINK = 80
const SHORTEST_LINK = 36
const LONGEST_LINK = 280
const GAP = 44
const NARROW_GAP = 32
const MOST_BESIDE = 3
const FLOOR = { height: 56, gap: 12 }
const CLOCK_HEIGHT = 84
// The library's credit sits in the lower right corner.
const CREDIT = 22

export interface Place {
  node: GraphNode
  x: number
  y: number
  width: number
  height: number
}

interface Arrangement {
  cards: Place[]
  /** Where the incident's clock has room. */
  clock: { x: number; y: number }
}

export interface Layout extends Arrangement {
  lines: Line[]
  machines: Place[]
  height: number
  isWide: boolean
}

/** A machine lies under what runs on it, unless everything started with it. */
const isFloor = ({ id, role }: GraphNode): boolean =>
  parts(id).kind === 'Node' && role !== 'root cause'

/**
 * The failure's way runs from left to right, and the other suspects sit below it. On a phone, it
 * runs from top to bottom, and they sit next to it.
 */
export function arrange(replay: Replay, width: number): Layout {
  const { nodes, edges } = replay
  const standing = nodes.filter((node) => !isFloor(node))
  const ids = routeOf(replay).map(({ id }) => id)
  const route = standing
    .filter(({ id }) => ids.includes(id))
    .toSorted((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id))
  // Next to what they are connected with, so that the lines don't cross.
  const nextTo = ({ id }: GraphNode) =>
    route.findLastIndex(({ id: effect }) =>
      edges.some(({ source, target }) => source === effect && target === id),
    )
  const beside = standing
    .filter(({ id }) => !ids.includes(id))
    .toSorted((a, b) => nextTo(a) - nextTo(b))

  const columns = [...new Set(route.map(({ column }) => column))].map((chosen) =>
    route.filter(({ column }) => column === chosen),
  )
  const gaps = Math.max(columns.length - 1, Math.min(beside.length, MOST_BESIDE))
  const isWide = width >= WIDE && (gaps + 1) * SMALLEST + gaps * SHORTEST_LINK <= width
  const { cards, clock } = isWide
    ? fromLeftToRight(columns, beside, gaps, width)
    : fromTopToBottom(route, beside, width)

  const lowest = Math.max(clock.y + CLOCK_HEIGHT, ...cards.map(({ y, height }) => y + height))
  const floor = lowest + (isWide ? GAP : NARROW_GAP)
  const { height, gap } = FLOOR
  const machines = nodes
    .filter(isFloor)
    .map((node, index) => ({ node, x: 0, y: floor + index * (height + gap), width, height }))
  return {
    cards,
    clock,
    machines,
    lines: linesBetween(cards, ids, edges, isWide),
    height: Math.max(lowest, ...machines.map((place) => place.y + height)) + CREDIT,
    isWide,
  }
}

function fromLeftToRight(
  columns: GraphNode[][],
  beside: GraphNode[],
  gaps: number,
  width: number,
): Arrangement {
  const roomy = (width - gaps * LINK) / (gaps + 1)
  const card = { width: Math.max(SMALLEST, Math.min(LARGEST, roomy)), height: 148 }
  const pitch = gaps ? Math.min(card.width + LONGEST_LINK, (width - card.width) / gaps) : 0
  const row = card.height + GAP
  const tallest = Math.max(...columns.map((nodes) => nodes.length))
  const onRoute = columns.flatMap((nodes, column) =>
    nodes.map((node, index) => {
      const y = ((tallest - nodes.length) / 2 + index) * row
      return { node, x: column * pitch, y, ...card }
    }),
  )
  const others = beside.map((node, index) => {
    const y = (tallest + Math.floor(index / gaps)) * row
    return { node, x: (1 + (index % gaps)) * pitch, y, ...card }
  })
  return { cards: [...onRoute, ...others], clock: { x: 0, y: tallest * row + 24 } }
}

function fromTopToBottom(route: GraphNode[], beside: GraphNode[], width: number): Arrangement {
  const card = { width: Math.min(400, (width - 16) / 2), height: 136 }
  const row = card.height + NARROW_GAP
  const right = card.width + 16
  const onRoute = route.map((node, index) => ({ node, x: 0, y: index * row, ...card }))
  const others = beside.map((node, index) => ({ node, x: right, y: index * row, ...card }))
  return { cards: [...onRoute, ...others], clock: { x: right, y: beside.length * row + 24 } }
}
