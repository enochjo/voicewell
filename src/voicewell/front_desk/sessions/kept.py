import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits import Tabs
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.front_desk.groups import Group, GroupId
from voicewell.front_desk.sessions.life import (
    Charged,
    Happened,
    LogRead,
    Stage,
    after,
    begun,
    bill,
    cost_so_far,
    is_live,
    is_over,
    may_still_rent,
    stage_saved,
    takes_up_a_room,
    tells_why_it_failed,
)
from voicewell.gpus import SESSIONS, Card
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, PageKey
from voicewell.shared.names import MadeName
from voicewell.shared.wire import written

_LOG_KEPT = 100_000
_RECENT_STARTS = 10
FIRST_START_SECONDS = 3 * 60


@dataclass(frozen=True)
class Session:
    number: SessionNumber
    name: str
    secret: str
    host_key: HostKey
    guest_key: GuestKey
    host: AccountId
    group: Group
    started_at: datetime


@dataclass(frozen=True)
class StartLog:
    session: Session
    logged: str


@dataclass(frozen=True)
class _Row:
    number: SessionNumber
    name: str
    secret: str
    host_key: HostKey
    guest_key: GuestKey
    host: AccountId
    group_id: GroupId
    group_name: MadeName
    started_at: datetime
    stage: str


@dataclass(frozen=True)
class _KeptStage:
    stage: str


@dataclass(frozen=True)
class _UsualStart:
    seconds: float | None


@dataclass(frozen=True)
class _KeptLog:
    session: SessionNumber
    log: str


class KeptSessions:
    def __init__(self, database: Database, tabs: Tabs, clock: Clock) -> None:
        self._database = database
        self._tabs = tabs
        self._clock = clock
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sessions (number INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, "
                "secret TEXT NOT NULL UNIQUE, host_key TEXT NOT NULL UNIQUE, guest_key TEXT NOT NULL UNIQUE, "
                "host INTEGER NOT NULL, group_id INTEGER NOT NULL, group_name TEXT NOT NULL, "
                "started_at TEXT NOT NULL, stage TEXT NOT NULL)"
            )
            tables.execute("CREATE TABLE IF NOT EXISTS start_logs (session INTEGER PRIMARY KEY, log TEXT NOT NULL)")

    def add(self, host: AccountId, group: Group, host_key: HostKey) -> Session:
        with self._database.changing() as tables:
            added = tables.execute(
                "INSERT INTO sessions (name, secret, host_key, guest_key, host, group_id, group_name, started_at, stage) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    SESSIONS + secrets.token_hex(8),
                    secrets.token_hex(32),
                    host_key,
                    GuestKey(secrets.token_urlsafe(24)),
                    host,
                    group.id,
                    group.name,
                    self._clock.now().isoformat(),
                    written(begun()),
                ),
            )
            assert added.lastrowid is not None
            number = SessionNumber(added.lastrowid)
            self._tabs.open(number, host, group.name)
            return self.numbered(number)

    def change(self, number: SessionNumber, happened: Happened) -> Stage:
        with self._database.changing() as tables:
            before, now = self.stage_of(number), self._clock.now()
            stage = after(before, happened, now)
            if (cost := cost_so_far(stage)) is not None:
                stage = after(stage, Charged(self._tabs.charge(number, cost)), now)
            if is_over(stage) and not is_over(before):
                self._settle(number, stage)
            tables.execute("UPDATE sessions SET stage = ? WHERE number = ?", (written(stage), number))
            if is_live(stage):
                tables.execute("DELETE FROM start_logs WHERE session = ?", (number,))
            if isinstance(happened, LogRead) and tells_why_it_failed(stage):
                tables.execute("INSERT OR REPLACE INTO start_logs VALUES (?, ?)", (number, happened.log[-_LOG_KEPT:]))
        return stage

    def _settle(self, number: SessionNumber, stage: Stage) -> None:
        if (owed := bill(stage)) is None:
            self._tabs.drop(number)
        else:
            self._tabs.close(number, owed.cost, owed.ended_at)

    def why_not_rent(self, number: SessionNumber, card: Card) -> str | None:
        if not may_still_rent(self.stage_of(number)):
            return "Its start was cancelled."
        return self._tabs.too_dear(number, card.dollars_per_hour)

    def stage_of(self, number: SessionNumber) -> Stage:
        (kept,) = self._database.read(_KeptStage, "SELECT stage FROM sessions WHERE number = ?", number)
        return stage_saved(kept.stage)

    def numbered(self, number: SessionNumber) -> Session:
        session = self.with_number(number)
        assert session is not None, f"no session has the number {number}"
        return session

    def with_number(self, number: SessionNumber) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE number = ?", number)

    def with_key(self, key: PageKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE ? IN (host_key, guest_key) ORDER BY number", key)

    def with_host_key(self, host_key: HostKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE host_key = ?", host_key)

    def with_guest_key(self, guest_key: GuestKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE guest_key = ?", guest_key)

    def carrying(self, secret: str) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE secret = ? AND stage ->> 'kind' != 'gone'", secret)

    def on_the_way_or_live(self) -> list[Session]:
        return [_read(row) for row in self._rows_not_gone() if takes_up_a_room(stage_saved(row.stage))]

    def not_gone(self) -> list[Session]:
        return [_read(row) for row in self._rows_not_gone()]

    def _rows_not_gone(self) -> Sequence[_Row]:
        return self._database.read(_Row, "SELECT * FROM sessions WHERE stage ->> 'kind' != 'gone' ORDER BY number")

    def _first(self, query: str, *values: str | int) -> Session | None:
        return next((_read(row) for row in self._database.read(_Row, query, *values)), None)

    def usual_start_seconds(self) -> int:
        (usual,) = self._database.read(
            _UsualStart,
            "SELECT AVG(unixepoch(ready_at) - unixepoch(started_at)) AS seconds FROM (SELECT started_at, "
            "stage ->> '$.cost.ready_at' AS ready_at FROM sessions WHERE ready_at IS NOT NULL ORDER BY number DESC LIMIT ?)",
            _RECENT_STARTS,
        )
        return FIRST_START_SECONDS if usual.seconds is None else round(usual.seconds)

    def start_log(self, number: SessionNumber | Literal["newest"]) -> StartLog | None:
        if number == "newest":
            kept = self._database.read(_KeptLog, "SELECT session, log FROM start_logs ORDER BY session DESC LIMIT 1")
        else:
            kept = self._database.read(_KeptLog, "SELECT session, log FROM start_logs WHERE session = ?", number)
        return next((StartLog(self.numbered(each.session), each.log) for each in kept), None)


def _read(row: _Row) -> Session:
    return Session(
        row.number,
        row.name,
        secret=row.secret,
        host_key=row.host_key,
        guest_key=row.guest_key,
        host=row.host,
        group=Group(row.group_id, row.group_name),
        started_at=row.started_at,
    )
