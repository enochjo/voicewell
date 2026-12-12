"""The Home shelf port's one fake, for the session tests and the Bench's tests."""

from datetime import datetime

from voicewell.clock import Clock


class FakeHomeShelf:
    """A Home shelf kept in memory, keeping each file at the time on `clock`. `files` holds every file kept in its
    folder, by its name."""

    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}

    def put(self, name: str, content: bytes) -> None:
        self.files[name] = content
        self._kept_at[name] = self._clock.now()

    def names(self, folder: str) -> list[str]:
        return [name for name in self.files if name.startswith(folder)]

    def get(self, name: str) -> bytes:
        return self.files[name]

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {name: self._kept_at[name] for name in self.names(folder)}

    def address(self, folder: str) -> str:
        return f"https://shelf.fake/{folder}"

    def size_in_bytes(self) -> int:
        return sum(len(content) for content in self.files.values())
