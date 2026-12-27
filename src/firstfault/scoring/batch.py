"""Scores the recorded runs and double-checks the matcher."""

import asyncio
from collections.abc import Sequence

from stirrup.core.models import LLMClient

from firstfault.data.download import DataFolder
from firstfault.runs import RunRecord, RunStore
from firstfault.scoring.ground_truth import load_ground_truth
from firstfault.scoring.score import score_answer
from firstfault.scoring.second_opinion import agrees

PARALLEL = 3


async def score_runs(results: RunStore, data: DataFolder, matcher: LLMClient) -> None:
    slots = asyncio.Semaphore(PARALLEL)

    async def score_run(run: RunRecord) -> None:
        truth = load_ground_truth(data.answer(run.incident))
        async with slots:
            score = await score_answer(run.outcome.answer, truth, matcher)
            drafts = {
                step: await score_answer(draft, truth, matcher)
                for step, draft in run.outcome.drafts.items()
            }
        results.save(run.model_copy(update={"score": score, "draft_scores": drafts}))

    await asyncio.gather(*(score_run(run) for run in results.load() if run.score is None))


def matcher_agreement(runs: Sequence[RunRecord], data: DataFolder) -> tuple[int, int]:
    """Count how many matched names agree with the ground truth's patterns, and how many exist."""
    checks = [
        agrees(match, load_ground_truth(data.answer(run.incident)))
        for run in runs
        if run.score
        for match in run.score.matches
    ]
    return sum(checks), len(checks)
