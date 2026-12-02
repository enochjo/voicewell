"""GPU startup's fake, for tests (ADR 39)."""


class FakeGpuStartup:
    """Starts every GPU it is asked to, at once, and remembers which, so the fake of sessions' GPUs answers only from
    those."""

    def __init__(self) -> None:
        self._started: set[str] = set()

    async def start(self, gpu: str) -> None:
        self._started.add(gpu)

    def started(self, gpu: str) -> bool:
        """Whether the GPU named `gpu` has been started."""
        return gpu in self._started
