import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from voicewell.front_desk.credits import Tabs
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.front_desk.groups import Group, GroupId
from voicewell.front_desk.sessions.life import (
    Charged,
    Happened,
    LogRead,
    RentAsked,
    Stage,
    after,
    begun,
    bill,
    bill_so_far,
    is_live,
    is_over,
    may_rent,
    may_still_rent,
    stage_saved,
    stray_may_go,
    takes_up_a_room,
    tells_why_it_failed,
)
from voicewell.front_desk.sessions.start_logs import StartLogs
from voicewell.gpus import SESSIONS, Card, MayEnd, MayRent
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, PageKey
from voicewell.shared.keys import Key
from voicewell.shared.names import MadeName
from voicewell.shared.wire import written

_RECENT_STARTS = 10
FIRST_START_SECONDS = 3 * 60


@dataclass(frozen=True)
class Session:
    number: SessionNumber
    name: str
    secret: Key
    host_key: HostKey
    guest_key: GuestKey
    host: AccountId
    group: Group
    started_at: datetime


@dataclass(frozen=True)
class _Row:
    number: SessionNumber
    name: str
    secret: Key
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


class KeptSessions:
    def __init__(self, database: Database, tabs: Tabs, clock: Clock) -> None:
        self._database = database
        self._tabs = tabs
        self._clock = clock
        self._start_logs = StartLogs(database)
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sessions (number INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, "
                "secret TEXT NOT NULL UNIQUE, host_key TEXT NOT NULL UNIQUE, guest_key TEXT NOT NULL UNIQUE, "
                "host INTEGER NOT NULL, group_id INTEGER NOT NULL, group_name TEXT NOT NULL, "
                "started_at TEXT NOT NULL, stage TEXT NOT NULL)"
            )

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
            session = self.with_number(SessionNumber(added.lastrowid))
            assert session is not None
            self._tabs.open(session.number, host, group.name)
            return session

    def change(self, number: SessionNumber, happened: Happened) -> Stage:
        with self._database.changing() as tables:
            before, now = self.stage_of(number), self._clock.now()
            stage = after(before, happened, now)
            if (so_far := bill_so_far(stage)) is not None:
                stage = after(stage, Charged(self._tabs.charge(number, so_far)), now)
            if (in_all := bill(stage)) is not None and not is_over(before):
                self._tabs.settle(number, in_all)
            tables.execute("UPDATE sessions SET stage = ? WHERE number = ?", (written(stage), number))
            if is_live(stage):
                self._start_logs.forget(number)
            if isinstance(happened, LogRead) and tells_why_it_failed(stage):
                self._start_logs.keep(number, happened.log)
        return stage

    def may_rent(self, session: Session) -> MayRent | None:
        with self._database.changing():
            may = may_rent(self.stage_of(session.number), session.name)
            self.change(session.number, RentAsked())
        return may

    def why_not_rent(self, number: SessionNumber, card: Card) -> str | None:
        if not may_still_rent(self.stage_of(number)):
            return "Its start was cancelled."
        return self._tabs.too_dear(number, card.dollars_per_hour)

    def stage_of(self, number: SessionNumber) -> Stage:
        (kept,) = self._database.read(_KeptStage, "SELECT stage FROM sessions WHERE number = ?", number)
        return stage_saved(kept.stage)

    def stray_may_go(self, gpu: str) -> MayEnd | None:
        kept = self._database.read(_KeptStage, "SELECT stage FROM sessions WHERE name = ?", gpu)
        return stray_may_go(next((stage_saved(each.stage) for each in kept), None), gpu)

    def with_number(self, number: SessionNumber) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE number = ?", number)

    def with_key(self, key: PageKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE ? IN (host_key, guest_key) ORDER BY number", key)

    def with_host_key(self, host_key: HostKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE host_key = ?", host_key)

    def with_guest_key(self, guest_key: GuestKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE guest_key = ?", guest_key)

    def carrying(self, secret: Key) -> Session | None:
        return self._first(
            "SELECT * FROM sessions WHERE secret = ? AND stage ->> 'kind' != 'gone'", secret.in_the_clear
        )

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
