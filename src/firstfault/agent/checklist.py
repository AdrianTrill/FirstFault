"""Version 2 of the workflow: the steps are a checklist inside one conversation.

The model lists suspects, tries to prove each one wrong and weighs them against each other. Code
makes sure that no suspect is dropped without a reason and that a run never ends without a lead.
"""

from dataclasses import dataclass, field
from typing import Annotated, Literal

import duckdb
from pydantic import BaseModel, Field
from stirrup.core.models import Tool, ToolResult

from firstfault.agent.answers import MAX_SUSPECTS, Finding, Suspects
from firstfault.agent.evidence import problems


class Dropped(BaseModel):
    """A suspect that is not a root cause."""

    name: Annotated[str, Field(description="The suspect, as you listed it.")]
    verdict: Annotated[
        Literal["symptom", "unrelated"],
        Field(description="symptom: something else caused its state. unrelated: it plays no part."),
    ]
    reason: Annotated[str, Field(description="What the evidence shows, in 1-2 sentences.")]


class Conclusion(BaseModel):
    """The smallest set of root causes that explains the incident."""

    root_causes: Annotated[list[Finding], Field(min_length=1, max_length=MAX_SUSPECTS)]
    dropped: Annotated[list[Dropped], Field(description="Every other suspect you listed.")] = []
    proven: Annotated[
        bool, Field(description="False if the evidence is thin and this is only the best lead.")
    ] = True


@dataclass
class Checklist:
    """Keeps what the model has listed and concluded so far, so nothing valid is ever lost."""

    connection: duckdb.DuckDBPyConnection
    # The only names that can be right, if the benchmark gives them.
    candidates: frozenset[str] = frozenset()
    suspects: list[Finding] = field(default_factory=list)
    leads: list[Finding] = field(default_factory=list)

    def best_lead(self) -> list[Finding]:
        """What to answer if the model never concludes: its last idea, or its top suspect."""
        return self.leads or self.suspects[:1]

    def list_suspects(self) -> Tool[Suspects, None]:
        def record(listed: Suspects) -> ToolResult[None]:
            valid, found = self._sort_out(listed.suspects)
            self.suspects = valid
            if found:
                kept = ", ".join(suspect.name for suspect in valid) or "none"
                return ToolResult(content=f"{' '.join(found)} Kept: {kept}.", success=False)
            return ToolResult(content="Recorded. Now try to prove each of them wrong.")

        return Tool[Suspects, None](
            name="list_suspects",
            description="Record your suspects, most likely first. You can call it again to change "
            "the list.",
            parameters=Suspects,
            executor=record,
        )

    def name_root_causes(self) -> Tool[Conclusion, None]:
        def check(conclusion: Conclusion) -> ToolResult[None]:
            valid, found = self._sort_out(conclusion.root_causes)
            named = {cause.name for cause in conclusion.root_causes}
            dropped = {suspect.name for suspect in conclusion.dropped}
            self.leads = [cause for cause in valid if cause.name not in dropped] or self.leads
            if not self.suspects:
                found.append("List your suspects with list_suspects first.")
            if both := sorted(named & dropped):
                found.append(f"You named {', '.join(both)} as a root cause and also dropped it.")
            open_cases = [s.name for s in self.suspects if s.name not in named | dropped]
            if open_cases:
                found.append(f"Say what became of {', '.join(open_cases)}.")
            if found:
                return ToolResult(content="Not accepted. " + " ".join(found), success=False)
            return ToolResult(content="Accepted.")

        return Tool[Conclusion, None](
            name="name_root_causes",
            description="Finish the investigation with its root causes.",
            parameters=Conclusion,
            executor=check,
        )

    def _sort_out(self, findings: list[Finding]) -> tuple[list[Finding], list[str]]:
        found = {f.name: self._problems(f) for f in findings}
        valid = [finding for finding in findings if not found[finding.name]]
        return valid, [problem for own in found.values() for problem in own]

    def _problems(self, finding: Finding) -> list[str]:
        name = finding.name.rsplit("/", 1)[-1]
        if self.candidates and name not in self.candidates:
            return [f"{name!r} is not one of the candidates."]
        return problems(self.connection, finding.name, finding.citations)
