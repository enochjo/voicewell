from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from voicewell.benchmark.timing import Gauges, Step
from voicewell.session.listener import Listener


@dataclass(frozen=True)
class FakeTimedGpu:
    listener: Listener
    machine: str = "a made-up Card, 4 cores"

    @contextmanager
    def steps(self) -> Generator[Callable[[], Sequence[Step]]]:
        yield lambda: [Step("hears", 0.02, 0.01)]

    @contextmanager
    def gauges(self) -> Generator[Callable[[], Gauges]]:
        yield lambda: Gauges((40.0, 60.0), 1.5)
