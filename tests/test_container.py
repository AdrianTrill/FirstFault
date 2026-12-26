"""Proof that the baseline's sandbox reaches neither the internet nor the answers.

These tests need a running Docker and fail without one, so the proof can't be skipped unnoticed.
"""

from collections.abc import AsyncIterator
from pathlib import Path

import docker
import pytest

from conftest import ALLOWED_FILES, EVIDENCE, SECRET
from firstfault.sandbox.container import OfflineSandbox, SandboxError

pytestmark = pytest.mark.anyio

CONNECT = """python - <<'EOF'
import socket
for host in ("1.1.1.1", "huggingface.co", "host.docker.internal"):
    try:
        socket.create_connection((host, 443), timeout=5)
        print("reached", host)
    except OSError as error:
        print(error.strerror)
EOF"""

VERSIONS = """-c '
import sys
from importlib.metadata import version
print(sys.prefix, *(version(name) for name in ("drain3", "numpy", "pandas")))'"""


@pytest.fixture(scope="module")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="module")
async def sandbox(incident: Path) -> AsyncIterator[OfflineSandbox]:
    provider = OfflineSandbox(incident)
    async with provider:
        yield provider


async def test_neither_the_internet_nor_the_host_is_reachable(sandbox: OfflineSandbox) -> None:
    attempts = (await sandbox.run_command(CONNECT)).stdout.splitlines()

    assert attempts[0] == "Network is unreachable"
    assert len(attempts) == 3
    assert not any(attempt.startswith("reached") for attempt in attempts)


async def test_answers_are_nowhere_in_the_container(sandbox: OfflineSandbox) -> None:
    search = f"grep -rlE '{SECRET}|{EVIDENCE}' / --exclude-dir=proc --exclude-dir=sys | sort"

    found = (await sandbox.run_command(search)).stdout.splitlines()

    assert found == [f"/home/user/{name}" for name in ALLOWED_FILES]


async def test_packages_match_the_rules_page(sandbox: OfflineSandbox) -> None:
    python = await sandbox.run_command(f"python {VERSIONS}")
    python3 = await sandbox.run_command(f"python3 {VERSIONS}")

    assert python.stdout == python3.stdout == "/usr/local 0.9.11 2.4.5 3.0.3\n"


async def test_memory_kills_are_not_reported_as_timeouts(incident: Path) -> None:
    sandbox = OfflineSandbox(incident, memory_limit="64m")
    async with sandbox:
        whole = await sandbox.run_command("python -c \"b'x' * 10**9\"")
        partial = await sandbox.run_command("python -c \"b'x' * 10**9\"; echo still running")
        slow = await sandbox.run_command("sleep 5", timeout=1)

    assert whole.error_kind == "out_of_memory"
    assert "64m memory limit" in whole.stderr
    assert (partial.error_kind, partial.stdout) == (None, "still running\n")
    assert "64m memory limit" in partial.stderr
    assert slow.error_kind == "timeout"
    assert sandbox.memory_kills == 2


async def test_a_dead_container_stops_the_run(incident: Path) -> None:
    sandbox = OfflineSandbox(incident)
    async with sandbox as run_shell:
        assert run_shell.name == "run_shell"
        docker.from_env().containers.get(sandbox.container_id).kill()
        with pytest.raises(SandboxError):
            await sandbox.run_command("ls")
