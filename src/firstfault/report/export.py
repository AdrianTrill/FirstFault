"""Writes the website's data files."""

import json

from firstfault.agent.investigation import Design
from firstfault.data.download import DataFolder
from firstfault.data.load import load_incident
from firstfault.data.split import load_split
from firstfault.rcaeval import results as rcaeval
from firstfault.rcaeval.cases import CaseFolder
from firstfault.report.doubts import only_confirmed
from firstfault.report.edits import incidents_with_rule
from firstfault.report.replay import build_replay
from firstfault.report.site import site_results
from firstfault.report.summary import BASELINE
from firstfault.runs import RESULTS, TRANSCRIPTS
from firstfault.sandbox.database import open_locked
from firstfault.scoring.batch import matcher_agreement
from firstfault.settings import REPOSITORY

SITE_DATA = REPOSITORY / "web" / "src" / "data"


def write_site_data(run: str) -> None:
    """Export the results, and the replay of one development run such as Scenario-21-1."""
    name = run.rsplit("-", 1)[0]
    incident = DataFolder().incident(name)
    transcript = TRANSCRIPTS / "development" / Design.CHECKLIST / f"{run}.jsonl"
    final = RESULTS["final"].load()
    locked = load_split().locked
    played_again = [run for run in RESULTS["development"].load() if run.incident in locked]
    baseline = [record for record in final if record.agent == BASELINE]
    with open_locked(load_incident(incident.snapshot, incident.databases)) as connection:
        replay = build_replay(name, transcript, connection, baseline)
    with_rule = incidents_with_rule({record.incident for record in final}, DataFolder())
    numbers = site_results(
        final,
        played_again,
        with_rule,
        only_confirmed(final, DataFolder()),
        matcher_agreement(final, DataFolder()),
    )
    second = [
        standing.model_dump(mode="json")
        for standing in rcaeval.standings(rcaeval.RESULTS["final"].load(), CaseFolder())
    ]
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    (SITE_DATA / "replay.json").write_text(replay.model_dump_json(indent=1) + "\n")
    (SITE_DATA / "results.json").write_text(numbers.model_dump_json(indent=1) + "\n")
    (SITE_DATA / "rcaeval.json").write_text(json.dumps(second, indent=1) + "\n")
