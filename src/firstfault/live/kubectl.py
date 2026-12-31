"""Reads a running cluster through kubectl. It can only list objects and logs, never change any."""

import json
import re
import subprocess
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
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
    r"{.metadata.uid} {.metadata.resourceVersion} {.data.tls\.crt}{'\n'}{end}"
)
# Marks the dozens of roles that come with Kubernetes.
BUILT_IN = "kubernetes.io/bootstrapping"
SECONDS = 120
REFUSED = re.compile(r"\(Forbidden\): (\S+) is forbidden")
FAILED = re.compile(r"^(?:Error from server|error: ).*", re.MULTILINE)
# How kubectl names the parts of the API that don't answer.
SILENT = re.compile(r"([\w.-]+)/v\w+: ")


class ClusterError(RuntimeError):
    """kubectl could not read the cluster."""


@dataclass(frozen=True)
class Kubectl:
    context: str = ""
    # These are read one by one if the user may not list the whole cluster.
    namespaces: tuple[str, ...] = ()
    # What the user may not read, what took too long, and what kubectl says about other failures.
    refused: set[str] = field(default_factory=set)
    too_slow: set[str] = field(default_factory=set)
    failed: set[str] = field(default_factory=set)

    def cluster(self) -> str:
        return self.context or self._run("config", "current-context").strip()

    def objects(self) -> list[Json]:
        found = self._list(",".join(KINDS))
        added = [*_tidy(_first_of_each_kind(self._extension_objects()))]
        _tell_apart(found, added)
        found = [body for body in found if BUILT_IN not in (body["metadata"].get("labels") or {})]
        return [*found, *added, *self._certificates()]

    def saw_everything(self) -> bool:
        """Tell whether something that wasn't listed doesn't exist."""
        return not (self.refused or self.too_slow or self.failed)

    def events(self) -> list[Json]:
        return self._list("events")

    def logs(
        self, namespace: str, pod: str, *, minutes: int, lines: int, previous: bool = False
    ) -> str:
        """Read a pod's log, or what its containers wrote before their last restart.

        If one container has no log, a line that starts with "error: " takes its place.
        """
        return self._run(
            "logs",
            pod,
            f"--namespace={namespace}",
            "--all-containers",
            "--ignore-errors",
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
            namespace, name, created, uid, version, *certificate = line.split(" ")
            yield {
                "kind": "Secret",
                "type": "kubernetes.io/tls",
                "metadata": {
                    "name": name,
                    "namespace": namespace,
                    "uid": uid,
                    "creationTimestamp": created,
                    "resourceVersion": version,
                },
                "certificateValidUntil": valid_until("".join(certificate)) or "(not readable)",
            }

    def _extension_objects(self) -> list[Json]:
        """An extension that is broken or slow must not keep anybody from the rest."""
        kinds = self._extensions()
        try:
            return self._get(",".join(kinds), "--all-namespaces")[0] if kinds else []
        except ClusterError:
            self.too_slow.update(kinds)
            return []

    def _extensions(self) -> list[str]:
        """List the kinds that don't come with Kubernetes. A broken one doesn't hide the others."""
        result = self._call("api-resources", "--verbs=list", "--output=name")
        if not GROUPS.issuperset(SILENT.findall(result.stderr)):
            self.failed.add(_reason(result))
        return [
            name
            for name in result.stdout.split()
            if name.partition(".")[2] not in GROUPS and not BOOKS.match(name)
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
        problems = FAILED.findall(result.stderr) if result.returncode else []
        self.failed.update(line for line in problems if not REFUSED.search(line))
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
            done = subprocess.run(command, capture_output=True, timeout=SECONDS)
            # If subprocess decoded this, every progress bar in a log would become many lines.
            out, problem = (each.decode("utf-8", "replace") for each in (done.stdout, done.stderr))
            return subprocess.CompletedProcess(command, done.returncode, out, problem)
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


def _tidy(items: Iterable[Json]) -> Iterator[Json]:
    """Extensions shape their objects as they like. Everything else here relies on a few habits."""
    for body in items:
        # Without these, it isn't stored anywhere, but made up for every request.
        if not body["metadata"].get("uid") or not body["metadata"].get("resourceVersion"):
            continue
        for part in ("spec", "status"):
            if part in body and not isinstance(body[part], dict):
                body[part] = {"value": body[part]} if body[part] else {}
        yield body


def _tell_apart(own: Sequence[Json], added: Sequence[Json]) -> None:
    """Some extensions reuse the name of a kind, such as Service. Then its group is named too."""
    groups: defaultdict[str, set[str]] = defaultdict(set)
    for body in (*own, *added):
        groups[body["kind"]].add(group_of(body))
    for body in added:
        if len(groups[body["kind"]]) > 1:
            body["kind"] = f"{body['kind']}.{group_of(body)}"


def group_of(body: Json) -> str:
    """Name the part of Kubernetes, or the extension, that its kind belongs to."""
    return str(body.get("apiVersion", "")).rpartition("/")[0]


def _key(item: Json) -> tuple[str, str, str]:
    metadata = item["metadata"]
    return item.get("kind", ""), metadata.get("namespace", ""), metadata["name"]


def _reason(result: subprocess.CompletedProcess[str]) -> str:
    # The lines before the last one only repeat it for every attempt.
    return (result.stderr.strip() or "kubectl failed").splitlines()[-1]
