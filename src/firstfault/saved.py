"""Measures the working copy on saved clusters. Breaking and investigating them are two steps.

So the clusters can run on other computers, and the model's key never leaves this one.
"""

import asyncio
import time
from collections.abc import Mapping
from importlib.metadata import version
from pathlib import Path

from firstfault.data.load import load_incident
from firstfault.holmes.meter import Meter, run_name
from firstfault.live.cli import QUICK_TURNS, RETRIES
from firstfault.live.client import OwnModel
from firstfault.live.collect import Scope, collect, record_objects
from firstfault.live.investigate import investigate
from firstfault.live.kubectl import Kubectl
from firstfault.live.settle import wait_for_effects
from firstfault.runs import RunStore
from firstfault.transcript import Transcript

WORKING_COPY = f"firstfault-{version('firstfault')}"
PARALLEL = 3


def save(kubectl: Kubectl, scope: Scope, folder: Path) -> None:
    """Save what `firstfault investigate` reads in the current cluster, and how long that takes."""
    started, recording = time.monotonic(), folder / "recording.jsonl"
    record_objects(kubectl, wait_for_effects(kubectl, print), recording)
    collect(kubectl, scope, folder / "incident", recording)
    (folder / "seconds.txt").write_text(f"{time.monotonic() - started:.1f}", "utf-8")


async def investigate_saved(
    meter: Meter,
    results: RunStore,
    questions: Mapping[str, str],
    root: Path,
    parallel: int = PARALLEL,
) -> None:
    """Play the missing runs. If the model's server fails, start again: finished runs are kept."""
    saved = [name for name in questions if (root / name / "seconds.txt").exists()]
    for name in saved:
        load_incident(root / name / "incident", root / name / "incident" / "databases")
    slots = asyncio.Semaphore(parallel)

    async def play(name: str, repeat: int) -> None:
        async with slots:
            folder = root / name
            url = meter.start(run_name(WORKING_COPY, name, repeat))
            client = OwnModel(meter.model.model_copy(update={"base_url": url}), "high", RETRIES)
            transcript = Transcript(folder / f"transcript-{repeat}.jsonl")
            incident, question = folder / "incident", questions[name]
            found = await investigate(incident, question, client, transcript, QUICK_TURNS)
            seconds = transcript.seconds + float((folder / "seconds.txt").read_text("utf-8"))
            record = meter.record(WORKING_COPY, name, repeat, found.report, seconds)
            results.save(record)
            print(f"{name} #{repeat}: {record.turns} calls, {seconds:.0f} s", flush=True)

    await asyncio.gather(*(play(*run) for run in results.missing(WORKING_COPY, saved)))
