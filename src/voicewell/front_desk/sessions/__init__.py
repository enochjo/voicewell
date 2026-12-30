from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits import Receipt, Tabs
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.front_desk.groups import Group, Groups, MayJoin
from voicewell.front_desk.sessions.kept import FIRST_START_SECONDS, KeptSessions, Session
from voicewell.front_desk.sessions.life import (
    DID_NOT_START,
    AskedToEnd,
    Booting,
    CalledIn,
    CodeFetched,
    EndedByHand,
    Gone,
    Live,
    Loading,
    NearlyReady,
    NeverBegun,
    Over,
    Renting,
    SaidItEnded,
    Stage,
    ToldToEnd,
    ToRent,
    cost_known,
    is_on_its_way,
    may_join,
    orders,
    why_it_never_started,
)
from voicewell.front_desk.sessions.start_logs import StartLogs
from voicewell.front_desk.sessions.working import Alarms, Rentals, StartSettings, Working
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import (
    GuestKey,
    HostKey,
    KeptVoice,
    Orders,
    PageKey,
    SessionNow,
    VoiceChange,
    VoiceForgotten,
)
from voicewell.shared.keys import Key
from voicewell.shared.names import MadeName

__all__ = [
    "FIRST_START_SECONDS",
    "AllRoomsBusy",
    "OnItsWay",
    "Ready",
    "Rentals",
    "SessionOver",
    "Sessions",
    "StartFailed",
    "StartSettings",
    "YourSession",
]

_FIRST_CAP = 5


@dataclass(frozen=True)
class YourSession:
    hosting: bool
    guest_key: GuestKey
    group_name: MadeName


@dataclass(frozen=True)
class AllRoomsBusy:
    pass


type StartStage = Literal["renting", "setting_up"]


@dataclass(frozen=True)
class OnItsWay:
    session: YourSession
    stage: StartStage
    elapsed_seconds: int
    expected_seconds: int


@dataclass(frozen=True)
class Ready:
    session: YourSession
    address: str


@dataclass(frozen=True)
class StartFailed:
    why: str


@dataclass(frozen=True)
class SessionOver:
    was_live: bool


@dataclass(frozen=True)
class Listed:
    number: SessionNumber
    group_name: MadeName
    host: AccountId
    started_at: datetime


@dataclass(frozen=True)
class FailedStart:
    number: SessionNumber
    group_name: MadeName
    card: str
    started_at: datetime
    logged: str


class _CallingIn:
    def __init__(self, kept: KeptSessions, alarms: Alarms, groups: Groups) -> None:
        self._kept = kept
        self._alarms = alarms
        self._groups = groups

    def carrying(self, session_secret: Key) -> Session | None:
        return self._kept.carrying(session_secret)

    def may_have_the_code(self, session: Session) -> bool:
        return is_on_its_way(self._kept.change(session.number, CodeFetched()))

    def heard_from(self, session: Session, now: SessionNow) -> Orders | None:
        happened = CalledIn(now.haiku) if now.ended_ago is None else SaidItEnded(now.haiku, now.ended_ago)
        stage = self._kept.change(session.number, happened)
        self._alarms.ring(session.number)
        return orders(stage, now)

    def voices(self, session: Session) -> tuple[KeptVoice, ...]:
        return self._groups.voices(session.group.id)

    def change_voice(self, session: Session, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        return self._groups.change_voice(session.group.id, change)


@dataclass(frozen=True)
class _KeptCap:
    cap: int


class Sessions:
    def __init__(self, database: Database, groups: Groups, tabs: Tabs, *, rentals: Rentals, clock: Clock) -> None:
        self._database = database
        self._tabs = tabs
        self._rentals = rentals
        self._clock = clock
        self._kept = KeptSessions(database, tabs, clock)
        self._start_logs = StartLogs(database)
        self._alarms = Alarms()
        self._working = Working(self._kept, rentals, clock, alarms=self._alarms)
        self.calling_in = _CallingIn(self._kept, self._alarms, groups)
        with database.changing() as tables:
            tables.execute("CREATE TABLE IF NOT EXISTS session_cap (cap INTEGER NOT NULL)")

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        async with self._working.running():
            yield

    def start(self, host: AccountId, group: Group, host_key: HostKey) -> YourSession | AllRoomsBusy:
        with self._database.changing():
            known = self._kept.with_key(host_key)
            if known is not None:
                return _yours(known, hosting=known.host_key == host_key)
            on = self._kept.on_the_way_or_live()
            for session in on:
                if session.group.id == group.id:
                    return _yours(session, hosting=session.host_key == host_key)
            why = self._tabs.none_affordable(host)
            if why is None and len(on) >= self.cap:
                return AllRoomsBusy()
            started = self._kept.add(host, group, host_key)
            if why is not None:
                self._kept.change(started.number, NeverBegun(why))
                return _yours(started, hosting=started.host_key == host_key)
        self._working.begin(started)
        return _yours(started, hosting=started.host_key == host_key)

    def progress(self, key: PageKey) -> OnItsWay | Ready | StartFailed | SessionOver:
        session = self._kept.with_key(key)
        if session is None:
            return SessionOver(was_live=False)
        yours = _yours(session, hosting=session.host_key == key)
        stage = self._kept.stage_of(session.number)
        match stage:
            case ToRent() | Renting() | Booting():
                return self._on_its_way(session, yours, "renting")
            case Loading() | NearlyReady():
                return self._on_its_way(session, yours, "setting_up")
            case Live():
                return Ready(yours, self._rentals.address(session))
            case AskedToEnd() | ToldToEnd() | Over() | Gone():
                return _over(yours, stage)

    def _on_its_way(self, session: Session, yours: YourSession, stage: StartStage) -> OnItsWay:
        return OnItsWay(
            yours,
            stage,
            elapsed_seconds=int((self._clock.now() - session.started_at).total_seconds()),
            expected_seconds=self._kept.usual_start_seconds(),
        )

    def end(self, host_key: HostKey) -> None:
        session = self._kept.with_host_key(host_key)
        if session is not None:
            self._end(session.number)

    def may_join(self, guest_key: GuestKey) -> MayJoin | None:
        session = self._kept.with_guest_key(guest_key)
        return None if session is None else may_join(self._kept.stage_of(session.number), session.group.id)

    def receipt(self, host_key: HostKey) -> Receipt | None:
        session = self._kept.with_host_key(host_key)
        return None if session is None else self._tabs.receipt(session.number)

    def listed(self) -> tuple[Listed, ...]:
        return tuple(
            Listed(session.number, session.group.name, session.host, session.started_at)
            for session in self._kept.on_the_way_or_live()
        )

    def end_number(self, number: SessionNumber) -> bool:
        was_on = number in (session.number for session in self.listed())
        if self._kept.with_number(number) is not None:
            self._end(number)
        return was_on

    def failed_start(self, number: SessionNumber | Literal["newest"]) -> FailedStart | None:
        kept = self._start_logs.of(number)
        session = None if kept is None else self._kept.with_number(kept.session)
        if kept is None or session is None:
            return None
        cost = cost_known(self._kept.stage_of(session.number))
        assert cost is not None, "only a GPU rented logs"
        return FailedStart(
            session.number, session.group.name, card=cost.card, started_at=session.started_at, logged=kept.log
        )

    @property
    def cap(self) -> int:
        return next((kept.cap for kept in self._database.read(_KeptCap, "SELECT cap FROM session_cap")), _FIRST_CAP)

    def allow_at_most(self, cap: int) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM session_cap")
            tables.execute("INSERT INTO session_cap VALUES (?)", (cap,))

    def _end(self, number: SessionNumber) -> None:
        self._kept.change(number, EndedByHand())
        self._alarms.ring(number)


def _yours(session: Session, *, hosting: bool) -> YourSession:
    return YourSession(hosting, session.guest_key, session.group.name)


def _over(yours: YourSession, stage: Stage) -> StartFailed | SessionOver:
    if (why := why_it_never_started(stage)) is not None:
        return StartFailed(why if yours.hosting else DID_NOT_START)
    cost = cost_known(stage)
    return SessionOver(was_live=cost is not None and cost.ready_at is not None)
