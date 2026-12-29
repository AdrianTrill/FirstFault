import { Background, Handle, MarkerType, Position, ReactFlow } from '@xyflow/react'
import type { Edge, Node, NodeProps, ReactFlowInstance } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useEffect, useMemo, useRef } from 'react'
import { parts } from '../format.ts'
import type { Replay } from '../types.ts'

const COLUMN = 235
const ROW = 96
// Neighbouring columns sit at different heights, so arrows that skip a column stay visible.
const DROP = 64

type Look = 'cause' | 'suspect' | 'cleared' | 'failing' | 'quiet'

const LOOKS: Record<Look, string> = {
  cause: 'border-rose-600 bg-rose-600 text-white shadow-lg',
  suspect: 'border-amber-500 bg-amber-50 text-slate-900',
  cleared: 'border-dashed border-slate-300 bg-white text-slate-500',
  failing: 'border-rose-300 bg-rose-50 text-slate-900',
  quiet: 'border-slate-200 bg-white text-slate-700',
}

type EntityNode = Node<{ id: string; look: Look }, 'entity'>

function Entity({ data }: NodeProps<EntityNode>) {
  const { kind, name } = parts(data.id)
  return (
    <div className={`w-48 rounded-lg border-2 px-3 py-2 transition-colors ${LOOKS[data.look]}`}>
      <Handle type="target" position={Position.Left} className="invisible" />
      <div className="text-xs opacity-80">{kind}</div>
      <div className="truncate text-sm font-semibold" title={data.id}>
        {name}
      </div>
      <Handle type="source" position={Position.Right} className="invisible" />
    </div>
  )
}

const NODE_TYPES = { entity: Entity }
const FIT = { padding: '24px' } as const

function lookOf(id: string, replay: Replay, phase: number): Look {
  const node = replay.nodes.find((candidate) => candidate.id === id)
  const suspect = replay.suspects.find(({ finding }) => finding.name === id)
  if (phase >= 2 && node?.role === 'root cause') return 'cause'
  if (phase >= 2 && suspect?.verdict === 'unrelated') return 'cleared'
  if (phase === 2 && suspect) return 'cleared'
  if (phase === 1 && suspect) return 'suspect'
  return node?.role === 'failing' ? 'failing' : 'quiet'
}

/** Drawn from cause to effect, so it reads left to right the way the failure travelled. */
export function ServiceGraph({ replay, phase }: { replay: Replay; phase: number }) {
  const frame = useRef<HTMLDivElement>(null)
  const flow = useRef<ReactFlowInstance<EntityNode, Edge>>(null)

  useEffect(() => {
    if (!frame.current) return
    const observer = new ResizeObserver(() => void flow.current?.fitView(FIT))
    observer.observe(frame.current)
    return () => observer.disconnect()
  }, [])

  const nodes = useMemo<EntityNode[]>(() => {
    const columns = new Map<number, string[]>()
    for (const { id, column } of replay.nodes) {
      columns.set(column, [...(columns.get(column) ?? []), id])
    }
    return [...columns].flatMap(([column, ids]) =>
      ids.map((id, index) => ({
        id,
        type: 'entity' as const,
        position: {
          x: column * COLUMN,
          y: (index - (ids.length - 1) / 2) * ROW + (column % 2) * DROP,
        },
        data: { id, look: lookOf(id, replay, phase) },
      })),
    )
  }, [replay, phase])

  const edges = useMemo<Edge[]>(
    () =>
      replay.edges.map(({ source, target, carried_failure }) => {
        const lit = phase >= 3 && carried_failure
        const color = lit ? '#e11d48' : '#94a3b8'
        return {
          id: `${source}>${target}`,
          source: target,
          target: source,
          animated: lit,
          style: { stroke: color, strokeWidth: 1.5 },
          markerEnd: { type: MarkerType.ArrowClosed, color },
        }
      }),
    [replay, phase],
  )

  return (
    <div
      ref={frame}
      className="h-60 w-full overflow-hidden rounded-xl border border-slate-200 md:h-64"
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={NODE_TYPES}
        className="light"
        fitView
        fitViewOptions={FIT}
        onInit={(instance) => {
          flow.current = instance
        }}
        nodesDraggable={false}
        nodesConnectable={false}
        zoomOnScroll={false}
        preventScrolling={false}
        minZoom={0.2}
      >
        <Background color="#cbd5e1" gap={20} />
      </ReactFlow>
    </div>
  )
}
