"""Reads ground_truth.yaml and groups entities that count as the same prediction."""

from pathlib import Path
from typing import Any, Self

import yaml
from pydantic import BaseModel, model_validator


class Entity(BaseModel, frozen=True):
    id: str
    kind: str = ""
    namespace: str | None = None
    name: str | None = None
    filter: tuple[str, ...] = ()
    root_cause: bool = False


class ScoringGroup(BaseModel, frozen=True):
    members: frozenset[str]
    root_cause: bool


class GroundTruth(BaseModel, frozen=True):
    document: dict[str, Any]
    groups: tuple[Entity, ...]
    aliases: tuple[frozenset[str], ...] = ()

    @model_validator(mode="after")
    def _has_a_root_cause(self) -> Self:
        if not any(entity.root_cause for entity in self.groups):
            raise ValueError("ground truth names no root cause")
        return self

    def scoring_groups(self) -> list[ScoringGroup]:
        """Merge aliases, including alias lists that share a member."""
        merged = [frozenset({entity.id}) for entity in self.groups]
        for alias in self.aliases:
            linked = [group for group in merged if group & alias]
            merged = [group for group in merged if not group & alias]
            merged.append(alias.union(*linked))
        roots = {entity.id for entity in self.groups if entity.root_cause}
        return [ScoringGroup(members=group, root_cause=bool(group & roots)) for group in merged]


def load_ground_truth(path: Path) -> GroundTruth:
    """Entities sit at the top level in some files and under spec in others."""
    document = yaml.safe_load(path.read_text("utf-8"))
    spec = document.get("spec", document)
    return GroundTruth(document=document, groups=spec["groups"], aliases=spec.get("aliases") or ())
