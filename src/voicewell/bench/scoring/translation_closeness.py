"""Translation closeness (#532, #533, #534): each Test clip's reference translation, made once and kept, and a
translated clip's closeness, all-at-once ceiling and live translation of the true words, each by chrF against it. A
translation that fails makes its clip's score unscored, never a broken limit (spec #470)."""

import asyncio
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial

from voicewell.bench.clip_set import AnswerLine, TestClipSet
from voicewell.bench.hearings import KOREAN, ClipReading, PlayedBack, Translating
from voicewell.bubbles import Bubbles, Speech
from voicewell.bubbles.translator import ToTranslate, Translator
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import timeline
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
    """A translated run's Translation closeness, ready before any clip plays: `translating` is how each clip is read,
    and `of` scores a played clip."""

    translating: Translating
    # A clip's translation scored from what it played, its ceiling and true words scored before it plays.
    scoring: Mapping[str, Callable[[PlayedTable], Translated]]

    def of(self, name: str, played_back: PlayedBack) -> Translated | Unanswered:
        """`name`'s three scores from what it played, or Unanswered when any live translation gave no whole answer.
        `name` must be one of the Test clips this was made for."""
        if not played_back.answered:
            return Unanswered(f"{name}'s translator gave no whole answer at least once")
        return self.scoring[name](played_back.played)


def translation_closeness(
    run: TranslatingWithReferences, answer_keys: "Mapping[str, Sequence[AnswerLine]]", test_clip_set: TestClipSet
) -> TranslationCloseness:
    """A reference translation is made once and kept beside `test_clip_set` for every later run (#532); one not in
    Korean is kept nowhere, as chrF can't catch a wrong reference."""
    reading = run.translating
    scoring: dict[str, Callable[[PlayedTable], Translated]] = {}
    for name, answer_key in answer_keys.items():
        words = _said(answer_key)
        if (kept := test_clip_set.reference_translation(name)) is not None:
            reference = kept
        elif (made := asyncio.run(run.reference.translate(ToTranslate(words, KOREAN, (), "")))) is None:
            why = f"{name}'s reference translation got no whole answer, so its Translation closeness isn't scored"
            scoring[name] = partial(_unscored, Translated(why, why, why))
            continue
        elif not _korean(made.text):
            why = (
                f"{name}'s reference translation came back not in Korean, so it wasn't kept and its Translation "
                "closeness isn't scored"
            )
            scoring[name] = partial(_unscored, Translated(why, why, why))
            continue
        else:
            test_clip_set.keep_reference_translation(name, made.text)
            reference = made.text
        ceiling: float | str = (
            f"{name}'s Answer key translated all at once got no whole answer, so its all-at-once ceiling isn't scored"
        )
        if (at_once := asyncio.run(reading.translator.translate(ToTranslate(words, KOREAN, (), "")))) is not None:
            ceiling = chrf(at_once.text, reference)
        true_words: float | str = (
            f"{name}'s Answer key translated live got no whole answer at least once, so its live translation of the "
            "true words isn't scored"
        )
        if (live := asyncio.run(_true_words_read(answer_key, reading))) is not None:
            true_words = chrf(live, reference)
        scoring[name] = partial(_scored, reference, ceiling, true_words)
    return TranslationCloseness(reading, scoring)


def _unscored(translated: Translated, _played: PlayedTable) -> Translated:
    return translated


def _scored(reference: str, ceiling: float | str, true_words: float | str, played: PlayedTable) -> Translated:
    return Translated(chrf(_read_at_the_end(played), reference), ceiling, true_words)


def _said(answer_key: "Sequence[AnswerLine]") -> str:
    turns = sorted(answer_key, key=lambda line: line.start_s)
    return "\n".join(" ".join(word.text for word in line.words) for line in turns)


async def _true_words_read(answer_key: "Sequence[AnswerLine]", reading: Translating) -> str | None:
    """The Answer key's words played into Bubbles as said and translated live, as in a session (#534)."""
    clock = SteppedClock.moved_only_by_steps()
    clip_reading = ClipReading(reading)
    bubbles = Bubbles(clip_reading.translator(clock), clock, reading.bubble_dials, lambda _language, _bubble: None)
    bubbles.read_in(frozenset({KOREAN}))
    turns = sorted(answer_key, key=lambda line: line.start_s)
    voices = {speaker: number for number, speaker in enumerate(dict.fromkeys(turn.speaker for turn in turns))}
    # One more than the words shown once the turn is saved.
    shown = [0] * len(turns)
    beat, now = timeline.SPACING_SECONDS, 0.0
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
