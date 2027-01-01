"""The match against HolmesGPT, with a made-up case and stand-ins for kubectl, tools and model."""

import json
import sys
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
import yaml
from pydantic import SecretStr

from fakes import FakeModel, say, use
from firstfault import saved
from firstfault.agent.investigation import Result
from firstfault.holmes import cases, judge, tools
from firstfault.holmes.cases import Case, load_case, load_selection
from firstfault.holmes.cluster import MARK, Cluster, OverloadError, SetupError
from firstfault.holmes.judge import JudgedRun, JudgedStore, JudgeError, judge_runs
from firstfault.holmes.match import Match
from firstfault.holmes.meter import Meter
from firstfault.holmes.results import (
    FIRSTFAULT,
    HOLMESGPT,
    SUCCESSOR,
    compare_groups,
    site_match,
    to_markdown,
)
from firstfault.holmes.saved import save_case
from firstfault.holmes.tools import Start
from firstfault.live.investigate import Answer
from firstfault.model import ModelClient
from firstfault.runs import Outcome
from firstfault.scoring.score import Score
from firstfault.settings import ModelSettings

KEY = "made-up-key"
# Keeps a file for every namespace, and writes down what it was asked to do. Also plays docker.
KUBECTL = """#!{python}
import json, sys
from pathlib import Path
here = Path(__file__).parent
with (here / "calls.txt").open("a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\\n")
spaces = here / "namespaces"
if sys.argv[1:3] == ["get", "namespaces"]:
    print(json.dumps({{"items": [{{"metadata": {{"name": p.name}}}} for p in spaces.iterdir()]}}))
elif sys.argv[1:3] == ["get", "pods"] and "--output=json" in sys.argv:
    restarts = len(list(here.glob("overloaded")))
    status = {{"containerStatuses": [{{"restartCount": restarts}}]}}
    metadata = {{"name": "scheduler", "namespace": "throwaway"}}
    print(json.dumps({{"items": [{{"metadata": metadata, "status": status}}]}}))
elif sys.argv[1] == "get":
    print("the", sys.argv[2])
elif sys.argv[1:3] == ["create", "namespace"]:
    (spaces / sys.argv[3]).touch()
elif sys.argv[1:3] == ["delete", "namespace"]:
    (spaces / sys.argv[3]).unlink()
"""


class ModelServer(BaseHTTPRequestHandler):
    """Answers every question, unless it holds the word that makes the server fail."""

    asked: list[tuple[str, dict[str, Any]]]

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append((self.headers["Authorization"], body))
        details = {"reasoning_tokens": 5}
        usage = {
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "completion_tokens_details": details,
        }
        message = {"role": "assistant", "content": "The bank is closed."}
        choices = [{"index": 0, "message": message, "finish_reason": "stop"}]
        reply = {"id": "1", "object": "chat.completion", "created": 0, "model": "fake"}
        text = json.dumps(reply | {"choices": choices, "usage": usage}).encode()
        self.send_response(503 if "outage" in json.dumps(body) else 200)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, *_: object) -> None: ...


class Script:
    """Stands in for a tool: a small program that asks the model once and writes its answer."""

    package = "none"
    trace = "answer.txt"

    def __init__(self, name: str, program: str) -> None:
        self.name = name
        self.program = program

    def start(self, case: Case, url: str, model: str, home: Path) -> Start:
        program = [sys.executable, "-c", self.program, case.question]
        return Start(program, {"MODEL": f"{url} {model}"})

    def answer(self, home: Path) -> str | None:
        path = home / "answer.txt"
        return path.read_text() if path.exists() else None


ASK = """
import json, os, sys, urllib.request
url, model = os.environ["MODEL"].split()
body = json.dumps({"model": model, "question": sys.argv[1], "temperature": 0}).encode()
urllib.request.urlopen(urllib.request.Request(url + "/chat/completions", body)).read()
"""
SOLVES = ASK + 'open("answer.txt", "w").write(os.environ["HOME"] + " " + os.getcwd())'


@pytest.fixture
def model_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[ModelSettings]:
    monkeypatch.setattr(ModelServer, "asked", [], raising=False)
    with HTTPServer(("127.0.0.1", 0), ModelServer) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/v1/"
        yield ModelSettings(base_url=url, api_key=SecretStr(KEY), name="fake")
        server.shutdown()


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder with a kubectl and a docker that come before the real ones."""
    folder = tmp_path / "machine"
    (folder / "namespaces").mkdir(parents=True)
    (folder / "namespaces" / MARK).touch()
    for name in ("kubectl", "docker"):
        (folder / name).write_text(KUBECTL.format(python=sys.executable))
        (folder / name).chmod(0o755)
    monkeypatch.setenv("PATH", str(folder), prepend=":")
    monkeypatch.setattr("firstfault.holmes.cluster.SETTLING_SECONDS", 0)
    monkeypatch.setattr("firstfault.holmes.cluster.ECHO_SECONDS", 0)
    return folder


@pytest.fixture
def case(tmp_path: Path) -> Case:
    folder = tmp_path / cases.FIXTURES / "01_shop"
    folder.mkdir(parents=True)
    (folder / "shop.txt").write_text("bank")
    document = {
        "user_prompt": "Why can nobody pay?",
        "expected_output": "The bank is closed",
        "before_test": "kubectl create namespace $(cat shop.txt)\nkubectl create namespace extra",
        "after_test": "kubectl delete namespace bank",
    }
    (folder / "test_case.yaml").write_text(yaml.safe_dump(document))
    (folder / "toolsets.yaml").write_text("toolsets: {skills: {enabled: false}}")
    return load_case("01_shop", tmp_path)


def test_every_case_is_used_or_left_out_for_one_reason() -> None:
    selection = load_selection()

    names = [*selection.chosen, *selection.trial, *sum(selection.left_out.values(), ())]
    assert len(names) == len(set(names))
    assert len(selection.chosen) == 47
    assert selection.graded_for_wording < set(selection.chosen)


@pytest.mark.usefixtures("machine")
def test_a_cluster_without_the_mark_is_never_touched(machine: Path) -> None:
    (machine / "namespaces" / MARK).rename(machine / "namespaces" / "production")

    with pytest.raises(SetupError, match="kubectl create namespace throwaway"):
        Cluster()

    assert (machine / "calls.txt").read_text() == "get namespaces --output=json\n"


def test_a_case_leaves_nothing_behind(machine: Path, case: Case) -> None:
    cluster = Cluster()
    cluster.break_it(case)
    broken = {path.name for path in (machine / "namespaces").iterdir()}
    (machine / "calls.txt").unlink()
    cluster.clean(case)

    assert broken == {MARK, "bank", "extra"}
    assert [path.name for path in (machine / "namespaces").iterdir()] == [MARK]
    *_, last = calls = (machine / "calls.txt").read_text().splitlines()
    assert "delete events --all --all-namespaces" in calls
    # Emptied last, because the cluster also logs what is removed.
    assert "truncate" in last


def test_the_tools_wait_until_the_fault_has_had_time_to_show(
    machine: Path, case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready: list[bool] = []
    monkeypatch.setattr(
        "firstfault.holmes.cluster.sleep",
        lambda _: ready.append((machine / "namespaces" / "extra").exists()),
    )

    Cluster().break_it(case)

    assert ready == [True]


def test_a_script_that_hangs_is_a_setup_failure(
    machine: Path, case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("firstfault.holmes.cluster.SCRIPT_SECONDS", 1)
    hanging = case.model_copy(update={"setup": "sleep 60", "cleanup": "sleep 60"})
    cluster = Cluster()

    with pytest.raises(SetupError, match="it took over 1 seconds"):
        cluster.break_it(hanging)
    (machine / "namespaces" / "bank").touch()
    cluster.clean(hanging)

    assert [path.name for path in (machine / "namespaces").iterdir()] == [MARK]


def test_both_tools_get_the_same_settings_and_never_the_key(model_server: ModelSettings) -> None:
    with Meter(model_server) as meter:
        body = json.dumps({"model": "fake", "temperature": 0.0}).encode()
        urlopen(Request(f"{meter.start('run-1')}/chat/completions", body)).read()
        with pytest.raises(HTTPError, match="503") as failed:
            urlopen(Request(f"{meter.start('run-2')}/chat/completions", b'{"model": "outage"}'))
        failed.value.close()

    [(key, asked), _] = ModelServer.asked
    assert key == f"Bearer {KEY}"
    assert (asked["temperature"], asked["reasoning_effort"]) == (1.0, "high")
    [call] = meter.calls["run-1"]
    assert (call.input, call.answer, call.reasoning) == (100, 15, 5)
    assert (meter.failures["run-1"], meter.failures["run-2"]) == (0, 1)


@pytest.mark.usefixtures("machine")
def test_both_tools_play_on_the_same_broken_cluster(
    case: Case, model_server: ModelSettings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SOME_SECRET", "private")
    leaks = 'import os; open("answer.txt", "w").write(str("SOME_SECRET" in os.environ))'
    results = JudgedStore(tmp_path / "results", repeats=2)
    with Meter(model_server) as meter:
        players = (Script(FIRSTFAULT, SOLVES), Script(HOLMESGPT, leaks))
        Match(Cluster(), meter, [players], results, tmp_path / "records").play(case)

    ours = [run for run in results.load() if run.agent == FIRSTFAULT]
    theirs = [run for run in results.load() if run.agent == HOLMESGPT]
    homes = {str(run.outcome.answer).split()[0] for run in ours}
    assert len(ours) == len(theirs) == len(homes) == 2
    assert str(Path.home()) not in homes
    assert {run.outcome.answer for run in theirs} == {"False"}
    assert (ours[0].turns, ours[0].input_tokens, ours[0].output_tokens) == (1, 100, 20)
    assert (tmp_path / "records" / "01_shop.txt").read_text().startswith("the pods")
    assert (tmp_path / "records" / "holmesgpt-01_shop-2.txt").read_text() == "False"


@pytest.mark.usefixtures("machine")
def test_only_the_setup_is_excused(case: Case, model_server: ModelSettings, tmp_path: Path) -> None:
    results = JudgedStore(tmp_path / "results", repeats=1)
    during_outage = case.model_copy(update={"name": "02_outage", "question": "outage"})
    impossible = case.model_copy(update={"name": "03_impossible", "setup": "exit 1"})
    crashes, asks = Script(FIRSTFAULT, "raise SystemExit(1)"), Script(HOLMESGPT, SOLVES)
    with Meter(model_server) as meter:
        match = Match(Cluster(), meter, [[crashes, asks]], results, tmp_path / "records")
        for each in (during_outage, impossible):
            match.play(each)

    # A tool that crashes has failed. A tool that the model's server let down plays again.
    [run] = results.load()
    assert (run.agent, run.incident, run.outcome.answer) == (FIRSTFAULT, "02_outage", None)
    log = (results.root / "setup-failures.jsonl").read_text()
    assert "ModelServerError" in log
    assert "SetupError" in log


def test_the_next_round_finds_the_same_broken_cluster(
    machine: Path, case: Case, model_server: ModelSettings, tmp_path: Path
) -> None:
    seen = machine / "seen.txt"
    look = f"""
import pathlib, time
time.sleep({{}})
spaces = sorted(p.name for p in pathlib.Path({str(machine / "namespaces")!r}).iterdir())
open({str(seen)!r}, "a").write(f"{{}} {{{{spaces}}}}\\n")
open("answer.txt", "w").write("done")
"""
    rounds = [
        [Script(FIRSTFAULT, look.format(0.5, "first"))],
        [Script("next", look.format(0, "second"))],
    ]
    results = JudgedStore(tmp_path / "results", repeats=1)

    with Meter(model_server) as meter:
        Match(Cluster(), meter, rounds, results, tmp_path / "records").play(case)

    broken = "['bank', 'extra', 'throwaway']"
    assert seen.read_text() == f"first {broken}\nsecond {broken}\n"
    assert {run.agent for run in results.load()} == {FIRSTFAULT, "next"}


def test_a_case_does_not_count_if_the_computer_was_overloaded(
    machine: Path, case: Case, model_server: ModelSettings, tmp_path: Path
) -> None:
    overloads = f'open({str(machine / "overloaded")!r}, "w"); open("answer.txt", "w").write("Yes")'
    results = JudgedStore(tmp_path / "results", repeats=1)

    with Meter(model_server) as meter:
        rounds = [[Script(FIRSTFAULT, overloads)]]
        match = Match(Cluster(), meter, rounds, results, tmp_path / "records")
        with pytest.raises(OverloadError, match="scheduler restarted"):
            match.play(case)

    assert not results.load()
    assert "OverloadError" in (results.root / "setup-failures.jsonl").read_text()
    assert [path.name for path in (machine / "namespaces").iterdir()] == [MARK]
    # The restarts stay visible, so the match can only go on with a new cluster.
    with pytest.raises(OverloadError):
        Cluster()


def test_a_broken_cluster_is_saved_once_and_then_cleaned(
    machine: Path, case: Case, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[set[str]] = []

    def read(kubectl: object, scope: object, folder: Path, recording: Path) -> None:
        seen.append({path.name for path in (machine / "namespaces").iterdir()})
        folder.mkdir(parents=True)

    monkeypatch.setattr(saved, "collect", read)
    monkeypatch.setattr(saved, "wait_for_effects", lambda *_: [])
    cluster = Cluster()

    save_case(cluster, case, tmp_path / "clusters")
    save_case(cluster, case, tmp_path / "clusters")

    assert seen == [{MARK, "bank", "extra"}]
    assert [path.name for path in (machine / "namespaces").iterdir()] == [MARK]


@pytest.mark.anyio
async def test_the_working_copy_investigates_what_was_saved(
    case: Case, model_server: ModelSettings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def solve(incident: Path, problem: str, client: ModelClient, *_: object) -> Answer:
        await client.generate([], {})
        return Answer(f"{problem} The bank is closed.", Result([], [], None))

    monkeypatch.setattr(saved, "investigate", solve)
    monkeypatch.setattr(saved, "load_incident", lambda *_: None)
    (tmp_path / "clusters" / case.name).mkdir(parents=True)
    (tmp_path / "clusters" / case.name / "seconds.txt").write_text("2.5")
    results = JudgedStore(tmp_path / "results", repeats=2)

    with Meter(model_server) as meter:
        questions = {case.name: case.question}
        await saved.investigate_saved(meter, results, questions, tmp_path / "clusters")

    first, second = results.load()
    assert (first.agent, first.repeat, second.repeat) == (saved.WORKING_COPY, 1, 2)
    assert first.outcome.answer == "Why can nobody pay? The bank is closed."
    assert (first.turns, first.input_tokens) == (1, 100)
    assert first.seconds >= 2.5


def test_holmesgpt_starts_with_the_settings_of_its_own_tests(case: Case, tmp_path: Path) -> None:
    holmes = tools.HolmesGPT(context_window=1000)

    start = holmes.start(case, "http://meter/v1", "fake", tmp_path)
    (tmp_path / "answer.json").write_text('{"result": "The bank is closed."}')

    config = yaml.safe_load((tmp_path / ".holmes" / "config.yaml").read_text())
    assert start.command[1:4] == ["ask", "Why can nobody pay?", "--no-interactive"]
    assert start.environment["OPENAI_API_BASE"] == "http://meter/v1"
    assert config["toolsets"]["bash"]["config"]["builtin_allowlist"] == "extended"
    assert config["toolsets"]["skills"] == {"enabled": False}
    assert holmes.answer(tmp_path) == "The bank is closed."


def test_firstfaults_answer_is_its_report(tmp_path: Path) -> None:
    folder = tmp_path / ".firstfault" / "kind-kind" / "2025-01-01-100000"
    folder.mkdir(parents=True)

    firstfault = tools.FirstFault(FIRSTFAULT, "v0.1.0")

    assert firstfault.answer(tmp_path) is None
    (folder / "report.txt").write_text("ROOT CAUSE")
    assert firstfault.answer(tmp_path) == "ROOT CAUSE"


def played(tool: str, case: str, answer: str | None, score: float | None = None) -> JudgedRun:
    return JudgedRun(
        agent=tool,
        incident=case,
        repeat=1,
        model="fake",
        outcome=Outcome(answer=answer, finished=answer is not None),
        turns=5,
        seconds=60,
        input_tokens=1000,
        output_tokens=100,
        public_cost_usd=0.01,
        score=None if score is None else Score(value=score),
    )


@pytest.mark.anyio
async def test_the_majority_of_three_votes_decides(
    case: Case, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(judge, "load_case", lambda _: case)
    results = JudgedStore(tmp_path / "results")
    results.save(played(FIRSTFAULT, "01_shop", "The bank has {{expected}} closed."))
    results.save(played(HOLMESGPT, "01_shop", None))
    yes = use("select_choice", reasons="It is there.", choice="A")
    no = use("select_choice", reasons="It is missing.", choice="B")
    model = FakeModel(yes, say("Let me think."), no, yes)

    await judge_runs(results, model)

    ours, theirs = results.load()
    assert ours.score is not None
    assert theirs.score is not None
    assert (ours.score.value, theirs.score.value) == (1.0, 0.0)
    assert [vote.choice for vote in ours.votes] == ["A", "B", "A"]
    prompt = str(model.calls[0][0][0].content)
    assert "- The bank is closed\n" in prompt
    assert "The bank has {{expected}} closed." in prompt


@pytest.mark.anyio
async def test_a_judge_without_a_verdict_leaves_the_answer_unscored(case: Case) -> None:
    with pytest.raises(JudgeError):
        await judge.ask(case, "The bank is closed.", FakeModel())


def test_the_report_pairs_both_tools_by_case() -> None:
    selection = load_selection()
    [wording, *_] = sorted(selection.graded_for_wording)
    cause = next(name for name in selection.chosen if name not in selection.graded_for_wording)
    runs = [
        played(FIRSTFAULT, cause, "Yes", 1.0),
        played(HOLMESGPT, cause, "No", 0.0),
        played(FIRSTFAULT, wording, "No", 0.0),
        played(HOLMESGPT, wording, "Yes", 1.0),
    ]

    everything, only_cause, with_wording = compare_groups(runs, selection)

    assert (everything.cases, everything.lead.mean) == (2, 0)
    assert (only_cause.firstfault, only_cause.holmesgpt) == (1, 0)
    assert (with_wording.firstfault, with_wording.holmesgpt) == (0, 1)
    assert f"| {cause} | 100% | 0% |" in to_markdown(runs, selection)

    later = [played(SUCCESSOR, case, "Yes", 1.0) for case in (cause, wording)]
    assert compare_groups([*runs, *later], selection, SUCCESSOR)[0].lead.mean == 0.5
    assert f"| {cause} | 100% | 0% | 100% |" in to_markdown([*runs, *later], selection)
    # Runs with another model are kept apart, without HolmesGPT.
    assert f"| {cause} | 100% |" in to_markdown(later, selection)

    latest = [run.model_copy(update={"agent": "firstfault-9.1"}) for run in later]
    site = site_match([*runs, *later, *latest], selection, {cause: "Why?", wording: "How sure?"})
    assert [each.tool for each in site.standings] == [FIRSTFAULT, HOLMESGPT, "firstfault-9.1"]
    assert site.standings[2].label == "FirstFault 9.1, made after seeing these cases"
    shares = {each.question: each.passed[HOLMESGPT] for each in site.cases}
    assert shares == {"Why?": 0, "How sure?": 1}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
