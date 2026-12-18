"""The Front desk's one database: the records the Front desk keeps across restarts and deploys, each module creating
and reading its own tables, and a copy of it all kept on the Home shelf."""

import asyncio
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from voicewell.home_shelf import HomeShelf

__all__ = ["FrontDeskDatabase"]

# Where on the Home shelf the copy is kept, beside the Benchmark's and the voices' folders.
COPY_NAME = "front-desk/database.sqlite3"


class FrontDeskDatabase:
    """The database kept in the file at `path`, made there if new, which holds whatever was kept in it before this
    program started; its copy is kept on `shelf`."""

    def __init__(self, path: Path, shelf: HomeShelf) -> None:
        # Only the Front desk's one event loop thread uses it, but a copy is read for the shelf on another.
        self._connection = sqlite3.connect(path, check_same_thread=False)
        # Each change is on the disk before it is answered, so a restart loses none.
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA synchronous=FULL")
        self._shelf = shelf

    @contextmanager
    def changing(self) -> Iterator[sqlite3.Connection]:
        """The database, to read and change: every change made through it is kept together once the block ends, or
        none of them if the block fails."""
        with self._connection:
            yield self._connection

    async def keep_a_copy(self) -> None:
        """Keeps a copy of the whole database as it is now on the Home shelf, replacing the copy kept before."""
        copy = sqlite3.connect(":memory:")
        self._connection.backup(copy)
        await asyncio.to_thread(self._shelf.put, COPY_NAME, copy.serialize())
        copy.close()
