"""The Home shelf port's one fake, for the session tests and the Benchmark's tests."""

import threading
from datetime import datetime

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import Kept


class FakeHomeShelf:
    """A Home shelf folder kept in memory, keeping each file at the time on `clock`. `files` holds every file kept in
    its folder, by its name; changing it is someone else changing the shelf. While `unreachable`, every ask of it
    fails, as when Tigris can't be reached. Between `hold` and `release`, each change waits, as on a slow link."""

    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self.unreachable = False
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}
        self._released = threading.Event()
        self._released.set()

    def hold(self) -> None:
        self._released.clear()

    def release(self) -> None:
        self._released.set()

    def put(self, name: str, content: bytes) -> None:
        self._reached()
        self.files[name] = content
        self._kept_at[name] = self._clock.now()

    def copy(self, name: str, to: str) -> None:
        self.put(to, self.files[name])

    def create(self, name: str, content: bytes) -> str | None:
        self._reached()
        self._released.wait()
        if name in self.files:
            return None
        self.put(name, content)
        return _version(content)

    def replace(self, name: str, content: bytes, version: str) -> str | None:
        self._reached()
        self._released.wait()
        if name not in self.files or _version(self.files[name]) != version:
            return None
        self.put(name, content)
        return _version(content)

    def delete(self, name: str, version: str) -> None:
        self._reached()
        self._released.wait()
        if name in self.files and _version(self.files[name]) == version:
            del self.files[name]

    def names(self, folder: str) -> list[str]:
        self._reached()
        return [name for name in self.files if name.startswith(folder)]

    def get(self, name: str) -> Kept:
        self._reached()
        return Kept(self.files[name], _version(self.files[name]))

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {name: self._kept_at[name] for name in self.names(folder)}

    def address(self, folder: str) -> str:
        return f"https://shelf.fake/{folder}"

    def size_in_bytes(self) -> int:
        return sum(len(content) for content in self.files.values())

    def _reached(self) -> None:
        if self.unreachable:
            raise ConnectionError("the fake Home shelf is unreachable")


def _version(content: bytes) -> str:
    """The version of a keep of `content`: as Tigris's, the same for the same content."""
    return str(hash(content))
