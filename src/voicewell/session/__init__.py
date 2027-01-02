import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial

from starlette.applications import Starlette

from voicewell.session.asks import in_time
from voicewell.session.connections import phone_connections
from voicewell.session.conversation import Conversation
from voicewell.session.hearing import Hearing, LivePhrase, PhraseGone, SettledPhrase
from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.listener import Heard, HeardAs, Listener
from voicewell.session.messages import Words
from voicewell.session.phones import Phones
from voicewell.session.turns import TURNS_BEFORE, Settled
from voicewell.session.writer import ToRead, ToTranslate, Writer
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import (
    EnrolledVoice,
    FrontDesk,
    SessionKeys,
    VoiceForgotten,
    VoiceId,
    keep_calling_in,
)
from voicewell.shared.languages import SpokenLanguage
from voicewell.shared.tasks import Work, first_done, started, tried
from voicewell.shared.translator import NoTranslator

__all__ = ["TURNS_BEFORE", "Outside", "Session"]

log = logging.getLogger(__name__)

_GIVES_UP_AFTER = timedelta(minutes=4)


@dataclass(frozen=True)
class Outside:
    listener: Listener
    writer: Writer | NoTranslator
    front_desk: FrontDesk
    clock: Clock


class Session:
    def __init__(self, outside: Outside, keys: SessionKeys, *, end_by: datetime | None) -> None:
        self._outside = outside
        self._keys = keys
        self._end_by = end_by
        self._begun: asyncio.Future[Conversation] = asyncio.get_running_loop().create_future()
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self._asked = _Asked(outside, leave=self._leave)
        self._hearing = Hearing(
            outside.listener,
            outside.clock,
            take=self._heard,
            is_shown=self._is_shown,
        )
        self.web = Starlette(routes=phone_connections(self._phones, self._hearing))

    async def run(self) -> None:
        front_desk, clock, writer = self._outside.front_desk, self._outside.clock, self._outside.writer
        conversation = Conversation(self._keys, await front_desk.voices(), self._asked)
        self._begun.set_result(conversation)
        calling_in = started(
            keep_calling_in(
                front_desk,
                clock,
                lambda: writer.haiku_used,
                ended=self._ended,
                told=conversation.ordered,
            )
        )
        try:
            await first_done(
                self._ended,
                calling_in,
                self._hearing.over(),
                *([] if self._end_by is None else [clock.sleep((self._end_by - clock.now()).total_seconds())]),
            )
            conversation.end()
            await self._see_out(conversation, calling_in)
        finally:
            calling_in.cancel()
            self._asked.stop()

    @property
    def is_over(self) -> bool:
        return self._ended.done()

    async def end(self) -> None:
        (await asyncio.shield(self._begun)).end()

    async def caught_up(self) -> bool:
        heard = await self._hearing.heard_everything()
        await self._asked.captioning.done()
        await _told_all(self._begun.result().phones)
        return heard

    def was_said(self, turn: TurnId) -> Settled:
        said = self._begun.result().turns.now(turn)
        assert said is not None, f"turn {turn} has gone"
        assert said.settled is not None, f"turn {turn} hasn't settled"
        return said.settled

    def _heard(self, what: LivePhrase | SettledPhrase | PhraseGone) -> None:
        self._begun.result().turns.heard(what)

    def _is_shown(self, phrase: PhraseId) -> bool:
        return self._begun.result().turns.is_shown(phrase)

    async def _phones(self) -> Phones:
        return (await asyncio.shield(self._begun)).phones

    def _leave(self) -> None:
        self._ended.set_result(self._outside.clock.now())
        self._hearing.stop()
        self._asked.captioning.stop()

    async def _see_out(self, conversation: Conversation, calling_in: asyncio.Task[None]) -> None:
        leaving = asyncio.gather(
            calling_in,
            self._asked.until(lambda: conversation.all_saved),
            _told_all(conversation.phones),
            return_exceptions=True,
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


async def _told_all(phones: Phones) -> None:
    for phone in phones.here:
        await phone.told_all()


class _Asked:
    def __init__(self, outside: Outside, *, leave: Callable[[], None]) -> None:
        self._outside = outside
        self.captioning = Work()
        self._lasting = Work()
        self._came = asyncio.Event()
        self.leave = leave
        self.writer = None if isinstance(outside.writer, NoTranslator) else _AskedOfTheWriter(outside.writer, self)

    def captioned[Answer](
        self,
        ask: Callable[[], Awaitable[Answer | None]],
        then: Callable[[Answer | None], None],
        *,
        if_late: Callable[[], None],
    ) -> Callable[[], object]:
        return in_time(
            lambda answered: self.captioning.start(self._answered(ask, answered)),
            then,
            if_late=if_late,
            after=partial(self._after, self.captioning),
        )

    def judged(
        self,
        heard: Heard,
        readings: Sequence[str],
        *,
        language: SpokenLanguage,
        then: Callable[[Sequence[HeardAs] | None], None],
    ) -> None:
        self.captioning.start(self._answered(lambda: heard.judged(readings, language=language), then))

    def keep_voice(self, voice: EnrolledVoice, then: Callable[[EnrolledVoice | VoiceForgotten | None], None]) -> None:
        self._lasting.start(self._answered(lambda: self._outside.front_desk.keep_voice(voice), then))

    def forget_voice(self, voice_id: VoiceId, then: Callable[[EnrolledVoice | VoiceForgotten | None], None]) -> None:
        self._lasting.start(self._answered(lambda: self._outside.front_desk.forget_voice(voice_id), then))

    def after(self, seconds: float, then: Callable[[], None]) -> Callable[[], object]:
        return self._after(self._lasting, seconds, then)

    def _after(self, work: Work, seconds: float, then: Callable[[], None]) -> Callable[[], object]:
        return work.start(self._answered(lambda: self._outside.clock.sleep(seconds), lambda _slept: then()))

    async def until(self, done: Callable[[], bool]) -> None:
        while not done():
            self._came.clear()
            await self._came.wait()

    def stop(self) -> None:
        self.captioning.stop()
        self._lasting.stop()

    async def _answered[Answer](
        self, ask: Callable[[], Awaitable[Answer]], then: Callable[[Answer | None], None]
    ) -> None:
        then(await tried(ask(), if_it_fails="What a session asked for failed, and it goes on without the answer"))
        self._came.set()


class _AskedOfTheWriter:
    def __init__(self, writer: Writer, asked: _Asked) -> None:
        self._writer = writer
        self._asked = asked

    def readings(
        self, request: ToRead, then: Callable[[tuple[str, ...] | None], None], *, if_late: Callable[[], None]
    ) -> Callable[[], object]:
        return self._asked.captioned(lambda: self._writer.readings(request), then, if_late=if_late)

    def translated(
        self, request: ToTranslate, then: Callable[[Words | None], None], *, if_late: Callable[[], None]
    ) -> Callable[[], object]:
        return self._asked.captioned(lambda: self._writer.translated(request), then, if_late=if_late)
