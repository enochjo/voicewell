import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncGenerator, Generator, Sequence
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import NewType

from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.tasks import started, stopped, tried
from voicewell.shared.wire import read_row

__all__ = ["AccountId", "Database", "SessionNumber", "Tables"]

log = logging.getLogger(__name__)

AccountId = NewType("AccountId", int)
SessionNumber = NewType("SessionNumber", int)

_FILE_NAME = "front_desk.sqlite3"
_COPY_FOLDER = "front-desk/"
_COPY_NAME = f"{_COPY_FOLDER}front_desk.sqlite3"
_COPIED_EVERY = timedelta(minutes=1)


type _Value = str | int | datetime | None


class Tables:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def execute(self, query: str, *values: _Value) -> int:
        return self._connection.execute(query, _as_kept(values)).rowcount

    def added[Row](self, query: str, each: type[Row], *values: _Value) -> Row:
        (row,) = _rows(self._connection.execute(query, _as_kept(values)), each)
        return row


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

    def read[Row](self, query: str, each: type[Row], *values: _Value) -> list[Row]:
        return _rows(self._connection.execute(query, _as_kept(values)), each)

    @contextmanager
    def changing(self) -> Generator[Tables, None, None]:
        if self._connection.in_transaction:
            yield Tables(self._connection)
            return
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            yield Tables(self._connection)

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
            copied = now or copied
            await self._clock.sleep(_COPIED_EVERY.total_seconds())

    async def _copy_if_changed(self, *, since: int | None) -> int:
        (changes_by_others,) = self.read("PRAGMA data_version", int)
        now = changes_by_others + self._connection.total_changes
        if now != since:
            await asyncio.to_thread(self._copy)
        return now

    def _copy(self) -> None:
        with closing(sqlite3.connect(self._path)) as reading:
            self._shelf.put(_COPY_NAME, reading.serialize())


def _rows[Row](found: sqlite3.Cursor, each: type[Row]) -> list[Row]:
    rows: list[tuple[object, ...]] = found.fetchall()
    columns = [column for column, *_ in found.description]
    return [read_row(dict(zip(columns, row, strict=True)), each) for row in rows]


def _as_kept(values: Sequence[_Value]) -> Sequence[str | int | None]:
    return [value.isoformat() if isinstance(value, datetime) else value for value in values]
