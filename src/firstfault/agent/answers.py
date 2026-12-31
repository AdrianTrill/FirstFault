"""The structured answers, and the check that every claim cites rows that prove it."""

import json
from typing import Annotated, Any, Self, cast

import duckdb
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    ModelWrapValidatorHandler,
    PrivateAttr,
    ValidationError,
    model_validator,
)
from stirrup.core.models import Tool, ToolResult

from firstfault.agent.evidence import CITATION, problems, quote

MAX_SUSPECTS = 5

# The model sometimes escapes quotes twice.
Text = Annotated[str, AfterValidator(lambda text: text.replace('\\"', '"'))]


class Finding(BaseModel):
    """An entity, how it caused the failures, and the rows that prove it."""

    name: Annotated[str, Field(description="The entity, as namespace/Kind/name.")]
    citations: Annotated[
        list[str], Field(description="At least one row that proves the claim, such as changes:12.")
    ]
    claim: Annotated[Text, Field(description="How it caused the failures, in 1-3 sentences.")]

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


def once(findings: list[Finding]) -> list[Finding]:
    """The model sometimes names the same entity twice."""
    first: dict[str, Finding] = {}
    for finding in findings:
        first.setdefault(finding.name, finding)
    return [*first.values()]


Findings = Annotated[
    list[Finding],
    Field(min_length=1, max_length=MAX_SUSPECTS),
    BeforeValidator(unwrap),
    AfterValidator(once),
]


class Explained(BaseModel):
    """Arguments that know what is wrong with them.

    Stirrup only tells the model that its arguments are not valid. Without the reason, it often
    sends the same ones again.
    """

    _problem: str = PrivateAttr("")

    @property
    def problem(self) -> str:
        return self._problem

    @model_validator(mode="wrap")
    @classmethod
    def _keep_the_reason(cls, data: Any, read: ModelWrapValidatorHandler[Self]) -> Self:
        try:
            return read(data)
        except ValidationError as error:
            reasons = (
                f"{'.'.join(map(str, each['loc']))}: {each['msg']}"
                for each in error.errors(include_url=False)
            )
            invalid = cast("Self", cls.model_construct())
            invalid._problem = f"Not valid. {'; '.join(reasons)}."
            return invalid


class Suspects(Explained):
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
