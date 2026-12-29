"""Writes an investigation as one web page that works offline and sends nothing anywhere."""

from pathlib import Path

from pydantic import BaseModel

from firstfault.report.replay import Replay

# Built from web/page.html by `npm run build:page`.
TEMPLATE = Path(__file__).with_name("page.html")
PLACE = "{{investigation}}"


class Page(BaseModel):
    # What the person on call said, if anything.
    problem: str
    # Where the data comes from, such as the name of the cluster.
    source: str
    replay: Replay


def write_page(page: Page, path: Path) -> None:
    # Logs can hold anything, and a "</script>" in one of them would end the data early.
    data = page.model_dump_json().replace("<", "\\u003c")
    path.write_text(TEMPLATE.read_text("utf-8").replace(PLACE, data, 1), "utf-8")
