"""The structured answers that end each step. Code checks them before a step may end."""

import json
from typing import Annotated, Any, Literal

import duckdb
from pydantic import BaseModel, Field, model_validator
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


class Suspects(BaseModel):
    """The suspects, most likely first."""

    suspects: Annotated[list[Finding], Field(min_length=1, max_length=MAX_SUSPECTS)]


class Verdict(BaseModel):
    """The result of testing one suspect."""

    verdict: Annotated[
        Literal["root_cause", "symptom", "unrelated"],
        Field(
            description="root_cause: the claim holds and nothing else explains it. symptom: it is "
            "affected, but something else caused that. unrelated: it plays no part."
        ),
    ]
    reasoning: Annotated[str, Field(description="What the evidence shows, in 1-3 sentences.")]
    caused_by: Annotated[str, Field(description="For a symptom, the entity behind it.")] = ""


class Diagnosis(BaseModel):
    """The smallest set of root causes that explains the incident."""

    root_causes: Annotated[list[Finding], Field(min_length=1)]


def list_suspects(connection: duckdb.DuckDBPyConnection) -> Tool[Suspects, None]:
    def check(answer: Suspects) -> ToolResult[None]:
        return _check(connection, answer.suspects)

    return Tool[Suspects, None](
        name="list_suspects",
        description="End this step with the list of suspects.",
        parameters=Suspects,
        executor=check,
    )


def give_verdict() -> Tool[Verdict, None]:
    return Tool[Verdict, None](
        name="give_verdict",
        description="End this step with your verdict on the suspect.",
        parameters=Verdict,
        executor=lambda _: ToolResult(content="Recorded."),
    )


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
