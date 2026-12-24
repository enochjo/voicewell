"""Sessions: each from its Host's tap on Start until its GPU is gone and its Receipt made. Nothing here waits on the network:
an answer says how a session stands, and the rest happens while `running`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits.tabs import Receipt, Tabs
from voicewell.front_desk.database import AccountId, Database, SessionNumber
from voicewell.front_desk.groups import Group, Groups
from voicewell.front_desk.sessions import life
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.kept import KeptSessions, Session
from voicewell.front_desk.sessions.life import Leaving, Live, Over, Renting, SettingUp
from voicewell.front_desk.sessions.working import GivenToSessions, Working
from voicewell.gpus import Gpus
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import KeptVoice, Orders, SessionNow, VoiceChange, VoiceForgotten

__all__ = [
    "AllRoomsBusy",
    "GivenToSessions",
    "OnItsWay",
    "Ready",
    "SessionOver",
    "Sessions",
    "StartFailed",
    "YourSession",
]

# The most sessions starting or live at once until the owner sets another, so a bug can't rent many GPUs before anyone
# notices. Guessed.
FIRST_CAP = 5


# What a Phone is answered of a session.


@dataclass(frozen=True)
class YourSession:
    """The session a Phone starts, waits for or is in, held for the Group named `group_name`. `hosting` it, the Phone gets in
    with the Host key it made, else with `guest_key`, which is all an Invite link carries, and works from the first moment."""

    hosting: bool
    guest_key: str
    group_name: str


@dataclass(frozen=True)
class AllRoomsBusy:
    """Nothing was started, as many sessions as may run at once already do."""


# How far a start has got: its GPU isn't running yet, or the session on it isn't ready.
type StartStage = Literal["renting", "setting_up"]


@dataclass(frozen=True)
class OnItsWay:
    """The session is starting, `elapsed_seconds` into the `expected_seconds` that recent starts took."""

    session: YourSession
    stage: StartStage
    elapsed_seconds: int
    expected_seconds: int


@dataclass(frozen=True)
class Ready:
    """The session can be reached at its Session address, `address`, and lets the Phone in with its key."""

    session: YourSession
    address: str


@dataclass(frozen=True)
class StartFailed:
    """The session never started, with `why` in words for the Host."""

    why: str


@dataclass(frozen=True)
class SessionOver:
    """No session starting or live has the key. `may_join` says that one it did let Guests into ended just now, so they may
    still become Members with it."""

    may_join: bool


# What the owner is shown.


@dataclass(frozen=True)
class LiveSession:
    """A session starting or live, held for the Group named `group_name`."""

    number: SessionNumber
    group_name: str
    host: AccountId
    started_at: datetime


@dataclass(frozen=True)
class FailedStart:
    """A session that isn't ready, or never was, with what its GPU, on a `card`, had `logged` when last read."""

    number: SessionNumber
    group_name: str
    card: str
    started_at: datetime
    logged: str


class Sessions:
    """Every session, kept in `database`: one for each of the `groups` at once, and only so many in all, each costing its
    Host what its Tab in `tabs` says. Each runs on one of the `gpus`, reached through `cloudflare`, with what is `given`."""

    def __init__(
        self,
        database: Database,
        groups: Groups,
        tabs: Tabs,
        gpus: Gpus,
        cloudflare: Cloudflare,
        clock: Clock,
        given: GivenToSessions,
    ) -> None:
        self._database = database
        self._groups = groups
        self._tabs = tabs
        self._cloudflare = cloudflare
        self._clock = clock
        self._kept = KeptSessions(database, tabs, clock)
        self._working = Working(self._kept, tabs, gpus, cloudflare, clock, given)
        with database.changing() as tables:
            # The cap the owner set, in its one row; none until they first set one.
            tables.execute("CREATE TABLE IF NOT EXISTS session_cap (cap INTEGER NOT NULL)")

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Until the block ends, rents, looks after, charges for and ends every session, those from before a restart too."""
        async with self._working.running():
            yield

    # A Phone's taps and asks.

    def start(self, host: AccountId, group: Group, host_key: str) -> YourSession | AllRoomsBusy:
        """Starts a session for `group`, which `host` pays for, or joins the one it has. `host_key` is new: asked again with
        one, it answers as at first and starts nothing. One that `host` can't afford has failed at once, taking no place."""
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
            started = self._kept.add(host, group, host_key)
            if why is not None:
                self._kept.change(started.number, lambda _stage, now: life.never_begun(now, why))
                return _yours(started, host_key)
        self._working.begin(started)
        return _yours(started, host_key)

    def progress(self, key: str) -> OnItsWay | Ready | StartFailed | SessionOver:
        """How the session whose Host or Guests' key is `key` stands."""
        session = self._kept.with_key(key)
        if session is None:
            return SessionOver(may_join=False)
        yours, now = _yours(session, key), self._clock.now()
        match session.stage:
            case Renting() | SettingUp():
                got_to = session.stage.got_to if isinstance(session.stage, SettingUp) else "rented"
                return OnItsWay(
                    yours,
                    "renting" if got_to == "rented" else "setting_up",
                    elapsed_seconds=int((now - session.started_at).total_seconds()),
                    expected_seconds=self._kept.usual_start_seconds(),
                )
            case Live():
                return Ready(yours, self._cloudflare.address(session.name))
            case Over(why=str(why)):
                # A Guest is told nothing of the Host's Credits.
                return StartFailed(why if yours.hosting else life.DID_NOT_START)
            case Leaving() | Over():
                return SessionOver(may_join=not yours.hosting and life.may_be_joined(session.stage, now))

    def end(self, host_key: str) -> None:
        """Ends the session whose Host key is `host_key`, or its start, if it isn't over. Its Host pays for nothing after now."""
        session = self._kept.with_key(host_key)
        # A Guests' key is given away in every Invite link, so ends nothing.
        if session is not None and session.host_key == host_key:
            self._end(session.number)

    def group_open_to(self, guest_key: str) -> Group | None:
        """The Group of the session whose Guests' key is `guest_key`, while they may become its Members: from when the session
        is live until a while after its end."""
        session = self._kept.with_key(guest_key)
        if session is None or session.guest_key != guest_key:
            return None
        return session.group if life.may_be_joined(session.stage, self._clock.now()) else None

    def receipt(self, host_key: str) -> Receipt | None:
        """The Receipt of the session whose Host key is `host_key`, once it is made."""
        session = self._kept.with_key(host_key)
        return self._tabs.receipt(session.number) if session is not None and session.host_key == host_key else None

    # What a session's GPU asks, as desk_link's DeskJobs says.

    def carrying(self, session_secret: str) -> Session | None:
        return self._kept.carrying(session_secret)

    def may_have_the_code(self, session: Session) -> bool:
        stage = self._kept.change(session.number, life.code_fetched).stage
        return isinstance(stage, Renting | SettingUp)

    def heard_from(self, session: Session, now: SessionNow) -> Orders:
        stage = self._kept.change(session.number, lambda stage, at: life.called_in(stage, at, now)).stage
        self._working.wake(session.number)
        return life.orders(stage)

    def voices(self, session: Session) -> tuple[KeptVoice, ...]:
        return self._groups.voices(session.group.id)

    def change_voice(self, session: Session, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        return self._groups.change_voice(session.group.id, change)

    # The owner's.

    def live(self) -> list[LiveSession]:
        """Every session starting or live, first started first."""
        return [
            LiveSession(session.number, session.group.name, session.host, session.started_at)
            for session in self._kept.on_the_way_or_live()
        ]

    def end_number(self, number: SessionNumber) -> bool:
        """Ends the session `number` as its Host would, and says whether it was starting or live. Asked from a program beside
        the running Front desk, that one sees to the rest."""
        if number not in (session.number for session in self._kept.on_the_way_or_live()):
            return False
        self._end(number)
        return True

    def failed_start(self, number: SessionNumber | None) -> FailedStart | None:
        """The session `number`, or the newest there is when None, if it isn't ready, or never was, and its GPU's log was
        read."""
        kept = self._kept.start_log(number)
        if kept is None:
            return None
        session, logged = kept
        assert not isinstance(session.stage, Renting) and session.stage.cost is not None, "only a GPU rented logs"
        return FailedStart(session.number, session.group.name, session.stage.cost.card, session.started_at, logged)

    @property
    def cap(self) -> int:
        """The most sessions that may be starting or live at once."""
        kept = self._database.read("SELECT cap FROM session_cap")
        return kept[0]["cap"] if kept else FIRST_CAP

    @cap.setter
    def cap(self, cap: int) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM session_cap")
            tables.execute("INSERT INTO session_cap VALUES (?)", (cap,))

    def _end(self, number: SessionNumber) -> None:
        self._kept.change(number, life.ended_by_hand)
        self._working.wake(number)


def _yours(session: Session, key: str) -> YourSession:
    """The session `session` to the Phone that gets in with `key`."""
    return YourSession(session.host_key == key, session.guest_key, session.group.name)
