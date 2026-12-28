"""Plays an agent's missing runs. Both agents share this code, their model and their limits."""

import asyncio
import time
import traceback
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from firstfault.data.download import Incident
from firstfault.model import Conversations, ModelClient, public_cost
from firstfault.runs import Outcome, RunRecord, RunStore
from firstfault.transcript import Transcript

MAX_TURNS = 100
ROUNDS = 3

type Investigate = Callable[[Incident, Conversations, Transcript], Awaitable[Outcome]]


class Data(Protocol):
    """Where a benchmark keeps its incidents and, apart from them, their answers."""

    def incident(self, name: str, /) -> Incident: ...
    def answer(self, name: str, /) -> Path: ...


@dataclass(frozen=True)
class Harness:
    data: Data
    results: RunStore
    transcripts: Path
    make_client: Callable[[], ModelClient]
    parallel: int

    async def run_missing(
        self, agent: str, investigate: Investigate, incidents: Sequence[str]
    ) -> int:
        """Play every missing run and return how many still failed because of the setup.

        A setup failure is logged and repeated. It never becomes a run with a wrong answer.
        """
        slots = asyncio.Semaphore(self.parallel)

        async def attempt(incident: str, repeat: int) -> None:
            async with slots:
                try:
                    record = await self._run(agent, investigate, incident, repeat)
                except Exception as error:
                    traceback.print_exc()
                    self.results.log_setup_failure(agent, incident, repeat, error)
                    return
            self.results.save(record)
            ending = "finished" if record.outcome.finished else "stopped early"
            print(
                f"{agent} {incident} #{repeat}: {ending}, {record.turns} turns, "
                f"{record.seconds:.0f} s",
                flush=True,
            )

        for _ in range(ROUNDS):
            missing = self.results.missing(agent, incidents)
            await asyncio.gather(*(attempt(incident, repeat) for incident, repeat in missing))
        return len(self.results.missing(agent, incidents))

    async def _run(
        self, agent: str, investigate: Investigate, incident: str, repeat: int
    ) -> RunRecord:
        if not self.data.answer(incident).exists():
            raise FileNotFoundError(f"{incident} is not fully downloaded")
        client = self.make_client()
        transcript = Transcript(self.transcripts / agent / f"{incident}-{repeat}.jsonl")
        start = time.monotonic()
        outcome = await investigate(self.data.incident(incident), client, transcript)
        return RunRecord(
            agent=agent,
            incident=incident,
            repeat=repeat,
            model=client.model_slug,
            outcome=outcome,
            turns=transcript.turns,
            seconds=round(time.monotonic() - start, 1),
            input_tokens=sum(call.input for part in client.conversations for call in part),
            output_tokens=sum(call.output for part in client.conversations for call in part),
            public_cost_usd=round(sum(map(public_cost, client.conversations)), 4),
        )
