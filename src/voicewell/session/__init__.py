import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from starlette.applications import Starlette

from voicewell.session.captions import Captions
from voicewell.session.connections import phone_connections
from voicewell.session.group_voices import GroupVoices
from voicewell.session.hearing import Hearing
from voicewell.session.listener import Listener
from voicewell.session.phones import Phones
from voicewell.session.turns import TURNS_BEFORE, Settled, Turns
from voicewell.session.voices import Voices, WhoIsWho
from voicewell.session.writer import Writer
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import FrontDesk, Orders, SessionOrder, keep_calling_in
from voicewell.shared.tasks import Work, first_done, started

__all__ = ["TURNS_BEFORE", "Outside", "Session"]

log = logging.getLogger(__name__)

_GIVES_UP_AFTER = timedelta(minutes=4)


@dataclass(frozen=True)
class Outside:
    listener: Listener
    writer: Writer
    front_desk: FrontDesk
    clock: Clock


class Session:
    def __init__(self, outside: Outside, order: SessionOrder) -> None:
        self._outside = outside
        self._order = order
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self._voices = Voices(tell=self._told_who_is_who)
        self._group_voices = GroupVoices(outside.front_desk, outside.clock, self._voices.changed_elsewhere)
        self._work = Work()
        self._turns = Turns(
            outside.writer, outside.clock, voices=self._voices, work=self._work, tell=self._turn_changed
        )
        self._captions = Captions(outside.writer, outside.clock, turns=self._turns, work=self._work)
        self._hearing = Hearing(outside.listener, outside.clock, take=self._turns.heard)
        self._phones = Phones(order, self._captions, self._voices, clock=outside.clock, session=self)
        self.web = Starlette(routes=phone_connections(self._phones, self._hearing.record))

    async def run(self) -> None:
        enrolled = await self._group_voices.read()
        self._voices.enroll(enrolled or ())
        self._phones.open(voices_read=enrolled is not None)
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
                self._hearing.over(),
            )
            self.end()
            await self._leave(calling_in)
        finally:
            calling_in.cancel()

    @property
    def is_over(self) -> bool:
        return self._ended.done()

    async def caught_up(self) -> bool:
        heard = await self._hearing.heard_everything()
        await self._work.done()
        await self._phones.told_all()
        return heard

    def was_said(self, turn: int) -> Settled:
        said = self._turns.now(turn)
        assert isinstance(said, Settled), f"turn {turn} hasn't settled"
        return said

    def _turn_changed(self, turn: int) -> None:
        self._captions.changed(turn)

    def _told_who_is_who(self, who: WhoIsWho) -> None:
        self._phones.follow(who)
        self._group_voices.follow(who.remembered)

    def _ordered(self, orders: Orders) -> None:
        self._phones.credits_are(low=orders.credits_low)
        if orders.end:
            self.end()

    def end(self) -> None:
        if not self.is_over:
            self._ended.set_result(self._outside.clock.now())
            self._hearing.stop()
            self._work.stop()
            self._captions.end()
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
