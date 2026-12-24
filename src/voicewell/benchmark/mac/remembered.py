"""What the Mac remembers between plays, in files of its Benchmark folder: each kept by a key, shared by every checkout,
by runs played at once and by the processes each plays at once."""

import contextlib
import os
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import cast

# How long a process waits for another's write, which takes milliseconds, before failing. Guessed.
_WAIT_SECONDS = 60


def written_whole(file: Path, content: bytes) -> None:
    """Writes `content` into `file`, whole, making its folder: a crash, or others writing it at once, never leaves half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    writing = file.with_name(f"{file.name}.writing-{os.getpid()}-{uuid.uuid4().hex}")
    writing.write_bytes(content)
    writing.rename(file)


class Remembered[V]:
    """Values kept in the file `file`, in its `table`, each by its key in the column `key` and kept in the column
    `value`: a key's value, once kept, is the value it gives back."""

    def __init__(self, file: Path, table: str, key: str, value: str) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        # Set up once, before any process playing at once starts: two setting it up at once may find the file locked.
        with contextlib.closing(sqlite3.connect(file, timeout=_WAIT_SECONDS)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(f"CREATE TABLE IF NOT EXISTS {table} ({key} PRIMARY KEY, {value} NOT NULL)")
        self._file = file
        self._recall = f"SELECT {value} FROM {table} WHERE {key} = ?"
        self._keep = f"INSERT OR IGNORE INTO {table} ({key}, {value}) VALUES (?, ?)"
        # A connection is never carried into a forked process or another thread, so each opens its own.
        self._opened: dict[tuple[int, int], sqlite3.Connection] = {}

    def recall(self, key: str) -> V | None:
        found = self._connection().execute(self._recall, (key,)).fetchone()
        return None if found is None else cast(V, found[0])

    def keep(self, key: str, value: V) -> None:
        with self._connection() as connection:
            connection.execute(self._keep, (key, value))

    def _connection(self) -> sqlite3.Connection:
        opener = (os.getpid(), threading.get_ident())
        if opener not in self._opened:
            connection = sqlite3.connect(self._file, timeout=_WAIT_SECONDS)
            connection.execute("PRAGMA synchronous = NORMAL")
            self._opened[opener] = connection
        return self._opened[opener]
