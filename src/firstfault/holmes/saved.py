"""Saves the clusters that HolmesGPT's cases break, to measure new versions of FirstFault."""

from pathlib import Path

from firstfault import saved
from firstfault.holmes.cases import FOLDER, Case
from firstfault.holmes.cluster import Cluster
from firstfault.live.collect import Scope
from firstfault.live.kubectl import Kubectl

CLUSTERS = FOLDER / "clusters"
# What `firstfault investigate` does without any options.
SCOPE = Scope(minutes=60)


def save_case(cluster: Cluster, case: Case, root: Path = CLUSTERS) -> None:
    """Break the cluster, and save what FirstFault reads there, unless that is done already."""
    folder = root / case.name
    if folder.exists():
        return
    try:
        cluster.break_it(case)
        saved.save(Kubectl(), SCOPE, folder)
    finally:
        cluster.clean(case)
