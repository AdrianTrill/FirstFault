"""The commands for a running cluster: firstfault record and firstfault investigate."""

import asyncio
import time
from datetime import datetime
from typing import Annotated

import typer

from firstfault.harness import MAX_TURNS
from firstfault.live.collect import Scope, collect, record_objects
from firstfault.live.investigate import Narrator
from firstfault.live.investigate import investigate as investigate_incident
from firstfault.live.kubectl import ClusterError, Kubectl
from firstfault.model import ModelClient
from firstfault.settings import REPOSITORY, ModelSettings

LIVE = REPOSITORY / "data" / "live"
# Someone on call needs an answer in minutes. The benchmark allows 100 turns and more thinking.
QUICK_TURNS = 40

Context = Annotated[
    str, typer.Option(help="The kubectl context of the cluster. The current one if left out.")
]


def record(
    every: Annotated[int, typer.Option(help="Seconds between two looks.")] = 30,
    context: Context = "",
) -> None:
    """Keep watching a cluster, so that a later investigation knows the values before an edit."""
    recording = LIVE / (context or "current") / "recording.jsonl"
    typer.echo("Recording changes. Stop with Ctrl-C.")
    while True:
        try:
            count = record_objects(Kubectl(context), recording)
        except ClusterError as error:
            typer.echo(f"{datetime.now():%H:%M:%S} {error}", err=True)
        else:
            typer.echo(f"{datetime.now():%H:%M:%S} {count} new versions")
        time.sleep(every)


def investigate(
    problem: Annotated[
        str, typer.Argument(help='What goes wrong, such as "checkout fails". Optional.')
    ] = "",
    minutes: Annotated[int, typer.Option(help="How far to look back.")] = 60,
    namespace: Annotated[
        list[str] | None, typer.Option(help="Read logs of this namespace only. Repeatable.")
    ] = None,
    prometheus: Annotated[
        str, typer.Option(help="Its address, for metrics and alerts. Optional.")
    ] = "",
    jaeger: Annotated[str, typer.Option(help="Its address, for traces. Optional.")] = "",
    thorough: Annotated[
        bool, typer.Option("--thorough", help="Take more time, as in the benchmark.")
    ] = False,
    context: Context = "",
) -> None:
    """Find the root cause of a problem in a running cluster. Only reads, never changes it."""
    folder = LIVE / (context or "current")
    incident = folder / f"{datetime.now():%Y-%m-%d-%H%M%S}"
    scope = Scope(minutes, tuple(namespace or ()), prometheus, jaeger)
    typer.echo("Reading the cluster")
    try:
        counts = collect(Kubectl(context), scope, incident, folder / "recording.jsonl")
    except ClusterError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo("  " + ", ".join(f"{count:,} {name}" for name, count in counts.items()))
    typer.echo("Investigating")
    start = time.monotonic()
    transcript = Narrator(incident / "transcript.jsonl")
    client = ModelClient(ModelSettings(), effort="max" if thorough else "high")
    turns = MAX_TURNS if thorough else QUICK_TURNS
    report = asyncio.run(investigate_incident(incident, problem, client, transcript, turns))
    (incident / "report.txt").write_text(f"{report}\n")
    minutes_taken, seconds_taken = divmod(round(time.monotonic() - start), 60)
    typer.echo(f"\n{report}\n\nTook {minutes_taken} min {seconds_taken} s.")
