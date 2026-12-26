"""The firstfault command line."""

from typing import Annotated

import typer

from firstfault.data.download import DataFolder, LockedIncidentError, download_incidents
from firstfault.data.split import load_split

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """Find the root cause of Kubernetes incidents, and measure it on ITBench-AA."""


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
