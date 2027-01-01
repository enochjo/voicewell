import asyncio
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from voicewell.hosting.database import Database
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.tasks import started, stopped, tried

__all__ = ["KeptCopy", "opened"]

log = logging.getLogger(__name__)

_FILE_NAME = "front_desk.sqlite3"
_COPY_FOLDER = "front-desk/"
_COPY_NAME = f"{_COPY_FOLDER}front_desk.sqlite3"
_COPIED_EVERY = timedelta(minutes=1)


def opened(folder: Path, shelf: HomeShelf) -> Database:
    path = folder / _FILE_NAME
    if not path.exists():
        _put_back(path, shelf)
    database = Database(path)
    _erase_older_sessions(database)
    return database


def _put_back(path: Path, shelf: HomeShelf) -> None:
    if _COPY_NAME not in shelf.names(_COPY_FOLDER):
        return
    with NamedTemporaryFile(dir=path.parent) as whole:
        whole.write(shelf.get(_COPY_NAME))
        whole.flush()
        os.fsync(whole.fileno())
        try:
            os.link(whole.name, path)
        except FileExistsError:
            log.warning("The Front desk's disk got its database back from another start meanwhile")
            return
    log.warning("The Front desk's disk held no database, so it goes on from the Home shelf's copy")


def _erase_older_sessions(database: Database) -> None:
    with database.changing() as tables:
        older = "SELECT 1 FROM sqlite_master WHERE name = 'sessions' AND sql NOT LIKE '%AUTOINCREMENT%'"
        if not database.read(older, int):
            return
        (newest,) = database.read("SELECT COALESCE(MAX(number), 0) FROM sessions", int)
        for table in ("sessions", "tabs", "start_logs"):
            tables.execute(f"DROP TABLE {table}")
        tables.execute("INSERT INTO sqlite_sequence VALUES ('sessions', ?)", newest)
    log.warning(
        "Every session up to %s, with its Receipt and log, was saved by an older Front desk and is erased", newest
    )


class KeptCopy:
    def __init__(self, database: Database, shelf: HomeShelf, clock: Clock) -> None:
        self._database = database
        self._shelf = shelf
        self._clock = clock

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        self._database.clear_the_log()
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
        now = self._database.changes
        if now != since:
            await asyncio.to_thread(lambda: self._shelf.put(_COPY_NAME, self._database.whole()))
        return now
