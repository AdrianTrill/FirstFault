"""Says what containers use, which ones run short, and which pods do more than their share."""

import json
from collections.abc import Iterator, Mapping, Sequence
from itertools import groupby
from statistics import mean
from typing import Any

import duckdb
from pydantic import BaseModel

from firstfault.agent.condition import LATEST, Trouble, amount
from firstfault.agent.graph import owner_of

# From these shares of its time and of its memory on, a container runs short.
THROTTLED, ALMOST_FULL = 0.25, 0.9
# A busy pod does more than its share if it uses many times what the others use on average.
BUSY_MILLICORES, MANY_TIMES = 100, 4
MEBIBYTE = 1024**2


class Use(BaseModel, frozen=True):
    """What one container used in the last minutes, and what it may use at most."""

    ref: str
    namespace: str
    pod: str
    # The deployment or other workload that the pod belongs to.
    owner: str | None
    container: str
    cpu_millicores: int | None
    throttled_share: float | None
    memory_mib: int | None
    limits: dict[str, Any]

    def __str__(self) -> str:
        parts = []
        if self.cpu_millicores is not None:
            parts.append(f"{self.cpu_millicores}m CPU{self._limit('cpu')}")
        if self.throttled_share:
            parts.append(f"throttled in {self.throttled_share:.0%} of the time")
        if self.memory_mib is not None:
            parts.append(f"{self.memory_mib} MiB memory{self._limit('memory')}")
        return f"[{self.ref}] {self.container} uses {', '.join(parts)}"

    def _limit(self, what: str) -> str:
        return f" of at most {self.limits[what]}" if what in self.limits else ""


def read_use(connection: duckdb.DuckDBPyConnection) -> list[Use]:
    """List the containers of all pods that still exist, workload by workload."""
    rows = connection.execute(LATEST).fetchall()
    objects = {(kind, namespace, name): json.loads(body) for kind, namespace, name, _, body in rows}
    found = []
    for row_id, namespace, pod, container, *numbers in connection.execute("""
        SELECT row_id, namespace, pod, container, cpu_millicores, throttled_share, memory_mib
        FROM container_usage ORDER BY row_id""").fetchall():
        if body := objects.get(("Pod", namespace, pod)):
            found.append(
                Use(
                    ref=f"container_usage:{row_id}",
                    namespace=namespace,
                    pod=pod,
                    owner=owner_of(namespace, body, objects),
                    container=container,
                    cpu_millicores=numbers[0],
                    throttled_share=numbers[1],
                    memory_mib=numbers[2],
                    limits=_limits(body, container),
                )
            )
    return sorted(found, key=lambda use: (use.owner or "", use.container, use.pod))


def _limits(pod: Mapping[str, Any], container: str) -> dict[str, Any]:
    for each in pod["spec"]["containers"]:
        if each["name"] == container:
            return dict((each.get("resources") or {}).get("limits") or {})
    return {}


def find_shortages(uses: Sequence[Use]) -> Iterator[Trouble]:
    for use in uses:
        if (use.throttled_share or 0) >= THROTTLED:
            yield _trouble(
                use,
                f"{use.container} is throttled in {use.throttled_share:.0%} of the time, because "
                f"its CPU limit is {use.limits.get('cpu', 'not known')}",
            )
        limit = amount(use.limits.get("memory", ""))
        if limit and (use.memory_mib or 0) * MEBIBYTE >= ALMOST_FULL * limit:
            yield _trouble(
                use,
                f"{use.container} used {use.memory_mib} MiB of its memory limit of "
                f"{use.limits['memory']}",
            )
    for _, group in groupby(uses, key=lambda use: (use.owner, use.container)):
        yield from _uneven([*group])


def _uneven(siblings: Sequence[Use]) -> Iterator[Trouble]:
    """Compare the pods of a deployment. Those of other workloads often have different tasks."""
    if len(siblings) < 2 or "/Deployment/" not in (siblings[0].owner or ""):
        return
    *others, busiest = sorted(siblings, key=lambda use: use.cpu_millicores or 0)
    used = [use.cpu_millicores or 0 for use in others]
    most = busiest.cpu_millicores or 0
    if most >= BUSY_MILLICORES and most >= MANY_TIMES * max(mean(used), 1):
        yield _trouble(
            busiest,
            f"{busiest.container} uses {most}m CPU, but in the other {len(others)} pods only "
            f"{used[0]}m to {used[-1]}m",
        )


def _trouble(use: Use, text: str) -> Trouble:
    entity = f"{use.namespace}/Pod/{use.pod}"
    return Trouble(entity=entity, owner=use.owner, ref=use.ref, text=text)
