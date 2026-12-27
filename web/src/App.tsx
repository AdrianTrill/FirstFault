import { Hero } from './components/Hero.tsx'
import { Method } from './components/Method.tsx'
import { ReplayPlayer } from './components/ReplayPlayer.tsx'
import { ResultsSection } from './components/ResultsSection.tsx'
import replayJson from './data/replay.json'
import resultsJson from './data/results.json'
import type { Replay, Results } from './types.ts'

const replay = replayJson as Replay
const results = resultsJson as Results

export default function App() {
  return (
    <>
      <Hero results={results} />
      <main>
        <ReplayPlayer replay={replay} />
        <ResultsSection results={results} />
        <Method />
      </main>
    </>
  )
}
