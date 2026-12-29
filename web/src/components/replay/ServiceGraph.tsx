import { ConnectionMode, type Edge, MarkerType, type Node, ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/base.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Replay } from '../../types.ts'
import { type EntityData, EntityCard } from './EntityCard.tsx'
import { IncidentClock } from './IncidentClock.tsx'
import { type LinkData, Link } from './Link.tsx'
import { type MachineData, Machine } from './Machine.tsx'
import { arrange, isMachine, type Layout } from './layout.ts'
import { lookOf, routeOf, type Scene } from './script.ts'
import { clock, type Span } from './time.ts'

type GraphItem = Node<EntityData, 'entity'> | Node<MachineData, 'machine'>

const NODE_TYPES = { entity: EntityCard, machine: Machine }
const EDGE_TYPES = { link: Link }
const LABELS = [
  { pattern: /targeted/, label: 'targets' },
  { pattern: /calls it/, label: 'is called by' },
]

interface Props {
  replay: Replay
  scene: Scene
  span: Span
}

function useWidth() {
  const frame = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (!frame.current) return
    const observer = new ResizeObserver(([entry]) => entry && setWidth(entry.contentRect.width))
    observer.observe(frame.current)
    return () => observer.disconnect()
  }, [])
  return { frame, width }
}

function itemsOf(replay: Replay, { places }: Layout, scene: Scene, span: Span): GraphItem[] {
  const route = routeOf(replay)
  return places.map(({ node, x, y, width, height }) => {
    const look = lookOf(node, replay, scene)
    const index = replay.suspects.findIndex(({ finding }) => finding.name === node.id)
    const isNumbered = index >= 0 && index < scene.listed && scene.step < 3
    const number = isNumbered ? index + 1 : undefined
    const common = { id: node.id, position: { x, y }, width, height }
    if (isMachine(node.id)) {
      const guests = replay.edges
        .filter(({ target }) => target === node.id)
        .flatMap(({ source }) => places.find((place) => place.node.id === source) ?? [])
        .map((place) => ({ id: place.node.id, x: place.x + place.width / 2 }))
      return { ...common, type: 'machine', data: { id: node.id, look, number, guests } }
    }
    const hop = route.find(({ id }) => id === node.id)
    const hitAt = hop && look === 'hit' ? clock(hop.moment).replace(/:00$/, '') : undefined
    return { ...common, type: 'entity', data: { node, look, number, hitAt, scene, span } }
  })
}

function linksOf(replay: Replay, { isWide }: Layout, scene: Scene): Edge<LinkData, 'link'>[] {
  const route = routeOf(replay).map(({ id }) => id)
  return replay.edges
    .filter(({ target }) => isWide || !isMachine(target))
    .map(({ source: effect, target: cause, why, carried_failure }) => {
      const onMachine = isMachine(cause)
      const hop = route.indexOf(effect)
      const lit = carried_failure && hop > 0 && hop < scene.reached
      return {
        id: `${cause}>${effect}`,
        type: 'link',
        source: cause,
        target: effect,
        sourceHandle: onMachine ? effect : isWide ? 'right' : 'bottom',
        targetHandle: onMachine ? 'bottom' : isWide ? 'left' : 'top',
        markerEnd: onMachine
          ? undefined
          : { type: MarkerType.ArrowClosed, color: lit ? '#fb7185' : '#64748b' },
        data: { label: LABELS.find(({ pattern }) => pattern.test(why))?.label ?? '', lit },
      }
    })
}

export function ServiceGraph({ replay, scene, span }: Props) {
  const { frame, width } = useWidth()
  const layout = useMemo(() => arrange(replay, width), [replay, width])
  const items = useMemo(() => itemsOf(replay, layout, scene, span), [replay, layout, scene, span])
  const links = useMemo(() => linksOf(replay, layout, scene), [replay, layout, scene])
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
          nodesFocusable={false}
          edgesFocusable={false}
          disableKeyboardA11y
        />
      )}
      <div className="absolute" style={{ left: layout.clock.x, top: layout.clock.y }}>
        <IncidentClock scene={scene} route={routeOf(replay)} isLarge={layout.isWide} />
      </div>
    </div>
  )
}
