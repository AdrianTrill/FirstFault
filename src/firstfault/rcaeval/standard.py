"""ITBench's standard agent on RCAEval: the same shell and sandbox, with a prompt for this data."""

from pathlib import Path

from stirrup.core.models import LLMClient

from firstfault.baseline.agent import investigate as investigate_with_shell
from firstfault.data.download import Incident
from firstfault.rcaeval.cases import read_info
from firstfault.runs import Outcome
from firstfault.transcript import Transcript

PROMPT = (Path(__file__).parent / "prompts" / "standard.txt").read_text("utf-8")
FILES = ("metrics.csv", "metrics_raw.csv", "logs.csv", "traces.csv")


async def investigate(incident: Incident, client: LLMClient, transcript: Transcript) -> Outcome:
    info = read_info(incident.snapshot)
    prompt = PROMPT.format(
        system=info.system,
        fault=f"{info.fault:%Y-%m-%d %H:%M:%S}",
        inject_time=info.inject_time,
        services=", ".join(info.candidate_services),
        example=info.candidate_services[0],
    )
    return await investigate_with_shell(incident, client, transcript, prompt, FILES)
