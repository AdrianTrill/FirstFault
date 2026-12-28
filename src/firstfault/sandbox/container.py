"""Stirrup's Docker sandbox, started without a network and with one incident's allowed files."""

import asyncio
import os
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import docker
from docker.client import DockerClient
from docker.models.containers import Container
from stirrup.core.models import Tool, ToolUseCountMetadata
from stirrup.tools.code_backends.base import CodeExecutionParams, CommandResult
from stirrup.tools.code_backends.docker import DockerCodeExecToolProvider

from firstfault.data.snapshot import SNAPSHOT_FILES, copy_files

DOCKERFILE = Path(__file__).parent / "image" / "Dockerfile"
HOME = "/home/user"
# Three runs at once have to fit in the 8 GB that Docker gets.
MEMORY_LIMIT = "2500m"


class SandboxError(RuntimeError):
    """The sandbox broke, not the agent, so the run must be repeated instead of scored."""


class OfflineSandbox(DockerCodeExecToolProvider):
    def __init__(
        self,
        incident: Path,
        files: Sequence[str] = SNAPSHOT_FILES,
        *,
        memory_limit: str = MEMORY_LIMIT,
    ) -> None:
        super().__init__(DOCKERFILE, is_dockerfile=True, working_dir=HOME)
        self._incident = incident
        self._files = files
        self._memory_limit = memory_limit
        self.memory_kills = 0

    async def __aenter__(self) -> Tool[CodeExecutionParams, ToolUseCountMetadata]:
        try:
            self._temp_dir = Path(tempfile.mkdtemp(prefix="firstfault-"))
            copy_files(self._incident, self._temp_dir, self._files)
            client = self._client = docker.from_env()
            image = await self._prepare_image()
            self._container = await asyncio.to_thread(self._start, client, image, self._temp_dir)
        except BaseException:
            await self.__aexit__(None, None, None)
            raise
        return self.get_code_exec_tool(name="run_shell")

    def _start(self, client: DockerClient, image: str, files: Path) -> Container:
        return client.containers.run(
            image,
            command="tail -f /dev/null",
            detach=True,
            init=True,
            network_mode="none",
            mem_limit=self._memory_limit,
            memswap_limit=self._memory_limit,
            user=f"{os.getuid()}:{os.getgid()}",
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            environment={"HOME": HOME},
            volumes={str(files): {"bind": HOME, "mode": "rw"}},
            working_dir=HOME,
        )

    async def run_command(self, cmd: str, *, timeout: int | None = None) -> CommandResult:
        """Run a command, telling memory kills apart from timeouts.

        Both can exit with 137, which Stirrup always reports as a timeout.
        """
        result = await super().run_command(cmd, timeout=timeout)
        kills = await self._count_memory_kills()
        if kills == self.memory_kills:
            return result
        self.memory_kills = kills
        note = f"A process was killed for using more than the {self._memory_limit} memory limit."
        if result.error_kind == "timeout":
            return replace(result, error_kind="out_of_memory", stderr=note)
        return replace(result, stderr=f"{result.stderr}\n{note}".lstrip())

    async def _count_memory_kills(self) -> int:
        """Read the kernel's own counter, which also shows whether the container is still alive."""
        events = await super().run_command("cat /sys/fs/cgroup/memory.events")
        if events.exit_code != 0:
            raise SandboxError(f"The sandbox stopped responding: {events.stderr}")
        return int(dict(line.split() for line in events.stdout.splitlines())["oom_kill"])
