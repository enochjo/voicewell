"""Claude Code's adapter: commands run on this machine."""

import asyncio
from collections.abc import Mapping, Sequence
from pathlib import Path

from voicewell.claude_code import Ran


class CommandStarter:
    """Keeps the ProcessStarter's promises by running each command on this machine, stopping it when too slow."""

    async def ran(
        self, command: Sequence[str], given: str, environment: Mapping[str, str], folder: Path, seconds: float
    ) -> Ran | None:
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                cwd=folder,
                env=dict(environment),
            )
        # Not installed, or not runnable: it never started.
        except OSError:
            return None
        try:
            output, _ = await asyncio.wait_for(process.communicate(given.encode()), seconds)
        except TimeoutError:
            return None
        # Too slow, or the run it was part of was stopped: it is stopped too, never left running.
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        assert process.returncode is not None
        return Ran(process.returncode, output.decode(errors="replace"))
