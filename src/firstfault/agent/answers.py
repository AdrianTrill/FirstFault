"""The structured answers, and the check that every claim cites rows that prove it."""

import json
from typing import Annotated, Any

import duckdb
from pydantic import BaseModel, BeforeValidator, Field, model_validator
from stirrup.core.models import Tool, ToolResult

from firstfault.agent.evidence import CITATION, problems, quote

MAX_SUSPECTS = 5


class Finding(BaseModel):
    """An entity, how it caused the failures, and the rows that prove it."""

    name: Annotated[str, Field(description="The entity, as namespace/Kind/name.")]
    citations: Annotated[
        list[str], Field(description="At least one row that proves the claim, such as changes:12.")
    ]
    claim: Annotated[str, Field(description="How it caused the failures, in 1-3 sentences.")]

    @model_validator(mode="before")
    @classmethod
    def _accept_rows_cited_in_the_claim(cls, data: Any) -> Any:
        """The model often cites rows only in its text, which proves the claim just as well."""
        if isinstance(data, dict) and not data.get("citations"):
            cited = [match.group() for match in CITATION.finditer(str(data.get("claim")))]
            return {**data, "citations": list(dict.fromkeys(cited))}
        return data


def unwrap(given: Any) -> Any:
    """The model often sends a whole list as text."""
    return json.loads(given) if isinstance(given, str) else given


Findings = Annotated[
    list[Finding], Field(min_length=1, max_length=MAX_SUSPECTS), BeforeValidator(unwrap)
]


class Suspects(BaseModel):
    """The suspects, most likely first."""

    suspects: Findings


class Diagnosis(BaseModel):
    """The smallest set of root causes that explains the incident."""

    root_causes: Annotated[list[Finding], Field(min_length=1)]


def name_root_causes(connection: duckdb.DuckDBPyConnection) -> Tool[Diagnosis, None]:
    def check(answer: Diagnosis) -> ToolResult[None]:
        return _check(connection, answer.root_causes)

    return Tool[Diagnosis, None](
        name="name_root_causes",
        description="Finish the investigation with its root causes.",
        parameters=Diagnosis,
        executor=check,
    )


def _check(connection: duckdb.DuckDBPyConnection, findings: list[Finding]) -> ToolResult[None]:
    found = [problem for f in findings for problem in problems(connection, f.name, f.citations)]
    if found:
        return ToolResult(content="Not accepted. " + " ".join(found), success=False)
    return ToolResult(content="Accepted.")


def to_official_answer(connection: duckdb.DuckDBPyConnection, findings: list[Finding]) -> str:
    """Write the answer in the benchmark's own JSON format, quoting the cited rows as evidence."""
    factors = [
        {
            "name": finding.name,
            "reasoning": finding.claim,
            "evidence": quote(connection, finding.citations),
        }
        for finding in findings
    ]
    return json.dumps({"contributing_factors": factors}, indent=2)
