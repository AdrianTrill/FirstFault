"""Version 2 of the workflow: the steps are a checklist inside one conversation.

The model lists suspects, tries to prove each one wrong and weighs them against each other. Code
makes sure that no suspect is dropped without a reason, that the model has read every row that it
cites, and that a run never ends without a lead.
"""

import json
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

import duckdb
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, model_validator
from stirrup.core.models import Tool, ToolResult

from firstfault.agent.answers import (
    MAX_SUSPECTS,
    Explained,
    Finding,
    Findings,
    Suspects,
    Text,
    once,
    unwrap,
)
from firstfault.agent.evidence import cited_in, problems


class Dropped(BaseModel):
    """A suspect that is not a root cause."""

    name: Annotated[str, Field(description="The suspect, as you listed it.")]
    verdict: Annotated[
        Literal["symptom", "unrelated"],
        Field(description="symptom: something else caused its state. unrelated: it plays no part."),
    ]
    reason: Annotated[Text, Field(description="What the evidence shows, in 1-2 sentences.")]


class Conclusion(Explained, BaseModel):
    """The smallest set of root causes that explains the incident."""

    root_causes: Findings
    dropped: Annotated[
        list[Dropped],
        Field(description="Every other suspect you listed."),
        BeforeValidator(unwrap),
    ] = []
    proven: Annotated[
        bool, Field(description="False if the evidence is thin and this is only the best lead.")
    ] = True

    @model_validator(mode="before")
    @classmethod
    def _unpack(cls, data: Any) -> Any:
        """The model often packs its whole answer into the first field: '[...], "dropped": ...'."""
        if not isinstance(data, dict) or not isinstance(text := data.get("root_causes"), str):
            return data
        for end in ("", "}"):
            try:
                packed = json.loads(f'{{"root_causes": {text}{end}')
            except ValueError:
                continue
            return {**data, **packed}
        return data


class OpenConclusion(Conclusion):
    """The root causes, unless nothing in this cluster is to blame."""

    root_causes: Annotated[
        list[Finding],
        Field(
            max_length=MAX_SUSPECTS,
            description="Usually one. Only name another if the problem would still be there after "
            "the first was put right.",
        ),
        BeforeValidator(unwrap),
        AfterValidator(once),
    ] = []
    summary: Annotated[
        Text,
        Field(
            description="The answer for somebody who reads nothing else, in 1-2 sentences: which "
            "Deployment or other object fails, in what way, and what made it fail."
        ),
    ] = ""
    instead: Annotated[
        Text,
        Field(
            description="Only if root_causes is empty: first what the logs or events complain "
            "about, if anything, then why nothing in this cluster caused it. 1-4 sentences that "
            "cite rows, such as objects:12."
        ),
    ] = ""
    check: Annotated[
        Text,
        Field(
            description="Only if proven is false: one command that would show whether this lead is "
            "right, such as kubectl exec deploy/cache -- redis-cli ping, and what it would print. "
            "You can't run it, but the person on call can."
        ),
    ] = ""
    fix: Annotated[
        Text,
        Field(
            description="What would put it right, in 1-3 sentences: what to change, and to which "
            "value that exists here. It is a suggestion, because you can't try it."
        ),
    ] = ""
    not_found: Annotated[
        list[str],
        Field(
            description="Names from the person on call that no recorded object has. Usually empty."
        ),
        BeforeValidator(unwrap),
    ] = []


@dataclass
class Checklist:
    """Keeps what the model has listed and concluded so far, so nothing valid is ever lost."""

    connection: duckdb.DuckDBPyConnection
    # The rows that the model has seen. The tools add to it.
    shown: set[str]
    # The only names that can be right, if the benchmark gives them.
    candidates: frozenset[str] = frozenset()
    form: type[Conclusion] = Conclusion
    suspects: list[Finding] = field(default_factory=list)
    leads: list[Finding] = field(default_factory=list)
    # The last conclusion about a live cluster that lacked nothing but a word about some suspects.
    draft: OpenConclusion | None = None

    def best_lead(self) -> list[Finding]:
        """What to answer if the model never concludes: its last idea, or its top suspect."""
        return self.leads or self.suspects[:1]

    def list_suspects(self) -> Tool[Suspects, None]:
        def record(listed: Suspects) -> ToolResult[None]:
            if listed.problem:
                return ToolResult(content=listed.problem, success=False)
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
            if conclusion.problem:
                return ToolResult(content=conclusion.problem, success=False)
            valid, found = self._sort_out(conclusion.root_causes)
            named = {cause.name for cause in conclusion.root_causes}
            dropped = {suspect.name for suspect in conclusion.dropped}
            self.leads = [cause for cause in valid if cause.name not in dropped] or self.leads
            if not self.suspects:
                found.append("List your suspects with list_suspects first.")
            if both := sorted(named & dropped):
                found.append(f"You named {', '.join(both)} as a root cause and also dropped it.")
            if isinstance(conclusion, OpenConclusion):
                if not conclusion.root_causes and not cited_in(conclusion.instead) & self.shown:
                    found.append("Name a root cause, or say in instead what rows show.")
                self.draft = self.draft if found else conclusion
            open_cases = [s.name for s in self.suspects if s.name not in named | dropped]
            if open_cases:
                found.append(f"Say what became of {', '.join(open_cases)}.")
            if found:
                return ToolResult(content="Not accepted. " + " ".join(found), success=False)
            return ToolResult(content="Accepted.")

        return Tool[Conclusion, None](
            name="name_root_causes",
            description="Finish the investigation with its root causes.",
            parameters=self.form,
            executor=check,
        )

    def _sort_out(self, findings: list[Finding]) -> tuple[list[Finding], list[str]]:
        """Return what can be used, without rows that the model never read, and all problems."""
        valid, found = [], []
        for finding in findings:
            read = [row for row in finding.citations if row.strip() in self.shown]
            if not self._problems(finding.name, read):
                valid.append(finding.model_copy(update={"citations": read}))
            own = self._problems(finding.name, finding.citations)
            if not own and len(read) < len(finding.citations):
                unread = ", ".join(row for row in finding.citations if row not in read)
                own = [f"{finding.name}: you haven't read {unread}. Only cite rows you have seen."]
            found += own
        return valid, found

    def _problems(self, name: str, citations: list[str]) -> list[str]:
        candidate = name.rsplit("/", 1)[-1]
        if self.candidates and candidate not in self.candidates:
            return [f"{candidate!r} is not one of the candidates."]
        return problems(self.connection, name, citations)
