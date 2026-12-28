from pathlib import Path

import pytest

from conftest import ALLOWED_FILES
from firstfault.data.snapshot import SNAPSHOT_FILES, copy_files


def test_only_allowed_files_are_copied(incident: Path, tmp_path: Path) -> None:
    copy_files(incident, tmp_path, SNAPSHOT_FILES)

    copied = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*.*"))
    assert copied == ALLOWED_FILES


@pytest.mark.parametrize("link", ["otel_logs_raw.tsv", "alerts"])
def test_links_out_of_the_incident_folder_are_refused(link: str, tmp_path: Path) -> None:
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "answer.json").write_text("{}")
    incident = tmp_path / "incident"
    incident.mkdir()
    target = answers if link == "alerts" else answers / "answer.json"
    (incident / link).symlink_to(target)

    with pytest.raises(ValueError, match="outside the incident folder"):
        copy_files(incident, tmp_path / "sandbox", SNAPSHOT_FILES)
