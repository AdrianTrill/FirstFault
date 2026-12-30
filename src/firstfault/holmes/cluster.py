"""Breaks things in a throwaway cluster, with HolmesGPT's own scripts, and cleans up afterwards."""

import json
import subprocess
from dataclasses import dataclass, field
from time import sleep

from firstfault.holmes.cases import Case

# Whoever creates this namespace says that everything else in the cluster may be deleted.
MARK = "throwaway"
SCRIPT_SECONDS = 600
# HolmesGPT's own tests set up every case before the first question, so each fault has minutes to
# show. Some of the scripts end before a pod has even started.
SETTLING_SECONDS = 120
# How long the cluster's own programs still write about a case that was just removed.
ECHO_SECONDS = 10
# What kind calls the only node of a cluster.
NODE = "kind-control-plane"


class SetupError(RuntimeError):
    """The cluster can't be used, or a case couldn't be set up. No tool is to blame."""


class OverloadError(RuntimeError):
    """The computer was too busy for the cluster, and the tools may have noticed."""


@dataclass
class Cluster:
    own_namespaces: frozenset[str] = field(init=False)

    def __post_init__(self) -> None:
        """Refuse other clusters: some cases delete namespaces, one of them called production."""
        self.own_namespaces = self._namespaces()
        if MARK not in self.own_namespaces:
            raise SetupError(
                "The cases create and delete namespaces. If nothing in this cluster matters, "
                f"run: kubectl create namespace {MARK}"
            )
        self.check_health()
        self._empty_logs()

    def check_health(self) -> None:
        """Only an overloaded computer makes the cluster's own programs restart.

        A tool then finds a second problem that has nothing to do with the case.
        """
        pods = json.loads(_kubectl("get", "pods", "--all-namespaces", "--output=json").stdout)
        restarted = [
            pod["metadata"]["name"]
            for pod in pods["items"]
            # One of the cases uses the namespace "default".
            if pod["metadata"]["namespace"] in self.own_namespaces - {"default"}
            and any(each["restartCount"] for each in pod["status"].get("containerStatuses", []))
        ]
        if restarted:
            raise OverloadError(f"{', '.join(restarted)} restarted. Create a new cluster.")

    def break_it(self, case: Case) -> None:
        """Set up the case, and give its fault the time to show."""
        done = _bash(case.setup, case)
        if done.returncode:
            raise SetupError(f"{case.name} could not be set up: {done.stdout[-500:]}")
        sleep(SETTLING_SECONDS)

    def describe(self) -> str:
        """What the cluster shows. A setup script can succeed without the fault being there."""
        looks = (("pods", "--output=wide"), ("events", "--sort-by=.lastTimestamp"))
        return "\n".join(_kubectl("get", *look, "--all-namespaces").stdout for look in looks)

    def clean(self, case: Case) -> None:
        """Leave nothing behind that the next investigation could stumble over."""
        _bash(case.cleanup, case)
        for name in self._namespaces() - self.own_namespaces:
            _kubectl("delete", "pods", "--all", f"--namespace={name}", "--force")
            _kubectl("delete", "namespace", name, "--timeout=600s")
        _kubectl("delete", "events", "--all", "--all-namespaces")
        if left := self._namespaces() - self.own_namespaces:
            raise SetupError(f"{case.name} left {', '.join(sorted(left))} behind")
        sleep(ECHO_SECONDS)
        self._empty_logs()

    def _empty_logs(self) -> None:
        """The cluster's own programs log every case by name, and a tool may read that."""
        script = "find /var/log/pods -name '*.log*' -exec truncate --size=0 {} +"
        done = _run("docker", "exec", NODE, "sh", "-c", script)
        if done.returncode:
            raise SetupError(f"Can't empty the logs of {NODE}: {done.stderr.strip()[-500:]}")

    def _namespaces(self) -> frozenset[str]:
        found = _kubectl("get", "namespaces", "--output=json")
        if found.returncode:
            raise SetupError(f"Can't read the cluster: {found.stderr.strip()[-500:]}")
        return frozenset(item["metadata"]["name"] for item in json.loads(found.stdout)["items"])


def _bash(script: str, case: Case) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["bash", "-c", script],
            cwd=case.folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            timeout=SCRIPT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(script, 1, f"it took over {SCRIPT_SECONDS} seconds")


def _kubectl(*arguments: str) -> subprocess.CompletedProcess[str]:
    return _run("kubectl", *arguments)


def _run(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, encoding="utf-8")
