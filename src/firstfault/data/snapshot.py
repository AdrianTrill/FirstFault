"""The files of an incident that an agent may see. Everything else stays out of the sandbox."""

import shutil
from pathlib import Path

SNAPSHOT_FILES = (
    "alerts/*.json",
    # One incident keeps its alerts in this file instead of an alerts/ folder.
    "alerts_in_alerting_state_*.json",
    "metrics/*.tsv",
    "k8s_events_raw.tsv",
    "k8s_objects_raw.tsv",
    "otel_logs_raw.tsv",
    "otel_traces_raw.tsv",
)


def copy_snapshot(incident: Path, destination: Path) -> None:
    """Copy the allowed files, refusing any that a link takes outside the incident folder."""
    root = incident.resolve()
    for pattern in SNAPSHOT_FILES:
        for source in incident.glob(pattern):
            if not source.resolve().is_relative_to(root):
                raise ValueError(f"{source} links to a file outside the incident folder")
            target = destination / source.relative_to(incident)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
