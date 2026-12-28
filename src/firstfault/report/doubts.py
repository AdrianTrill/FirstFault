"""Shows how much the result depends on matches that the answer files' patterns don't confirm.

Added after the final test, because every unconfirmed match was in FirstFault's favour.
"""

from collections.abc import Sequence

from firstfault.data.download import DataFolder
from firstfault.runs import RunRecord
from firstfault.scoring.ground_truth import GroundTruth, load_ground_truth
from firstfault.scoring.score import score_matches
from firstfault.scoring.second_opinion import agrees


def only_confirmed(runs: Sequence[RunRecord], data: DataFolder) -> list[RunRecord]:
    """Score the runs again, with every unconfirmed match counted as wrong."""
    return [_strictly(run, load_ground_truth(data.answer(run.incident))) for run in runs]


def _strictly(run: RunRecord, truth: GroundTruth) -> RunRecord:
    if run.score is None or not run.score.matches:
        return run
    matches = [
        match
        if agrees(match, truth)
        else match.model_copy(update={"normalized_gt_entity_id": None})
        for match in run.score.matches
    ]
    return run.model_copy(update={"score": score_matches(matches, truth)})
