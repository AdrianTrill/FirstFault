"""Measures the working copy on saved clusters. Breaking and investigating them are two steps.

So the clusters can run on GitHub's computers, and the model's key never leaves this one.
"""

import asyncio
import time
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from firstfault.data.load import load_incident
from firstfault.holmes.cases import FOLDER, Case
from firstfault.holmes.cluster import Cluster
from firstfault.holmes.meter import Meter, run_name
from firstfault.live.cli import QUICK_TURNS, RETRIES
from firstfault.live.client import OwnModel
from firstfault.live.collect import Scope, collect
from firstfault.live.investigate import investigate
from firstfault.live.kubectl import Kubectl
from firstfault.runs import RunStore
from firstfault.transcript import Transcript

CLUSTERS = FOLDER / "clusters"
WORKING_COPY = f"firstfault-{version('firstfault')}"
# What `firstfault investigate` does without any options.
SCOPE = Scope(minutes=60)
PARALLEL = 3


def save_cluster(cluster: Cluster, case: Case, root: Path = CLUSTERS) -> None:
    """Break the cluster, and save what FirstFault reads there, unless that is done already."""
    folder = root / case.name
    if folder.exists():
        return
    try:
        cluster.break_it(case)
        started = time.monotonic()
        collect(Kubectl(), SCOPE, folder / "incident", folder / "recording.jsonl")
        (folder / "seconds.txt").write_text(f"{time.monotonic() - started:.1f}", "utf-8")
    finally:
        cluster.clean(case)


async def investigate_saved(
    meter: Meter, results: RunStore, cases: Sequence[Case], root: Path = CLUSTERS
) -> None:
    """Play the missing runs. If the model's server fails, start again: finished runs are kept."""
    saved = {case.name: case for case in cases if (root / case.name / "seconds.txt").exists()}
    for name in saved:
        load_incident(root / name / "incident", root / name / "incident" / "databases")
    slots = asyncio.Semaphore(PARALLEL)

    async def play(case: Case, repeat: int) -> None:
        async with slots:
            folder = root / case.name
            url = meter.start(run_name(WORKING_COPY, case.name, repeat))
            client = OwnModel(meter.model.model_copy(update={"base_url": url}), "high", RETRIES)
            transcript = Transcript(folder / f"transcript-{repeat}.jsonl")
            incident = folder / "incident"
            found = await investigate(incident, case.question, client, transcript, QUICK_TURNS)
            seconds = transcript.seconds + float((folder / "seconds.txt").read_text("utf-8"))
            record = meter.record(WORKING_COPY, case.name, repeat, found.report, seconds)
            results.save(record)
            print(f"{case.name} #{repeat}: {record.turns} calls, {seconds:.0f} s", flush=True)

    missing = results.missing(WORKING_COPY, [*saved])
    await asyncio.gather(*(play(saved[name], repeat) for name, repeat in missing))
