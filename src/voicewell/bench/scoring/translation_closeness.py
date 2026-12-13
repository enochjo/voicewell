"""A translated clip's scores: Translation closeness, each Test clip's reference translation made once and kept, and
the clip's closeness, all-at-once ceiling and live translation of the true words, each by chrF against it; how its
reader, and a reader of the true words translated live, understood it, and its best case; and what translating it
cost. A translation or judging that fails leaves its clip's score unscored, never a broken limit."""

import asyncio
import unicodedata
from collections import Counter
from collections.abc import Callable, Coroutine, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial

from voicewell.bench.clip_set import AnswerLine, TestClipSet
from voicewell.bench.hearings import KOREAN, ReadingOneClip, PlayedBack, Translating, in_korean
from voicewell.claude_code import ClaudeCode
from voicewell.judge import Judge
from voicewell.bench.scoring.scoring import counts_as_a_word
from voicewell.bench.scoring.understanding import BestCase, ClipUnderstanding, Screen, Understanding, Unscored
from voicewell.bubbles import ANSWER_UNSEEN, TRANSLATION_ASKED, Bubbles, Speech
from voicewell.bubbles.translator import Translator
from voicewell.clock.stepped import SteppedClock
from voicewell.hearing import timeline
from voicewell.intestines import KEEPS_NOTHING
from voicewell.phone_link import ShownWord

# The standard chrF's (Popović 2015).
_CHRF_LONGEST = 6
_CHRF_BETA = 2


@dataclass(frozen=True)
class Scored:
    """chrF out of 100 against the clip's reference translation."""

    points: float


@dataclass(frozen=True)
class Translated:
    """A translated clip whose every live translation answered: its three scores, each scored or the reason it isn't;
    how its reader understood it, and a reader of its true words translated live, and its `best_case`; its Translation
    `asks`, those whose answer no reader saw, `unseen`, and what its live translations and guesses cost, in US
    `cents`; and its `speech_seconds`, from the Answer key's first word to its last."""

    closeness: Scored | Unscored
    ceiling: Scored | Unscored
    true_words: Scored | Unscored
    understood: Understanding | Unscored
    true_words_understood: Understanding | Unscored
    best_case: BestCase | Unscored
    asks: int
    unseen: int
    cents: float
    speech_seconds: float

    @property
    def unscored(self) -> tuple[str, ...]:
        """Why each unscored score isn't, a reason shared by several scores given once."""
        scores = (
            self.closeness,
            self.ceiling,
            self.true_words,
            self.understood,
            self.true_words_understood,
            self.best_case,
        )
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
    """A translated run: each Test clip read as `translating` reads it, its reference translation, when none is kept,
    made by `reference`, and how its readers understood it judged by `judge`, both asking through `claude_code`."""

    translating: Translating
    reference: Translator
    judge: Judge
    claude_code: ClaudeCode


type _ClipScorings = dict[str, Callable[[PlayedBack], Translated]]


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
        """`name`'s scores, or Unanswered when a live translation gave no whole answer; may wait for the scores still
        being made, raising their failure. `name` must be a Test clip this was made for."""
        if not played_back.answered:
            return Unanswered(f"{name}'s translator gave no whole answer at least once")
        return self._scoring_made.result()[name](played_back)


def _stop_every_task(loop: asyncio.AbstractEventLoop) -> None:
    for task in asyncio.all_tasks(loop):
        task.cancel()


def translation_closeness(
    run: TranslatingWithReferences, answer_keys: "Mapping[str, Sequence[AnswerLine]]", test_clip_set: TestClipSet
) -> TranslationCloseness:
    """Each reference translation and clip's key questions are made once and kept beside `test_clip_set`, but a
    reference not in Korean is kept nowhere, as chrF can't catch a wrong one. The rest are made as the clips play."""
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
) -> Callable[[PlayedBack], Translated]:
    reading = run.translating
    turns = sorted(answer_key, key=lambda line: line.start_s)
    said = [word for line in turns for word in line.words]
    speech_seconds = max(word.end_s for word in said) - min(word.start_s for word in said)
    words = "\n".join(" ".join(word.text for word in line.words) for line in turns)
    understanding = ClipUnderstanding(name, answer_key, run.judge, test_clip_set)
    reference = await _reference(name, words, run.reference, test_clip_set)
    ceiling: Scored | Unscored = Unscored(
        f"{name}'s Answer key translated all at once got no whole answer, so its all-at-once ceiling isn't scored"
    )
    if isinstance(reference, Unscored):
        ceiling = reference
    elif (at_once := await reading.translator.translate(in_korean(words))) is not None:
        ceiling = Scored(_chrf(at_once.text, reference))
    true_words: Scored | Unscored = Unscored(
        f"{name}'s Answer key translated live got no whole answer at least once, so its live translation of the "
        "true words isn't scored"
    )
    true_words_understood: Understanding | Unscored = Unscored(
        f"{name}'s Answer key translated live got no whole answer at least once, so how its reader understood it "
        "isn't scored"
    )
    if (screens := await _true_words_read(turns, reading, beat)) is not None:
        true_words = reference if isinstance(reference, Unscored) else Scored(_chrf(_read(screens[-1]), reference))
        true_words_understood = await understanding.of(screens)
    best_case: BestCase | Unscored = Unscored(
        f"{name}'s reference translation wasn't made, so its best case isn't scored"
    )
    if not isinstance(reference, Unscored):
        best_case = await understanding.best_case(reference)
    return partial(
        _translated, reference, ceiling, true_words, understanding, true_words_understood, best_case, speech_seconds
    )


async def _reference(name: str, words: str, translator: Translator, test_clip_set: TestClipSet) -> str | Unscored:
    """The Test clip `name`'s reference translation of `words`, its Answer key's, kept, or made by `translator` and
    kept; Unscored, with why, when none is made."""
    if (kept := test_clip_set.reference_translation(name)) is not None:
        return kept
    if (made := await translator.translate(in_korean(words))) is None:
        return Unscored(
            f"{name}'s reference translation got no whole answer, so its Translation closeness isn't scored"
        )
    if not _korean(made.text):
        return Unscored(
            f"{name}'s reference translation came back not in Korean, so it wasn't kept and its Translation "
            "closeness isn't scored"
        )
    test_clip_set.keep_reference_translation(name, made.text)
    return made.text


def _translated(
    reference: str | Unscored,
    ceiling: Scored | Unscored,
    true_words: Scored | Unscored,
    understanding: ClipUnderstanding,
    true_words_understood: Understanding | Unscored,
    best_case: BestCase | Unscored,
    speech_seconds: float,
    played_back: PlayedBack,
) -> Translated:
    played = played_back.played
    # Bubbles says each Translation ask, and each answer no reader saw, in the Intestines.
    said = [moment.label for moment in played.intestines if moment.lane == "Translation"]
    # Every Stand-in Phone reads Korean and none leaves early, so the Host's reads the same as each.
    shown = next(iter(played.shown.values()))
    screens = [_screen(showing.at, ((bubble.id, bubble.translated) for bubble in showing.bubbles)) for showing in shown]
    return Translated(
        reference if isinstance(reference, Unscored) else Scored(_chrf(_read(screens[-1]), reference)),
        ceiling,
        true_words,
        asyncio.run(understanding.of(screens)),
        true_words_understood,
        best_case,
        said.count(TRANSLATION_ASKED),
        said.count(ANSWER_UNSEEN),
        played_back.cents,
        speech_seconds,
    )


def _screen(at: float, bubbles: Iterable[tuple[int, Iterable[ShownWord]]]) -> Screen:
    """What a reader was shown from `at`: each Bubble's id and translated words, read as a score reads them."""
    return Screen(
        at,
        tuple((bubble, " ".join(word.text for word in words if counts_as_a_word(word))) for bubble, words in bubbles),
    )


def _read(screen: Screen) -> str:
    # A Guessed word is written as guessed, in its place in the translation.
    return "\n".join(text for _, text in screen.bubbles)


async def _true_words_read(turns: "Sequence[AnswerLine]", reading: Translating, beat: float) -> list[Screen] | None:
    """The Answer key's words, `turns` in the order they start, played into Bubbles as said and translated live, as in
    a session: each different screen a reader was shown, with when, the last as it ended."""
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
    screens = [Screen(now, ())]

    def seen() -> None:
        # The true words have no "…", so every translated word is heard.
        heard = (
            (bubble.id, (ShownWord(word, "heard") for word in bubble.translated if isinstance(word, str)))
            for bubble in bubbles.shown_in(KOREAN)
        )
        screen = _screen(now, heard)
        if screen.bubbles != screens[-1].bubbles:
            screens.append(screen)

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
        seen()
    bubbles.heard_everything()
    seen()
    waiting = asyncio.ensure_future(bubbles.translated_everything())
    while not waiting.done():
        await asyncio.sleep(0)
        step = min(clock.until_woken(), beat)
        await clock.step(step)
        now += step
        seen()
    await waiting
    seen()
    if not reading_the_true_words.answered:
        return None
    return screens


def _korean(text: str) -> bool:
    # So an English answer never becomes the yardstick.
    letters = [letter for letter in text if letter.isalpha()]
    return sum("HANGUL" in unicodedata.name(letter, "") for letter in letters) * 2 > len(letters)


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
