"""Translation closeness: each Test clip's reference translation, made once and kept, and a translated clip's
closeness, all-at-once ceiling and live translation of the true words, each by chrF against it. A translation that
fails leaves its clip's score unscored, never a broken limit."""

import asyncio
import unicodedata
from collections import Counter
from collections.abc import Callable, Coroutine, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial

from voicewell.bench.clip_set import AnswerLine, TestClipSet
from voicewell.bench.hearings import KOREAN, ReadingOneClip, PlayedBack, Translating, in_korean
from voicewell.bench.scoring.scoring import ReaderScore, counts_as_a_word, scored_for_the_reader
from voicewell.bubbles import ANSWER_UNSEEN, TRANSLATION_ASKED, Bubbles, Speech
from voicewell.bubbles.translator import Translator, as_translated
from voicewell.clock.stepped import SteppedClock
from voicewell.hearing import timeline
from voicewell.intestines import KEEPS_NOTHING
from voicewell.played_table import PlayedTable

# The standard chrF's (Popović 2015).
_CHRF_LONGEST = 6
_CHRF_BETA = 2


@dataclass(frozen=True)
class Scored:
    """chrF out of 100 against the clip's reference translation."""

    points: float


@dataclass(frozen=True)
class Unscored:
    """Why a score wasn't made, so a failure never reads as a broken limit."""

    why: str


@dataclass(frozen=True)
class Translated:
    """A translated clip whose every live translation answered: its three scores, each scored or the reason it isn't,
    and what its reader saw, scored for such a clip alone, with its Translation `asks`, those whose answer no reader saw,
    `unseen`, and its `speech_seconds`, from the Answer key's first word to its last."""

    closeness: Scored | Unscored
    ceiling: Scored | Unscored
    true_words: Scored | Unscored
    reader: ReaderScore
    asks: int
    unseen: int
    speech_seconds: float

    @property
    def unscored(self) -> tuple[str, ...]:
        """Why each unscored score isn't, a reason shared by several scores given once."""
        scores = (self.closeness, self.ceiling, self.true_words)
        return tuple(dict.fromkeys(score.why for score in scores if isinstance(score, Unscored)))


@dataclass(frozen=True)
class Unanswered:
    """A live translation gave no whole answer, so neither the clip's translation nor its reader is scored."""

    why: str

    @property
    def unscored(self) -> tuple[str, ...]:
        return (self.why,)


@dataclass(frozen=True)
class TranslatingWithReferences:
    """A translated run: each Test clip read as `translating` reads it, and its reference translation, when none is
    kept, made by `reference`."""

    translating: Translating
    reference: Translator


type _ClipScorings = dict[str, Callable[[PlayedTable], Translated]]


class TranslationCloseness:
    """A translated run's Translation closeness, scored as the clips play."""

    def __init__(self, every_clip: Callable[[], Coroutine[None, None, _ClipScorings]]) -> None:
        self._every_clip = every_clip

    @contextmanager
    def made_while_playing(self) -> Iterator["TranslationScores"]:
        """Gives the block what scores each played clip, making each clip's other scores meanwhile; nothing is left
        running after it. Its end waits for them, raising their failure; a block that raises stops them."""
        making = asyncio.new_event_loop()
        with ThreadPoolExecutor(1) as working:
            scoring_made = working.submit(asyncio.run, self._every_clip(), loop_factory=lambda: making)
            try:
                yield TranslationScores(scoring_made)
            except BaseException:
                # Raises only when they are already made, and the loop closed.
                with suppress(RuntimeError):
                    making.call_soon_threadsafe(_stop_every_task, making)
                raise
            scoring_made.result()


class TranslationScores:
    """Scores each played clip's translation, the clips' ceilings and true words still being made as they play."""

    def __init__(self, scoring_made: Future[_ClipScorings]) -> None:
        self._scoring_made = scoring_made

    def of(self, name: str, played_back: PlayedBack) -> Translated | Unanswered:
        """`name`'s three scores, or Unanswered when a live translation gave no whole answer; may wait for the scores
        still being made, raising their failure. `name` must be a Test clip this was made for."""
        if not played_back.answered:
            return Unanswered(f"{name}'s translator gave no whole answer at least once")
        return self._scoring_made.result()[name](played_back.played)


def _stop_every_task(loop: asyncio.AbstractEventLoop) -> None:
    for task in asyncio.all_tasks(loop):
        task.cancel()


def translation_closeness(
    run: TranslatingWithReferences, answer_keys: "Mapping[str, Sequence[AnswerLine]]", test_clip_set: TestClipSet
) -> TranslationCloseness:
    """Each reference translation is made once and kept beside `test_clip_set` for every later run, but one not in
    Korean is kept nowhere, as chrF can't catch a wrong reference. The other scores are made as the clips play."""
    # Read now, as each played clip changes the beat and restores it. shortcut: the beat is a process-wide setting
    # (see hearing_times in voicewell.hearing.timeline); upgrade along with it.
    beat = timeline.SPACING_SECONDS

    async def every_clip() -> _ClipScorings:
        made = await asyncio.gather(
            *(_clip_scoring(name, answer_key, run, test_clip_set, beat) for name, answer_key in answer_keys.items())
        )
        return dict(zip(answer_keys, made, strict=True))

    return TranslationCloseness(every_clip)


async def _clip_scoring(
    name: str,
    answer_key: "Sequence[AnswerLine]",
    run: TranslatingWithReferences,
    test_clip_set: TestClipSet,
    beat: float,
) -> Callable[[PlayedTable], Translated]:
    reading = run.translating
    turns = sorted(answer_key, key=lambda line: line.start_s)
    said = [word for line in turns for word in line.words]
    speech_seconds = max(word.end_s for word in said) - min(word.start_s for word in said)
    words = "\n".join(" ".join(word.text for word in line.words) for line in turns)
    if (kept := test_clip_set.reference_translation(name)) is not None:
        reference = kept
    elif (made := await run.reference.translate(in_korean(words))) is None:
        unscored = Unscored(
            f"{name}'s reference translation got no whole answer, so its Translation closeness isn't scored"
        )
        return partial(_translated, lambda _played: unscored, unscored, unscored, speech_seconds)
    elif not _korean(made.text):
        unscored = Unscored(
            f"{name}'s reference translation came back not in Korean, so it wasn't kept and its Translation "
            "closeness isn't scored"
        )
        return partial(_translated, lambda _played: unscored, unscored, unscored, speech_seconds)
    else:
        test_clip_set.keep_reference_translation(name, made.text)
        reference = made.text
    ceiling: Scored | Unscored = Unscored(
        f"{name}'s Answer key translated all at once got no whole answer, so its all-at-once ceiling isn't scored"
    )
    if (at_once := await reading.translator.translate(in_korean(words))) is not None:
        ceiling = Scored(_chrf(at_once.text, reference))
    true_words: Scored | Unscored = Unscored(
        f"{name}'s Answer key translated live got no whole answer at least once, so its live translation of the "
        "true words isn't scored"
    )
    if (live := await _true_words_read(turns, reading, beat)) is not None:
        true_words = Scored(_chrf(live, reference))
    return partial(_translated, partial(_closeness, reference), ceiling, true_words, speech_seconds)


def _translated(
    closeness: Callable[[PlayedTable], Scored | Unscored],
    ceiling: Scored | Unscored,
    true_words: Scored | Unscored,
    speech_seconds: float,
    played: PlayedTable,
) -> Translated:
    # Bubbles says each Translation ask, and each answer no reader saw, in the Intestines.
    said = [moment.label for moment in played.intestines if moment.lane == "Translation"]
    return Translated(
        closeness(played),
        ceiling,
        true_words,
        scored_for_the_reader(played),
        said.count(TRANSLATION_ASKED),
        said.count(ANSWER_UNSEEN),
        speech_seconds,
    )


def _closeness(reference: str, played: PlayedTable) -> Scored:
    return Scored(_chrf(_read_at_the_end(played), reference))


async def _true_words_read(turns: "Sequence[AnswerLine]", reading: Translating, beat: float) -> str | None:
    """The Answer key's words, `turns` in the order they start, played into Bubbles as said and translated live, as in
    a session."""
    clock = SteppedClock.moved_only_by_steps()
    reading_the_true_words = ReadingOneClip(reading)
    bubbles = Bubbles(
        reading_the_true_words.translator(clock),
        clock,
        reading.bubble_dials,
        lambda _language, _bubble: None,
        KEEPS_NOTHING,
        # Only Korean is read, so none of what is read is as heard.
        frozenset(),
        # The true words have no "…", so nothing is guessed.
        lambda _words: None,
    )
    bubbles.read_in(frozenset({KOREAN}))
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
                changed.append(
                    Speech(
                        line=line,
                        voice=voices[turn.speaker],
                        said_at=turn.start_s,
                        words=words,
                        final=said,
                        saved=saved,
                        ends_at=turn.words[said - 1].end_s if said else turn.start_s,
                    )
                )
                shown[line] = said + saved
        bubbles.heard(changed, now)
    bubbles.heard_everything()
    waiting = asyncio.ensure_future(bubbles.translated_everything())
    while not waiting.done():
        await asyncio.sleep(0)
        await clock.step(min(clock.until_woken(), beat))
    await waiting
    if not reading_the_true_words.answered:
        return None
    return "\n".join(as_translated(bubble.translated) for bubble in bubbles.shown_in(KOREAN))


def _korean(text: str) -> bool:
    # So an English answer never becomes the yardstick.
    letters = [letter for letter in text if letter.isalpha()]
    return sum("HANGUL" in unicodedata.name(letter, "") for letter in letters) * 2 > len(letters)


def _read_at_the_end(played: PlayedTable) -> str:
    # Every Stand-in Phone reads Korean and none leaves early, so the Host's reads the same as each.
    last = next(iter(played.shown.values()))[-1]
    # A Guessed word is written as guessed, in its place in the translation.
    return "\n".join(
        " ".join(word.text for word in bubble.translated if counts_as_a_word(word)) for bubble in last.bubbles
    )


def _chrf(hypothesis: str, reference: str) -> float:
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
