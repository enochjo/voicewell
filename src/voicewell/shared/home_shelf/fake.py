"""The Home shelf port's one fake, for tests."""

from datetime import datetime

from voicewell.shared.clock import Clock


class FakeHomeShelf:
    """A Home shelf folder kept in memory, keeping each file at the time on `clock`. `files` holds every file kept in
    its folder, by its name; changing it is someone else changing the shelf. While `unreachable`, every ask of it
    fails, as when Tigris can't be reached."""

    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self.unreachable = False
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}

    def put(self, name: str, content: bytes) -> None:
        self._reached()
        self.files[name] = content
        self._kept_at[name] = self._clock.now()

    def names(self, folder: str) -> list[str]:
        self._reached()
        return [name for name in self.files if name.startswith(folder)]

    def get(self, name: str) -> bytes:
        self._reached()
        return self.files[name]

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {name: self._kept_at[name] for name in self.names(folder)}

    def address(self, folder: str) -> str:
        return f"https://shelf.fake/{folder}"

    def _reached(self) -> None:
        if self.unreachable:
            raise ConnectionError("the fake Home shelf is unreachable")
