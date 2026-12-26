import contextlib
import os
import sqlite3
import threading
import uuid
from pathlib import Path

_WAIT_SECONDS = 60


def written_whole(file: Path, content: bytes) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    writing = file.with_name(f"{file.name}.writing-{os.getpid()}-{uuid.uuid4().hex}")
    writing.write_bytes(content)
    writing.rename(file)


class Remembered[V]:
    def __init__(self, file: Path, table: str, *, key: str, value: str, kind: type[V]) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(file, timeout=_WAIT_SECONDS)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(f"CREATE TABLE IF NOT EXISTS {table} ({key} PRIMARY KEY, {value} NOT NULL)")
        self._file = file
        self._kind = kind
        self._recall = f"SELECT {value} FROM {table} WHERE {key} = ?"
        self._keep = f"INSERT OR IGNORE INTO {table} ({key}, {value}) VALUES (?, ?)"
        self._opened: dict[tuple[int, int], sqlite3.Connection] = {}

    def recall(self, key: str) -> V | None:
        found = self._connection().execute(self._recall, (key,)).fetchone()
        if found is None:
            return None
        (value,) = found
        assert isinstance(value, self._kind), f"{self._file.name} kept a {type(value).__name__}"
        return value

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
