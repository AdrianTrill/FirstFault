"""The commands of the rematch with HolmesGPT: firstfault sregym save, meter, score, report."""

import time
from pathlib import Path
from typing import Annotated

import typer

from firstfault.holmes.meter import Meter
from firstfault.live.collect import Scope
from firstfault.live.kubectl import Kubectl
from firstfault.saved import save as save_cluster
from firstfault.settings import REPOSITORY, ModelSettings
from firstfault.sregym.results import (
    GradedStore,
    grade_runs,
    import_runs,
    read_calls,
    to_markdown,
)

app = typer.Typer(no_args_is_help=True, help="A rematch with HolmesGPT, on the faults of SREGym.")
FOLDER = REPOSITORY / "data" / "sregym"
CALLS = FOLDER / "calls.jsonl"
RESULTS = REPOSITORY / "results" / "sregym"

Results = Annotated[Path, typer.Option(help="Where the runs are kept.")]


@app.command()
def meter(
    host: Annotated[str, typer.Option(help="Which address the tools call.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="And which port.")] = 8011,
) -> None:
    """Pass the tools' calls on to the model, with the same settings for all. Keeps the key here."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    with Meter(ModelSettings(), port, CALLS, host):
        typer.echo(f"Counting the calls at http://{host}:{port}. Stop with Ctrl-C.")
        while True:
            time.sleep(60)


@app.command()
def save(
    folder: Annotated[Path, typer.Argument(help="Where to put it. Must not exist yet.")],
    namespace: Annotated[list[str], typer.Option(help="Read logs of this namespace.")],
    prometheus: Annotated[str, typer.Option(help="Its address.")] = "",
    jaeger: Annotated[str, typer.Option(help="Its address.")] = "",
) -> None:
    """Save what `firstfault investigate` would read in the current cluster."""
    names = tuple(namespace)
    scope = Scope(minutes=60, namespaces=names, prometheus=prometheus, jaeger=jaeger)
    save_cluster(Kubectl(namespaces=names), scope, folder)


@app.command()
def score(
    played: Annotated[list[Path], typer.Argument(help="Folders that SREGym wrote its results to.")],
    sregym: Annotated[Path, typer.Option(help="SREGym itself, as setup.sh prepares it.")],
    results: Results = RESULTS,
) -> None:
    """Take over the runs that were played, and let SREGym's judge grade them."""
    store, calls, model = GradedStore(results), read_calls(CALLS), ModelSettings()
    for folder in played:
        for run in import_runs(folder, calls, model.name, store):
            typer.echo(f"To be repeated: {run}")
    with Meter(model) as judge:
        grade_runs(store, sregym, judge)


@app.command()
def report(results: Results = RESULTS) -> None:
    """Show how often each tool found the cause, and save it next to the runs."""
    text = to_markdown(GradedStore(results).load())
    (results / "summary.md").write_text(text, "utf-8")
    typer.echo(text)
