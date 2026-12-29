"""HolmesGPT's own judge, word for word, but with our model instead of GPT-4.1.

It sees the expected elements and the answer. It isn't told which tool wrote the answer. Each answer
is judged three times and the majority counts.
"""

import asyncio
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError
from stirrup.core.models import LLMClient, Tool, ToolCall, ToolResult, UserMessage

from firstfault.holmes.cases import Case, load_case
from firstfault.runs import RunRecord, RunStore
from firstfault.scoring.score import Score

PROMPT = Path(__file__).with_name("judge_prompt.txt").read_text("utf-8")
VOTES = 3
ATTEMPTS = 3
PARALLEL = 6


class JudgeError(RuntimeError):
    """The judge gave no usable reply, so the answer stays unscored."""


class Choice(BaseModel, frozen=True):
    reasons: Annotated[
        str,
        Field(
            description="Write out in a step by step manner your reasoning to be sure that your "
            "conclusion is correct. Avoid simply stating the correct answer at the outset."
        ),
    ]
    choice: Annotated[Literal["A", "B"], Field(description="The choice")]


SELECT = Tool[Choice, None](
    name="select_choice",
    description="Call this function to select a choice.",
    parameters=Choice,
    executor=lambda _: ToolResult(content=""),
)


class JudgedRun(RunRecord, frozen=True):
    votes: tuple[Choice, ...] = ()


class JudgedStore(RunStore):
    def load(self) -> Sequence[JudgedRun]:
        paths = sorted(self.root.glob("*/*.json"))
        return [JudgedRun.model_validate_json(path.read_text("utf-8")) for path in paths]


async def judge_runs(results: JudgedStore, judge: LLMClient) -> None:
    slots = asyncio.Semaphore(PARALLEL)

    async def judge_run(run: JudgedRun) -> None:
        async with slots:
            votes = await ask(load_case(run.incident), run.outcome.answer, judge)
        results.save(run.model_copy(update={"votes": votes, "score": count(votes)}))

    await asyncio.gather(*(judge_run(run) for run in results.load() if run.score is None))


async def ask(case: Case, answer: str | None, judge: LLMClient) -> tuple[Choice, ...]:
    if answer is None:
        return ()
    expected = "\n- ".join(case.expected)
    before, after = PROMPT.replace("{{expected}}", expected, 1).split("{{output}}")
    prompt = before + answer + after
    return tuple([await _vote(prompt, judge) for _ in range(VOTES)])


def count(votes: Sequence[Choice]) -> Score:
    """A run without an answer fails."""
    if not votes:
        return Score(value=0.0)
    [(winner, _)] = Counter(vote.choice for vote in votes).most_common(1)
    return Score(value=float(winner == "A"))


async def _vote(prompt: str, judge: LLMClient) -> Choice:
    for _ in range(ATTEMPTS):
        reply = await judge.generate([UserMessage(content=prompt)], {SELECT.name: SELECT})
        for block in reply.blocks:
            if isinstance(block, ToolCall):
                try:
                    return Choice.model_validate_json(block.arguments)
                except ValidationError:
                    continue
    raise JudgeError(f"No usable reply after {ATTEMPTS} attempts")
