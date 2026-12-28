"""What the command lines of both benchmarks share."""

import asyncio
from collections.abc import Sequence

import typer

from firstfault.data.download import is_frozen
from firstfault.harness import Harness, Investigate
from firstfault.settings import REPOSITORY


def play(
    harness: Harness, agent: str, investigate: Investigate, incidents: Sequence[str], *, final: bool
) -> None:
    """Play the missing runs. Locked incidents are refused unless the code is frozen."""
    if final and not is_frozen(REPOSITORY):
        raise typer.BadParameter("Freeze and tag the code first", param_hint="--final")
    failed = asyncio.run(harness.run_missing(agent, investigate, incidents))
    if failed:
        typer.echo(f"{failed} runs failed because of the setup. Fix it and run this again.")
        raise typer.Exit(1)
