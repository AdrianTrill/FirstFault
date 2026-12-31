import { useEffect } from 'react'
import { AgainstHolmes } from './components/AgainstHolmes.tsx'
import { Flaw } from './components/Flaw.tsx'
import { Hero } from './components/Hero.tsx'
import { TryIt } from './components/TryIt.tsx'
import { Method } from './components/Method.tsx'
import { Rematch } from './components/Rematch.tsx'
import { ReplayPlayer } from './components/ReplayPlayer.tsx'
import { ResultsSection } from './components/ResultsSection.tsx'
import { SecondBenchmark } from './components/SecondBenchmark.tsx'
import holmesgptJson from './data/holmesgpt.json'
import rcaevalJson from './data/rcaeval.json'
import replayJson from './data/replay.json'
import resultsJson from './data/results.json'
import sregymJson from './data/sregym.json'
import type { Match, Player, Rematch as RematchResult, Replay, Results } from './types.ts'

const replay = replayJson as Replay
const results = resultsJson as Results
const players = rcaevalJson as unknown as Player[]
const match = holmesgptJson as unknown as Match
const rematch = sregymJson as RematchResult

/** The browser looks for the part of the page in a link before React has drawn it. */
function useLinkedPart() {
  useEffect(() => {
    const id = window.location.hash.slice(1)
    if (!id) return
    const frame = requestAnimationFrame(() => {
      document.getElementById(id)?.scrollIntoView({ behavior: 'instant' })
    })
    return () => cancelAnimationFrame(frame)
  }, [])
}

export default function App() {
  useLinkedPart()
  return (
    <>
      <a
        href="#replay"
        className="sr-only rounded-full bg-white px-5 py-3 text-sm font-semibold text-slate-950 focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-20"
      >
        Skip to content
      </a>
      <Hero results={results} />
      <main>
        <ReplayPlayer replay={replay} />
        <ResultsSection results={results} />
        <Flaw results={results} />
        <SecondBenchmark players={players} />
        <AgainstHolmes match={match} />
        <Rematch rematch={rematch} />
        <TryIt />
        <Method />
      </main>
    </>
  )
}
