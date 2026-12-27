from firstfault.report.summary import incident_scores, summarise, to_markdown
from firstfault.runs import Outcome, RunRecord
from firstfault.scoring.score import Score


def run(incident: str, repeat: int, score: float | None, agent: str = "baseline") -> RunRecord:
    return RunRecord(
        agent=agent,
        incident=incident,
        repeat=repeat,
        model="fake",
        outcome=Outcome(answer=None, finished=score != 0),
        turns=10 * repeat,
        seconds=60 * repeat,
        input_tokens=0,
        output_tokens=0,
        public_cost_usd=0.1,
        score=None if score is None else Score(value=score),
    )


def test_every_incident_counts_the_same_whatever_its_number_of_runs() -> None:
    runs = [run("A", 1, 1.0), run("A", 2, 1.0), run("A", 3, 0.0), run("B", 1, 0.0)]

    assert incident_scores(runs, "baseline") == {"A": 2 / 3, "B": 0.0}
    assert summarise(runs, "baseline").score == 1 / 3


def test_unscored_runs_stay_out_of_the_averages() -> None:
    summary = summarise([run("A", 1, 1.0), run("A", 3, None)], "baseline")

    assert (summary.runs, summary.score, summary.turns, summary.minutes) == (1, 1.0, 10, 1)


def test_markdown_puts_the_agents_side_by_side() -> None:
    text = to_markdown([run("A", 1, 0.5), run("A", 1, 1.0, agent="other"), run("B", 1, 0.0)])

    assert "| Incident | baseline | other |" in text
    assert "| A | 50% | 100% |" in text
    assert "| B | 0% |  |" in text
