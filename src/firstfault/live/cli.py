"""The commands for a running cluster, firstfault investigate and record, and firstfault demo."""

import asyncio
import time
import webbrowser
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from firstfault.demo.incident import write_incident
from firstfault.demo.recording import Recording
from firstfault.demo.story import PROBLEM
from firstfault.harness import MAX_TURNS
from firstfault.live.collect import Scope, collect, record_objects
from firstfault.live.investigate import Narrator
from firstfault.live.investigate import investigate as investigate_incident
from firstfault.live.kubectl import ClusterError, Kubectl
from firstfault.live.page import Page, write_page
from firstfault.model import Conversations, ModelClient
from firstfault.settings import ModelSettings

STORE = Path.home() / ".firstfault"
# Someone on call needs an answer in minutes. The benchmark allows 100 turns and more thinking.
QUICK_TURNS = 40
NO_MODEL = """FirstFault needs a model behind an OpenAI-compatible API. Set MODEL_BASE_URL, \
MODEL_API_KEY and MODEL_NAME as environment variables, or in a file called .env in this folder.
To see it work without a model, run: firstfault demo"""

Context = Annotated[
    str, typer.Option(help="The kubectl context of the cluster. The current one if left out.")
]


@dataclass(frozen=True)
class Assignment:
    folder: Path
    problem: str
    source: str
    open_page: bool
    # What to call the run when saying how long it took.
    run: str = "It"


def record(
    every: Annotated[int, typer.Option(help="Seconds between two looks.")] = 30,
    context: Context = "",
) -> None:
    """Keep watching a cluster, so that a later investigation knows the values before an edit."""
    recording = _open_store(context or "current") / "recording.jsonl"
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
    open_page: Annotated[
        bool, typer.Option("--open", help="Show the result in your browser.")
    ] = False,
) -> None:
    """Find the root cause of a problem in a running cluster. Only reads, never changes it."""
    client = _connect_model(thorough=thorough)
    place = _open_store(context or "current")
    folder = _new_folder(place)
    scope = Scope(minutes, tuple(namespace or ()), prometheus, jaeger)
    typer.echo("Reading the cluster")
    try:
        counts = collect(Kubectl(context), scope, folder, place / "recording.jsonl")
    except ClusterError as error:
        typer.echo(f"Could not read the cluster: {error}", err=True)
        raise typer.Exit(1) from error
    _show_counts(counts)
    typer.echo("Investigating")
    assignment = Assignment(folder, problem, context or "current cluster", open_page)
    transcript = Narrator(folder / "transcript.jsonl")
    _solve(assignment, client, transcript, MAX_TURNS if thorough else QUICK_TURNS)


def demo(
    live: Annotated[
        bool, typer.Option("--live", help="Let your own model investigate instead.")
    ] = False,
    open_page: Annotated[
        bool, typer.Option("--open/--no-open", help="Show the result in your browser.")
    ] = True,
) -> None:
    """Watch FirstFault solve a small made-up outage. Needs no cluster and no model."""
    recording = Recording()
    client: Conversations = _connect_model() if live else recording
    folder = _new_folder(_open_store("demo"))
    typer.echo(f"Making up an outage. The shop's owner says: {PROBLEM}")
    _show_counts(write_incident(folder))
    how = "" if live else ", with the recorded answers of a real model"
    typer.echo(f"Investigating{how}")
    clock = time.monotonic if live else recording.clock
    transcript = Narrator(folder / "transcript.jsonl", clock)
    run = "It" if live else "The recorded run"
    assignment = Assignment(folder, PROBLEM, "made-up demo shop", open_page, run)
    _solve(assignment, client, transcript, QUICK_TURNS)


def _open_store(name: str) -> Path:
    # Only its owner may read it, because logs can hold anything.
    STORE.mkdir(mode=0o700, exist_ok=True)
    return STORE / name


def _connect_model(*, thorough: bool = False) -> ModelClient:
    try:
        settings = ModelSettings()
    except ValidationError as error:
        typer.echo(NO_MODEL, err=True)
        raise typer.Exit(1) from error
    return ModelClient(settings, effort="max" if thorough else "high")


def _new_folder(place: Path) -> Path:
    return place / f"{datetime.now():%Y-%m-%d-%H%M%S}"


def _show_counts(counts: Mapping[str, int]) -> None:
    typer.echo("  " + ", ".join(f"{count:,} {name}" for name, count in counts.items()))


def _solve(
    assignment: Assignment, client: Conversations, transcript: Narrator, max_turns: int
) -> None:
    folder, problem = assignment.folder, assignment.problem
    answer = asyncio.run(investigate_incident(folder, problem, client, transcript, max_turns))
    (folder / "report.txt").write_text(f"{answer.report}\n")
    minutes, seconds = divmod(round(transcript.seconds), 60)
    took = f"{minutes} min {seconds} s" if minutes else f"{seconds} s"
    typer.echo(f"\n{answer.report}\n\n{assignment.run} took {took}.")
    if answer.replay is None:
        return
    path = folder / "report.html"
    write_page(Page(problem=problem, source=assignment.source, replay=answer.replay), path)
    typer.echo(f"See how it got there: {path.as_uri()}")
    if assignment.open_page:
        webbrowser.open(path.as_uri())
