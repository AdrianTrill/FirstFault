"""The commands for a running cluster, firstfault investigate and record, and firstfault demo."""

import asyncio
import re
import time
import webbrowser
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from stirrup.core.exceptions import ContextOverflowError

from firstfault.demo.incident import write_incident
from firstfault.demo.recording import Recording
from firstfault.demo.story import PROBLEM
from firstfault.harness import MAX_TURNS
from firstfault.live.client import ModelError, OwnModel
from firstfault.live.collect import Scope, collect, read_gaps, record_objects
from firstfault.live.investigate import Narrator, draw
from firstfault.live.investigate import investigate as investigate_incident
from firstfault.live.kubectl import ClusterError, Kubectl
from firstfault.live.page import Page, write_page
from firstfault.live.settle import wait_for_effects
from firstfault.model import Conversations
from firstfault.settings import ModelSettings

STORE = Path.home() / ".firstfault"
# Someone on call needs an answer in minutes. The benchmark allows 100 turns and more thinking.
QUICK_TURNS = 60
# With the pauses in between, this rides out about a minute of trouble.
RETRIES = 10
NO_MODEL = """FirstFault needs a model behind an OpenAI-compatible API. Set MODEL_BASE_URL, \
MODEL_API_KEY and MODEL_NAME as environment variables, or in a file called .env in this folder.
To see it work without a model, run: firstfault demo"""
TOO_SMALL = """This model can't hold enough at once. Use one with a larger context, or read less: \
--namespace for one part of the cluster, --minutes for less time."""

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
    recording = _open_store(_cluster(Kubectl(context))) / "recording.jsonl"
    typer.echo("Recording changes. Stop with Ctrl-C.")
    while True:
        kubectl = Kubectl(context)
        try:
            count = record_objects(kubectl, kubectl.objects(), recording)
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
    wait: Annotated[
        bool, typer.Option(help="Give an edit of the last two minutes time to show its effects.")
    ] = True,
    context: Context = "",
    open_page: Annotated[
        bool, typer.Option("--open", help="Show the result in your browser.")
    ] = False,
) -> None:
    """Find the root cause of a problem in a running cluster. Only reads, never changes it."""
    client = _connect_model(thorough=thorough)
    kubectl = Kubectl(context, tuple(namespace or ()))
    cluster = _cluster(kubectl)
    place = _open_store(cluster)
    folder = _new_folder(place)
    scope = Scope(minutes, kubectl.namespaces, prometheus, jaeger)
    recording = place / "recording.jsonl"
    typer.echo(f"Reading the cluster, {cluster}")
    try:
        if wait:
            record_objects(kubectl, wait_for_effects(kubectl, typer.echo), recording)
        counts = collect(kubectl, scope, folder, recording)
    except ClusterError as error:
        advice = "\nName the namespaces that you may read with --namespace." * bool(kubectl.refused)
        raise _stop(f"Could not read the cluster: {error}{advice}") from error
    _show_counts(counts)
    if kubectl.refused:
        typer.echo(f"  You may not read {', '.join(sorted(kubectl.refused))}")
    if kubectl.too_slow:
        typer.echo(f"  Too slow to be read: {', '.join(sorted(kubectl.too_slow))}")
    for why in sorted(kubectl.failed):
        typer.echo(f"  Not everything could be read. {why}")
    for what, why in read_gaps(folder).telemetry.items():
        typer.echo(f"  Without the {what}: {why}")
    typer.echo("Investigating")
    assignment = Assignment(folder, problem, cluster, open_page)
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


def _cluster(kubectl: Kubectl) -> str:
    try:
        return kubectl.cluster()
    except ClusterError as error:
        raise _stop(f"Could not read the cluster: {error}") from error


def _open_store(name: str) -> Path:
    # Only its owner may read it, because logs can hold anything.
    STORE.mkdir(mode=0o700, exist_ok=True)
    # Some names of clusters hold characters that a folder can't have.
    return STORE / re.sub(r"[^\w.-]+", "-", name)


def _stop(reason: str) -> typer.Exit:
    typer.echo(reason, err=True)
    return typer.Exit(1)


def _connect_model(*, thorough: bool = False) -> OwnModel:
    try:
        settings = ModelSettings()
    except ValidationError as error:
        raise _stop(NO_MODEL) from error
    client = OwnModel(settings, "max" if thorough else "high", RETRIES)
    typer.echo(f"Checking the model, {settings.name}")
    try:
        asyncio.run(client.check())
    except ModelError as error:
        raise _stop(str(error)) from error
    return client


def _new_folder(place: Path) -> Path:
    return place / f"{datetime.now():%Y-%m-%d-%H%M%S}"


def _show_counts(counts: Mapping[str, int]) -> None:
    typer.echo("  " + ", ".join(f"{count:,} {name}" for name, count in counts.items()))


def _solve(
    assignment: Assignment, client: Conversations, transcript: Narrator, max_turns: int
) -> None:
    folder, problem = assignment.folder, assignment.problem
    try:
        answer = asyncio.run(investigate_incident(folder, problem, client, transcript, max_turns))
    except ModelError as error:
        raise _stop(str(error)) from error
    except ContextOverflowError as error:
        raise _stop(TOO_SMALL) from error
    (folder / "report.txt").write_text(f"{answer.report}\n", "utf-8")
    minutes, seconds = divmod(round(transcript.seconds), 60)
    took = f"{minutes} min {seconds} s" if minutes else f"{seconds} s"
    typer.echo(f"\n{answer.report}\n\n{assignment.run} took {took}.")
    replay = draw(folder, transcript.path, answer.result)
    if replay is None:
        return
    path = folder / "report.html"
    write_page(Page(problem=problem, source=assignment.source, replay=replay), path)
    typer.echo(f"See how it got there: {path.as_uri()}")
    if assignment.open_page:
        webbrowser.open(path.as_uri())
