"""Writes the website's data files."""

from firstfault.data.download import DataFolder
from firstfault.data.load import load_incident
from firstfault.report.doubts import only_confirmed
from firstfault.report.edits import incidents_with_rule
from firstfault.report.replay import build_replay
from firstfault.report.site import site_results
from firstfault.report.summary import BASELINE, FIRSTFAULT
from firstfault.runs import RESULTS, TRANSCRIPTS
from firstfault.sandbox.database import open_locked
from firstfault.scoring.batch import matcher_agreement
from firstfault.settings import REPOSITORY

SITE_DATA = REPOSITORY / "web" / "src" / "data"


def write_site_data(run: str, results: str) -> None:
    """Export the results, and the replay of one FirstFault run such as Scenario-21-1."""
    name = run.rsplit("-", 1)[0]
    incident = DataFolder().incident(name)
    transcript = TRANSCRIPTS / results / FIRSTFAULT / f"{run}.jsonl"
    baseline = [record for record in RESULTS[results].load() if record.agent == BASELINE]
    with open_locked(load_incident(incident.snapshot, incident.databases)) as connection:
        replay = build_replay(name, transcript, connection, baseline)
    final = RESULTS["final"].load()
    with_rule = incidents_with_rule({record.incident for record in final}, DataFolder())
    numbers = site_results(
        final,
        RESULTS["development"].load(),
        with_rule,
        only_confirmed(final, DataFolder()),
        matcher_agreement(final, DataFolder()),
    )
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    (SITE_DATA / "replay.json").write_text(replay.model_dump_json(indent=1) + "\n")
    (SITE_DATA / "results.json").write_text(numbers.model_dump_json(indent=1) + "\n")
