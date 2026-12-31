"""The faults of SREGym, and which of them count.

SREGym's own standard set of 17 is locked until the code is frozen. FirstFault practises on others,
drawn at random. problems.json gives a reason for every fault that was left out.
"""

import random
import re
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from firstfault.data.split import SEED

SOURCE = "https://github.com/SREGym/SREGym"
FILE = Path(__file__).with_name("problems.json")
DESCRIPTIONS = Path(__file__).with_name("descriptions.json")
# The same fault often exists in several applications. Only one of them is drawn.
APPLICATION = re.compile(r"(_long_delay)?_(astronomy_shop|hotel_res|social_net)\w*$")


class Problems(BaseModel, frozen=True):
    # The version of SREGym, because its faults change from week to week.
    commit: str
    locked: tuple[str, ...]
    practice: tuple[str, ...]
    # In drawn order. They replace practice faults that can't be set up.
    spare: tuple[str, ...]
    left_out: dict[str, tuple[str, ...]]


def load_problems() -> Problems:
    return Problems.model_validate_json(FILE.read_text("utf-8"))


def load_descriptions() -> dict[str, str]:
    """Say in a few words what each fault of the rematch breaks. Written after the match."""
    return TypeAdapter(dict[str, str]).validate_json(DESCRIPTIONS.read_text("utf-8"))


def draw(names: Iterable[str]) -> list[str]:
    """Put the faults in random order, with one application for each."""
    kinds: dict[str, list[str]] = {}
    for name in sorted(names):
        kinds.setdefault(APPLICATION.sub("", name), []).append(name)
    dice = random.Random(SEED)
    return [dice.choice(kinds[kind]) for kind in dice.sample(sorted(kinds), len(kinds))]
