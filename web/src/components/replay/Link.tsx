import { type Edge, type EdgeProps, getStraightPath } from '@xyflow/react'

export interface LinkData extends Record<string, unknown> {
  name: string
  /** True once the failure has travelled along it. */
  lit: boolean
}

const SPARKS = [0, 500, 1000]
const ROOM_FOR_NAME = 72

/** Runs from cause to effect. */
export function Link({
  sourceX,
  sourceY,
  targetX,
  targetY,
  markerEnd,
  data,
}: EdgeProps<Edge<LinkData, 'link'>>) {
  const [path, middle, centre] = getStraightPath({ sourceX, sourceY, targetX, targetY })
  const isLevel = sourceY === targetY
  const isUpright = sourceX === targetX
  if (!data) return null
  return (
    <g>
      <path d={path} stroke="white" strokeOpacity="0.25" strokeWidth="1.5" markerEnd={markerEnd} />
      {data.lit && (
        <>
          <path
            d={path}
            pathLength="1"
            className="animate-draw stroke-rose-400/30"
            strokeWidth="7"
            strokeLinecap="round"
          />
          <path d={path} pathLength="1" className="animate-draw stroke-rose-400" strokeWidth="2" />
          {SPARKS.map((delay) => (
            <circle
              key={delay}
              r="3.5"
              className="animate-travel fill-rose-100"
              style={{ offsetPath: `path("${path}")`, animationDelay: `${600 + delay}ms` }}
            />
          ))}
        </>
      )}
      {(!isLevel || targetX - sourceX > ROOM_FOR_NAME) && (
        <text
          x={isUpright ? middle + 14 : middle}
          y={isLevel ? sourceY - 10 : centre + 4}
          textAnchor={isUpright ? 'start' : 'middle'}
          paintOrder="stroke"
          strokeWidth="8"
          strokeLinejoin="round"
          className={`stroke-panel text-[11px] transition-[fill] duration-500 ${data.lit ? 'fill-rose-200' : 'fill-slate-400'}`}
        >
          {data.name}
        </text>
      )}
    </g>
  )
}
