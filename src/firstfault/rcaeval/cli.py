"""The commands for the second benchmark: firstfault rcaeval download, run and report."""

from enum import StrEnum
from typing import Annotated

import typer

from firstfault.commands import play
from firstfault.harness import Harness, Investigate
from firstfault.model import ModelClient
from firstfault.rcaeval import agent as firstfault
from firstfault.rcaeval import growth, reference, standard
from firstfault.rcaeval.cases import CaseFolder
from firstfault.rcaeval.download import download_cases
from firstfault.rcaeval.results import RESULTS, standings, to_markdown
from firstfault.rcaeval.split import load_split
from firstfault.runs import TRANSCRIPTS
from firstfault.settings import ModelSettings

app = typer.Typer(no_args_is_help=True, help="The same test on a second benchmark, RCAEval.")


class Player(StrEnum):
    FIRSTFAULT = "firstfault"
    STANDARD = "standard"
    REFERENCE = "reference"
    BARO = "baro"
    GROWTH = "growth"


PLAYERS: dict[Player, Investigate] = {
    Player.FIRSTFAULT: firstfault.investigate,
    Player.STANDARD: standard.investigate,
    Player.REFERENCE: reference.investigate,
    Player.BARO: reference.rank_with_baro,
    Player.GROWTH: growth.investigate,
}

Final = Annotated[
    bool, typer.Option("--final", help="Use the 108 locked cases. Refused until the freeze.")
]


@app.command()
def download() -> None:
    """Get the cases with RCAEval's own tool, which hides their answers (about 15 GB)."""
    download_cases(CaseFolder())


@app.command()
def run(
    agent: Annotated[Player, typer.Option(help="Who investigates.")] = Player.FIRSTFAULT,
    only: Annotated[list[str] | None, typer.Option(help="Run just this case. Repeatable.")] = None,
    parallel: Annotated[int, typer.Option(help="How many runs to play at once.")] = 4,
    final: Final = False,
) -> None:
    """Play one agent on every case."""
    split = load_split()
    settings = ModelSettings()
    stage = "final" if final else "development"
    harness = Harness(
        data=CaseFolder(),
        results=RESULTS[stage],
        transcripts=TRANSCRIPTS / "rcaeval" / stage,
        make_client=lambda: ModelClient(settings, effort="max"),
        parallel=parallel,
    )
    incidents = only or (split.locked if final else split.development)
    play(harness, agent.value, PLAYERS[agent], incidents, final=final)


@app.command()
def report(final: Final = False) -> None:
    """Show how often each agent names the faulty service first, and save it next to the runs."""
    results = RESULTS["final" if final else "development"]
    text = to_markdown(standings(results.load(), CaseFolder()))
    (results.root / "summary.md").write_text(text, "utf-8")
    typer.echo(text)
