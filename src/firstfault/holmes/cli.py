"""The commands of the match against HolmesGPT: firstfault holmes download, play, score, report."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer

from firstfault.data.download import is_frozen
from firstfault.holmes.cases import FOLDER, download_cases, load_case, load_selection
from firstfault.holmes.cluster import Cluster, OverloadError, SetupError
from firstfault.holmes.judge import JudgedStore, judge_runs
from firstfault.holmes.match import Match
from firstfault.holmes.meter import Meter
from firstfault.holmes.results import FIRSTFAULT, SUCCESSOR, site_match, to_markdown
from firstfault.holmes.saved import CLUSTERS, save_case
from firstfault.holmes.tools import FirstFault, HolmesGPT, install
from firstfault.model import ModelClient
from firstfault.report.export import SITE_DATA
from firstfault.runs import REPEATS
from firstfault.saved import PARALLEL, investigate_saved
from firstfault.settings import REPOSITORY, ModelSettings

app = typer.Typer(
    no_args_is_help=True, help="A match against HolmesGPT, on HolmesGPT's own test cases."
)
RESULTS = REPOSITORY / "results" / "holmesgpt"
TRIAL = FOLDER / "trial"
PLAYER = FirstFault(FIRSTFAULT, "v0.1.0")
# It was made after seeing answers to these cases, so its result is no fair comparison.
IMPROVED = FirstFault(SUCCESSOR, "v0.2.0rc1")

Results = Annotated[Path, typer.Option(help="Where the runs are kept.")]


@app.command()
def download(
    cases_only: Annotated[bool, typer.Option("--cases-only", help="Without the tools.")] = False,
) -> None:
    """Get HolmesGPT's test cases, and the tools in the versions that are compared."""
    download_cases()
    for tool in () if cases_only else (PLAYER, HolmesGPT(0), IMPROVED):
        install(tool)


@app.command()
def play(
    trial: Annotated[
        bool, typer.Option("--trial", help="The three cases that don't count.")
    ] = False,
    only: Annotated[list[str] | None, typer.Option(help="Just this case. Repeatable.")] = None,
) -> None:
    """Break the current cluster in 47 ways, and let the tools find the cause three times each."""
    if not trial and not is_frozen(REPOSITORY):
        raise typer.BadParameter("Only frozen code may play the cases that count")
    selection, settings, cluster = load_selection(), ModelSettings(), _open_cluster()
    results = JudgedStore(TRIAL, repeats=1) if trial else JudgedStore(RESULTS)
    with Meter(settings) as meter:
        rounds = ((PLAYER, HolmesGPT(settings.context_window)), (IMPROVED,))
        match = Match(cluster, meter, rounds, results, FOLDER / "records")
        for name in only or (selection.trial if trial else selection.chosen):
            match.play(load_case(name))


@app.command()
def save(
    part: Annotated[int, typer.Option(help="Which part of the cases, from 0 on.")] = 0,
    parts: Annotated[int, typer.Option(help="In how many parts they are split.")] = 1,
) -> None:
    """Break the current cluster in 47 ways, and save what FirstFault reads there."""
    cluster = _open_cluster()
    for name in load_selection().chosen[part::parts]:
        save_case(cluster, load_case(name))


@app.command()
def investigate(
    results: Results = RESULTS,
    repeats: Annotated[int, typer.Option(help="Runs per case.")] = REPEATS,
    parallel: Annotated[
        int, typer.Option(help="Runs at once. Use 1 for a model on your own computer.")
    ] = PARALLEL,
) -> None:
    """Let the working copy investigate the saved clusters. Its makers know these cases."""
    questions = {name: load_case(name).question for name in load_selection().chosen}
    store = JudgedStore(results, repeats)
    with Meter(ModelSettings()) as meter:
        asyncio.run(investigate_saved(meter, store, questions, CLUSTERS, parallel))


@app.command()
def score(results: Results = RESULTS) -> None:
    """Judge the answers that have no verdict yet."""
    judge = ModelClient(ModelSettings(), effort="high")
    asyncio.run(judge_runs(JudgedStore(results), judge))


@app.command()
def report(results: Results = RESULTS) -> None:
    """Show how often each tool passed, and save it next to the runs and for the website."""
    runs, selection = JudgedStore(results).load(), load_selection()
    text = to_markdown(runs, selection)
    (results / "summary.md").write_text(text, "utf-8")
    typer.echo(text)
    if results == RESULTS:
        questions = {name: load_case(name).question for name in selection.chosen}
        numbers = site_match(runs, selection, questions).model_dump_json(indent=1)
        (SITE_DATA / "holmesgpt.json").write_text(numbers + "\n", "utf-8")


def _open_cluster() -> Cluster:
    try:
        return Cluster()
    except (SetupError, OverloadError) as error:
        typer.echo(error, err=True)
        raise typer.Exit(1) from error
