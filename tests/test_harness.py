from pathlib import Path

import pytest

from firstfault.data.download import DataFolder, Incident
from firstfault.harness import ROUNDS, Harness
from firstfault.model import Conversations, ModelClient
from firstfault.runs import REPEATS, Outcome, RunStore
from firstfault.sandbox.container import SandboxError
from firstfault.settings import ModelSettings
from firstfault.transcript import Transcript

pytestmark = pytest.mark.anyio

ADDRESS = "http://private-server.example"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    data = DataFolder(tmp_path / "data")
    answer = data.answer("Scenario-1")
    answer.parent.mkdir(parents=True)
    answer.touch()
    settings = ModelSettings(base_url=ADDRESS, api_key="secret", name="fake")
    return Harness(
        data=data,
        results=RunStore(tmp_path / "results"),
        transcripts=tmp_path / "transcripts",
        make_client=lambda: ModelClient(settings, effort="max"),
        parallel=2,
    )


class Investigation:
    """Fails with a setup error the first few times, then succeeds."""

    def __init__(self, failures: int = 0) -> None:
        self.failures = failures
        self.calls = 0

    async def __call__(
        self, incident: Incident, client: Conversations, transcript: Transcript
    ) -> Outcome:
        self.calls += 1
        if self.calls <= self.failures:
            raise SandboxError(f"Lost the connection to {ADDRESS}")
        return Outcome(answer="{}", finished=True)


async def test_finished_runs_are_not_played_again(harness: Harness) -> None:
    first, second = Investigation(), Investigation()

    await harness.run_missing("baseline", first, ["Scenario-1"])
    await harness.run_missing("baseline", second, ["Scenario-1"])

    assert (first.calls, second.calls) == (REPEATS, 0)


async def test_setup_failures_are_repeated_and_leave_no_wrong_answer(harness: Harness) -> None:
    investigation = Investigation(failures=2)

    still_missing = await harness.run_missing("baseline", investigation, ["Scenario-1"])

    assert still_missing == 0
    assert [run.repeat for run in harness.results.load()] == [1, 2, 3]
    log = (harness.results.root / "setup-failures.jsonl").read_text()
    assert log.count("SandboxError") == 2
    assert ADDRESS not in log


async def test_a_lasting_setup_failure_is_reported_instead_of_scored(harness: Harness) -> None:
    investigation = Investigation(failures=1000)

    still_missing = await harness.run_missing("baseline", investigation, ["Scenario-1"])

    assert still_missing == REPEATS
    assert investigation.calls == REPEATS * ROUNDS
    assert harness.results.load() == []


async def test_incomplete_downloads_are_never_played(harness: Harness) -> None:
    investigation = Investigation()

    assert await harness.run_missing("baseline", investigation, ["Scenario-9"]) == REPEATS
    assert investigation.calls == 0
