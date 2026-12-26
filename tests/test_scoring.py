"""One test per scoring rule of the ITBench-AA rules page, on a made-up incident."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from stirrup.core.models import AssistantMessage, ChatMessage, TextBlock, Tool

from firstfault.scoring.ground_truth import GroundTruth, load_ground_truth
from firstfault.scoring.matcher import Match, MatcherError
from firstfault.scoring.score import score_answer, score_matches

pytestmark = pytest.mark.anyio

# Two root causes: the config map, and the cache through its alias. The web shop is a symptom.
TRUTH = """
groups:
  - {id: config-1, kind: ConfigMap, namespace: shop, filter: [payment-config], root_cause: true}
  - {id: cache-deployment-1, kind: Deployment, namespace: shop, filter: [cache], root_cause: true}
  - {id: cache-pod-1, kind: Pod, namespace: shop, filter: [cache-.*]}
  - {id: web-service-1, kind: Service, namespace: shop, filter: [web]}
  - {id: web-pod-1, kind: Pod, namespace: shop, filter: [web-.*]}
aliases:
  - [cache-deployment-1, cache-pod-1]
  - [web-service-1, web-pod-1]
"""
UNMATCHED = None


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def truth(tmp_path: Path) -> GroundTruth:
    return load(TRUTH, tmp_path)


def load(text: str, folder: Path) -> GroundTruth:
    path = folder / "ground_truth.yaml"
    path.write_text(text)
    return load_ground_truth(path)


def matches(*ids: str | None) -> list[Match]:
    return [
        Match(submitted_entity_name=f"shop/Pod/{id or 'stranger'}", normalized_gt_entity_id=id)
        for id in ids
    ]


@pytest.mark.parametrize(
    ("ids", "expected"),
    [
        pytest.param(["config-1", "cache-deployment-1"], 1, id="only the root causes"),
        pytest.param(["config-1"], 0, id="a missed root cause scores 0"),
        pytest.param(["config-1", "cache-pod-1"], 1, id="an alias of a root cause counts as it"),
        pytest.param(
            ["config-1", "cache-pod-1", UNMATCHED], 2 / 3, id="an unmatched entity is wrong"
        ),
        pytest.param(["config-1", "cache-pod-1", "web-pod-1"], 2 / 3, id="a symptom is wrong"),
        pytest.param(
            ["config-1", "cache-pod-1", "cache-deployment-1", "web-pod-1"],
            2 / 3,
            id="aliases of one root cause count once",
        ),
        pytest.param(
            ["config-1", "cache-pod-1", "web-pod-1", "web-service-1"],
            2 / 3,
            id="aliases of one symptom count once",
        ),
        pytest.param(
            ["config-1", "cache-pod-1", UNMATCHED, UNMATCHED],
            2 / 3,
            id="a repeated name counts once",
        ),
    ],
)
def test_scoring_rule(ids: list[str | None], expected: float, truth: GroundTruth) -> None:
    assert score_matches(matches(*ids), truth).value == pytest.approx(expected)


def test_different_unmatched_names_each_count(truth: GroundTruth) -> None:
    strangers = [
        Match(submitted_entity_name=name, normalized_gt_entity_id=None) for name in ("a", "b")
    ]

    score = score_matches([*matches("config-1", "cache-pod-1"), *strangers], truth)

    assert (score.value, score.false_positives) == (0.5, 2)


def test_alias_lists_that_share_a_member_become_one_group(tmp_path: Path) -> None:
    truth = load(
        "groups: [{id: a, root_cause: true}, {id: b}, {id: c}]\naliases: [[a, b], [b, c]]", tmp_path
    )

    assert score_matches(matches("c"), truth).value == 1


def test_entities_can_be_nested_under_spec(tmp_path: Path) -> None:
    truth = load("spec: {groups: [{id: a, root_cause: true}, {id: b}]}", tmp_path)

    assert score_matches(matches("a"), truth).value == 1


def test_ground_truth_without_a_root_cause_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="no root cause"):
        load("groups: [{id: a}]", tmp_path)


class FakeMatcher:
    """Replays prepared replies and records the prompts it was given."""

    model_slug = "fake"
    context_window_tokens = 1

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    async def generate(
        self, messages: list[ChatMessage], tools: dict[str, Tool[Any, Any]]
    ) -> AssistantMessage:
        self.prompts.append(str(messages[0].content))
        return AssistantMessage(blocks=[TextBlock(text=self.replies.pop(0))])


CONFIG = "shop/ConfigMap/payment-config"
CACHE = "shop/Deployment/cache"
ANSWER = json.dumps(
    {"contributing_factors": [{"name": CONFIG, "evidence": ["a list"]}, {"name": CACHE}]}
)


def reply(*pairs: tuple[str, str | None]) -> str:
    entities = [{"submitted_entity_name": n, "normalized_gt_entity_id": i} for n, i in pairs]
    return json.dumps({"contributing_factor_entities": entities})


GOOD_REPLY = reply((CONFIG, "config-1"), (CACHE, "cache-pod-1"))


@pytest.mark.parametrize(
    "text",
    [None, "", "The root cause is the cache.", '{"contributing_factors": []}', '{"other": 1}'],
)
async def test_no_usable_answer_scores_0_without_asking_the_matcher(
    text: str | None, truth: GroundTruth
) -> None:
    matcher = FakeMatcher()

    assert (await score_answer(text, truth, matcher)).value == 0
    assert matcher.prompts == []


async def test_matcher_sees_the_official_prompt_with_both_documents(truth: GroundTruth) -> None:
    matcher = FakeMatcher(f"```json\n{GOOD_REPLY}\n```")

    assert (await score_answer(ANSWER, truth, matcher)).value == 1
    [prompt] = matcher.prompts
    assert prompt.startswith("You are an expert AI evaluator")
    assert '"id": "web-service-1"' in prompt
    assert f'"name": "{CONFIG}"' in prompt
    assert "{ground_truth}" not in prompt
    assert "{generated_response}" not in prompt


@pytest.mark.parametrize(
    "bad_reply",
    [
        pytest.param("Sorry, I can't do that.", id="not JSON"),
        pytest.param(reply((CONFIG, "config-1")), id="an entity is missing"),
        pytest.param(reply((CACHE, "config-1"), (CONFIG, "cache-pod-1")), id="order changed"),
        pytest.param(reply((CONFIG, "config-1"), (CACHE, "made-up-1")), id="unknown id"),
    ],
)
async def test_bad_matcher_replies_are_retried_and_never_scored(
    bad_reply: str, truth: GroundTruth
) -> None:
    assert (await score_answer(ANSWER, truth, FakeMatcher(bad_reply, GOOD_REPLY))).value == 1
    with pytest.raises(MatcherError):
        await score_answer(ANSWER, truth, FakeMatcher(bad_reply, bad_reply, bad_reply))
