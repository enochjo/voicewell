"""Claude Code's one fake, for the Benchmark's own tests: a process starter that starts nothing."""

from collections.abc import Callable, Mapping, Sequence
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
    next of `answers`, a test's: None for one that ran too long. A test may instead set `answering` to answer each by
    what was started, for commands started more than one at a time."""

    def __init__(self) -> None:
        self.answers: list[Ran | None] = []
        self.answering: Callable[[Started], Ran | None] | None = None
        self.started: list[Started] = []

    async def ran(
        self, command: Sequence[str], given: str, environment: Mapping[str, str], folder: Path, seconds: float
    ) -> Ran | None:
        held = tuple(sorted(path.name for path in folder.iterdir()))  # noqa: ASYNC240 - a test's folder, read at once
        started = Started(tuple(command), given, dict(environment), held)
        self.started.append(started)
        return self.answering(started) if self.answering is not None else self.answers.pop(0)
