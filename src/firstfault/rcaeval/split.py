"""The RCAEval incidents: 12 for development and 108 locked for the test.

RCAEval numbers its cases in a fixed order that says nothing about them, such as re2-ob-0042. So
they can be drawn before opening any data. Running this module rewrites split.json from the seed.
"""

import random
from pathlib import Path

from firstfault.data.split import SEED, Split

DATASET = "https://zenodo.org/records/14590730"
REVISION = "v1"
# The four sets that have metrics, logs and traces, with their number of cases.
SIZES = {"re2-ob": 90, "re2-tt": 90, "re3-ob": 30, "re3-tt": 30}
DEVELOPMENT_EACH = 3
LOCKED_EACH = 27
SPLIT_FILE = Path(__file__).with_name("split.json")


def make_split() -> Split:
    """Draw equally from every set, so the two large ones don't drown the others."""
    draw = random.Random(SEED)
    development: list[str] = []
    locked: list[str] = []
    for name, size in SIZES.items():
        numbers = draw.sample(range(1, size + 1), DEVELOPMENT_EACH + LOCKED_EACH)
        cases = [f"{name}-{number:04d}" for number in numbers]
        development += sorted(cases[:DEVELOPMENT_EACH])
        locked += sorted(cases[DEVELOPMENT_EACH:])
    return Split(
        dataset=DATASET,
        revision=REVISION,
        seed=SEED,
        development=tuple(development),
        locked=tuple(locked),
    )


def load_split() -> Split:
    return Split.model_validate_json(SPLIT_FILE.read_text("utf-8"))


if __name__ == "__main__":
    SPLIT_FILE.write_text(make_split().model_dump_json(indent=2) + "\n", "utf-8")
