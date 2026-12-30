"""Lets the tools investigate the same broken cluster."""

import os
import shutil
import subprocess
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from firstfault.holmes.cases import Case
from firstfault.holmes.cluster import Cluster, OverloadError, SetupError
from firstfault.holmes.meter import Meter
from firstfault.holmes.tools import Tool
from firstfault.model import public_cost
from firstfault.runs import Outcome, RunRecord, RunStore

# Far more than either tool ever needs. Without it, a tool that hangs would stop the match.
LONGEST_RUN = 1200
KEPT = ("PATH", "KUBECONFIG", "LANG")


class ModelServerError(RuntimeError):
    """The model's server failed during a run that gave no answer, so the run is repeated."""


@dataclass(frozen=True)
class Match:
    cluster: Cluster
    meter: Meter
    # The tools of one round play at the same time. The next round finds the same broken cluster.
    rounds: Sequence[Sequence[Tool]]
    results: RunStore
    # What the cluster showed and what every tool did, to find out later why an answer was wrong.
    records: Path

    def play(self, case: Case) -> None:
        """Play the missing runs of one case. A setup failure is logged, and never scored."""
        rounds = [
            [
                (tool, repeat)
                for tool in tools
                for _, repeat in self.results.missing(tool.name, [case.name])
            ]
            for tools in self.rounds
        ]
        if not any(rounds):
            return
        try:
            self.cluster.break_it(case)
            self.records.mkdir(parents=True, exist_ok=True)
            (self.records / f"{case.name}.txt").write_text(self.cluster.describe(), "utf-8")
            records = [record for missing in rounds for record in self._play_round(missing, case)]
            self.cluster.check_health()
            for record in records:
                self.results.save(record)
        except (SetupError, OverloadError) as error:
            print(error, flush=True)
            self.results.log_setup_failure("cluster", case.name, 0, error)
            # The restarts would also show in every later case.
            if isinstance(error, OverloadError):
                raise
        finally:
            self.cluster.clean(case)

    def _play_round(self, missing: Sequence[tuple[Tool, int]], case: Case) -> list[RunRecord]:
        with ThreadPoolExecutor(len(missing) or 1) as pool:
            attempts = [pool.submit(self._attempt, tool, case, repeat) for tool, repeat in missing]
        return [record for attempt in attempts if (record := attempt.result())]

    def _attempt(self, tool: Tool, case: Case, repeat: int) -> RunRecord | None:
        try:
            record = self._run(tool, case, repeat)
        except ModelServerError as error:
            self.results.log_setup_failure(tool.name, case.name, repeat, error)
            return None
        ending = "answered" if record.outcome.finished else "no answer"
        print(
            f"{tool.name} {case.name} #{repeat}: {ending}, {record.turns} calls, "
            f"{record.seconds:.0f} s",
            flush=True,
        )
        return record

    def _run(self, tool: Tool, case: Case, repeat: int) -> RunRecord:
        run = f"{tool.name}-{case.name}-{repeat}"
        self.meter.forget(run)
        model = self.meter.model.name
        with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            home = Path(folder)
            start = tool.start(case, self.meter.url(run), model, home)
            clock = time.monotonic()
            said = _call(start.command, _environment(home) | start.environment, home)
            seconds = time.monotonic() - clock
            answer = tool.answer(home)
            for trace in home.glob(tool.trace):
                shutil.copy(trace, self.records / f"{run}{trace.suffix}")
        if answer is None and self.meter.failures[run]:
            raise ModelServerError
        if answer is None:
            print(f"{run} said: {said[-1000:]}", flush=True)
        calls = self.meter.calls[run]
        return RunRecord(
            agent=tool.name,
            incident=case.name,
            repeat=repeat,
            model=model,
            outcome=Outcome(answer=answer, finished=answer is not None),
            turns=len(calls),
            seconds=round(seconds, 1),
            input_tokens=sum(call.input for call in calls),
            output_tokens=sum(call.output for call in calls),
            public_cost_usd=round(public_cost(calls), 4),
        )


def _environment(home: Path) -> dict[str, str]:
    kubeconfig = str(Path.home() / ".kube" / "config")
    kept = {name: os.environ[name] for name in KEPT if name in os.environ}
    return {"KUBECONFIG": kubeconfig} | kept | {"HOME": str(home)}


def _call(command: list[str], environment: dict[str, str], home: Path) -> str:
    try:
        done = subprocess.run(
            command,
            cwd=home,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            timeout=LONGEST_RUN,
        )
    except subprocess.TimeoutExpired:
        return "it took too long"
    return done.stdout
