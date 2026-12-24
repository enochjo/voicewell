"""The record of every session, each kept with its Tab, so what a session costs always follows from how it stands."""

import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from voicewell.front_desk.credits.tabs import Tabs
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.front_desk.groups import Group, GroupId
from voicewell.front_desk.sessions.life import Live, Over, Renting, SettingUp, Stage, charged
from voicewell.gpus import SESSIONS
from voicewell.shared.clock import Clock
from voicewell.shared.wire import read_any_version, written

# The most of a start's log that is kept, its end, in characters, as the whole database is copied after changes. Guessed.
LOG_KEPT = 100_000
# How many of the most recent starts a start is expected to take as long as, and how long it is expected to take, in
# seconds, before there is any. Guessed.
RECENT_STARTS = 10
FIRST_START_SECONDS = 3 * 60


@dataclass(frozen=True)
class Session:
    """One session, held for `group` as it was named then and paid for by `host`, since the tap that started it at
    `started_at`."""

    number: SessionNumber
    # Its GPU's name on RunPod and its tunnel's on Cloudflare, and no other session's.
    name: str
    # What its GPU shows the Front desk, and what lets a Phone in as its Host's and as a Guest's.
    secret: str
    host_key: str
    guest_key: str
    host: AccountId
    group: Group
    started_at: datetime
    stage: Stage


class KeptSessions:
    """Every session ever started, kept in `database`, with its Tab in `tabs`."""

    def __init__(self, database: Database, tabs: Tabs, clock: Clock) -> None:
        self._database = database
        self._tabs = tabs
        self._clock = clock
        with database.changing() as tables:
            # `stage` is one of life's six as JSON, with its `kind`.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sessions (number INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, "
                "secret TEXT NOT NULL UNIQUE, host_key TEXT NOT NULL UNIQUE, guest_key TEXT NOT NULL UNIQUE, "
                "host INTEGER NOT NULL, group_id INTEGER NOT NULL, group_name TEXT NOT NULL, "
                "started_at TEXT NOT NULL, stage TEXT NOT NULL)"
            )
            # What the GPU of each session that isn't ready, or never was, had logged when last read.
            tables.execute("CREATE TABLE IF NOT EXISTS start_logs (session INTEGER PRIMARY KEY, log TEXT NOT NULL)")

    def add(self, host: AccountId, group: Group, host_key: str) -> Session:
        """A new session, whose GPU is to be rented, with its Tab open."""
        with self._database.changing() as tables:
            added = tables.execute(
                "INSERT INTO sessions (name, secret, host_key, guest_key, host, group_id, group_name, started_at, stage) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    SESSIONS + secrets.token_hex(8),
                    secrets.token_hex(32),
                    host_key,
                    secrets.token_urlsafe(24),
                    host,
                    group.id,
                    group.name,
                    self._clock.now().isoformat(),
                    written(Renting()),
                ),
            )
            assert added.lastrowid is not None
            number = SessionNumber(added.lastrowid)
            self._tabs.open(number, host, group.name)
            return self.numbered(number)

    def change(self, number: SessionNumber, decide: Callable[[Stage, datetime], Stage]) -> Session:
        """The one way a session changes: to what `decide` makes of how it stands and the time, both read now, with no wait
        inside, so nothing decided from an older look is ever written over what happened since. Its Host is charged by now."""
        with self._database.changing() as tables:
            session = self.numbered(number)
            now = self._clock.now()
            stage = decide(session.stage, now)
            if isinstance(stage, SettingUp | Live):
                stage = charged(stage, now, self._tabs.charge(number, stage.cost))
            if isinstance(stage, Over) and not isinstance(session.stage, Over):
                if stage.cost is None:
                    self._tabs.drop(number)
                else:
                    self._tabs.close(number, stage.cost, stage.ended_at)
            tables.execute("UPDATE sessions SET stage = ? WHERE number = ?", (written(stage), number))
            if isinstance(stage, Live):
                tables.execute("DELETE FROM start_logs WHERE session = ?", (number,))
        return replace(session, stage=stage)

    def numbered(self, number: SessionNumber) -> Session:
        """The session whose number is `number`, there for sure."""
        (session,) = self._where("number = ?", number)
        return session

    def with_key(self, key: str) -> Session | None:
        """The session whose Host or Guests' key is `key`."""
        return next(iter(self._where("? IN (host_key, guest_key)", key)), None)

    def with_host_key(self, host_key: str) -> Session | None:
        """The session whose Host key is `host_key`."""
        return next(iter(self._where("host_key = ?", host_key)), None)

    def with_guest_key(self, guest_key: str) -> Session | None:
        """The session whose Guests' key is `guest_key`."""
        return next(iter(self._where("guest_key = ?", guest_key)), None)

    def carrying(self, secret: str) -> Session | None:
        """The session whose GPU shows `secret`, until that GPU is gone."""
        return next(iter(self._where("secret = ? AND stage ->> 'kind' != 'gone'", secret)), None)

    def on_the_way_or_live(self) -> list[Session]:
        """Every session starting or live, and not to end, first started first."""
        return self._where("stage ->> 'kind' IN ('renting', 'setting_up', 'live')")

    def not_gone(self) -> list[Session]:
        """Every session that may still have a GPU or a tunnel."""
        return self._where("stage ->> 'kind' != 'gone'")

    def _where(self, condition: str, *values: str | int) -> list[Session]:
        return [
            _read(row)
            for row in self._database.read(f"SELECT * FROM sessions WHERE {condition} ORDER BY number", *values)
        ]

    def usual_start_seconds(self) -> int:
        """How long a start is expected to take, from the tap until Phones can be let in, going by the most recent ones."""
        ((average,),) = self._database.read(
            "SELECT AVG(unixepoch(ready_at) - unixepoch(started_at)) FROM (SELECT started_at, "
            "stage ->> '$.cost.ready_at' AS ready_at FROM sessions WHERE ready_at IS NOT NULL ORDER BY number DESC LIMIT ?)",
            RECENT_STARTS,
        )
        return FIRST_START_SECONDS if average is None else round(average)

    def keep_start_log(self, number: SessionNumber, log: str) -> None:
        """Keeps the end of `log`, what the GPU of a session never yet live has logged."""
        with self._database.changing() as tables:
            tables.execute("INSERT OR REPLACE INTO start_logs VALUES (?, ?)", (number, log[-LOG_KEPT:]))

    def start_log(self, number: SessionNumber | None) -> tuple[Session, str] | None:
        """The session `number`, or the newest when None, whose start's log is kept, with that log."""
        query = "SELECT session, log FROM start_logs"
        if number is None:
            kept = self._database.read(f"{query} ORDER BY session DESC LIMIT 1")
        else:
            kept = self._database.read(f"{query} WHERE session = ?", number)
        return (self.numbered(kept[0]["session"]), kept[0]["log"]) if kept else None


def _read(row: sqlite3.Row) -> Session:
    return Session(
        row["number"],
        row["name"],
        row["secret"],
        row["host_key"],
        row["guest_key"],
        row["host"],
        Group(GroupId(row["group_id"]), row["group_name"]),
        datetime.fromisoformat(row["started_at"]),
        read_any_version(row["stage"], Stage),
    )
