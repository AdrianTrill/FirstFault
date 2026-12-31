"""The firstfault command line."""

import asyncio
import sys
from io import TextIOWrapper
from typing import Annotated

import typer

from firstfault.agent.investigation import Design, investigator
from firstfault.baseline.agent import investigate as investigate_baseline
from firstfault.baseline.with_rule import investigate_with_rule
from firstfault.commands import play
from firstfault.data.download import DataFolder, LockedIncidentError, download_incidents
from firstfault.data.split import load_split
from firstfault.harness import Harness, Investigate
from firstfault.holmes.cli import app as holmes
from firstfault.live import cli as live
from firstfault.model import ModelClient
from firstfault.rcaeval.cli import app as rcaeval
from firstfault.report.answers import find_flaws
from firstfault.report.corrected import flaws_section
from firstfault.report.doubts import only_confirmed
from firstfault.report.edits import incidents_with_rule
from firstfault.report.export import write_site_data
from firstfault.report.summary import standings, standings_table, to_markdown
from firstfault.runs import RESULTS, TRANSCRIPTS, RunRecord
from firstfault.scoring.batch import matcher_agreement, score_runs
from firstfault.settings import ModelSettings
from firstfault.sregym.cli import app as sregym

Only = Annotated[list[str] | None, typer.Option(help="Run just this incident. Repeatable.")]
Parallel = Annotated[int, typer.Option(help="How many runs to play at once.")]
Final = Annotated[
    bool, typer.Option("--final", help="Use the 28 locked incidents. Refused until the freeze.")
]

PLAYED_AGAIN = """## The 28 incidents of the final test, played again

FirstFault 2 was built after the answers to these incidents were known, so this is not a fair test.
The other agents' runs are from the final test."""

app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(rcaeval, name="rcaeval")
app.add_typer(holmes, name="holmes")
app.add_typer(sregym, name="sregym")
app.command()(live.demo)
app.command()(live.investigate)
app.command()(live.record)


@app.callback()
def main() -> None:
    """Find the root cause of Kubernetes incidents, and measure it on ITBench-AA."""
    # Logs can contain anything, but a terminal on Windows may not be able to show it.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper):
            stream.reconfigure(errors="replace")


@app.command()
def download(
    locked: Annotated[
        bool,
        typer.Option("--locked", help="Get the 28 locked incidents. Refused until the freeze."),
    ] = False,
) -> None:
    """Download the 12 development incidents (about 9 GB)."""
    split = load_split()
    try:
        download_incidents(split.locked if locked else split.development, DataFolder())
    except LockedIncidentError as error:
        raise typer.BadParameter(str(error), param_hint="--locked") from error


@app.command()
def baseline(
    only: Only = None,
    parallel: Parallel = 3,
    with_rule: Annotated[
        bool, typer.Option("--with-rule", help="Also give it FirstFault's rule about edits.")
    ] = False,
    final: Final = False,
) -> None:
    """Play the benchmark's standard agent, three times per incident."""
    if with_rule:
        _play("baseline-with-rule", investigate_with_rule, only, parallel, final)
    else:
        _play("baseline", investigate_baseline, only, parallel, final)


@app.command()
def run(
    only: Only = None,
    parallel: Parallel = 4,
    design: Annotated[
        Design, typer.Option(help="A simpler version, to measure what each part adds.")
    ] = Design.CHECKLIST,
    final: Final = False,
) -> None:
    """Play FirstFault, three times per incident."""
    _play(design.value, investigator(design), only, parallel, final)


@app.command()
def score(final: Final = False) -> None:
    """Score the runs that have no score yet."""
    matcher = ModelClient(ModelSettings(), effort="high")
    asyncio.run(score_runs(RESULTS["final" if final else "development"], DataFolder(), matcher))


@app.command()
def check_answers() -> None:
    """Check the benchmark's expected answers against its own recordings."""
    split = load_split()
    downloaded = [name for name in split.development + split.locked if _has(name)]
    flaws = find_flaws(sorted(downloaded, key=lambda name: int(name.split("-")[1])), DataFolder())
    for name, flaw in flaws.items():
        typer.echo(f"{name}: {flaw.kind}. {flaw.explanation}.")
    typer.echo(f"{len(flaws)} of {len(downloaded)} answers don't fit the recorded data.")


def _has(incident: str) -> bool:
    return DataFolder().incident(incident).snapshot.exists()


@app.command()
def report(
    final: Final = False,
    site: Annotated[
        str | None,
        typer.Option(help="Also write the website's data, replaying a run such as Scenario-21-1."),
    ] = None,
) -> None:
    """Show the scores, cost and time of every agent, and save them next to the runs."""
    split = load_split()
    results = RESULTS["final" if final else "development"]
    runs = results.load()
    incidents = split.locked if final else split.development
    played = [run for run in runs if run.incident in incidents]
    text = _tables(played)
    if final:
        text += f"\n{flaws_section(played, find_flaws(incidents, DataFolder()))}\n"
    if played_again := [run for run in runs if run.incident not in incidents]:
        text += f"\n{PLAYED_AGAIN}\n\n{_tables([*RESULTS['final'].load(), *played_again])}"
    (results.root / "summary.md").write_text(text, "utf-8")
    typer.echo(text)
    if site:
        write_site_data(site)


def _tables(runs: list[RunRecord]) -> str:
    agreed, names = matcher_agreement(runs, DataFolder())
    with_rule = incidents_with_rule({run.incident for run in runs}, DataFolder())
    return (
        f"{to_markdown(runs, with_rule)}\n"
        f"Matcher check: {agreed} of {names} names agree with the ground truth's patterns. "
        "With all others counted as wrong:\n\n"
        f"{standings_table(standings(only_confirmed(runs, DataFolder()), with_rule))}\n"
    )


def _play(
    agent: str, investigate: Investigate, only: list[str] | None, parallel: int, final: bool
) -> None:
    split = load_split()
    results = RESULTS["final" if final else "development"]
    settings = ModelSettings()
    harness = Harness(
        data=DataFolder(),
        results=results,
        transcripts=TRANSCRIPTS / results.root.name,
        make_client=lambda: ModelClient(settings, effort="max"),
        parallel=parallel,
    )
    incidents = only or (split.locked if final else split.development)
    play(harness, agent, investigate, incidents, final=final)
