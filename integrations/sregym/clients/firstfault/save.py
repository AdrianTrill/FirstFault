"""Only saves what FirstFault reads, so that it can practise without a cluster. Needs no model."""

import os
from pathlib import Path

from clients.firstfault import conductor, investigator


def main() -> None:
    app = conductor.wait_for_problem()
    folder = Path(os.environ["AGENT_LOGS_DIR"]) / "saved"
    investigator.save(app, folder)
    (folder / "question.txt").write_text(investigator.question(app), "utf-8")


if __name__ == "__main__":
    main()
