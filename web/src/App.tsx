import { Hero } from './components/Hero.tsx'
import { LiveCluster } from './components/LiveCluster.tsx'
import { Method } from './components/Method.tsx'
import { ReplayPlayer } from './components/ReplayPlayer.tsx'
import { ResultsSection } from './components/ResultsSection.tsx'
import { SecondBenchmark } from './components/SecondBenchmark.tsx'
import rcaevalJson from './data/rcaeval.json'
import replayJson from './data/replay.json'
import resultsJson from './data/results.json'
import type { Player, Replay, Results } from './types.ts'

const replay = replayJson as Replay
const results = resultsJson as Results
const players = rcaevalJson as unknown as Player[]

export default function App() {
  return (
    <>
      <Hero results={results} />
      <main>
        <ReplayPlayer replay={replay} />
        <ResultsSection results={results} />
        <SecondBenchmark players={players} />
        <LiveCluster />
        <Method />
      </main>
    </>
  )
}
