import { ConnectionMode, type Edge, MarkerType, type Node, ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/base.css'
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { parts } from '../../format.ts'
import type { Replay } from '../../types.ts'
import { type EntityData, EntityCard } from './EntityCard.tsx'
import type { Guess } from './guess.ts'
import { IncidentClock } from './IncidentClock.tsx'
import { arrange, type Layout, type Place } from './layout.ts'
import { nameOf } from './lines.ts'
import { type LinkData, Link } from './Link.tsx'
import { type MachineData, Machine } from './Machine.tsx'
import { lookOf, placeOf, routeOf, type Scene } from './script.ts'
import { clock, type Span } from './time.ts'

type GraphItem = Node<EntityData, 'entity'> | Node<MachineData, 'machine'>

const NODE_TYPES = { entity: EntityCard, machine: Machine }
const EDGE_TYPES = { link: Link }

interface Props {
  replay: Replay
  scene: Scene
  span: Span
  guess: Guess
}

function useWidth() {
  const frame = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  // Before the first paint, so that nothing below the graph has to move.
  useLayoutEffect(() => {
    const element = frame.current
    if (!element) return
    const measure = () => setWidth(element.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return { frame, width }
}

/** Without `measured`, every update would remove the lines for a moment and draw them again. */
const boxOf = ({ node, x, y, width, height }: Place) => ({
  id: node.id,
  position: { x, y },
  width,
  height,
  measured: { width, height },
})

function itemsOf({ cards, machines }: Layout, { replay, scene, span, guess }: Props): GraphItem[] {
  const route = routeOf(replay)
  const numberOf = (id: string) => {
    const place = placeOf(id, replay)
    return place >= 0 && place < scene.listed && scene.step < 3 ? place + 1 : undefined
  }
  const entities = cards.map((place): GraphItem => {
    const { node } = place
    const look = lookOf(node, replay, scene)
    const moment = look === 'hit' && route.find(({ id }) => id === node.id)?.moment
    const hitAt = moment ? clock(moment).replace(/:00$/, '') : undefined
    const data = { node, look, number: numberOf(node.id), hitAt, scene, span, guess }
    return { ...boxOf(place), type: 'entity', data }
  })
  const floor = machines.map((place): GraphItem => {
    const { node } = place
    const guests = replay.edges
      .filter(({ target }) => target === node.id)
      .map(({ source }) => parts(source).name)
    const look = lookOf(node, replay, scene)
    const data = { id: node.id, look, number: numberOf(node.id), guests, guess }
    return { ...boxOf(place), type: 'machine', data }
  })
  return [...entities, ...floor]
}

function linksOf({ lines }: Layout, replay: Replay, scene: Scene): Edge<LinkData, 'link'>[] {
  const reached = routeOf(replay)
    .slice(0, scene.reached)
    .map(({ id }) => id)
  return lines.map(({ edge, leaves, arrives }) => {
    const lit = edge.carried_failure && reached.includes(edge.source)
    return {
      id: `${edge.target}>${edge.source}`,
      type: 'link',
      source: edge.target,
      target: edge.source,
      sourceHandle: leaves,
      targetHandle: arrives,
      markerEnd: { type: MarkerType.ArrowClosed, color: lit ? '#fb7185' : '#64748b' },
      data: { name: nameOf(edge), lit },
    }
  })
}

export function ServiceGraph(props: Props) {
  const { replay, scene, span, guess } = props
  const { frame, width } = useWidth()
  const layout = useMemo(() => arrange(replay, width), [replay, width])
  const items = useMemo(
    () => itemsOf(layout, { replay, scene, span, guess }),
    [layout, replay, scene, span, guess],
  )
  const links = useMemo(() => linksOf(layout, replay, scene), [layout, replay, scene])
  return (
    <div
      ref={frame}
      role="group"
      aria-label="Service graph"
      className="relative"
      style={{ height: layout.height }}
    >
      {width > 0 && (
        <ReactFlow
          nodes={items}
          edges={links}
          nodeTypes={NODE_TYPES}
          edgeTypes={EDGE_TYPES}
          connectionMode={ConnectionMode.Loose}
          defaultViewport={{ x: 0, y: 0, zoom: 1 }}
          panOnDrag={false}
          zoomOnScroll={false}
          preventScrolling={false}
          nodesDraggable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          disableKeyboardA11y
        />
      )}
      <div
        className="pointer-events-none absolute"
        style={{ left: layout.clock.x, top: layout.clock.y }}
      >
        <IncidentClock scene={scene} route={routeOf(replay)} span={span} isLarge={layout.isWide} />
      </div>
    </div>
  )
}
