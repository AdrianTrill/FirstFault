"""FirstFault and its opponents on RCAEval, tested with a made-up case."""

import json
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from bookshop import SERVICES, fault_time, write_bookshop
from fakes import FakeModel, say, use
from firstfault.rcaeval import agent, growth, reference, standard
from firstfault.rcaeval.cases import CaseFolder
from firstfault.rcaeval.load import load_case
from firstfault.rcaeval.results import among_first, place, standings, to_markdown
from firstfault.rcaeval.timeline import collect_facts
from firstfault.runs import Outcome, RunRecord
from firstfault.sandbox.database import open_locked
from firstfault.transcript import Transcript

pytestmark = pytest.mark.anyio

CASE = "re2-ob-0001"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def cases(tmp_path: Path) -> CaseFolder:
    write_bookshop(tmp_path)
    return CaseFolder(tmp_path)


@pytest.fixture
def database(cases: CaseFolder, tmp_path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    with open_locked(load_case(cases.incident(CASE).snapshot, tmp_path)) as connection:
        yield connection


def suspect(name: str, citation: str) -> dict[str, object]:
    return {"name": f"app/Service/{name}", "claim": "It broke.", "citations": [citation]}


def test_code_finds_what_moved_and_leaves_out_what_did_not(
    database: duckdb.DuckDBPyConnection,
) -> None:
    facts = collect_facts(database, fault_time())

    texts = [fact.text for fact in facts]
    assert any(text.startswith("payment_cpu 1") and "-> 5" in text for text in texts)
    [message] = [text for text in texts if "payment logged this 6 times (0 before)" in text]
    assert message.endswith("timeout calling bank, id '0x', try 0, error: bank is closed")
    assert any("payment app.Payment/Charge: errors 0 of 20 -> 18 of 20" in text for text in texts)
    assert not any("cartservice" in text or "paid order" in text for text in texts)
    assert [fact.start for fact in facts] == sorted(fact.start for fact in facts)


def test_services_that_record_no_calls_are_found_through_their_callers(
    database: duckdb.DuckDBPyConnection,
) -> None:
    edges = set(agent.service_graph(database).edges)

    assert edges == {("service/web", "service/payment"), ("service/web", "service/cartservice")}


async def test_firstfault_ranks_its_root_cause_before_its_other_suspects(
    cases: CaseFolder, tmp_path: Path
) -> None:
    cause, other = suspect("payment", "logs:21"), suspect("web", "spans:1")
    model = FakeModel(
        use("run_sql", sql="SELECT row_id FROM spans"),
        use("list_suspects", suspects=[other, cause]),
        use(
            "name_root_causes",
            root_causes=[cause],
            dropped=[{"name": other["name"], "verdict": "symptom", "reason": "It waits."}],
        ),
    )

    outcome = await agent.investigate(
        cases.incident(CASE), model, Transcript(tmp_path / "run.jsonl")
    )

    assert outcome == Outcome(answer='{"ranks": ["payment", "web"]}', finished=True)
    prompt = str(model.calls[0][0][1].content)
    assert ", ".join(SERVICES) in prompt
    assert "payment_cpu" in prompt
    assert "planted-fault" not in prompt


async def test_a_name_that_is_no_candidate_is_sent_back(cases: CaseFolder, tmp_path: Path) -> None:
    model = FakeModel(use("list_suspects", suspects=[suspect("node-1", "logs:1")]))

    outcome = await agent.investigate(
        cases.incident(CASE), model, Transcript(tmp_path / "run.jsonl")
    )

    assert "'node-1' is not one of the candidates" in str(model.calls[1][0][-1].content)
    assert outcome == Outcome(answer=None, finished=False)


async def test_the_simple_rule_ranks_services_by_how_much_their_resources_grew(
    cases: CaseFolder, tmp_path: Path
) -> None:
    transcript = Transcript(tmp_path / "run.jsonl")

    outcome = await growth.investigate(cases.incident(CASE), FakeModel(), transcript)

    assert outcome == Outcome(answer='{"ranks": ["payment", "cartservice"]}', finished=True)


@pytest.mark.parametrize(
    ("ranks", "expected"),
    [
        (["payment"], 1),
        (["payment_cpu", "web"], 1),
        (["web_cpu", "web_mem", "payment"], 2),
        (["payment-db_cpu"], 1),
        (["web"], None),
    ],
)
def test_place_counts_each_service_once(ranks: list[str], expected: int | None) -> None:
    assert place(json.dumps({"ranks": ranks}), "payment") == expected


def test_no_answer_counts_as_a_miss() -> None:
    assert place(None, "payment") is None
    assert [among_first(position) for position in (1, 2, 5, 6, None)] == [1, 0.8, 0.2, 0, 0]


def run(player: str, *ranks: str, case: str = CASE) -> RunRecord:
    return RunRecord(
        agent=player,
        incident=case,
        repeat=1,
        model="fake",
        outcome=Outcome(answer=json.dumps({"ranks": ranks}), finished=True),
        turns=10,
        seconds=60,
        input_tokens=1,
        output_tokens=1,
        public_cost_usd=0.01,
    )


def test_a_perfect_score_still_has_an_interval(cases: CaseFolder) -> None:
    names = [f"re2-ob-{number:04}" for number in range(1, 109)]
    labels = [json.dumps({"case_id": name, "service": "payment"}) for name in names]
    cases.answer(CASE).write_text("\n".join(labels))

    [ours] = standings([run("firstfault", "payment", case=name) for name in names], cases)

    # The exact lower limit for n of n is 0.025 ** (1 / n).
    assert ours.first_right.low == pytest.approx(0.025 ** (1 / 108))
    assert (ours.first_right.mean, ours.first_right.high) == (1.0, 1.0)


def test_report_compares_the_agents_on_the_same_cases(cases: CaseFolder) -> None:
    runs = [run("firstfault", "payment"), run("reference", "web", "payment")]
    theirs, ours = standings(runs, cases)

    assert (ours.first_right.mean, ours.among_first, ours.by_set) == (1.0, 1.0, {"re2-ob": 1.0})
    assert (theirs.first_right.mean, theirs.among_first) == (0.0, 0.8)
    assert theirs.lead
    assert theirs.lead_among_first
    assert (theirs.lead.mean, round(theirs.lead_among_first.mean, 6)) == (1.0, 0.2)
    text = to_markdown([theirs, ours])
    assert "| 0.0% (0.0% to 97.5%) | +100.0 (+100.0 to +100.0) | 80.0% |" in text


FAKE_BRIDGE = """
import json, sys
schema = {"type": "object", "properties": {"ranks": {"type": "array"}}, "required": ["ranks"]}
tools = [{"name": n, "description": n, "parameters": schema} for n in ("look", "submit")]
print(json.dumps({"prompt": "Find it.", "tools": tools}), flush=True)
for line in sys.stdin:
    call = json.loads(line)
    if call["arguments"] == {"ranks": []}:
        print(json.dumps({"error": "ranks is empty"}), flush=True)
    elif call["arguments"] == {"crash": True}:
        sys.exit(1)
    else:
        print(json.dumps({"seen": call}), flush=True)
"""


@pytest.fixture
def _fake_bridge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = tmp_path / "bridge.py"
    script.write_text(FAKE_BRIDGE)
    monkeypatch.setattr(reference, "BRIDGE", script)
    monkeypatch.setattr(reference, "COMMAND", ("python3",))


@pytest.mark.usefixtures("_fake_bridge")
async def test_reference_agent_uses_rcaevals_own_prompt_and_tools(
    cases: CaseFolder, tmp_path: Path
) -> None:
    model = FakeModel(use("look", at=1), use("submit", ranks=[]), use("submit", ranks=["web"]))

    outcome = await reference.investigate(
        cases.incident(CASE), model, Transcript(tmp_path / "run.jsonl")
    )

    assert outcome == Outcome(answer='{"ranks":["web"]}', finished=True)
    messages, tools = model.calls[0]
    assert messages[-1].content == "Find it."
    assert tools["submit"].parameters.model_json_schema()["required"] == ["ranks"]
    assert '{"tool": "look", "arguments": {"at": 1}}' in str(model.calls[1][0][-1].content)
    assert "ranks is empty" in str(model.calls[2][0][-1].content)


@pytest.mark.usefixtures("_fake_bridge")
async def test_a_broken_bridge_is_a_setup_failure_not_an_answer(
    cases: CaseFolder, tmp_path: Path
) -> None:
    async with reference._serve(cases.incident(CASE).snapshot) as bridge:
        await bridge.read()
        with pytest.raises(reference.BridgeError):
            await bridge.call("look", {"crash": True})


@pytest.mark.usefixtures("_fake_bridge")
async def test_reference_agent_that_never_submits_has_no_answer(
    cases: CaseFolder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reference, "MAX_TURNS", 3)

    outcome = await reference.investigate(
        cases.incident(CASE), FakeModel(say("Thinking.")), Transcript(tmp_path / "run.jsonl")
    )

    assert outcome == Outcome(answer=None, finished=False)


async def test_the_shell_agent_sees_the_data_but_not_the_answers(
    cases: CaseFolder, tmp_path: Path
) -> None:
    case = cases.incident(CASE).snapshot
    (case / "metrics_raw.csv").write_text("time\n")
    look = use("run_shell", cmd='ls; cat *; echo \'{"ranks": ["web"]}\' > agent_output.json')
    finish = use("finish", reason="Done", paths=["/home/user/agent_output.json"])
    model = FakeModel(look, finish)

    outcome = await standard.investigate(
        cases.incident(CASE), model, Transcript(tmp_path / "run.jsonl")
    )

    prompt, seen = str(model.calls[0][0][-1].content), str(model.calls[1][0][-1].content)
    assert "2023-11-14 22:13:20 UTC (1700000000 in Unix seconds)" in prompt
    assert ", ".join(SERVICES) in prompt
    assert all(name in seen for name in standard.FILES)
    assert "planted-fault" not in seen
    assert "task.json" not in seen
    assert place(outcome.answer, "web") == 1


@pytest.mark.parametrize("answer", ["", "not JSON", '{"ranks": "web"}', '{"answer": ["web"]}'])
def test_an_unreadable_answer_counts_as_a_miss(answer: str) -> None:
    assert place(answer, "web") is None
