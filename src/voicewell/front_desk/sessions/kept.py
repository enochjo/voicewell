import logging
import secrets
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits import Tabs
from voicewell.front_desk.ids import SessionNumber
from voicewell.front_desk.sessions.life import (
    CalledIn,
    Gone,
    Happened,
    Live,
    Over,
    Rented,
    Renting,
    SettingUp,
    Stage,
    begun,
    start_limit_minutes,
    told_of_credits,
)
from voicewell.gpus import SESSIONS, Card
from voicewell.hosting.database import Database
from voicewell.hosting.groups import AccountId, Group, GroupId
from voicewell.hosting.letting_in import make_keys
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey, SessionKeys, SessionSecret
from voicewell.shared.speech_models import ModelSize, SpeechModels
from voicewell.shared.wire import kind_of, read_any_version, written

log = logging.getLogger(__name__)

_LOG_KEPT = 100_000
_RECENT_STARTS = 10
FIRST_START_SECONDS = 3 * 60


@dataclass(frozen=True)
class Session:
    number: SessionNumber
    name: str
    secret: SessionSecret
    keys: SessionKeys
    host: AccountId
    group: Group
    started_at: datetime
    stage: Stage
    speech_models: SpeechModels


@dataclass(frozen=True)
class StartLog:
    session: Session
    logged: str


@dataclass(frozen=True)
class _SessionRow:
    number: SessionNumber
    name: str
    secret: SessionSecret
    host_key: HostKey
    guest_key: GuestKey
    host: AccountId
    group_id: GroupId
    group_name: str
    started_at: datetime
    stage: str
    ctc: ModelSize
    llm: ModelSize

    def session(self) -> Session:
        return Session(
            self.number,
            self.name,
            self.secret,
            SessionKeys(self.host_key, self.guest_key),
            self.host,
            Group(self.group_id, self.group_name),
            self.started_at,
            read_any_version(self.stage, Stage),
            SpeechModels(self.ctc, self.llm),
        )


@dataclass(frozen=True)
class _LogRow:
    session: SessionNumber
    log: str


@dataclass(frozen=True)
class _UsualStart:
    seconds: float | None


class KeptSessions:
    def __init__(self, database: Database, tabs: Tabs, clock: Clock) -> None:
        self._database = database
        self._tabs = tabs
        self._clock = clock
        with database.changing() as tables:
            self._erase_those_numbered_before_numbers_were_kept()
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sessions (number INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, "
                "secret TEXT NOT NULL UNIQUE, host_key TEXT NOT NULL UNIQUE, guest_key TEXT NOT NULL UNIQUE, "
                "host INTEGER NOT NULL, group_id INTEGER NOT NULL, group_name TEXT NOT NULL, "
                "started_at TEXT NOT NULL, stage TEXT NOT NULL, ctc TEXT NOT NULL, llm TEXT NOT NULL)"
            )
            tables.execute("CREATE TABLE IF NOT EXISTS start_logs (session INTEGER PRIMARY KEY, log TEXT NOT NULL)")

    def _erase_those_numbered_before_numbers_were_kept(self) -> None:
        with self._database.changing() as tables:
            older = "SELECT 1 FROM sqlite_master WHERE name = 'sessions' AND sql NOT LIKE '%AUTOINCREMENT%'"
            if not self._database.read(older, int):
                return
            (newest,) = self._database.read("SELECT COALESCE(MAX(number), 0) FROM sessions", int)
            tables.execute("DROP TABLE sessions")
            tables.execute("DELETE FROM start_logs")
            tables.execute("INSERT INTO sqlite_sequence VALUES ('sessions', ?)", newest)
            self._tabs.erase()
        log.warning("Every session up to %s, saved by an older Front desk, is erased with its Receipt and log", newest)

    def add(self, host: AccountId, group: Group, host_key: HostKey, *, speech_models: SpeechModels) -> Session:
        keys = make_keys(host_key)
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO sessions (name, secret, host_key, guest_key, host, group_id, group_name, started_at, stage, "
                "ctc, llm) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                SESSIONS + secrets.token_hex(8),
                secrets.token_hex(32),
                keys.host_key,
                keys.guest_key,
                host,
                group.id,
                group.name,
                self._clock.now(),
                written(begun()),
                speech_models.ctc,
                speech_models.llm,
            )
            (session,) = self._every("SELECT * FROM sessions WHERE host_key = ?", host_key)
            self._tabs.open(session.number, host, group.name, speech_models=speech_models)
            return session

    def change(self, number: SessionNumber, happened: Happened) -> Session:
        with self._database.changing() as tables:
            session = self.numbered(number)
            now = self._clock.now()
            if isinstance(happened, Rented):
                self._tabs.hear(number, happened.gpu)
            if isinstance(happened, CalledIn):
                self._tabs.hear(number, happened.said.haiku)
            stage = happened.changes(session.stage, now)
            if isinstance(stage, SettingUp | Live):
                stage = told_of_credits(stage, now, self._tabs.charge(number))
            if isinstance(stage, Over):
                self._tabs.close(number, live_at=stage.live_at, ended_at=stage.ended_at)
            tables.execute("UPDATE sessions SET stage = ? WHERE number = ?", written(stage), number)
            if isinstance(stage, Live):
                tables.execute("DELETE FROM start_logs WHERE session = ?", number)
        return replace(session, stage=stage)

    def why_not_rent(self, number: SessionNumber, card: Card) -> str | None:
        session = self.numbered(number)
        if not isinstance(session.stage, Renting):
            return "Its start was cancelled."
        first_minutes = start_limit_minutes(session.speech_models)
        return self._tabs.why_too_dear(session.host, card, first_minutes=first_minutes)

    def numbered(self, number: SessionNumber) -> Session:
        (session,) = self._every("SELECT * FROM sessions WHERE number = ?", number)
        return session

    def with_key(self, key: SessionKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE ? IN (host_key, guest_key) ORDER BY number", key)

    def with_host_key(self, host_key: HostKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE host_key = ?", host_key)

    def with_guest_key(self, guest_key: GuestKey) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE guest_key = ?", guest_key)

    def carrying(self, secret: SessionSecret) -> Session | None:
        return self._first("SELECT * FROM sessions WHERE secret = ? AND stage ->> 'kind' != ?", secret, kind_of(Gone))

    def on_the_way_or_live(self) -> list[Session]:
        return self._every(
            "SELECT * FROM sessions WHERE stage ->> 'kind' IN (?, ?, ?) ORDER BY number",
            *map(kind_of, (Renting, SettingUp, Live)),
        )

    def not_gone(self) -> list[Session]:
        return self._every("SELECT * FROM sessions WHERE stage ->> 'kind' != ? ORDER BY number", kind_of(Gone))

    def _first(self, query: str, *values: str) -> Session | None:
        return next(iter(self._every(query, *values)), None)

    def _every(self, query: str, *values: str | int) -> list[Session]:
        return [row.session() for row in self._database.read(query, _SessionRow, *values)]

    def usual_start_seconds(self, speech_models: SpeechModels) -> int:
        (usual,) = self._database.read(
            "SELECT AVG(unixepoch(live_at) - unixepoch(started_at)) AS seconds FROM (SELECT started_at, "
            "stage ->> 'live_at' AS live_at FROM sessions WHERE live_at IS NOT NULL AND ctc = ? AND llm = ? "
            "ORDER BY number DESC LIMIT ?)",
            _UsualStart,
            speech_models.ctc,
            speech_models.llm,
            _RECENT_STARTS,
        )
        return round(_first_start_seconds(speech_models) if usual.seconds is None else usual.seconds)

    def keep_start_log(self, number: SessionNumber, log: str) -> None:
        with self._database.changing() as tables:
            tables.execute("INSERT OR REPLACE INTO start_logs VALUES (?, ?)", number, log[-_LOG_KEPT:])

    def start_log(self, number: SessionNumber | Literal["newest"]) -> StartLog | None:
        if number == "newest":
            kept = self._database.read("SELECT session, log FROM start_logs ORDER BY session DESC LIMIT 1", _LogRow)
        else:
            kept = self._database.read("SELECT session, log FROM start_logs WHERE session = ?", _LogRow, number)
        return StartLog(self.numbered(kept[0].session), kept[0].log) if kept else None


def _first_start_seconds(speech_models: SpeechModels) -> float:
    return FIRST_START_SECONDS * max(1, speech_models.download_gb("NVIDIA") / SpeechModels().download_gb("NVIDIA"))
