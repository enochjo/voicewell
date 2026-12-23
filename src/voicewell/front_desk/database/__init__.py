"""The Front desk's one database: the records the Front desk keeps across restarts and deploys, each module creating
and reading its own tables, and a copy of it all kept on the Home shelf."""

import asyncio
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from voicewell.shared.home_shelf import HomeShelf

__all__ = ["FrontDeskDatabase"]

log = logging.getLogger(__name__)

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
        self._connection.row_factory = sqlite3.Row
        self._shelf = shelf

    def read(self, query: str, *values: str | int) -> list[sqlite3.Row]:
        """Every row `query` finds with `values`, each column by its name or place. Inside a `changing` block, it sees that
        block's changes."""
        return self._connection.execute(query, values).fetchall()

    @contextmanager
    def changing(self) -> Iterator[sqlite3.Connection]:
        """The database, for no one else to change until the block ends. Its changes are kept together, or none
        if it fails. A block inside another is part of it."""
        if self._connection.in_transaction:
            yield self._connection
            return
        with self._connection:
            # Taken before anything is read: SQLite otherwise takes it only at the first write.
            self._connection.execute("BEGIN IMMEDIATE")
            yield self._connection

    async def keep_a_copy(self) -> None:
        """Keeps a copy of the whole database as it is now on the Home shelf, replacing the copy kept before. One that
        can't be kept is logged and left to the next, which holds its changes too."""
        try:
            with closing(sqlite3.connect(":memory:")) as copy:
                self._connection.backup(copy)
                await asyncio.to_thread(self._shelf.put, COPY_NAME, copy.serialize())
        except Exception:
            log.exception("Couldn't keep a copy of the Front desk's database on the Home shelf")
