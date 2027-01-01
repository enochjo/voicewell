from dataclasses import dataclass
from datetime import datetime, timedelta

from starlette.applications import Starlette
from starlette.types import ASGIApp

from voicewell.hosting.groups import Group, Groups
from voicewell.hosting.letting_in import SpentKeys, let_in, make_keys
from voicewell.hosting.page_asks import AllRoomsBusy, Ready, SessionOver, YourSession
from voicewell.session import Outside, Session
from voicewell.session.listener import Listener
from voicewell.session.writer import Writer
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import (
    EnrolledVoice,
    ForgetVoice,
    HostKey,
    KeepVoice,
    KeptVoice,
    Orders,
    SessionKey,
    SessionKeys,
    SessionNow,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
)
from voicewell.shared.tasks import Work, first_done
from voicewell.shared.translator import NoTranslator

__all__ = ["Hears", "OneAtATime"]

_ENDS_WITHIN_SECONDS = 10
_SOON = timedelta(minutes=30)


@dataclass(frozen=True)
class Hears:
    listener: Listener
    writer: Writer | NoTranslator
    clock: Clock


class _GroupHere:
    def __init__(self, groups: Groups, group: Group) -> None:
        self._groups = groups
        self._group = group

    async def call_in(self, _now: SessionNow) -> Orders:
        return Orders(credits_low=False, end=False)

    async def voices(self) -> tuple[EnrolledVoice, ...]:
        return tuple(kept.voice for kept in self._groups.voices(self._group.id))

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten:
        versions = {kept.voice.id: kept.version for kept in self._groups.voices(self._group.id)}
        return self._changed(KeepVoice(voice, versions.get(voice.id)))

    async def forget_voice(self, voice_id: VoiceId) -> EnrolledVoice | VoiceForgotten:
        return self._changed(ForgetVoice(voice_id, version=None))

    def _changed(self, change: VoiceChange) -> EnrolledVoice | VoiceForgotten:
        now = self._groups.change_voice(self._group.id, change)
        return now.voice if isinstance(now, KeptVoice) else now


@dataclass(frozen=True)
class _On:
    group: Group
    keys: SessionKeys
    session: Session


class _Latest:
    def __init__(self, now: datetime) -> None:
        self._begun: _On | None = None
        self._used_at = now

    @property
    def on(self) -> _On | None:
        return None if self._begun is None or self._begun.session.is_over else self._begun

    @property
    def web(self) -> ASGIApp:
        return Starlette() if self._begun is None else self._begun.session.web

    def is_used_soon(self, now: datetime) -> bool:
        return self._begun is not None or now - self._used_at < _SOON

    def is_used(self, now: datetime) -> None:
        self._used_at = now

    def begins(self, on: _On) -> None:
        self._begun = on

    def has_gone(self, gone: _On, now: datetime) -> None:
        self._used_at = now
        if self._begun is gone:
            self._begun = None


class OneAtATime:
    def __init__(self, groups: Groups, hears: Hears) -> None:
        self._groups = groups
        self._hears = hears
        self._latest = _Latest(hears.clock.now())
        self._spent_keys = SpentKeys()
        self._work = Work()

    @property
    def web(self) -> ASGIApp:
        return self._latest.web

    @property
    def are_likely_soon(self) -> bool:
        return self._latest.is_used_soon(self._hears.clock.now())

    def host_is_here(self) -> None:
        self._latest.is_used(self._hears.clock.now())

    def start(self, group: Group, host_key: HostKey) -> YourSession | AllRoomsBusy:
        on = self._latest.on
        if on is None or on.keys.host_key != host_key:
            ended = self._spent_keys.let_in_to_the_ended(host_key, group, costs_credits=False)
            if ended is not None:
                return ended
        if on is None:
            on = self._begin(group, host_key)
        elif on.group.id != group.id:
            return AllRoomsBusy(f"Your session with {on.group.name} is still on. End it first.")
        return self._yours(on, on.keys.host_key)

    def progress(self, key: SessionKey, *, address: str) -> Ready | SessionOver:
        on = self._latest.on
        if on is None or key not in (on.keys.host_key, on.keys.guest_key):
            return SessionOver(was_live=False)
        return Ready(self._yours(on, key), address)

    async def end(self, host_key: HostKey) -> None:
        on = self._latest.on
        if on is not None and on.keys.host_key == host_key:
            await on.session.end()
        else:
            self._spent_keys.add(host_key)

    async def stop(self) -> None:
        if (on := self._latest.on) is not None:
            await on.session.end()
        await first_done(self._work.done(), self._hears.clock.sleep(_ENDS_WITHIN_SECONDS))
        await self._work.stopped()

    def _begin(self, group: Group, host_key: HostKey) -> _On:
        keys = make_keys(host_key)
        hears = self._hears
        outside = Outside(hears.listener, hears.writer, _GroupHere(self._groups, group), hears.clock)
        on = _On(group, keys, Session(outside, keys, end_by=None))
        self._latest.begins(on)
        self._spent_keys.add(host_key)
        self._work.start(self._runs(on))
        return on

    async def _runs(self, on: _On) -> None:
        try:
            await on.session.run()
        finally:
            self._latest.has_gone(on, self._hears.clock.now())

    def _yours(self, on: _On, key: SessionKey) -> YourSession:
        return let_in(key, on.keys, on.group, costs_credits=False)
