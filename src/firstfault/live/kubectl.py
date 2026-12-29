"""Reads a running cluster through kubectl. It can only list objects and logs, never change any."""

import json
import subprocess
from dataclasses import dataclass
from typing import Any

type Json = dict[str, Any]

# Secrets are left out on purpose, because everything collected is sent to the model.
KINDS = (
    "deployments,statefulsets,daemonsets,replicasets,jobs,cronjobs,pods,services,configmaps,"
    "ingresses,networkpolicies,resourcequotas,limitranges,horizontalpodautoscalers,"
    "persistentvolumeclaims,persistentvolumes,namespaces,nodes"
)
SECONDS = 120


class ClusterError(RuntimeError):
    """kubectl could not read the cluster."""


@dataclass(frozen=True)
class Kubectl:
    context: str = ""

    def objects(self) -> list[Json]:
        return self._list(KINDS)

    def events(self) -> list[Json]:
        return self._list("events")

    def logs(
        self, namespace: str, pod: str, *, minutes: int, lines: int, previous: bool = False
    ) -> str:
        """Read a pod's log, or what its containers wrote before their last restart."""
        return self._run(
            "logs",
            pod,
            f"--namespace={namespace}",
            "--all-containers",
            "--timestamps",
            f"--since={minutes}m",
            f"--tail={lines}",
            *(["--previous"] if previous else []),
        )

    def _list(self, kinds: str) -> list[Json]:
        output = self._run(
            "get", kinds, "--all-namespaces", "--output=json", "--show-managed-fields"
        )
        return list(json.loads(output)["items"])

    def _run(self, verb: str, *arguments: str) -> str:
        context = [f"--context={self.context}"] if self.context else []
        command = ["kubectl", verb, *arguments, *context]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=SECONDS)
        except FileNotFoundError as error:
            raise ClusterError("kubectl is not installed") from error
        except subprocess.TimeoutExpired as error:
            raise ClusterError(f"kubectl {verb} took more than {SECONDS} seconds") from error
        if result.returncode:
            # The lines before the last one only repeat it for every attempt.
            raise ClusterError((result.stderr.strip() or f"kubectl {verb} failed").splitlines()[-1])
        return result.stdout
