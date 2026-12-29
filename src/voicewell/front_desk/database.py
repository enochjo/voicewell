import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncGenerator, Generator, Sequence
from contextlib import asynccontextmanager, closing, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NewType

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.tasks import Failed, WentWrong, started, stopped, tried
from voicewell.shared.wire import read_rows

__all__ = ["AccountId", "Database", "SessionNumber"]

log = logging.getLogger(__name__)

AccountId = NewType("AccountId", int)
SessionNumber = NewType("SessionNumber", int)

_FILE_NAME = "front_desk.sqlite3"
_COPY_FOLDER = "front-desk/"
_COPY_NAME = f"{_COPY_FOLDER}{_FILE_NAME}"
_COPIED_EVERY = timedelta(minutes=1)


@dataclass(frozen=True)
class _PutBackMeanwhile(WentWrong):
    pass


@dataclass(frozen=True)
class _ChangesByOthers:
    data_version: int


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
            came_back = self._put_in_place(whole.name)
        if isinstance(came_back, _PutBackMeanwhile):
            log.warning("The Front desk's disk got its database back from another start meanwhile")
        else:
            log.warning("The Front desk's disk held no database, so it goes on from the Home shelf's copy")

    def _put_in_place(self, whole: str) -> Path | _PutBackMeanwhile:
        try:
            os.link(whole, self._path)
        except FileExistsError:
            return _PutBackMeanwhile()
        return self._path

    def read[Row](self, a: type[Row], query: str, *values: str | int) -> Sequence[Row]:
        return read_rows(self._connection.execute(query, values), a)

    @contextmanager
    def changing(self) -> Generator[sqlite3.Connection, None, None]:
        if self._connection.in_transaction:
            yield self._connection
            return
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            yield self._connection

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        copying = started(self._copying())
        try:
            yield
        finally:
            await stopped([copying])

    async def _copying(self) -> None:
        copied: int | None = None
        while True:
            now = await tried(
                self._copy_if_changed(since=copied),
                if_it_fails="Couldn't copy the Front desk's database to the Home shelf; it is tried again",
            )
            copied = copied if isinstance(now, Failed) else now
            await self._clock.sleep(_COPIED_EVERY.total_seconds())

    async def _copy_if_changed(self, *, since: int | None) -> int:
        (by_others,) = self.read(_ChangesByOthers, "PRAGMA data_version")
        now = by_others.data_version + self._connection.total_changes
        if now != since:
            await asyncio.to_thread(self._copy)
        return now

    def _copy(self) -> None:
        with closing(sqlite3.connect(self._path)) as reading:
            self._shelf.put(_COPY_NAME, reading.serialize())
