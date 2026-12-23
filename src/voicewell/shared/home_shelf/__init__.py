"""The Home shelf's port: the one way files are kept between machines and sessions, by the Benchmark and by
Group voices, so it sits below both. Its adapter and its fake sit beside it."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

__all__ = ["HomeShelf", "Kept"]


@dataclass(frozen=True)
class Kept:
    """A file as it was kept: its `content`, and the `version` naming that one keep of it, which a change made only if
    the file is unchanged since read names."""

    content: bytes
    version: str


class HomeShelf(Protocol):
    """A folder on the Home shelf: named files, each name a path of folders and a file, split by `/`. A copy may be
    handed to another process on this machine, to fetch from it what was kept before it was handed over."""

    def put(self, name: str, content: bytes) -> None:
        """Keeps `content` under `name`, replacing whatever was kept there."""
        ...

    def copy(self, name: str, to: str) -> None:
        """Keeps what is kept under `name` under `to` too, replacing whatever was kept there, without fetching it."""
        ...

    def create(self, name: str, content: bytes) -> str | None:
        """Keeps `content` under `name` only if nothing is kept there: the new keep's version, or None if refused."""
        ...

    def replace(self, name: str, content: bytes, version: str) -> str | None:
        """Keeps `content` under `name` only if the keep `version` is still there: the new keep's version, or None if
        refused, as when someone else changed or deleted the file since."""
        ...

    def delete(self, name: str, version: str) -> None:
        """Deletes the file under `name` only if the keep `version` is still there, else leaves the file as it is."""
        ...

    def names(self, folder: str) -> list[str]:
        """The name of every file kept in `folder`, a path of folders ending in `/`, or in the folders inside it, in
        no particular order; none when nothing is kept there."""
        ...

    def get(self, name: str) -> Kept:
        """What is kept under `name`. Asking for a name nothing is kept under is a bug, and stops the program."""
        ...

    def kept_at(self, folder: str) -> dict[str, datetime]:
        """When each file in `folder`, a path of folders ending in `/`, or in the folders inside it, was last kept,
        in UTC, by its name; none when nothing is kept there."""
        ...

    def address(self, folder: str) -> str:
        """Where another machine holding the Home shelf's keys reaches `folder`, a path of folders ending in `/`, over
        Amazon S3's protocol: the address of a file in it is this followed by the file's name."""
        ...

    def size_in_bytes(self) -> int:
        """How many bytes the whole Home shelf holds: this folder and everything kept beside it."""
        ...
