"""One session, on its own GPU: every Phone's sound is heard, made into a Transcript, and shown to each Phone as Bubbles in its
language. `Session` is the only way in, for its GPU, for Phones played by code and for the Benchmark."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from starlette.routing import BaseRoute

from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.config import Config, shipped_config
from voicewell.session.group_voices import GroupVoices
from voicewell.session.hearing import HeardBeat, Hearing, Listener
from voicewell.session.phones import Phones
from voicewell.session.phones.connections import phone_connections
from voicewell.session.transcript import SHIPPED_SCORERS, RememberedDecoding, Scorers, Transcript, TranscriptChange
from voicewell.session.watcher import Watcher
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import EnrolledVoice, FrontDesk, Orders, SessionOrder, keep_calling_in
from voicewell.shared.languages import SPEAKABLE

__all__ = ["HowPlayed", "Outside", "Session", "as_shipped"]

log = logging.getLogger(__name__)

# How long an ended session tries to tell the Front desk so, and to save its last Enrolled voices, before it gives up. Long
# enough for the Front desk to restart, and within the few minutes left before RunPod's stop. Guessed.
GIVES_UP_AFTER = timedelta(minutes=4)


@dataclass(frozen=True)
class Outside:
    """The outside systems one session reaches."""

    listener: Listener
    translator: MeteredTranslator
    front_desk: FrontDesk
    clock: Clock
    # Where decoded words are remembered between plays of one Clip, or None, as for every real session.
    decoding: RememberedDecoding | None


@dataclass(frozen=True)
class HowPlayed:
    """What a session plays by: a Config, the learned scorers' Coefficients, and the languages it may hear spoken."""

    config: Config
    scorers: Scorers
    may_hear: frozenset[str]


def as_shipped() -> HowPlayed:
    """How every real session plays. Raises ConfigProblems when the shipped Config can't be played."""
    return HowPlayed(shipped_config(), SHIPPED_SCORERS, frozenset(SPEAKABLE))


class Session:
    """The session started with `order`, from when this is made, with an event loop running. Serve its `routes` and `run` it.
    `watcher` is told each TranscriptChange and each Bubble as it changes, and why, in the events of `transcript.events` and
    `bubbles.events`; NOBODY watches a real one."""

    def __init__(self, outside: Outside, order: SessionOrder, how: HowPlayed, watcher: Watcher) -> None:
        self._outside = outside
        self._order = order
        self._how = how
        self._watcher = watcher
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()
        self._voices = GroupVoices(outside.front_desk, outside.clock, self._changed_elsewhere)
        # Made once the Group's voices are read, which is before any Phone is let in.
        self._transcript: Transcript
        self._hearing = Hearing(outside.listener, outside.clock, self._heard, self._heard_to_the_end)
        self._phones = Phones(
            order,
            how.may_hear,
            outside.translator,
            outside.clock,
            how.config.translation,
            self._name_voice,
            self._end,
            watcher,
        )
        # Where its Phones reach it, under its Session address.
        self.routes: list[BaseRoute] = phone_connections(self._phones, self._hearing.record)

    async def run(self) -> None:
        """Runs the session, letting Phones in once its Group's voices are read, until it has ended, whatever ends it. Returns
        once its Phones and the Front desk are told and its voices saved, or it gave up trying. Call it once."""
        enrolled = await self._voices.read()
        words_and_lines, scorers = self._how.config.words_and_lines, self._how.scorers
        self._transcript = Transcript(enrolled or (), words_and_lines, scorers, self._outside.decoding, self._watcher)
        self._phones.open(voices_read=enrolled is not None)
        clock, translator = self._outside.clock, self._outside.translator
        calling_in = asyncio.create_task(
            keep_calling_in(self._outside.front_desk, clock, lambda: translator.used, self._ended, self._ordered)
        )
        # Whichever comes first ends it. One whose hearing failed would hear nobody, and go on costing its Host.
        ends: list[asyncio.Future[Any]] = [
            self._ended,
            calling_in,
            asyncio.ensure_future(clock.sleep((self._order.end_by - clock.now()).total_seconds())),
            asyncio.ensure_future(self._phones.left_empty()),
            asyncio.ensure_future(self._hearing.lost()),
        ]
        try:
            await asyncio.wait(ends, return_when=asyncio.FIRST_COMPLETED)
            self._end()
            await self._leave(calling_in)
        finally:
            for end in ends:
                end.cancel()

    async def caught_up(self) -> None:
        """Returns once all recorded so far is heard, translated and shown on every Phone. For whoever plays Phones by code,
        once every Recording so far has ended."""
        await self._hearing.heard_everything()
        await self._phones.caught_up()

    def _heard(self, beat: HeardBeat) -> None:
        self._follow(self._transcript.take(beat, self._phones.source_languages))

    def _heard_to_the_end(self, phone: str) -> None:
        self._follow(self._transcript.heard_to_the_end(phone))

    def _name_voice(self, voice: int, name: str) -> None:
        self._follow(self._transcript.name(voice, name))

    def _changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        self._follow(self._transcript.changed_elsewhere(voice_id, voice))

    def _follow(self, change: TranscriptChange) -> None:
        """Every change of the Transcript goes this one way: to whoever watches, to every Phone, and to the Group."""
        self._watcher.saw(change)
        self._phones.follow(change)
        self._voices.follow(change)

    def _ordered(self, orders: Orders) -> None:
        self._phones.credits_are(low=orders.credits_low)
        if orders.end:
            self._end()

    def _end(self) -> None:
        """Ends the session, unless it has ended: the moment its Host's bill stops at, after which nothing is heard or
        translated, and every Phone told."""
        if not self._ended.done():
            self._ended.set_result(self._outside.clock.now())
            self._hearing.stop()
            self._phones.say_ended()

    async def _leave(self, calling_in: asyncio.Task[None]) -> None:
        """Returns once all an ended session still has to do is done, or it gave up. Fails if any of it failed, the rest done
        first, so that a voice that can't be saved never keeps the Host's bill open."""
        leaving = asyncio.gather(calling_in, self._voices.saved(), self._phones.told_all(), return_exceptions=True)
        giving_up = asyncio.ensure_future(self._outside.clock.sleep(GIVES_UP_AFTER.total_seconds()))
        await asyncio.wait((leaving, giving_up), return_when=asyncio.FIRST_COMPLETED)
        giving_up.cancel()
        if not leaving.done():
            leaving.cancel()
            log.error(
                "The session exits with its end untold, a voice unsaved or a Phone not reached, after trying for a while"
            )
            return
        for each in leaving.result():
            if isinstance(each, BaseException):
                raise each
