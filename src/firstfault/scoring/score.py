"""Turns one answer into a score. Only name matching uses a model; the arithmetic is Python."""

from collections.abc import Sequence

from pydantic import BaseModel, ValidationError
from stirrup.core.models import LLMClient

from firstfault.scoring.ground_truth import GroundTruth
from firstfault.scoring.matcher import Answer, Match, match_entities


class Score(BaseModel, frozen=True):
    value: float
    true_positives: int = 0
    false_positives: int = 0
    missed_root_causes: int = 0
    matches: tuple[Match, ...] = ()


async def score_answer(text: str | None, truth: GroundTruth, matcher: LLMClient) -> Score:
    """Score one run. A missing, invalid or empty answer is the agent's own failure and gets 0."""
    try:
        answer = Answer.model_validate_json(text or "")
    except ValidationError:
        return Score(value=0.0)
    if not answer.contributing_factors:
        return Score(value=0.0)
    return score_matches(await match_entities(answer, truth, matcher), truth)


def score_matches(matches: Sequence[Match], truth: GroundTruth) -> Score:
    groups = truth.scoring_groups()
    matched_ids = {match.normalized_gt_entity_id for match in matches}
    named = [group for group in groups if group.members & matched_ids]
    unmatched = {
        match.submitted_entity_name for match in matches if match.normalized_gt_entity_id is None
    }

    true_positives = sum(group.root_cause for group in named)
    false_positives = len(named) - true_positives + len(unmatched)
    missed = sum(group.root_cause for group in groups) - true_positives
    return Score(
        value=0.0 if missed else true_positives / (true_positives + false_positives),
        true_positives=true_positives,
        false_positives=false_positives,
        missed_root_causes=missed,
        matches=tuple(matches),
    )
