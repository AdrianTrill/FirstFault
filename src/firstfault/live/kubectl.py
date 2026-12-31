"""Reads a running cluster through kubectl. It can only list objects and logs, never change any."""

import json
import re
import subprocess
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from firstfault.live.certificates import valid_until

type Json = dict[str, Any]

# Secrets are left out on purpose, because everything collected is sent to the model.
KINDS = (
    *("deployments", "statefulsets", "daemonsets", "replicasets", "jobs", "cronjobs", "pods"),
    *("services", "ingresses", "ingressclasses", "networkpolicies", "configmaps"),
    *("resourcequotas", "limitranges", "horizontalpodautoscalers", "poddisruptionbudgets"),
    *("persistentvolumeclaims", "persistentvolumes", "storageclasses", "namespaces", "nodes"),
    *("serviceaccounts", "roles", "rolebindings", "clusterroles", "clusterrolebindings"),
    *("mutatingwebhookconfigurations", "validatingwebhookconfigurations", "endpointslices"),
    *("priorityclasses", "runtimeclasses", "replicationcontrollers"),
)
# Kinds of any other group were added by an extension, such as a certificate or a route.
GROUPS = {
    *("", "apps", "autoscaling", "batch", "policy", "apiextensions.k8s.io", "node.k8s.io"),
    *("admissionregistration.k8s.io", "apiregistration.k8s.io", "certificates.k8s.io"),
    *("coordination.k8s.io", "discovery.k8s.io", "events.k8s.io", "flowcontrol.apiserver.k8s.io"),
    *("metrics.k8s.io", "networking.k8s.io", "rbac.authorization.k8s.io", "resource.k8s.io"),
    *("scheduling.k8s.io", "storage.k8s.io", "storagemigration.k8s.io"),
}
# In these, extensions keep books about every pod.
BOOKS = re.compile(r"^(ipamhandle|blockaffinit|cilium(endpoint|identit)|.*reports?\.)")
MOST_OF_A_KIND = 500
# All that is ever printed of a secret: its name, and the certificate that every visitor gets too.
CERTIFICATES = (
    r"{range .items[*]}{.metadata.namespace} {.metadata.name} {.metadata.creationTimestamp} "
    r"{.metadata.uid} {.data.tls\.crt}{'\n'}{end}"
)
# Marks the dozens of roles that come with Kubernetes.
BUILT_IN = "kubernetes.io/bootstrapping"
SECONDS = 120
REFUSED = re.compile(r"\(Forbidden\): (\S+) is forbidden")


class ClusterError(RuntimeError):
    """kubectl could not read the cluster."""


@dataclass(frozen=True)
class Kubectl:
    context: str = ""
    # These are read one by one if the user may not list the whole cluster.
    namespaces: tuple[str, ...] = ()
    # What the user may not read.
    refused: set[str] = field(default_factory=set)

    def cluster(self) -> str:
        return self.context or self._run("config", "current-context").strip()

    def objects(self) -> list[Json]:
        found = self._list(",".join(KINDS))
        if kinds := self._extensions():
            found += _first_of_each_kind(self._get(",".join(kinds), "--all-namespaces")[0])
        found = [body for body in found if BUILT_IN not in (body["metadata"].get("labels") or {})]
        return [*found, *self._certificates()]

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

    def _certificates(self) -> Iterator[Json]:
        """Describe the secrets that hold a certificate, without what else is in them."""
        only = ("--all-namespaces", "--field-selector=type=kubernetes.io/tls")
        found = self._call("get", "secrets", *only, f"--output=jsonpath={CERTIFICATES}").stdout
        for line in found.splitlines():
            namespace, name, created, uid, *certificate = line.split(" ")
            yield {
                "kind": "Secret",
                "type": "kubernetes.io/tls",
                "metadata": {
                    "name": name,
                    "namespace": namespace,
                    "uid": uid,
                    "creationTimestamp": created,
                    "resourceVersion": uid,
                },
                "certificateValidUntil": valid_until("".join(certificate)) or "(not readable)",
            }

    def _extensions(self) -> list[str]:
        """List the kinds that don't come with Kubernetes. A broken one doesn't hide the others."""
        names = self._call("api-resources", "--verbs=list", "--output=name").stdout.split()
        return [
            name for name in names if name.partition(".")[2] not in GROUPS and not BOOKS.match(name)
        ]

    def _list(self, kinds: str) -> list[Json]:
        items, problem = self._get(kinds, "--all-namespaces")
        if problem:
            items += [
                item
                for namespace in self.namespaces
                for item in self._get(kinds, f"--namespace={namespace}")[0]
            ]
        if problem and not items:
            raise ClusterError(problem)
        # Both ways can find the same object.
        return [*{_key(item): item for item in items}.values()]

    def _get(self, kinds: str, where: str) -> tuple[list[Json], str]:
        """List what the user may see. kubectl does so even if it refuses some of the kinds."""
        result = self._call("get", kinds, where, "--output=json", "--show-managed-fields")
        self.refused.update(REFUSED.findall(result.stderr))
        items = json.loads(result.stdout)["items"] if result.stdout.strip() else []
        return items, _reason(result) if result.returncode else ""

    def _run(self, verb: str, *arguments: str) -> str:
        result = self._call(verb, *arguments)
        if result.returncode:
            raise ClusterError(_reason(result))
        return result.stdout

    def _call(self, verb: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        context = [f"--context={self.context}"] if self.context else []
        command = ["kubectl", verb, *arguments, *context]
        try:
            return subprocess.run(
                command, capture_output=True, encoding="utf-8", errors="replace", timeout=SECONDS
            )
        except FileNotFoundError as error:
            raise ClusterError("kubectl is not installed") from error
        except subprocess.TimeoutExpired as error:
            raise ClusterError(f"kubectl {verb} took more than {SECONDS} seconds") from error


def _first_of_each_kind(items: list[Json]) -> list[Json]:
    """An extension can hold any number of objects, so none may crowd out the rest."""
    seen: Counter[str] = Counter()
    kept = []
    for item in items:
        seen[item.get("kind", "")] += 1
        if seen[item.get("kind", "")] <= MOST_OF_A_KIND:
            kept.append(item)
    return kept


def _key(item: Json) -> tuple[str, str, str]:
    metadata = item["metadata"]
    return item.get("kind", ""), metadata.get("namespace", ""), metadata["name"]


def _reason(result: subprocess.CompletedProcess[str]) -> str:
    # The lines before the last one only repeat it for every attempt.
    return (result.stderr.strip() or "kubectl failed").splitlines()[-1]
