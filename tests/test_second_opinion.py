import pytest

from firstfault.scoring.ground_truth import Entity, GroundTruth
from firstfault.scoring.matcher import Match
from firstfault.scoring.second_opinion import agrees

TRUTH = GroundTruth(
    document={},
    groups=(
        Entity(id="cache-pod-1", kind="Pod", namespace="shop", filter=("cache-.*",)),
        Entity(id="cache-service-1", kind="Service", namespace="shop", filter=(r"cache\b",)),
        Entity(id="web-service-1", kind="Service", namespace="shop", filter=(r"web\b",)),
        Entity(id="slow-web", kind="NetworkChaos", namespace="chaos-mesh", filter=("slow-web",)),
        Entity(id="api-deployment", kind="Deployment", namespace="shop", filter=("api.*",)),
        Entity(id="api-pod-1", kind="Pod", namespace="shop", filter=("api.*",)),
        Entity(id="old-web", kind="StatefulSet", namespace="shop", filter=("*-legacy",)),
        Entity(id="budget-1", kind="Namespace", namespace="shop", name="shop", root_cause=True),
    ),
    aliases=(frozenset({"cache-pod-1", "cache-service-1"}),),
)


@pytest.mark.parametrize(
    ("name", "matched", "expected"),
    [
        ("shop/Service/web", "web-service-1", True),
        ("shop/Service/web", None, False),
        ("shop/Service/web", "cache-service-1", False),
        # A deployment stands for its pods, and any alias of the right group will do.
        ("shop/Deployment/cache", "cache-pod-1", True),
        ("shop/Deployment/cache", "cache-service-1", True),
        ("shop/Pod/cache-6b8f7d9c4d-k2v9p", "cache-pod-1", True),
        ("shop/Namespace/shop", "budget-1", True),
        ("shop/StatefulSet/web-legacy", "old-web", True),
        ("cluster/Namespace/shop", "budget-1", True),
        # The deployment is listed itself here, so its pod is the wrong match.
        ("shop/Deployment/api", "api-deployment", True),
        ("shop/Deployment/api", "api-pod-1", False),
        ("chaos-mesh/Schedule/slow-web", "slow-web", True),
        ("shop/Schedule/slow-web", None, True),
        # web\\b also matches the start of web-admin, which is a different service.
        ("shop/Service/web-admin", None, True),
        ("other/Service/web", None, True),
        ("not a valid name", None, True),
    ],
)
def test_second_opinion(name: str, matched: str | None, expected: bool) -> None:
    match = Match(submitted_entity_name=name, normalized_gt_entity_id=matched)

    assert agrees(match, TRUTH) is expected
