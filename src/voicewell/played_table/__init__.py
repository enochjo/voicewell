"""The Played table: named Simulated Phones played by Stand-in Phones through a whole session, put together as every
session is, so the session tests and the Benchmark play Phones one way. What each Phone showed, and when, comes back by
Phone, beside the Saved lines. Like the startups, it sits outside the eleven modules and puts the app together; no
program Voicewell deploys loads it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from starlette.applications import Starlette

from voicewell.bubbles import TODAYS_BUBBLE_DIALS, BubbleDials, BubbleGone, BubbleNow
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
from voicewell.trace import Saying, TraceEntry, TurnAsked
from voicewell.phone_link import Bubble, BubbleEnded, LineSaved, LiveLine, LiveLineEnded, phone_connections
from voicewell.played_table.stand_in_phone import (
    ClosedAs,
    ClosedBySession,
    Received,
    Shown,
    SimulatedPhone,
    StandInPhones,
)
from voicewell import languages
from voicewell.session_app import HandOff, KeepingHandOff, SessionApp, WhoSpokeWhen, bubble_sent
from voicewell.transcript import TODAYS_DIALS, Dials, SavedLine

# A played table's Saved lines, and the Saved lines and Live lines each Phone showed, are offered here so a session test
# needs nothing more of the Transcript or the Phone link.
__all__ = [
    "Bubble",
    "BubbleEnded",
    "BubbleGone",
    "BubbleNow",
    "bubble_sent",
    "TODAYS_BUBBLE_DIALS",
    "TODAYS_DIALS",
    "Dials",
    "ClosedAs",
    "HandOff",
    "KeepingHandOff",
    "WhoSpokeWhen",
    "ClosedBySession",
    "LineSaved",
    "LiveLine",
    "LiveLineEnded",
    "PlayedTable",
    "Received",
    "SavedLine",
    "SimulatedPhone",
    "StandInPhones",
    "TraceEntry",
    "TurnAsked",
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
    # Every key moment of its Trace, in the order said.
    trace: tuple[TraceEntry, ...]
    # Each Phone that spoke a language the session may hear, a Source language once it chose, so showed the Bubbles in
    # it as heard.
    as_heard: frozenset[str]
    # Every change to a Bubble, by each Target language, in the order its readers were told them, each with the
    # clauses it shows and the words they translate, which no Phone is sent.
    bubbles: Mapping[str, tuple[BubbleNow | BubbleGone, ...]] = field(default_factory=dict)
    # Every beat's Turns as Who said it asked of them, in order.
    turns_asked: tuple[tuple[TurnAsked, ...], ...] = ()


async def play_table(
    who_spoke_when: WhoSpokeWhen,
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
    """Plays `phones`, the first the Host's, for `seconds` of a session that may hear `speakable` spoken, until all is
    heard and translated; then the Host's Phone gives the names `names_at_the_end` gives, and all leave."""
    # Only the Stand-in Phones move the session's clock, so a translator's wait on it passes as the table plays; and
    # it is the only clock stepped on its loop, so it settles, each step finding the same however long Haiku took.
    clock = SteppedClock.settling()
    started = clock.now()
    kept = _Keeping(clock, started)
    bubbles: dict[str, list[BubbleNow | BubbleGone]] = {}
    session = SessionApp(
        who_spoke_when,
        clock,
        voices,
        speakable,
        dials,
        bubble_dials,
        translator(clock),
        kept,
        lambda language, bubble: bubbles.setdefault(language, []).append(bubble),
    )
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
        told = {language: tuple(changes) for language, changes in bubbles.items()}
        played = PlayedTable(
            session.saved(), closed, shown, received, tuple(kept.moments), as_heard, told, tuple(kept.turns)
        )
        await table.name_voices(names_at_the_end(played))
        await session.voices_saved()
        return replace(played, received=dict(zip(phones, table.received, strict=True)))


class _Keeping:
    """A Recorder keeping every moment said, in order, each timed on the session's clock `clock` from `started`, as the
    Stand-in Phones time what each Phone received; and every beat's Turns as Who said it asks of them."""

    keeps = True

    def __init__(self, clock: Clock, started: datetime) -> None:
        self._clock = clock
        self._started = started
        self.moments: list[TraceEntry] = []
        self.turns: list[tuple[TurnAsked, ...]] = []

    def said(self, saying: Saying) -> None:
        at = (self._clock.now() - self._started).total_seconds()
        self.moments.append(TraceEntry(**vars(saying), at=at))

    def asked(self, turns: tuple[TurnAsked, ...]) -> None:
        self.turns.append(turns)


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

    async def translate(self, request: ToTranslate) -> Translation | None:
        # The session plays on while Haiku answers, but never past when the answer arrives until it has.
        return await self._session_clock.done_after(self._seconds, self._translator.translate(request))

    async def guess(self, request: ToGuess) -> Guess | None:
        return await self._session_clock.done_after(self._seconds, self._translator.guess(request))

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        return await self._session_clock.done_after(self._seconds, self._translator.translate_guess(request))
