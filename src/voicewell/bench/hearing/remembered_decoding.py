"""Word decoding remembered on the Mac, shared by every checkout and every clip played at once, so a side whose code
doesn't change decoding skips most of its work."""

import contextlib
import os
import sqlite3
from pathlib import Path

# How long a clip player waits for another's write, which takes milliseconds, before failing. Guessed.
_WAIT_SECONDS = 60


class MacDecoding:
    """Decoded words kept in the file `file`, which readings played side by side, and the clips each plays at once,
    share safely."""

    def __init__(self, file: Path) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        # Set up once, before any clip player starts: two players setting it up at once may find the file locked.
        with contextlib.closing(sqlite3.connect(file, timeout=_WAIT_SECONDS)) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("CREATE TABLE IF NOT EXISTS decoded (key TEXT PRIMARY KEY, words BLOB NOT NULL)")
        self._file = file
        # A connection is never carried into a forked clip player, so each process opens its own.
        self._opened: tuple[int, sqlite3.Connection] | None = None

    def recall(self, key: str) -> bytes | None:
        found = self._connection().execute("SELECT words FROM decoded WHERE key = ?", (key,)).fetchone()
        return None if found is None else bytes(found[0])

    def keep(self, key: str, words: bytes) -> None:
        with self._connection() as connection:
            connection.execute("INSERT OR IGNORE INTO decoded (key, words) VALUES (?, ?)", (key, words))

    def _connection(self) -> sqlite3.Connection:
        if self._opened is None or self._opened[0] != os.getpid():
            connection = sqlite3.connect(self._file, timeout=_WAIT_SECONDS)
            connection.execute("PRAGMA synchronous = NORMAL")
            self._opened = (os.getpid(), connection)
        return self._opened[1]
