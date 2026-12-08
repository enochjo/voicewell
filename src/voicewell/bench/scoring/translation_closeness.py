"""Translation closeness (#532, #533, #534): each Test clip's reference translation, made once and kept, and a
translated clip's closeness, all-at-once ceiling and live translation of the true words, each by chrF against it. A
translation that fails makes its clip's score unscored, never a broken limit (spec #470)."""

import asyncio
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial

from voicewell.bench.clip_set import AnswerLine, TestClipSet
from voicewell.bench.hearings import KOREAN, ClipReading, PlayedBack, Translating
from voicewell.bubbles import Bubbles, Speech
from voicewell.bubbles.translator import ToTranslate, Translator
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import timeline
from voicewell.intestines import KEEPS_NOTHING
from voicewell.played_table import PlayedTable

# The standard chrF's (Popović 2015).
_CHRF_LONGEST = 6
_CHRF_BETA = 2


@dataclass(frozen=True)
class Translated:
    """Each score is chrF out of 100 against the clip's reference translation (#532, #533, #534), or the reason it
    isn't scored, so a failure never reads as a broken limit (spec #470)."""

    closeness: float | str
    ceiling: float | str
    true_words: float | str

    @property
    def unscored(self) -> tuple[str, ...]:
        # A reason shared by several scores is given once.
        scores = (self.closeness, self.ceiling, self.true_words)
        return tuple(dict.fromkeys(score for score in scores if isinstance(score, str)))


@dataclass(frozen=True)
class Unanswered:
    """A live translation gave no whole answer, so neither the clip's translation nor its reader is scored (spec
    #470)."""

    why: str

    @property
    def unscored(self) -> tuple[str, ...]:
        return (self.why,)


@dataclass(frozen=True)
class TranslatingWithReferences:
    """A translated run: each Test clip read as `translating` reads it, and its reference translation, when none is
    kept, made by `reference`, Claude Opus (#532)."""

    translating: Translating
    reference: Translator


@dataclass(frozen=True)
class TranslationCloseness:
    """A translated run's Translation closeness: `translating` is how each clip is read, and `of` scores a played clip.
    The clips are played inside `made_while_playing`, as the rest of each clip's scores are made meanwhile."""

    translating: Translating
    # A clip's translation scored from what it played, its ceiling and true words still being made as the clips play.
    scoring_made: "Future[dict[str, Callable[[PlayedTable], Translated]]]"
    # Where they are being made, so a run that stops early can stop them.
    making: asyncio.AbstractEventLoop

    def of(self, name: str, played_back: PlayedBack) -> Translated | Unanswered:
        """`name`'s three scores from what it played, or Unanswered when any live translation gave no whole answer;
        may wait for the scores made while the clips play, raising their failure. `name` must be one of the Test clips
        this was made for."""
        if not played_back.answered:
            return Unanswered(f"{name}'s translator gave no whole answer at least once")
        return self.scoring_made.result()[name](played_back.played)

    @contextmanager
    def made_while_playing(self) -> Iterator[None]:
        """Waits, once the block ends, for every clip's scores, raising their failure; a block that raises stops them,
        waiting for no translation still out."""
        try:
            yield
        except BaseException:
            # Raises only when they are already made, and the loop closed.
            with suppress(RuntimeError):
                self.making.call_soon_threadsafe(_stop_every_task, self.making)
            raise
        self.scoring_made.result()


def _stop_every_task(loop: asyncio.AbstractEventLoop) -> None:
    for task in asyncio.all_tasks(loop):
        task.cancel()


def translation_closeness(
    run: TranslatingWithReferences, answer_keys: "Mapping[str, Sequence[AnswerLine]]", test_clip_set: TestClipSet
) -> TranslationCloseness:
    """A reference translation is made once and kept beside `test_clip_set` for every later run (#532); one not in
    Korean is kept nowhere, as chrF can't catch a wrong reference. Every clip's scores, besides those from what it
    played, are made while the clips play."""
    # Read now, as each played clip changes the beat and restores it. shortcut: the beat is a process-wide setting
    # (see hearing_times in voicewell.hearing.timeline); upgrade along with it.
    beat = timeline.SPACING_SECONDS

    async def every_clip() -> dict[str, Callable[[PlayedTable], Translated]]:
        made = await asyncio.gather(
            *(_clip_scoring(name, answer_key, run, test_clip_set, beat) for name, answer_key in answer_keys.items())
        )
        return dict(zip(answer_keys, made, strict=True))

    making = asyncio.new_event_loop()
    working = ThreadPoolExecutor(1)
    scoring_made = working.submit(asyncio.run, every_clip(), loop_factory=lambda: making)
    working.shutdown(wait=False)
    return TranslationCloseness(run.translating, scoring_made, making)


async def _clip_scoring(
    name: str,
    answer_key: "Sequence[AnswerLine]",
    run: TranslatingWithReferences,
    test_clip_set: TestClipSet,
    beat: float,
) -> Callable[[PlayedTable], Translated]:
    reading = run.translating
    words = _said(answer_key)
    if (kept := test_clip_set.reference_translation(name)) is not None:
        reference = kept
    elif (made := await run.reference.translate(ToTranslate(words, KOREAN, (), ""))) is None:
        why = f"{name}'s reference translation got no whole answer, so its Translation closeness isn't scored"
        return partial(_unscored, Translated(why, why, why))
    elif not _korean(made.text):
        why = (
            f"{name}'s reference translation came back not in Korean, so it wasn't kept and its Translation "
            "closeness isn't scored"
        )
        return partial(_unscored, Translated(why, why, why))
    else:
        test_clip_set.keep_reference_translation(name, made.text)
        reference = made.text
    ceiling: float | str = (
        f"{name}'s Answer key translated all at once got no whole answer, so its all-at-once ceiling isn't scored"
    )
    if (at_once := await reading.translator.translate(ToTranslate(words, KOREAN, (), ""))) is not None:
        ceiling = chrf(at_once.text, reference)
    true_words: float | str = (
        f"{name}'s Answer key translated live got no whole answer at least once, so its live translation of the "
        "true words isn't scored"
    )
    if (live := await _true_words_read(answer_key, reading, beat)) is not None:
        true_words = chrf(live, reference)
    return partial(_scored, reference, ceiling, true_words)


def _unscored(translated: Translated, _played: PlayedTable) -> Translated:
    return translated


def _scored(reference: str, ceiling: float | str, true_words: float | str, played: PlayedTable) -> Translated:
    return Translated(chrf(_read_at_the_end(played), reference), ceiling, true_words)


def _said(answer_key: "Sequence[AnswerLine]") -> str:
    turns = sorted(answer_key, key=lambda line: line.start_s)
    return "\n".join(" ".join(word.text for word in line.words) for line in turns)


async def _true_words_read(answer_key: "Sequence[AnswerLine]", reading: Translating, beat: float) -> str | None:
    """The Answer key's words played into Bubbles as said and translated live, as in a session (#534)."""
    clock = SteppedClock.moved_only_by_steps()
    clip_reading = ClipReading(reading)
    bubbles = Bubbles(
        clip_reading.translator(clock), clock, reading.bubble_dials, lambda _language, _bubble: None, KEEPS_NOTHING
    )
    bubbles.read_in(frozenset({KOREAN}))
    turns = sorted(answer_key, key=lambda line: line.start_s)
    voices = {speaker: number for number, speaker in enumerate(dict.fromkeys(turn.speaker for turn in turns))}
    # One more than the words shown once the turn is saved.
    shown = [0] * len(turns)
    now = 0.0
    while any(count <= len(turn.words) for count, turn in zip(shown, turns, strict=True)):
        now += beat
        # Lets each translation asked for start, pausing the clock while it is out, before the clock moves on.
        await asyncio.sleep(0)
        await clock.step(beat)
        changed = []
        for line, turn in enumerate(turns):
            said = sum(word.end_s <= now for word in turn.words)
            saved = said == len(turn.words) and shown[line] == said
            if said > shown[line] or saved:
                words = tuple(word.text for word in turn.words[:said])
                changed.append(Speech(line, voices[turn.speaker], turn.start_s, words, said, saved))
                shown[line] = said + saved
        bubbles.heard(changed)
    bubbles.heard_everything()
    waiting = asyncio.ensure_future(bubbles.translated_everything())
    while not waiting.done():
        await asyncio.sleep(0)
        await clock.step(min(clock.until_woken(), beat))
    await waiting
    if not clip_reading.answered:
        return None
    return "\n".join(bubble.translated for bubble in bubbles.shown_in(KOREAN))


def _korean(text: str) -> bool:
    # So an English answer never becomes the yardstick (#515).
    letters = [letter for letter in text if letter.isalpha()]
    return sum("HANGUL" in unicodedata.name(letter, "") for letter in letters) * 2 > len(letters)


def _read_at_the_end(played: PlayedTable) -> str:
    # Every Stand-in Phone reads Korean and none leaves early, so the Host's reads the same as each.
    last = next(iter(played.shown.values()))[-1]
    return "\n".join(bubble.translated for bubble in last.bubbles)


def chrf(hypothesis: str, reference: str) -> float:
    """chrF (Popović 2015), out of 100, spaces left out."""
    hypothesis, reference = "".join(hypothesis.split()), "".join(reference.split())
    precisions, recalls = [], []
    for n in range(1, _CHRF_LONGEST + 1):
        hypothesis_grams = Counter(hypothesis[at : at + n] for at in range(len(hypothesis) - n + 1))
        reference_grams = Counter(reference[at : at + n] for at in range(len(reference) - n + 1))
        if hypothesis_grams and reference_grams:
            matched = (hypothesis_grams & reference_grams).total()
            precisions.append(matched / hypothesis_grams.total())
            recalls.append(matched / reference_grams.total())
    if not precisions:
        return 0.0
    precision, recall = sum(precisions) / len(precisions), sum(recalls) / len(recalls)
    if precision + recall == 0:
        return 0.0
    weight = _CHRF_BETA**2
    return 100 * (1 + weight) * precision * recall / (weight * precision + recall)
