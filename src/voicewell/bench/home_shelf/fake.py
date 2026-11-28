"""The Home shelf port's one fake, for tests (ADR 39)."""

from datetime import datetime

from voicewell.clock import Clock


class FakeHomeShelf:
    """A Home shelf kept in memory, keeping each file at the time on `clock`. `files` holds every file kept in the Bench's folder, by its name, `fetched` the name of each file
    fetched, once each time, and `elsewhere_bytes` how many bytes the rest of the Home shelf holds."""

    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self.fetched: list[str] = []
        self.elsewhere_bytes = 0
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}

    def put(self, name: str, content: bytes) -> None:
        self.files[name] = content
        self._kept_at[name] = self._clock.now()

    def names(self, folder: str) -> list[str]:
        return [name for name in self.files if name.startswith(folder)]

    def get(self, name: str) -> bytes:
        self.fetched.append(name)
        return self.files[name]

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {name: self._kept_at[name] for name in self.names(folder)}

    def delete(self, name: str) -> None:
        self.files.pop(name, None)
        self._kept_at.pop(name, None)

    def size_in_bytes(self) -> int:
        return self.elsewhere_bytes + sum(len(content) for content in self.files.values())
