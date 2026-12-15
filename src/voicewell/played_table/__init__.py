"""The Played table: named Simulated Phones played by Stand-in Phones through a whole session, put together as every
session is, so the session tests and the Bench play Phones one way. What each Phone showed, and when, comes back by
Phone, beside the Saved lines. Like the startups, it sits outside the eleven modules and puts the app together; no
program Voicewell deploys loads it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from starlette.applications import Starlette

from voicewell.bubbles import TODAYS_BUBBLE_DIALS, BubbleDials
from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)
from voicewell.clock import Clock
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener
from voicewell.intestines import Moment, Saying
from voicewell.phone_link import Bubble, LineSaved, LiveLine, LiveLineEnded, phone_connections
from voicewell.played_table.stand_in_phone import (
    ClosedAs,
    ClosedBySession,
    Received,
    Shown,
    SimulatedPhone,
    StandInPhones,
)
from voicewell import languages
from voicewell.session_app import LineRenamed, SessionApp, bubble_sent
from voicewell.transcript import TODAYS_DIALS, Dials, SavedLine

# A played table's Saved lines, and the Saved lines and Live lines each Phone showed, are offered here so a session test
# needs nothing more of the Transcript or the Phone link.
__all__ = [
    "Bubble",
    "bubble_sent",
    "TODAYS_BUBBLE_DIALS",
    "TODAYS_DIALS",
    "Dials",
    "ClosedAs",
    "ClosedBySession",
    "LineSaved",
    "LiveLine",
    "LiveLineEnded",
    "Moment",
    "PlayedTable",
    "Received",
    "SavedLine",
    "Shown",
    "SimulatedPhone",
    "StandInPhones",
    "answered_after",
    "play_table",
]


@dataclass(frozen=True)
class PlayedTable:
    """A played table, every Phone by name, timed on the session's clock. What a Phone showed and received runs from
    when it was let in until the end, or until it left."""

    # Every Saved line, in the order saved, each line's place its id in the lines Phones are sent.
    saved: tuple[SavedLine, ...]
    # How the session closed each connection of a Phone it closed, its text connection's first.
    closed: Mapping[str, tuple[ClosedAs, ...]]
    # What a Phone showed, and from when, before the Voice names asked at the end.
    shown: Mapping[str, tuple[Shown, ...]]
    # Every message a Phone was sent on its text connection, in arrival order, then the Voice names given at the end;
    # the Phone link's rules give again from them what it showed.
    received: Mapping[str, tuple[Received, ...]]
    # Every Saved line a join of two voices renamed, with when, in order.
    renamed: tuple[LineRenamed, ...]
    # Every key moment of its Intestines, in the order said.
    intestines: tuple[Moment, ...]
    # Each Phone that spoke a language the session may hear, a Spoken language once it chose, so showed the Bubbles in
    # it as heard.
    as_heard: frozenset[str]


async def play_table(
    listener: Listener,
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    voices: GroupVoices,
    translator: Callable[[SteppedClock], Translator],
    names_at_the_end: Callable[["PlayedTable"], Mapping[int, str]],
    speakable: frozenset[str] = frozenset(languages.speakable()),
    dials: Dials = TODAYS_DIALS,
    *,
    bubble_dials: BubbleDials,
) -> PlayedTable:
    """Plays `phones`, the first the Host's, each Recording heard by its Phone's name, for `seconds` of a session that
    may hear `speakable` spoken, by default every speakable language, and until all is heard and translated; then the Host's Phone gives the names `names_at_the_end` gives, and all leave."""
    # Only the Stand-in Phones move the session's clock, so a translator's wait on it passes as the table plays.
    clock = SteppedClock.moved_only_by_steps()
    started = clock.now()
    kept = _Keeping(clock, started)
    session = SessionApp(listener, clock, voices, speakable, dials, bubble_dials, translator(clock), kept)
    async with StandInPhones(Starlette(routes=phone_connections(session)), clock, started) as stand_ins:
        table = await stand_ins.seat_simulated(await session.give_host_pass(), phones)
        await table.play_until(seconds)
        # Every Phone stays until hearing has finished, so each Saved line is shown, and every word given its Final.
        await table.stop_recording()
        await session.heard_everything()
        await table.look_until(session.translated_everything())
        closed = dict(zip(phones, table.closed, strict=True))
        shown = dict(zip(phones, table.shown, strict=True))
        received = dict(zip(phones, table.received, strict=True))
        as_heard = frozenset(name for name, phone in phones.items() if phone.reads_in in speakable)
        played = PlayedTable(session.saved(), closed, shown, received, session.renamed(), tuple(kept.moments), as_heard)
        await table.name_voices(names_at_the_end(played))
        await session.voices_saved()
        return replace(played, received=dict(zip(phones, table.received, strict=True)))


class _Keeping:
    """A Recorder keeping every moment said, in order, each timed on the session's clock `clock` from `started`, as the
    Stand-in Phones time what each Phone received."""

    keeps = True

    def __init__(self, clock: Clock, started: datetime) -> None:
        self._clock = clock
        self._started = started
        self.moments: list[Moment] = []

    def said(self, saying: Saying) -> None:
        at = (self._clock.now() - self._started).total_seconds()
        self.moments.append(Moment(**vars(saying), at=at))


def answered_after(seconds: float, translator: Translator) -> Callable[[SteppedClock], Translator]:
    """`translator` made for a played table's session clock: each answer arrives `seconds` after it was asked for, on
    that clock, however long `translator` took, so a table plays the same each time its answers are the same."""
    return lambda session_clock: _AnsweredAfter(seconds, translator, session_clock)


class _AnsweredAfter:
    """A Translator answering as `translator` answers, each answer `seconds` after it was asked for on
    `session_clock`."""

    def __init__(self, seconds: float, translator: Translator, session_clock: SteppedClock) -> None:
        self._seconds = seconds
        self._translator = translator
        self._session_clock = session_clock

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._session_clock.paused_while(self._translator.translate(asked))
        # The session's clock still reads when the translation was asked for, so it answers as long after that.
        await self._session_clock.sleep(self._seconds)
        return answer

    async def guess(self, asked: ToGuess) -> Guess | None:
        answer = await self._session_clock.paused_while(self._translator.guess(asked))
        await self._session_clock.sleep(self._seconds)
        return answer

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        answer = await self._session_clock.paused_while(self._translator.translate_guess(asked))
        await self._session_clock.sleep(self._seconds)
        return answer
