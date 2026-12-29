"""Confidence intervals from a bootstrap over incidents."""

from collections.abc import Mapping
from statistics import mean
from typing import Any

from pydantic import BaseModel

RESAMPLES = 10_000
SEED = 42


class Interval(BaseModel, frozen=True):
    mean: float
    low: float
    high: float

    def __str__(self) -> str:
        return f"{self.mean:.1%} ({self.low:.1%} to {self.high:.1%})"

    def in_points(self) -> str:
        """Show a difference between two scores, with its sign."""
        # Adding 0 turns -0.0 into 0.0.
        mean, low, high = (round(100 * value, 1) + 0 for value in (self.mean, self.low, self.high))
        return f"{mean:+} ({low:+} to {high:+})"


def confidence_interval(values: Mapping[str, float]) -> Interval:
    """Give the 95% interval of the mean. Incidents are resampled, because runs of one repeat it."""
    sample = list(values.values())
    if len(set(sample)) == 1:
        return Interval(mean=sample[0], low=sample[0], high=sample[0])
    # Loading SciPy takes a second, and most commands don't need it.
    from scipy.stats import bootstrap

    result: Any = bootstrap(
        (sample,),
        lambda resample: float(mean(resample)),
        confidence_level=0.95,
        n_resamples=RESAMPLES,
        method="percentile",
        vectorized=False,
        rng=SEED,
    )
    low, high = result.confidence_interval
    return Interval(mean=mean(sample), low=float(low), high=float(high))


def paired_difference(ours: Mapping[str, float], theirs: Mapping[str, float]) -> Interval:
    """Compare two agents incident by incident, so hard incidents weigh on both equally."""
    if ours.keys() != theirs.keys():
        raise ValueError("both agents need scores on the same incidents")
    return confidence_interval({name: ours[name] - theirs[name] for name in ours})
