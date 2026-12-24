"""The Front desk's one database, which outlives restarts and deploys, and its copy on the Home shelf. Each module above
makes its own tables, and reads and changes them itself."""

import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager, suppress
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NewType

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf

__all__ = ["AccountId", "Database", "SessionNumber"]

log = logging.getLogger(__name__)

# What one module's records call another's. Neither is ever used again, even once what it numbered is gone.
AccountId = NewType("AccountId", int)
SessionNumber = NewType("SessionNumber", int)

# Never voicewell.sqlite3 or front-desk/database.sqlite3: those hold the records from before Voicewell started afresh, kept
# as they were.
_FILE_NAME = "front_desk.sqlite3"
_COPY_FOLDER = "front-desk/"
_COPY_NAME = f"{_COPY_FOLDER}front_desk.sqlite3"
# At most how often it is copied, so also how much a lost disk loses. Guessed.
_COPIED_EVERY = timedelta(minutes=1)


class Database:
    """The database kept in `folder` and copied to `shelf`. With none in `folder`, as on a new disk, it begins from the copy, or
    empty when there never was one. Fails when `shelf` doesn't say which, as an empty one would soon replace the copy."""

    def __init__(self, folder: Path, shelf: HomeShelf, clock: Clock) -> None:
        self._path = folder / _FILE_NAME
        self._shelf = shelf
        self._clock = clock
        if not self._path.exists():
            self._put_back()
        # Only one thread uses it, but in tests not the one that made it.
        self._connection = sqlite3.connect(self._path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode = WAL")
        # Each change is on the disk before it is answered, so a restart loses none.
        self._connection.execute("PRAGMA synchronous = FULL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        # What is deleted, such as a voice, is wiped, so no copy holds it.
        self._connection.execute("PRAGMA secure_delete = ON")

    def _put_back(self) -> None:
        """Begins from the Home shelf's copy, if there is one."""
        if _COPY_NAME not in self._shelf.names(_COPY_FOLDER):
            return
        with NamedTemporaryFile(dir=self._path.parent) as whole:
            whole.write(self._shelf.get(_COPY_NAME))
            whole.flush()
            os.fsync(whole.fileno())
            # It gets its name only once whole, and never takes it from one the owner's command, or the Front desk beside it,
            # just put back and may have changed since.
            with suppress(FileExistsError):
                os.link(whole.name, self._path)
        log.warning("The Front desk's disk held no database, so it goes on from the Home shelf's copy")

    def read(self, query: str, *values: str | int) -> list[sqlite3.Row]:
        """Every row `query` finds with `values`, each column by its name or place. Inside a `changing` block, it sees that
        block's changes."""
        return self._connection.execute(query, values).fetchall()

    @contextmanager
    def changing(self) -> Iterator[sqlite3.Connection]:
        """The database, for no one else to change until the block ends. Its changes are kept together, or none if it fails. A
        block inside another is part of it. Never wait inside one: what ran meanwhile would be part of it too."""
        if self._connection.in_transaction:
            yield self._connection
            return
        with self._connection:
            # Taken before anything is read: SQLite otherwise takes it only at the first write.
            self._connection.execute("BEGIN IMMEDIATE")
            yield self._connection

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Until the block ends, keeps the Home shelf's copy up to date, at most a minute behind."""
        copying = asyncio.create_task(self._copying())
        try:
            yield
        finally:
            copying.cancel()

    async def _copying(self) -> None:
        copied: tuple[int, int] | None = None
        while True:
            now = self._changes()
            if now != copied:
                try:
                    await asyncio.to_thread(self._copy)
                    copied = now
                except Exception:
                    log.exception("Couldn't copy the Front desk's database to the Home shelf; it is tried again")
            await self._clock.sleep(_COPIED_EVERY.total_seconds())

    def _changes(self) -> tuple[int, int]:
        """What differs once anything was changed: by the owner's command, a program of its own, or by this one."""
        ((others,),) = self.read("PRAGMA data_version")
        return others, self._connection.total_changes

    def _copy(self) -> None:
        # Through a connection of its own, so it holds whole blocks only and nobody waits for it.
        with closing(sqlite3.connect(self._path)) as reading:
            self._shelf.put(_COPY_NAME, reading.serialize())
