import { type Edge, type EdgeProps, getStraightPath } from '@xyflow/react'

export interface LinkData extends Record<string, unknown> {
  label: string
  /** True once the failure has travelled along it. */
  lit: boolean
}

const SPARKS = [0, 500, 1000]

/** Runs from cause to effect. */
export function Link({
  sourceX,
  sourceY,
  targetX,
  targetY,
  markerEnd,
  data,
}: EdgeProps<Edge<LinkData, 'link'>>) {
  const [path, middle] = getStraightPath({ sourceX, sourceY, targetX, targetY })
  const isLevel = sourceY === targetY
  if (!data) return null
  return (
    <g>
      <path
        d={path}
        stroke="white"
        strokeOpacity={isLevel ? 0.25 : 0.14}
        strokeDasharray={isLevel ? undefined : '3 5'}
        strokeWidth="1.5"
        markerEnd={markerEnd}
      />
      {isLevel && data.label && (
        <text
          x={middle}
          y={sourceY - 10}
          textAnchor="middle"
          className={`text-[11px] transition-[fill] duration-500 ${data.lit ? 'fill-rose-200' : 'fill-slate-400'}`}
        >
          {data.label}
        </text>
      )}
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
    </g>
  )
}
