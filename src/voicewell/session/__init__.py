import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from starlette.routing import BaseRoute

from voicewell.session.config import Config
from voicewell.session.group_voices import GroupVoices
from voicewell.session.hearing import HeardTurn, Hearing, TurnGone
from voicewell.session.hearing.listener import Listener
from voicewell.session.phones import Phones
from voicewell.session.phones.captions import Captions, OpenTurn, SettledTurn, Show
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.connections import phone_connections
from voicewell.session.phones.messages import EndSession, NameVoice
from voicewell.session.voices import Voices
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import EnrolledVoice, FrontDesk, Orders, SessionOrder, VoiceId, keep_calling_in
from voicewell.shared.languages import SPEAKABLE
from voicewell.shared.tasks import first_done, started

__all__ = ["Outside", "Session"]

log = logging.getLogger(__name__)

_GIVES_UP_AFTER = timedelta(minutes=4)


@dataclass(frozen=True)
class Outside:
    listener: Listener
    writer: Writer
    front_desk: FrontDesk
    clock: Clock


class Session:
    def __init__(self, outside: Outside, order: SessionOrder, config: Config) -> None:
        self._outside = outside
        self._order = order
        self._config = config
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self._group_voices = GroupVoices(outside.front_desk, outside.clock, self._changed_elsewhere)
        self._voices = Voices((), config.voices)
        self._hearing = Hearing(outside.listener, outside.clock, config.turns, take=self._heard)

        def captions(show: Show) -> Captions:
            return Captions(outside.writer, outside.clock, config.captions, show=show)

        self._phones = Phones(order, frozenset(SPEAKABLE), outside.clock, captions_shown_to=captions, asked=self._asked)
        self.routes: list[BaseRoute] = phone_connections(self._phones, self._hearing.record)

    async def run(self) -> None:
        enrolled = await self._group_voices.read()
        self._voices = Voices(enrolled or (), self._config.voices)
        self._phones.open(voices_read=enrolled is not None)
        self._follow_voices()
        clock, writer = self._outside.clock, self._outside.writer
        calling_in = started(
            keep_calling_in(self._outside.front_desk, clock, lambda: writer.used, ended=self._ended, told=self._ordered)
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

    def _heard(self, what: HeardTurn | TurnGone) -> None:
        match what:
            case TurnGone(turn):
                self._phones.heard_nothing(turn)
            case HeardTurn(turn, seconds, heard, settled):
                if settled:
                    voice = self._voices.who_said(heard.voiceprint, seconds)
                    self._follow_voices()
                    self._phones.heard(SettledTurn(turn, voice, heard.words, heard.other_hearings))
                else:
                    self._phones.heard(OpenTurn(turn, self._voices.sounds_like(heard.voiceprint), heard.words))

    def _asked(self, by_a_phone: NameVoice | EndSession) -> None:
        match by_a_phone:
            case NameVoice(voice, name, remember):
                self._voices.name(voice, name, remember=remember)
                self._follow_voices()
            case EndSession():
                self._end()

    def _changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        self._voices.changed_elsewhere(voice_id, voice)
        self._follow_voices()

    def _follow_voices(self) -> None:
        change = self._voices.changed()
        self._phones.follow(change)
        self._group_voices.follow(change)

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
        leaving = asyncio.gather(
            calling_in, self._group_voices.saved(), self._phones.told_all(), return_exceptions=True
        )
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
