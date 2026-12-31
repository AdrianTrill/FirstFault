"""Plays one fault with the tools apart, to see if they disturbed each other in the rematch.

FirstFault comes first, because it leaves no traces: it only reads. Then HolmesGPT follows, one run
after another. After each step, the restarts of all containers are written down.
"""

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from subprocess import run

from clients.firstfault import conductor
from clients.firstfault.rematch import REPEATS, firstfault, holmesgpt, play

RESTARTS = (
    "{range .items[*]}{.metadata.namespace}/{.metadata.name} "
    "{.status.containerStatuses[*].restartCount} "
    "{.status.containerStatuses[*].lastState.terminated.reason}{'\\n'}{end}"
)


def note_restarts(file: Path) -> None:
    command = ["kubectl", "get", "pods", "--all-namespaces", f"--output=jsonpath={RESTARTS}"]
    file.write_text(run(command, capture_output=True, text=True).stdout, "utf-8")


def main() -> None:
    app = conductor.wait_for_problem()
    logs = Path(os.environ["AGENT_LOGS_DIR"]) / "rematch"
    logs.mkdir()
    (logs / "app.json").write_text(json.dumps(app, indent=1), "utf-8")
    base = os.environ["AGENT_API_BASE"].rstrip("/")
    note_restarts(logs / "restarts-0-before.txt")
    with ProcessPoolExecutor(REPEATS) as together:
        for repeat in range(1, REPEATS + 1):
            together.submit(play, firstfault, app, base, repeat, logs)
    note_restarts(logs / "restarts-1-after-firstfault.txt")
    for repeat in range(1, REPEATS + 1):
        with ProcessPoolExecutor(1) as alone:
            alone.submit(play, holmesgpt, app, base, repeat, logs)
        note_restarts(logs / f"restarts-2-after-holmesgpt-{repeat}.txt")
    conductor.submit("diagnosis", "")


if __name__ == "__main__":
    main()
