"""The Home shelf's port: the one way files are kept between machines and sessions (ADR 150), by the Bench and by
Group voices, so it sits below both. Its adapter and its fake sit beside it."""

from datetime import datetime
from typing import Protocol

__all__ = ["HomeShelf"]


class HomeShelf(Protocol):
    """A folder on the Home shelf: named files, each name a path of folders and a file, split by `/`. A copy may be
    handed to another process on this machine, to fetch from it what was kept before it was handed over."""

    def put(self, name: str, content: bytes) -> None:
        """Keeps `content` under `name`, replacing whatever was kept there."""
        ...

    def names(self, folder: str) -> list[str]:
        """The name of every file kept in `folder`, a path of folders ending in `/`, or in the folders inside it, in
        no particular order; none when nothing is kept there."""
        ...

    def get(self, name: str) -> bytes:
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
