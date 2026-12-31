"""Runs FirstFault on one problem: it diagnoses, and never changes the cluster."""

import os
from pathlib import Path

from clients.firstfault import conductor
from clients.firstfault.investigator import investigate

SECONDS = 1700


def main() -> None:
    app = conductor.wait_for_problem()
    logs = Path(os.environ["AGENT_LOGS_DIR"]) / "firstfault"
    conductor.submit("diagnosis", investigate(app, os.environ["AGENT_API_BASE"], logs, SECONDS))


if __name__ == "__main__":
    main()
