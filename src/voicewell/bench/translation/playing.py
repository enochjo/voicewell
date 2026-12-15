"""Playing stretches of the Test meetings' words, with no audio, into Bubbles translated live as in a session: each
word reaches them as made-up hearing would show it, with its mistakes and delays, and no "…" is ever guessed. A
stretch's clock stands still while Haiku is out, so its answer shows at the moment of speech it was asked at."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.bench.stopped import Stopped
from voicewell.bench.translation.mistakes import Mistakes, Tally, heard
from voicewell.bench.translation.stretches import Stretch
from voicewell.bubbles import (
    ANSWER_UNSEEN,
    TODAYS_BUBBLE_DIALS,
    TRANSLATION_ASKED,
    BubbleGone,
    BubbleNow,
    Bubbles,
    Speech,
)
from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
    as_translated,
)
from voicewell.clock.stepped import SteppedClock
from voicewell.intestines import Saying
from voicewell.languages import BENCH_READING_LANGUAGE, speakable
from voicewell.played_table import Received, bubble_sent

# How often new words reach the Bubbles, in seconds of speech. Guessed: well inside a word.
_BEAT_SECONDS = 0.25
# The most Translation asks out to the translator at once, every stretch playing at once on its own clock: well under
# the ~150 Haiku's key takes in flight, so a fully fresh side isn't refused for asking too much at once.
ASKS_AT_ONCE = 100
# Real seconds a stretch's last translations may take once all its words are heard. Guessed: twice the longest the
# translator waits for one answer, 300 s.
_TRANSLATED_WITHIN_SECONDS = 600
# Real seconds whatever playing leaves running may take to end once every stretch is played. Guessed: well under a
# second unless something hangs.
_CLOSING_DOWN_SECONDS = 30


@dataclass(frozen=True)
class ShownClause:
    """One Clause on a reader's screen: its `korean`, the `english` heard that it came from, when the last of those
    words was said, `said_by`, in seconds of its stretch, and where its words are, `at`, by line heard and place there,
    which no other Clause of the stretch shares."""

    korean: str
    english: str
    said_by: float
    at: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Screen:
    """What a reader was shown from `at`, in seconds of its stretch: every Clause of every Bubble, in order."""

    at: float
    clauses: tuple[ShownClause, ...]


@dataclass(frozen=True)
class Played:
    """One stretch as played: each different screen, the last as it ended, and every message its reader's Phone was
    sent, `received` at the moment that screen showed; its Translation asks, `unseen` those answered but never shown,
    and what their answers cost, in US `cents`; and the mistakes made-up hearing made in it."""

    stretch: Stretch
    screens: tuple[Screen, ...]
    received: tuple[Received, ...]
    asks: int
    unseen: int
    cents: float
    mistakes: Tally


def played(stretches: Sequence[Stretch], translator: Translator, mistakes: Mistakes) -> list[Played]:
    """Each of `stretches` played, all at once, with hearing's `mistakes`, by `translator`, its asks capped, each
    stretch's clock still while one is out. Raises Stopped, naming what hung, when playing or closing down never ends."""

    async def all_played() -> list[Played]:
        asking = asyncio.Semaphore(ASKS_AT_ONCE)
        try:
            return list(
                await asyncio.gather(*(_played(stretch, translator, mistakes, asking) for stretch in stretches))
            )
        finally:
            await _closed_down()

    # Not asyncio.run, whose own close-down waits without end for anything left running.
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(all_played())
    finally:
        loop.close()


async def _closed_down() -> None:
    """Ends whatever playing left running. Raises Stopped, naming it, when it still runs _CLOSING_DOWN_SECONDS on."""
    left = asyncio.all_tasks() - {asyncio.current_task()}
    for task in left:
        task.cancel()
    loop = asyncio.get_running_loop()
    try:
        async with asyncio.timeout(_CLOSING_DOWN_SECONDS):
            ended = await asyncio.gather(*left, return_exceptions=True)
            await loop.shutdown_asyncgens()
            await loop.shutdown_default_executor()
    except TimeoutError:
        running = sorted({_named(task) for task in left if not task.done()}) or ["a thread it started"]
        raise Stopped(
            f"Playing ended, but {', '.join(running)} still ran {_CLOSING_DOWN_SECONDS} s later, so the reading kept "
            "nothing."
        ) from None
    for failed in ended:
        if isinstance(failed, Exception):
            raise failed


def _named(task: "asyncio.Task[object]") -> str:
    return getattr(task.get_coro(), "__qualname__", repr(task))


class _Counting:
    """A Recorder counting Translation asks and the answers to them no reader saw."""

    keeps = True

    def __init__(self) -> None:
        self.asks = 0
        self.unseen = 0

    def said(self, saying: Saying) -> None:
        self.asks += saying.label == TRANSLATION_ASKED
        self.unseen += saying.label == ANSWER_UNSEEN


class _AsPlayed:
    """`translator` as a stretch plays it, asked no more than `asking` lets at once: `clock` standing still while it
    is out or waiting its turn, so Haiku's wait takes no time of speech, adding up what its answers cost; and guessing
    nothing, so each "…" stays, as guessing is scored only where it is real, on Hearing."""

    def __init__(self, translator: Translator, clock: SteppedClock, asking: asyncio.Semaphore) -> None:
        self._translator = translator
        self._clock = clock
        self._asking = asking
        self.cents = 0.0

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._clock.paused_while(self._asked(asked))
        self.cents += answer.cents if answer is not None else 0.0
        return answer

    async def _asked(self, asked: ToTranslate) -> Translation | None:
        async with self._asking:
            return await self._translator.translate(asked)

    async def guess(self, asked: ToGuess) -> Guess | None:
        return None

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        return None


async def _played(stretch: Stretch, translator: Translator, mistakes: Mistakes, asking: asyncio.Semaphore) -> Played:
    clock = SteppedClock.moved_only_by_steps()
    # Each Bubble changed since the screen was last looked at, sent to the reader's Phone as that screen shows.
    changed_bubbles: list[BubbleNow | BubbleGone] = []
    received: list[Received] = []
    counting = _Counting()
    as_played = _AsPlayed(translator, clock, asking)
    bubbles = Bubbles(
        as_played,
        clock,
        TODAYS_BUBBLE_DIALS,
        lambda _language, bubble: changed_bubbles.append(bubble),
        counting,
        # The material is spoken in the one speakable language, English, until it names its own Language pair.
        frozenset(speakable()),
        lambda _words: None,
    )
    bubbles.read_in(frozenset({BENCH_READING_LANGUAGE}))
    start = stretch.start_s
    lines, tally = heard(
        [stretch.meeting.turns[number] for number in stretch.played], mistakes, f"{stretch.meeting.name} {start}"
    )
    voices = {voice: number for number, voice in enumerate(sorted({line.voice for line in lines}))}
    first_shown, final = mistakes.delay_first_shown, max(mistakes.delay_first_shown, mistakes.delay_final)
    # Each line's words shown and final as last handed to the Bubbles, None once saved.
    handed: list[tuple[int, int] | None] = [(0, 0)] * len(lines)
    now = 0.0
    screens = [Screen(now, ())]

    def seen() -> None:
        received.extend(Received(now, bubble_sent(bubble)) for bubble in changed_bubbles)
        changed_bubbles.clear()
        shown: list[ShownClause] = []
        for bubble in bubbles.shown_in(BENCH_READING_LANGUAGE):
            behind = iter(bubble.heard)
            for clause in bubble.clauses:
                english = as_translated([next(behind) for _ in clause.at])
                said_by = max(lines[line].words[place].end_s for line, place in clause.at) - start
                shown.append(ShownClause(clause.text, english, said_by, clause.at))
        if tuple(shown) != screens[-1].clauses:
            screens.append(Screen(now, tuple(shown)))

    lasts = stretch.end_s - start
    while now < lasts or any(each is not None for each in handed):
        now += _BEAT_SECONDS
        # Lets each translation asked for start, the clock pausing while it is out, before the clock moves on.
        await asyncio.sleep(0)
        await clock.step(_BEAT_SECONDS)
        changed = []
        for number, line in enumerate(lines):
            if handed[number] is None:
                continue
            showing = sum(word.end_s - start + first_shown <= now for word in line.words)
            finals = sum(word.end_s - start + final <= now for word in line.words)
            saved = finals == len(line.words)
            if (showing, finals) != handed[number] or saved:
                changed.append(
                    Speech(
                        line=number,
                        voice=voices[line.voice],
                        said_at=line.said_at - start,
                        words=tuple(
                            word.final if place < finals else word.first
                            for place, word in enumerate(line.words[:showing])
                        ),
                        final=finals,
                        saved=saved,
                        ends_at=(line.words[showing - 1].end_s if showing else line.said_at) - start,
                        final_spans=tuple((word.start_s - start, word.end_s - start) for word in line.words[:finals]),
                    )
                )
                handed[number] = None if saved else (showing, finals)
        bubbles.heard(changed, now)
        seen()
    bubbles.heard_everything()
    seen()
    waiting = asyncio.ensure_future(bubbles.translated_everything())
    try:
        async with asyncio.timeout(_TRANSLATED_WITHIN_SECONDS):
            while not waiting.done():
                await asyncio.sleep(0)
                step = min(clock.until_woken(), _BEAT_SECONDS)
                await clock.step(step)
                now += step
                seen()
            await waiting
    except TimeoutError:
        waiting.cancel()
        raise Stopped(
            f"{stretch.meeting.name} from {start:g} s was still being translated {_TRANSLATED_WITHIN_SECONDS} s after "
            "all its words were heard, so the reading kept nothing."
        ) from None
    seen()
    return Played(stretch, tuple(screens), tuple(received), counting.asks, counting.unseen, as_played.cents, tally)
