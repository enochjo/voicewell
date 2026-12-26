import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NewType

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.tasks import started, stopped

__all__ = ["AccountId", "Database", "SessionNumber"]

log = logging.getLogger(__name__)

AccountId = NewType("AccountId", int)
SessionNumber = NewType("SessionNumber", int)

_FILE_NAME = "front_desk.sqlite3"
_COPY_FOLDER = "front-desk/"
_COPY_NAME = f"{_COPY_FOLDER}front_desk.sqlite3"
_COPIED_EVERY = timedelta(minutes=1)


class Database:
    def __init__(self, folder: Path, shelf: HomeShelf, clock: Clock) -> None:
        self._path = folder / _FILE_NAME
        self._shelf = shelf
        self._clock = clock
        if not self._path.exists():
            self._put_back()
        self._connection = sqlite3.connect(self._path)
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = FULL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA secure_delete = ON")

    def _put_back(self) -> None:
        if _COPY_NAME not in self._shelf.names(_COPY_FOLDER):
            return
        with NamedTemporaryFile(dir=self._path.parent) as whole:
            whole.write(self._shelf.get(_COPY_NAME))
            whole.flush()
            os.fsync(whole.fileno())
            try:
                os.link(whole.name, self._path)
            except FileExistsError:
                log.warning("The Front desk's disk got its database back from another start meanwhile")
                return
        log.warning("The Front desk's disk held no database, so it goes on from the Home shelf's copy")

    def read(self, query: str, *values: str | int) -> list[sqlite3.Row]:
        found = self._connection.execute(query, values)
        return [sqlite3.Row(found, row) for row in found.fetchall()]

    @contextmanager
    def changing(self) -> Iterator[sqlite3.Connection]:
        if self._connection.in_transaction:
            yield self._connection
            return
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            yield self._connection

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        copying = started(self._copying())
        try:
            yield
        finally:
            await stopped([copying])

    async def _copying(self) -> None:
        copied: tuple[int, int] | None = None
        while True:
            try:
                now = self._changes()
                if now != copied:
                    await asyncio.to_thread(self._copy)
                    copied = now
            except Exception:
                log.exception("Couldn't copy the Front desk's database to the Home shelf; it is tried again")
            await self._clock.sleep(_COPIED_EVERY.total_seconds())

    def _changes(self) -> tuple[int, int]:
        ((others,),) = self.read("PRAGMA data_version")
        return others, self._connection.total_changes

    def _copy(self) -> None:
        with closing(sqlite3.connect(self._path)) as reading:
            self._shelf.put(_COPY_NAME, reading.serialize())
