"""Claude Code's one fake, for the Bench's own tests: a process starter that starts nothing."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.claude_code import Ran


@dataclass(frozen=True)
class Started:
    """One command as it would have been started: its `given` standard input, and what its `folder` held then."""

    command: tuple[str, ...]
    given: str
    environment: dict[str, str]
    folder_held: tuple[str, ...]


class FakeStarter:
    """A ProcessStarter that keeps each command it is asked to run in `started`, in order, and answers each with the
    next of `answers`, a test's: None for one that ran too long."""

    def __init__(self) -> None:
        self.answers: list[Ran | None] = []
        self.started: list[Started] = []

    async def ran(
        self, command: Sequence[str], given: str, environment: Mapping[str, str], folder: Path, seconds: float
    ) -> Ran | None:
        held = tuple(sorted(path.name for path in folder.iterdir()))  # noqa: ASYNC240 - a test's folder, read at once
        self.started.append(Started(tuple(command), given, dict(environment), held))
        return self.answers.pop(0)
