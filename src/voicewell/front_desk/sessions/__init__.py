import itertools
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP
from typing import Literal

from voicewell.front_desk.credits import Cents, Receipt, Tabs
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.front_desk.groups import Group, Groups
from voicewell.front_desk.sessions import life
from voicewell.front_desk.sessions.kept import FIRST_START_SECONDS, KeptSessions, Session
from voicewell.front_desk.sessions.life import Leaving, Live, Over, Renting, SettingUp
from voicewell.front_desk.sessions.working import Alarms, Rentals, StartSettings, Working
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import (
    GuestKey,
    HostKey,
    KeptVoice,
    Orders,
    SessionKey,
    SessionNow,
    SessionSecret,
    VoiceChange,
    VoiceForgotten,
)
from voicewell.shared.speech_models import CTC, LLM, SpeechModels

__all__ = [
    "FIRST_START_SECONDS",
    "AllRoomsBusy",
    "Hosting",
    "OnItsWay",
    "Ready",
    "Rentals",
    "SessionOver",
    "Sessions",
    "SpeechModelsOffered",
    "StartFailed",
    "StartSettings",
    "Visiting",
    "YourSession",
]

_FIRST_CAP = 5


@dataclass(frozen=True)
class Hosting:
    host_key: HostKey
    guest_key: GuestKey
    group_name: str


@dataclass(frozen=True)
class Visiting:
    guest_key: GuestKey
    group_name: str


type YourSession = Hosting | Visiting


@dataclass(frozen=True)
class PricedSpeechModels:
    speech_models: SpeechModels
    hourly_price: str | None


@dataclass(frozen=True)
class SpeechModelsOffered:
    usual: SpeechModels
    pairs: tuple[PricedSpeechModels, ...]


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
    group_name: str
    host: AccountId
    started_at: datetime


@dataclass(frozen=True)
class FailedStart:
    number: SessionNumber
    group_name: str
    card: str
    started_at: datetime
    logged: str


class _CallingIn:
    def __init__(self, kept: KeptSessions, alarms: Alarms, groups: Groups) -> None:
        self._kept = kept
        self._alarms = alarms
        self._groups = groups

    def carrying(self, session_secret: SessionSecret) -> Session | None:
        return self._kept.carrying(session_secret)

    def may_have_the_code(self, session: Session) -> bool:
        stage = self._kept.change(session.number, life.CodeFetched()).stage
        return isinstance(stage, Renting | SettingUp)

    def heard_from(self, session: Session, now: SessionNow) -> Orders | None:
        stage = self._kept.change(session.number, life.CalledIn(now)).stage
        self._alarms.ring(session.number)
        return life.orders(stage, now)

    def voices(self, session: Session) -> tuple[KeptVoice, ...]:
        return self._groups.voices(session.group.id)

    def change_voice(self, session: Session, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        return self._groups.change_voice(session.group.id, change)


class Sessions:
    def __init__(self, database: Database, groups: Groups, tabs: Tabs, *, rentals: Rentals, clock: Clock) -> None:
        self._database = database
        self._tabs = tabs
        self._rentals = rentals
        self._clock = clock
        self._kept = KeptSessions(database, tabs, clock)
        self._alarms = Alarms()
        self._working = Working(self._kept, rentals, clock, alarms=self._alarms)
        self.calling_in = _CallingIn(self._kept, self._alarms, groups)
        with database.changing() as tables:
            tables.execute("CREATE TABLE IF NOT EXISTS session_cap (cap INTEGER NOT NULL)")

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        async with self._working.running():
            yield

    def start(
        self, host: AccountId, group: Group, host_key: HostKey, *, speech_models: SpeechModels
    ) -> YourSession | AllRoomsBusy:
        with self._database.changing():
            known = self._kept.with_key(host_key)
            if known is not None:
                return _yours(known, host_key)
            on = self._kept.on_the_way_or_live()
            for session in on:
                if session.group.id == group.id:
                    return _yours(session, session.guest_key)
            why = self._tabs.none_affordable(host)
            if why is None and len(on) >= self.cap:
                return AllRoomsBusy()
            started = self._kept.add(host, group, host_key, speech_models=speech_models)
            if why is not None:
                self._kept.change(started.number, life.NeverBegun(why))
                return _yours(started, host_key)
        self._working.begin(started)
        return _yours(started, host_key)

    async def speech_models_offered(self) -> SpeechModelsOffered:
        pairs = [SpeechModels(ctc, llm) for ctc, llm in itertools.product(CTC, LLM)]
        prices = await self._rentals.expected_prices(pairs)
        return SpeechModelsOffered(
            usual=SpeechModels(),
            pairs=tuple(
                PricedSpeechModels(pair, None if price is None else str(Cents.rounded(price * 100, ROUND_HALF_UP)))
                for pair, price in zip(pairs, prices, strict=True)
            ),
        )

    def progress(self, key: SessionKey) -> OnItsWay | Ready | StartFailed | SessionOver:
        session = self._kept.with_key(key)
        if session is None:
            return SessionOver(was_live=False)
        yours = _yours(session, key)
        match session.stage:
            case Renting() | SettingUp():
                got_to = session.stage.got_to if isinstance(session.stage, SettingUp) else "rented"
                return OnItsWay(
                    yours,
                    "renting" if got_to == "rented" else "setting_up",
                    elapsed_seconds=int((self._clock.now() - session.started_at).total_seconds()),
                    expected_seconds=self._kept.usual_start_seconds(session.speech_models),
                )
            case Live():
                return Ready(yours, self._rentals.address(session))
            case Over(why=str(why)):
                return StartFailed(why if isinstance(yours, Hosting) else life.DID_NOT_START)
            case Leaving(cost=cost) | Over(cost=cost):
                return SessionOver(was_live=cost is not None and cost.ready_at is not None)

    def end(self, host_key: HostKey) -> None:
        session = self._kept.with_host_key(host_key)
        if session is not None:
            self._end(session.number)

    def group_open_to(self, guest_key: GuestKey) -> Group | None:
        session = self._kept.with_guest_key(guest_key)
        return session.group if session is not None and isinstance(session.stage, Live) else None

    def receipt(self, host_key: HostKey) -> Receipt | None:
        session = self._kept.with_host_key(host_key)
        return None if session is None else self._tabs.receipt(session.number)

    def listed(self) -> tuple[Listed, ...]:
        return tuple(
            Listed(session.number, session.group.name, session.host, session.started_at)
            for session in self._kept.on_the_way_or_live()
        )

    def end_number(self, number: SessionNumber) -> bool:
        if number not in (session.number for session in self.listed()):
            return False
        self._end(number)
        return True

    def failed_start(self, number: SessionNumber | Literal["newest"]) -> FailedStart | None:
        log = self._kept.start_log(number)
        if log is None:
            return None
        session = log.session
        assert not isinstance(session.stage, Renting), "only a GPU rented logs"
        assert session.stage.cost is not None, "only a GPU rented logs"
        return FailedStart(session.number, session.group.name, session.stage.cost.card, session.started_at, log.logged)

    @property
    def cap(self) -> int:
        return next(iter(self._database.read("SELECT cap FROM session_cap", int)), _FIRST_CAP)

    @cap.setter
    def cap(self, cap: int) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM session_cap")
            tables.execute("INSERT INTO session_cap VALUES (?)", cap)

    def _end(self, number: SessionNumber) -> None:
        self._kept.change(number, life.EndedByHand())
        self._alarms.ring(number)


def _yours(session: Session, key: SessionKey) -> YourSession:
    if session.host_key == key:
        return Hosting(session.host_key, session.guest_key, session.group.name)
    return Visiting(session.guest_key, session.group.name)
