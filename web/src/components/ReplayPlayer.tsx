import type { Replay } from '../types.ts'
import { Figures } from './Figures.tsx'
import { Stage } from './replay/Stage.tsx'

export function ReplayPlayer({ replay }: { replay: Replay }) {
  return (
    <section
      id="replay"
      className="overflow-x-clip bg-slate-950 px-4 py-20 text-slate-300 [color-scheme:dark] sm:px-6 lg:py-28"
    >
      <div className="mx-auto max-w-7xl">
        <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-6">
          <div className="max-w-2xl">
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Watch one investigation
            </h2>
            <p className="mt-4 text-lg text-pretty">
              A real run of FirstFault 2 on {replay.incident} from ITBench-AA, chosen because it is
              easy to follow. The graph shows what the cluster recorded.
            </p>
          </div>
          <Figures replay={replay} />
        </div>
        <div className="mt-10">
          <Stage replay={replay} isGuided />
        </div>
      </div>
    </section>
  )
}
