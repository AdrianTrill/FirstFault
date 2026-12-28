"""The opponents on RCAEval: its reference agent and BARO, both with RCAEval's own code.

The reference agent gets its own prompt and tools, in the same loop as FirstFault.
"""

import asyncio
import json
from asyncio.subprocess import PIPE, Process
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from stirrup import Agent
from stirrup.core.exceptions import OutputTokenLimitError
from stirrup.core.models import LLMClient, Tool, ToolResult

from firstfault.data.download import Incident
from firstfault.harness import MAX_TURNS
from firstfault.rcaeval.cases import VERSION
from firstfault.runs import Outcome
from firstfault.transcript import Transcript

BRIDGE = Path(__file__).with_name("bridge.py")
COMMAND = ("uv", "run", "--no-project", "--with", f"RCAEval[core]=={VERSION}", "python")
# Longer than any answer of the tools, which RCAEval cuts at 8,000 characters.
LONGEST_LINE = 1_000_000

type Json = dict[str, Any]


class BridgeError(RuntimeError):
    """RCAEval's tools broke, not the agent, so the run must be repeated instead of scored."""


class Arguments(BaseModel, extra="allow"):
    """Passes arguments on unchecked, because RCAEval's tools check them."""


@dataclass
class Bridge:
    """Talks to RCAEval's tools for one case, one call at a time."""

    process: Process
    _turn: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def read(self) -> Json:
        line = await self.process.stdout.readline() if self.process.stdout else b""
        if not line:
            raise BridgeError("RCAEval's tools stopped")
        return dict(json.loads(line))

    async def call(self, tool: str, arguments: Json) -> Json:
        if self.process.stdin is None:
            raise BridgeError("RCAEval's tools take no input")
        async with self._turn:
            request = json.dumps({"tool": tool, "arguments": arguments})
            self.process.stdin.write(f"{request}\n".encode())
            await self.process.stdin.drain()
            return await self.read()


async def investigate(incident: Incident, client: LLMClient, transcript: Transcript) -> Outcome:
    async with _serve(incident.snapshot) as bridge:
        start = await bridge.read()
        tools = {spec["name"]: _tool(bridge, spec) for spec in start["tools"]}
        agent = Agent(
            client,
            "reference",
            max_turns=MAX_TURNS,
            finish_tool=tools.pop("submit"),
            tools=[*tools.values()],
            logger=transcript,
        )
        try:
            submitted, _, _ = await agent.run(start["prompt"])
        except OutputTokenLimitError:
            submitted = None
    answer = submitted.model_dump_json() if submitted else None
    return Outcome(answer=answer, finished=submitted is not None)


async def rank_with_baro(
    incident: Incident, _client: LLMClient, _transcript: Transcript
) -> Outcome:
    """BARO ranks metrics by how far they move. RCAEval reports it as the classic method."""
    async with _serve(incident.snapshot) as bridge:
        await bridge.read()
        reply = await bridge.call("rank_anomalies", {"modality": "metrics", "top_k": 100})
    ranks = [entry["name"] for entry in reply["ranked"]]
    return Outcome(answer=json.dumps({"ranks": ranks}), finished=True)


@asynccontextmanager
async def _serve(case: Path) -> AsyncIterator[Bridge]:
    process = await asyncio.create_subprocess_exec(
        *COMMAND, str(BRIDGE), str(case), stdin=PIPE, stdout=PIPE, limit=LONGEST_LINE
    )
    try:
        yield Bridge(process)
    finally:
        # Killing uv would leave its child running. Without input, both end by themselves.
        if process.stdin:
            process.stdin.close()
        await process.wait()


def _tool(bridge: Bridge, spec: Json) -> Tool[Arguments, None]:
    """Offer one of RCAEval's tools, with its own description of the arguments."""

    class Described(Arguments):
        @classmethod
        def model_json_schema(cls, *_: Any, **__: Any) -> Json:
            return dict(spec["parameters"])

    async def execute(arguments: Arguments) -> ToolResult[None]:
        reply = await bridge.call(spec["name"], arguments.model_dump())
        return ToolResult(content=json.dumps(reply), success="error" not in reply)

    return Tool[Arguments, None](
        name=spec["name"],
        description=spec["description"],
        parameters=Described,
        executor=execute,
    )
