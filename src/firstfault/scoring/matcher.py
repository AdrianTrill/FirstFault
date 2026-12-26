"""Maps the entities an agent named onto the ground truth, using the official grading prompt.

The model only matches names. It never sees which agent wrote the answer and never scores it.
"""

import json
from pathlib import Path

from pydantic import BaseModel, ValidationError
from stirrup.core.models import LLMClient, TextBlock, UserMessage

from firstfault.scoring.ground_truth import GroundTruth

PROMPT = Path(__file__).with_name("grading_prompt.txt").read_text()
ATTEMPTS = 3


class MatcherError(RuntimeError):
    """The matcher gave no usable reply, so the answer stays unscored instead of getting 0."""


class ContributingFactor(BaseModel, extra="allow"):
    name: str


class Answer(BaseModel, extra="allow"):
    """An agent's answer. Only the names are scored, so other fields may have any shape."""

    contributing_factors: list[ContributingFactor]


class Match(BaseModel, frozen=True):
    submitted_entity_name: str
    normalized_gt_entity_id: str | None
    reasoning: str = ""


class MatcherReply(BaseModel):
    contributing_factor_entities: list[Match]


async def match_entities(answer: Answer, truth: GroundTruth, matcher: LLMClient) -> list[Match]:
    prompt = _build_prompt(answer, truth)
    names = [factor.name for factor in answer.contributing_factors]
    known_ids = {None, *(member for group in truth.scoring_groups() for member in group.members)}
    for _ in range(ATTEMPTS):
        message = await matcher.generate([UserMessage(content=prompt)], tools={})
        text = "".join(block.text for block in message.blocks if isinstance(block, TextBlock))
        matches = _parse_reply(text)
        if [match.submitted_entity_name for match in matches] == names and known_ids.issuperset(
            match.normalized_gt_entity_id for match in matches
        ):
            return matches
    raise MatcherError(f"No usable reply after {ATTEMPTS} attempts")


def _build_prompt(answer: Answer, truth: GroundTruth) -> str:
    start, rest = PROMPT.split("{ground_truth}")
    middle, end = rest.split("{generated_response}")
    truth_json = json.dumps(truth.document, indent=2, default=str)
    return f"{start}{truth_json}{middle}{answer.model_dump_json(indent=2)}{end}"


def _parse_reply(text: str) -> list[Match]:
    """Read the JSON object, ignoring any code fence around it."""
    try:
        reply = MatcherReply.model_validate_json(text[text.find("{") : text.rfind("}") + 1])
    except ValidationError:
        return []
    return reply.contributing_factor_entities
