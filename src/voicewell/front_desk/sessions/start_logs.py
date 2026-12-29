from dataclasses import dataclass
from typing import Literal

from voicewell.front_desk.database import Database, SessionNumber

_LONGEST = 100_000


@dataclass(frozen=True)
class StartLog:
    session: SessionNumber
    log: str


class StartLogs:
    def __init__(self, database: Database) -> None:
        self._database = database
        with database.changing() as tables:
            tables.execute("CREATE TABLE IF NOT EXISTS start_logs (session INTEGER PRIMARY KEY, log TEXT NOT NULL)")

    def keep(self, session: SessionNumber, log: str) -> None:
        with self._database.changing() as tables:
            tables.execute("INSERT OR REPLACE INTO start_logs VALUES (?, ?)", (session, log[-_LONGEST:]))

    def forget(self, session: SessionNumber) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM start_logs WHERE session = ?", (session,))

    def of(self, session: SessionNumber | Literal["newest"]) -> StartLog | None:
        if session == "newest":
            kept = self._database.read(StartLog, "SELECT session, log FROM start_logs ORDER BY session DESC LIMIT 1")
        else:
            kept = self._database.read(StartLog, "SELECT session, log FROM start_logs WHERE session = ?", session)
        return next(iter(kept), None)
