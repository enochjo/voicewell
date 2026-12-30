import sqlite3
from collections.abc import Generator, Sequence
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from voicewell.shared.wire import read_row

__all__ = ["Database", "Tables"]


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
    def __init__(self, path: Path) -> None:
        self._path = path
        self._connection = sqlite3.connect(path)
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = FULL")
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA secure_delete = ON")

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

    @property
    def changes(self) -> int:
        (changes_by_others,) = self.read("PRAGMA data_version", int)
        return changes_by_others + self._connection.total_changes

    def clear_the_log(self) -> None:
        self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def whole(self) -> bytes:
        with closing(sqlite3.connect(self._path)) as reading:
            return reading.serialize()


def _rows[Row](found: sqlite3.Cursor, each: type[Row]) -> list[Row]:
    rows: list[tuple[object, ...]] = found.fetchall()
    columns = [column for column, *_ in found.description]
    return [read_row(dict(zip(columns, row, strict=True)), each) for row in rows]


def _as_kept(values: Sequence[_Value]) -> Sequence[str | int | None]:
    return [value.isoformat() if isinstance(value, datetime) else value for value in values]
