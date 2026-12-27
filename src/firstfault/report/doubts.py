"""Shows how much the result depends on matches that the answer files' patterns don't confirm.

Added after the final test, because every unconfirmed match was in FirstFault's favour.
"""

from collections.abc import Sequence, Set

from firstfault.data.download import DataFolder
from firstfault.report.statistics import paired_difference
from firstfault.report.summary import BASELINE, FIRSTFAULT, incident_scores
from firstfault.runs import RunRecord
from firstfault.scoring.ground_truth import GroundTruth, load_ground_truth
from firstfault.scoring.score import score_matches
from firstfault.scoring.second_opinion import agrees


def worst_case(runs: Sequence[RunRecord], data: DataFolder, with_rule: Set[str]) -> str:
    """Compare the agents again, with every unconfirmed match counted as wrong."""
    strict = only_confirmed(runs, data)
    ours, theirs = incident_scores(strict, FIRSTFAULT), incident_scores(strict, BASELINE)
    if ours.keys() != theirs.keys():
        return ""
    others = sorted(ours.keys() - with_rule)
    elsewhere = paired_difference(
        {name: ours[name] for name in others}, {name: theirs[name] for name in others}
    )
    return (
        f"Worst case, with unconfirmed matches counted as wrong: {paired_difference(ours, theirs)} "
        f"overall, {elsewhere} where the rule about edits doesn't apply.\n"
    )


def only_confirmed(runs: Sequence[RunRecord], data: DataFolder) -> list[RunRecord]:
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
