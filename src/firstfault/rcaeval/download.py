"""Gets the cases with RCAEval's own tool, which numbers them and keeps their answers apart."""

import shutil
import subprocess

from firstfault.rcaeval.cases import VERSION, CaseFolder
from firstfault.rcaeval.split import SIZES, load_split

EXPORT = ("uvx", "--from", f"RCAEval[agent]=={VERSION}", "rcaeval-agent", "export")


def download_cases(folder: CaseFolder) -> None:
    """Fetch the four sets one by one, and keep only the cases that were drawn."""
    split = load_split()
    drawn = {*split.development, *split.locked}
    tasks, originals = folder.root / "tasks", folder.root / "data"
    folder.root.mkdir(parents=True, exist_ok=True)
    for name in SIZES:
        if not (tasks / name).exists():
            command = [*EXPORT, "--dataset", name, "--out", tasks.name]
            subprocess.run(command, cwd=folder.root, check=True)
        for case in (tasks / name / "cases").iterdir():
            if case.name not in drawn:
                shutil.rmtree(case)
    # Their folders are named after the answers.
    shutil.rmtree(originals, ignore_errors=True)
