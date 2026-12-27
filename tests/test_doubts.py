from pathlib import Path

from firstfault.data.download import DataFolder
from firstfault.report.doubts import worst_case
from firstfault.runs import Outcome, RunRecord
from firstfault.scoring.matcher import Match
from firstfault.scoring.score import Score

TRUTH = """
groups:
  - {id: cache-1, kind: Deployment, namespace: shop, filter: [cache], root_cause: true}
"""


def run(agent: str, incident: str, name: str) -> RunRecord:
    match = Match(submitted_entity_name=name, normalized_gt_entity_id="cache-1")
    return RunRecord(
        agent=agent,
        incident=incident,
        repeat=1,
        model="fake",
        outcome=Outcome(answer="{}", finished=True),
        turns=1,
        seconds=1,
        input_tokens=0,
        output_tokens=0,
        public_cost_usd=0,
        score=Score(value=1.0, matches=(match,)),
    )


def test_worst_case_counts_unconfirmed_matches_as_wrong(tmp_path: Path) -> None:
    data = DataFolder(tmp_path)
    for incident in ("A", "B"):
        data.answer(incident).parent.mkdir(parents=True)
        data.answer(incident).write_text(TRUTH)
    confirmed, unconfirmed = "shop/Deployment/cache", "shop/Deployment/storage"
    runs = [
        *(run("baseline", incident, unconfirmed) for incident in "AB"),
        run("firstfault", "A", confirmed),
        run("firstfault", "B", unconfirmed),
    ]

    text = worst_case(runs, data, with_rule={"B"})

    assert "50.0% (0.0% to 100.0%) overall" in text
    assert "100.0% (100.0% to 100.0%) where the rule about edits doesn't apply" in text
