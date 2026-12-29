"""Checks the matcher against the ground truth's own name patterns.

The official matcher is GPT-5.5. Ours is the free DeepSeek model, so its work is double-checked.
"""

import re
from fnmatch import fnmatch

from firstfault.scoring.ground_truth import Entity, GroundTruth
from firstfault.scoring.matcher import Match

POD_SUFFIX = "-5d4f8c7b9f-x2x4z"
# The grading prompt treats these two kinds as the same workload.
WORKLOADS = {"Deployment", "Pod"}


def agrees(match: Match, truth: GroundTruth) -> bool:
    """True if the patterns lead to the same scoring group as the matcher, or both find none."""
    fitting = [entity for entity in truth.groups if fits(match.submitted_entity_name, entity)]
    # A deployment can stand for its pods, but not if the ground truth lists the deployment itself.
    exact = [e for e in fitting if f"/{e.kind}/" in match.submitted_entity_name]
    by_pattern = {entity.id for entity in exact or fitting}
    if match.normalized_gt_entity_id is None:
        return not by_pattern
    return any(
        match.normalized_gt_entity_id in group.members and group.members & by_pattern
        for group in truth.scoring_groups()
    )


def fits(submitted: str, entity: Entity) -> bool:
    """Compare a name such as shop/Deployment/web with the patterns of an expected entity."""
    namespace, _, rest = submitted.partition("/")
    kind, _, name = rest.partition("/")
    # The grading prompt also lets a chaos schedule stand for the experiment it spawned.
    is_schedule = (namespace, kind) == ("chaos-mesh", "Schedule")
    if kind != entity.kind and not is_schedule and not {kind, entity.kind} <= WORKLOADS:
        return False
    if entity.kind != "Namespace" and entity.namespace not in (None, namespace):
        return False
    names = {name, name + POD_SUFFIX, re.sub(r"-[a-z0-9]{6,10}-[a-z0-9]{5}$", "", name)}
    return entity.name in names or any(
        _matches(pattern, candidate) for pattern in entity.filter for candidate in names
    )


def _matches(pattern: str, name: str) -> bool:
    """Some filters are written like *-web, which is not a valid regular expression."""
    try:
        return re.fullmatch(pattern, name) is not None
    except re.error:
        return fnmatch(name, pattern)
