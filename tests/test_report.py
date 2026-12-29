import pytest

from firstfault.report.answers import Flaw
from firstfault.report.site import site_results
from firstfault.report.statistics import Interval, confidence_interval, paired_difference
from firstfault.report.summary import (
    incident_scores,
    shares,
    standings,
    standings_table,
    summarise,
    to_markdown,
)
from firstfault.runs import Outcome, RunRecord
from firstfault.scoring.score import Score


def run(
    incident: str, repeat: int, score: float | None, agent: str = "baseline", **drafts: float
) -> RunRecord:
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
        draft_scores={step: Score(value=value) for step, value in drafts.items()},
    )


def test_every_incident_counts_the_same_whatever_its_number_of_runs() -> None:
    runs = [run("A", 1, 1.0), run("A", 2, 1.0), run("A", 3, 0.0), run("B", 1, 0.0)]

    assert incident_scores(runs, "baseline") == {"A": 2 / 3, "B": 0.0}
    assert summarise(runs, "baseline").score == 1 / 3


def test_unscored_runs_stay_out_of_the_averages() -> None:
    summary = summarise([run("A", 1, 1.0), run("A", 3, None)], "baseline")

    assert (summary.runs, summary.score, summary.turns, summary.minutes) == (1, 1.0, 10, 1)


def test_a_run_that_stopped_before_a_step_scores_0_for_it() -> None:
    runs = [run("A", 1, 1.0, "firstfault", suspects=0.5), run("A", 2, 0.0, "firstfault")]

    assert incident_scores(runs, "firstfault", "suspects") == {"A": 0.25}


def test_report_shows_agents_steps_and_incidents() -> None:
    text = to_markdown(
        [
            *(run(name, 1, 0.5) for name in "AB"),
            *(run(name, 1, 0.75, "with-steps") for name in "AB"),
            *(run(name, 1, 1.0, "firstfault", suspects=0.25, tests=0.8) for name in "AB"),
        ],
        with_rule={"A"},
    )

    assert "| baseline | 50.0% (50.0% to 50.0%) |" in text
    assert "| baseline | 50.0% | +50.0 (+50.0 to +50.0) |" in text
    assert "| FirstFault, had it named every suspect it listed | 25.0% |" in text
    assert "| FirstFault, with its four steps | 100.0% |" in text
    assert "| FirstFault without the rule about edits | 75.0% |" in text
    assert "| A | 50% | 100% | 75% |" in text
    assert "One conversation" not in text


def test_incidents_with_the_rule_about_edits_are_shown_apart() -> None:
    runs = [
        *(run(name, 1, score) for name, score in (("A", 0.0), ("B", 0.5), ("C", 0.5))),
        *(run(name, 1, 1.0, "firstfault") for name in "ABC"),
    ]

    theirs, ours = standings(runs, {"A", "not played"})

    assert (theirs.score.inside, theirs.lead.inside.mean) == (0.0, 1.0)
    assert (theirs.score.outside, theirs.lead.outside.mean) == (0.5, 0.5)
    assert ours.lead.everywhere.mean == 0.0
    assert "| firstfault | 100.0% |  | 100.0% |  | 100.0% |  |" in standings_table([theirs, ours])


def test_the_shares_add_up_to_the_lead() -> None:
    played = {"baseline": 0.1, "baseline-with-rule": 0.6, "with-rule": 0.9, "firstfault": 0.8}
    runs = [run(name, 1, score, agent) for agent, score in played.items() for name in "AB"]

    points = [round(share.points.mean, 6) for share in shares(runs)]

    assert points == [0.5, 0.3, -0.1]
    assert "| The four separate steps | -10.0 (-10.0 to -10.0) |" in to_markdown(runs, set())
    assert shares(runs[1:]) == []


def test_firstfault_is_only_compared_on_the_same_incidents() -> None:
    runs = [run("A", 1, 1.0, "firstfault"), run("B", 1, 1.0, "firstfault"), run("A", 1, 0.0)]

    assert [standing.agent for standing in standings(runs, {"A"})] == ["firstfault"]


def test_differences_show_their_sign_but_never_minus_zero() -> None:
    assert Interval(mean=0.3984, low=-0.1, high=1).in_points() == "+39.8 (-10.0 to +100.0)"
    assert Interval(mean=-1e-17, low=-0.0, high=0).in_points() == "+0.0 (+0.0 to +0.0)"


def test_interval_covers_the_spread_between_incidents() -> None:
    interval = confidence_interval({str(i): float(i % 2) for i in range(28)})

    # For 28 coin flips the exact interval is about 0.5 +- 1.96 * 0.5 / sqrt(28).
    assert interval.mean == 0.5
    assert interval.low == pytest.approx(0.5 - 0.185, abs=0.04)
    assert interval.high == pytest.approx(0.5 + 0.185, abs=0.04)


def test_pairing_removes_the_difference_between_easy_and_hard_incidents() -> None:
    theirs = {str(i): i / 28 for i in range(28)}
    ours = {name: value + 0.1 for name, value in theirs.items()}

    interval = paired_difference(ours, theirs)

    assert interval.low == pytest.approx(0.1)
    assert interval.high == pytest.approx(0.1)


def test_agents_must_be_compared_on_the_same_incidents() -> None:
    with pytest.raises(ValueError, match="same incidents"):
        paired_difference({"A": 1.0}, {"B": 1.0})


def test_site_shows_the_final_test_as_scored_and_with_doubtful_matches_as_wrong() -> None:
    played = {"baseline": 0.0, "baseline-with-rule": 0.6, "with-rule": 0.9, "firstfault": 0.8}
    final = [run(name, 1, score, agent) for agent, score in played.items() for name in "XY"]
    strict = [
        run.model_copy(update={"score": Score(value=run.score.value / 2)})
        for run in final
        if run.score
    ]
    again = [run("X", 1, 0.5, "firstfault-2"), run("Y", 1, 1.0, "firstfault-2")]

    flaw = Flaw(kind="incomplete", explanation="It leaves out Z.")

    site = site_results(final, again, strict, agreement=(1, 2), flaws={"X": flaw})

    assert {agent.agent: agent.score.mean for agent in site.agents} == played
    assert (site.lead.points.mean, site.strict_lead.points.mean) == (0.8, 0.4)
    assert [round(share.points.mean, 6) for share in site.lead.shares] == [0.6, 0.3, -0.1]
    assert [round(share.points.mean, 6) for share in site.strict_lead.shares] == [0.3, 0.15, -0.05]
    assert [
        (i.incident, i.baseline, i.baseline_with_rule, i.firstfault) for i in site.incidents
    ] == [
        ("X", 0.0, 0.6, 0.8),
        ("Y", 0.0, 0.6, 0.8),
    ]
    assert site.version_2 == 0.75
    assert [(part.incidents, part.firstfault) for part in (site.as_scored, site.sound)] == [
        (2, 0.8),
        (1, 0.8),
    ]
