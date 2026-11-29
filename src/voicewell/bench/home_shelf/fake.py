"""The Home shelf port's one fake, for tests (ADR 39)."""

import time
from datetime import datetime
from pathlib import Path

from voicewell.clock import Clock

# How long a held fetch waits for its go before it fails, so a test that never gives one ends.
_HELD_AT_MOST_SECONDS = 60


class FakeHomeShelf:
    """A Home shelf kept in memory, keeping each file at the time on `clock`. `files` holds every file kept in the
    Bench's folder, by its name, `fetched` the name of each file fetched, once each time, and `elsewhere_bytes` how
    many bytes the rest of the Home shelf holds."""

    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self.fetched: list[str] = []
        self.elsewhere_bytes = 0
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}
        self._held: tuple[str, Path] | None = None

    def holding_fetches(self, under: str, signals: Path) -> "FakeHomeShelf":
        """This shelf, holding the same files, but holding every fetch of a file whose name starts `under`, from any
        process it is handed to: the fetch first makes the file `fetching` in the folder `signals`, then waits until
        the file `go` is there, failing after a minute without it."""
        held = FakeHomeShelf(self._clock)
        held.files, held.fetched, held._kept_at = self.files, self.fetched, self._kept_at
        held._held = (under, signals)
        return held

    def put(self, name: str, content: bytes) -> None:
        self.files[name] = content
        self._kept_at[name] = self._clock.now()

    def names(self, folder: str) -> list[str]:
        return [name for name in self.files if name.startswith(folder)]

    def get(self, name: str) -> bytes:
        if self._held is not None and name.startswith(self._held[0]):
            signals = self._held[1]
            (signals / "fetching").touch()
            for _ in range(_HELD_AT_MOST_SECONDS * 10):
                if (signals / "go").exists():
                    break
                time.sleep(0.1)
            else:
                raise AssertionError(f"Fetching {name} was held, and no go came")
        self.fetched.append(name)
        return self.files[name]

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {name: self._kept_at[name] for name in self.names(folder)}

    def delete(self, name: str) -> None:
        self.files.pop(name, None)
        self._kept_at.pop(name, None)

    def size_in_bytes(self) -> int:
        return self.elsewhere_bytes + sum(len(content) for content in self.files.values())
