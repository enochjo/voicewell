import asyncio
import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from starlette.routing import BaseRoute

from voicewell.session.bubbles import BubbleEvent, Bubbles, GlotLid, Ports
from voicewell.session.bubbles.punctuator import Punctuator
from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.config import Config, shipped_config
from voicewell.session.group_voices import GroupVoices
from voicewell.session.hearing import HeardBeat, Hearing, Listener
from voicewell.session.phones import Phones
from voicewell.session.phones.connections import phone_connections
from voicewell.session.phones.messages import EndSession, NameVoice
from voicewell.session.transcript import (
    SHIPPED_SCORERS,
    RememberedDecoding,
    Scorers,
    Transcript,
    TranscriptChange,
    TranscriptEvent,
)
from voicewell.session.watcher import Watcher
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import EnrolledVoice, FrontDesk, Orders, SessionOrder, VoiceId, keep_calling_in
from voicewell.shared.languages import SPEAKABLE
from voicewell.shared.tasks import first_done, started

__all__ = ["HowPlayed", "Outside", "Session", "SessionEvent", "as_shipped"]

log = logging.getLogger(__name__)

_GIVES_UP_AFTER = timedelta(minutes=4)

type SessionEvent = TranscriptChange | TranscriptEvent | BubbleEvent


@dataclass(frozen=True)
class Outside:
    listener: Listener
    translator: MeteredTranslator
    front_desk: FrontDesk
    clock: Clock
    decoding: RememberedDecoding
    punctuator: Punctuator
    load_glotlid: Callable[[], GlotLid]


@dataclass(frozen=True)
class HowPlayed:
    config: Config
    scorers: Scorers
    may_hear: frozenset[str]


def as_shipped() -> HowPlayed:
    return HowPlayed(shipped_config(), SHIPPED_SCORERS, frozenset(SPEAKABLE))


class Session:
    def __init__(
        self, outside: Outside, order: SessionOrder, how: HowPlayed, *, watcher: Watcher[SessionEvent]
    ) -> None:
        self._outside = outside
        self._order = order
        self._how = how
        self._watcher = watcher
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self._voices = GroupVoices(outside.front_desk, outside.clock, self._changed_elsewhere)
        self._transcript: Transcript
        self._hearing = Hearing(outside.listener, outside.clock, self._heard, heard_to_the_end=self._heard_to_the_end)
        ports = Ports(outside.translator, outside.punctuator, outside.load_glotlid, outside.clock)
        bubbles = functools.partial(
            Bubbles, may_hear=how.may_hear, ports=ports, entries=how.config.translation, watcher=watcher
        )
        self._phones = Phones(order, how.may_hear, outside.clock, bubbles_shown_to=bubbles, asked=self._asked)
        self.routes: list[BaseRoute] = phone_connections(self._phones, self._hearing.record)

    async def run(self) -> None:
        enrolled = await self._voices.read()
        self._transcript = Transcript(
            enrolled or (),
            self._how.config.words_and_lines,
            self._how.scorers,
            remembered=self._outside.decoding,
            watcher=self._watcher,
        )
        self._phones.open(voices_read=enrolled is not None)
        clock, translator = self._outside.clock, self._outside.translator
        calling_in = started(
            keep_calling_in(
                self._outside.front_desk, clock, lambda: translator.used, ended=self._ended, told=self._ordered
            )
        )
        try:
            await first_done(
                self._ended,
                calling_in,
                clock.sleep((self._order.end_by - clock.now()).total_seconds()),
                self._phones.left_empty(),
                self._hearing.lost(),
            )
            self._end()
            await self._leave(calling_in)
        finally:
            self._ended.cancel()
            calling_in.cancel()

    async def caught_up(self) -> None:
        await self._hearing.heard_everything()
        await self._phones.caught_up()

    def _heard(self, beat: HeardBeat) -> None:
        self._follow(self._transcript.take(beat, self._phones.source_languages))

    def _heard_to_the_end(self, phone: str) -> None:
        self._follow(self._transcript.heard_to_the_end(phone))

    def _asked(self, by_a_phone: NameVoice | EndSession) -> None:
        match by_a_phone:
            case NameVoice(voice, name, remember):
                self._follow(self._transcript.name(voice, name, remember=remember))
            case EndSession():
                self._end()

    def _changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        self._follow(self._transcript.changed_elsewhere(voice_id, voice))

    def _follow(self, change: TranscriptChange) -> None:
        self._watcher.saw(change)
        self._phones.follow(change)
        self._voices.follow(change)

    def _ordered(self, orders: Orders) -> None:
        self._phones.credits_are(low=orders.credits_low)
        if orders.end:
            self._end()

    def _end(self) -> None:
        if not self._ended.done():
            self._ended.set_result(self._outside.clock.now())
            self._hearing.stop()
            self._phones.say_ended()

    async def _leave(self, calling_in: asyncio.Task[None]) -> None:
        leaving = asyncio.gather(calling_in, self._voices.saved(), self._phones.told_all(), return_exceptions=True)
        await first_done(leaving, self._outside.clock.sleep(_GIVES_UP_AFTER.total_seconds()))
        if not leaving.done():
            leaving.cancel()
            log.error(
                "The session exits with its end untold, a voice unsaved or a Phone not reached, after trying for a while"
            )
            return
        for each in leaving.result():
            if isinstance(each, BaseException):
                raise each
