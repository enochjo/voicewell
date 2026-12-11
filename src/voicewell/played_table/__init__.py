"""The Played table: named Simulated Phones played by Stand-in Phones through a whole session, put together as every
session is, on the stepped clock, so the session tests and the Bench play Phones one way. What each Phone showed, and
when, comes back named by Phone, beside the Saved lines as the Session app saved them. A translator that runs on a
clock of its own, such as the Bench's real one, takes as long on the session's clock as it took on its own.

Like the startups, it sits outside the eleven modules and puts the app together (ADR 102). No program Voicewell deploys
loads it, and the Front desk's image leaves it out. It holds the Stand-in Phone and the Simulated Phone, in
stand_in_phone, and playing a table, here; this interface offers all of them."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from starlette.applications import Starlette

from voicewell.bubbles import TODAYS_BUBBLE_DIALS, BubbleDials, reads_as_heard
from voicewell.bubbles.translator import Guess, ToGuess, ToTranslate, Translation, Translator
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
from voicewell.session_app import ENGLISH, LineRenamed, SessionApp
from voicewell.transcript import TODAYS_DIALS, Dials, SavedLine

# A played table's Saved lines, and the Saved lines and Live lines each Phone showed, are offered here so a session test
# needs nothing more of the Transcript or the Phone link.
__all__ = [
    "Bubble",
    "TODAYS_BUBBLE_DIALS",
    "BubbleDials",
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
    "play_table",
    "timed_on",
]


@dataclass(frozen=True)
class PlayedTable:
    """A played table: every Saved line, as the Session app saved them, in the order saved, each line's place its id
    in the lines Phones are sent; and, for each Phone by name, how the session closed each of its connections it
    closed, its text connection's first, and what it showed, and from when, on the session's clock, from when it was
    let in until the end, or until it left; every Saved line a join of two voices renamed, with when, in order;
    and, for each Phone by name, every message it was sent on its text connection, with when it arrived, in arrival
    order, over the same stretch as what it showed and then the Voice names given at the end, from which the Phone
    link's rules give again what it showed; its Intestines, every key moment in the order said, on the same
    session's clock as what each Phone received; and each Phone, by name, that read a Spoken language, so showed its
    Bubbles as heard."""

    saved: tuple[SavedLine, ...]
    closed: Mapping[str, tuple[ClosedAs, ...]]
    shown: Mapping[str, tuple[Shown, ...]]
    received: Mapping[str, tuple[Received, ...]]
    renamed: tuple[LineRenamed, ...]
    intestines: tuple[Moment, ...]
    as_heard: frozenset[str]


async def play_table(
    listener: Listener,
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    voices: GroupVoices,
    translator: Callable[[SteppedClock], Translator],
    names_at_the_end: Callable[["PlayedTable"], Mapping[int, str]],
    spoken_languages: frozenset[str] = ENGLISH,
    dials: Dials = TODAYS_DIALS,
    *,
    bubble_dials: BubbleDials,
) -> PlayedTable:
    """Plays `phones`, each by its name, through a session held to `spoken_languages` that hears through `listener`,
    its Transcript made by `dials`, today's unless given, and its Bubbles by `bubble_dials`, its Group's Remembered
    voices kept by `voices`, from the session's start until `seconds` after it, and translates through the translator
    `translator` makes on the session's clock, so each translation takes as long on that clock as the translator
    waits on it.

    Each Phone's Recording is heard by its name, so `listener` knows the Phone a window is of by it. The session's clock
    starts as the Phones are seated, so a Simulated Phone's moments are the session's. The first of `phones` is the
    Host's Phone, the rest Guests' Phones that arrive with its invite. At the end, every Phone that hasn't left stops
    recording, stays until the session has heard everything and sent it every Saved line, and every translation
    asked for has answered, the clock moving on until it has; then the Host's Phone asks the session to give each voice
    the Voice name `names_at_the_end` gives it, by its number, from the table played so far, as a person at the table
    would, and every Phone leaves. What each Phone showed is what it showed before those asks, so the names asked at
    the end change only what the session's Group keeps; what each Phone received ends with them, as a Phone page
    shows them. Its Intestines are always kept, timed from the same session start as what each Phone received."""
    # Only the Stand-in Phones move the session's clock, so a translator's wait on it passes as the table plays.
    clock = SteppedClock.moved_only_by_steps()
    started = clock.now()
    kept = _Keeping(clock, started)
    session = SessionApp(listener, clock, voices, spoken_languages, dials, bubble_dials, translator(clock), kept)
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
        as_heard = frozenset(
            name for name, phone in phones.items() if reads_as_heard(phone.reading_language, spoken_languages)
        )
        played = PlayedTable(session.saved(), closed, shown, received, session.renamed(), tuple(kept.moments), as_heard)
        await table.name_voices(names_at_the_end(played))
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


def timed_on(clock: Clock, translator: Translator) -> Callable[[SteppedClock], Translator]:
    """`translator`, which runs on `clock`, such as the Mac's, made for a played table's session clock: that clock
    pauses while each translation is out, and its answer arrives exactly as long after it was asked for, on that
    clock, as it took on `clock` (spec #470), so a real translator's time counts as it would in a real session."""
    return lambda session_clock: _TimedOn(clock, translator, session_clock)


class _TimedOn:
    """A Translator answering as `translator` answers, each answer as long after it was asked for on `session_clock`
    as it took on `clock`, as `timed_on` says."""

    def __init__(self, clock: Clock, translator: Translator, session_clock: SteppedClock) -> None:
        self._clock = clock
        self._translator = translator
        self._session_clock = session_clock

    async def translate(self, asked: ToTranslate) -> Translation | None:
        started = self._clock.now()
        answer = await self._session_clock.paused_while(self._translator.translate(asked))
        # The session's clock still reads when the translation was asked for, so it answers as long after that.
        await self._session_clock.sleep((self._clock.now() - started).total_seconds())
        return answer

    async def guess(self, asked: ToGuess) -> Guess | None:
        started = self._clock.now()
        answer = await self._session_clock.paused_while(self._translator.guess(asked))
        await self._session_clock.sleep((self._clock.now() - started).total_seconds())
        return answer
