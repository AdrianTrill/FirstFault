"""The commands that people try first, run from start to end without a model or a cluster."""

import json
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from cluster import Cluster
from fakes import FakeModel, use
from firstfault.agent.timeline import Entry
from firstfault.cli import app
from firstfault.demo.recording import Recording
from firstfault.demo.story import ADDRESS_EDITED, END, OUT_OF_MEMORY, START
from firstfault.live import cli
from firstfault.report.replay import Replay, build_replay
from firstfault.sandbox.database import open_locked
from firstfault.settings import ModelSettings

WEB = "shop/Deployment/web"
HOSTILE = "</script><script>alert(1)</script>"


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("home") / ".firstfault"


@pytest.fixture(scope="module")
def opened() -> list[str]:
    return []


@pytest.fixture(scope="module")
def demo(store: Path, opened: list[str]) -> Result:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cli, "STORE", store)
        patch.setattr(cli, "Recording", partial(Recording, pause=0))
        patch.setattr(cli, "PROBLEM", HOSTILE)
        patch.setattr("webbrowser.open", opened.append)
        return CliRunner().invoke(app, ["demo"])


@pytest.fixture
def folder(demo: Result, store: Path) -> Path:
    [folder] = (store / "demo").iterdir()
    return folder


def data_of(page: str) -> Any:
    return json.loads(page.split('id="investigation">')[1].split("</script>")[0])


def test_the_demo_finds_the_mistyped_port(demo: Result) -> None:
    assert demo.exit_code == 0, demo.output
    assert "ROOT CAUSE\n\n  shop/Deployment/payment" in demo.output
    assert "env[BANK_URL].value: http://bank:8080 -> http://bank:8081" in demo.output


def test_its_page_opens_and_holds_the_whole_investigation(folder: Path, opened: list[str]) -> None:
    page = folder / "report.html"

    assert opened == [page.as_uri()]
    # Data from a cluster can't end the script that holds it, or start another one.
    assert HOSTILE not in page.read_text()
    data = data_of(page.read_text())
    assert data["problem"] == HOSTILE
    replay = Replay.model_validate(data["replay"])
    assert [(edit.old, edit.new) for edit in replay.edits] == [
        ("http://bank:8080", "http://bank:8081")
    ]
    route = {(edge.target, edge.source) for edge in replay.edges if edge.carried_failure}
    assert route == {
        ("shop/Deployment/payment", "shop/Deployment/checkout"),
        ("shop/Deployment/checkout", "shop/Deployment/web"),
    }


def test_nobody_else_can_read_what_was_collected(folder: Path, store: Path) -> None:
    assert store.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize(
    ("alert", "start"),
    [
        (OUT_OF_MEMORY, OUT_OF_MEMORY.replace(second=0)),
        # An alert that has been firing for days doesn't stretch the picture.
        (START - timedelta(days=3), START),
        # Without an alert, a little of the time before the fault shows what was normal.
        (None, ADDRESS_EDITED.replace(minute=25, second=0)),
    ],
)
def test_the_replay_shows_the_part_that_matters(
    alert: datetime | None, start: datetime, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entries = [Entry(start=alert, source="alert", ref="alerts:1", text="")] if alert else []
    monkeypatch.setattr("firstfault.report.replay.collect_entries", lambda _: entries)
    [database] = (folder / "databases").iterdir()

    with open_locked(database) as connection:
        replay = build_replay("demo", folder / "transcript.jsonl", connection)

    assert replay.start == start
    assert END <= replay.end < END + timedelta(minutes=1)


def test_a_cluster_is_investigated_from_start_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cluster = Cluster(tmp_path / "bin")
    cluster.refuse("nodes")
    monkeypatch.setenv("PATH", cluster.path())
    monkeypatch.setattr(cli, "STORE", tmp_path / "store")
    cause = {"name": WEB, "claim": "It calls a closed port.", "citations": ["changes:1"]}
    model = FakeModel(
        use("list_suspects", suspects=[cause]), use("name_root_causes", root_causes=[cause])
    )
    monkeypatch.setattr(cli, "_connect_model", lambda **_: model)

    result = CliRunner().invoke(app, ["investigate", "The shop is down"])

    assert result.exit_code == 0, result.output
    assert "Reading the cluster, arn:made-up/shop" in result.output
    assert "You may not read nodes" in result.output
    assert f"ROOT CAUSE\n\n  {WEB}" in result.output
    [page] = (tmp_path / "store" / "arn-made-up-shop").glob("*/report.html")
    assert data_of(page.read_text("utf-8"))["source"] == "arn:made-up/shop"


def test_without_a_model_it_says_what_to_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "STORE", tmp_path / "store")
    monkeypatch.setitem(ModelSettings.model_config, "env_file", None)
    for name in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME"):
        monkeypatch.delenv(name, raising=False)

    result = CliRunner().invoke(app, ["investigate", "checkout fails"])

    assert result.exit_code == 1
    assert "MODEL_BASE_URL" in result.output
    assert "firstfault demo" in result.output
    assert not (tmp_path / "store").exists()


def test_the_model_can_be_set_in_the_folder_people_are_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = ["MODEL_BASE_URL=http://localhost:1/v1", "MODEL_API_KEY=made-up", "MODEL_NAME=here"]
    (tmp_path / ".env").write_text("\n".join(lines))
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.chdir(tmp_path)

    assert ModelSettings().name == "here"
