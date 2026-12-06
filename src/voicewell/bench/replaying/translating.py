"""Translating on the Bench (spec #470), `scripts/bench --translate`. A translation that fails makes its clip's
score Unscored, never a broken limit."""

import asyncio
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from voicewell.bench.run_record import Stopped
from voicewell.bubbles import Bubbles, Speech
from voicewell.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock import Clock
from voicewell.clock.fake import SteppedClock
from voicewell.hearing import timeline
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials, PlayedTable, timed_on

if TYPE_CHECKING:
    # Only named: the Test clip set plays through ClipReading, so importing it here would go round in a circle.
    from voicewell.bench.replaying.test_clip_set import AnswerLine

KOREAN = "kor_Hang"
_CHECK = ToTranslate("Good morning, everyone.", KOREAN, (), "")
# The standard chrF's (Popović 2015).
_CHRF_LONGEST = 6
_CHRF_BETA = 2


@dataclass(frozen=True)
class AsHeard:
    """Needs no internet."""


AS_HEARD = AsHeard()


@dataclass(frozen=True)
class Translating:
    """Each translation takes as long on a clip's session clock as it took on `clock`, the Mac's (spec #470)."""

    translator: Translator
    clock: Clock
    bubble_dials: BubbleDials
    reference: Translator


@dataclass(frozen=True)
class TranslatingWithReferences:
    translating: Translating
    references: Mapping[str, "str | ClosenessUnscored"]
    ceilings: Mapping[str, "float | CeilingUnscored"]
    true_words: Mapping[str, "float | TrueWordsUnscored"]


@dataclass(frozen=True)
class Translated:
    """Scores by chrF out of 100 against the clip's reference translation (#532, #533, #534)."""

    closeness: float
    ceiling: "float | CeilingUnscored"
    true_words: "float | TrueWordsUnscored"


@dataclass(frozen=True)
class TrueWordsUnscored:
    why: str


@dataclass(frozen=True)
class CeilingUnscored:
    why: str


@dataclass(frozen=True)
class ClosenessUnscored:
    """What the reader saw is still scored; only Translation closeness isn't (#532)."""

    why: str


@dataclass(frozen=True)
class TranslationUnscored:
    """Nothing of the clip's reading is scored, so a failure never reads as a broken limit (spec #470)."""

    why: str


def checked(reading: AsHeard | Translating) -> Stopped | None:
    match reading:
        case AsHeard():
            return None
        case Translating(translator):
            if asyncio.run(translator.translate(_CHECK)) is None:
                return Stopped(
                    "Nothing was played: a translated run's first, small translation failed, so this Mac has no "
                    "internet, Anthropic is down, or it refused the Anthropic key. Run scripts/check-accounts, then "
                    "run the Bench again."
                )
            return None


class ClipReading:
    def __init__(self, reading: AsHeard | TranslatingWithReferences) -> None:
        self._reading = reading
        self._failed = False

    @property
    def reads_in(self) -> str | None:
        match self._reading:
            case AsHeard():
                return None
            case TranslatingWithReferences():
                return KOREAN

    @property
    def bubble_dials(self) -> BubbleDials:
        match self._reading:
            case AsHeard():
                return TODAYS_BUBBLE_DIALS
            case TranslatingWithReferences(translating=Translating(bubble_dials=bubble_dials)):
                return bubble_dials

    def translator(self, session_clock: SteppedClock) -> Translator:
        match self._reading:
            case AsHeard():
                # Nobody reads another language, so it is never asked.
                return FakeTranslator(session_clock, delay=0)
            case TranslatingWithReferences(translating=Translating(translator, clock)):
                return timed_on(clock, _Counted(translator, self._answered))(session_clock)

    def translation(
        self, name: str, played: PlayedTable
    ) -> AsHeard | Translated | ClosenessUnscored | TranslationUnscored:
        match self._reading:
            case AsHeard():
                return AS_HEARD
            case TranslatingWithReferences(references=references, ceilings=ceilings, true_words=true_words):
                if self._failed:
                    return TranslationUnscored(f"{name}'s translator gave no whole answer at least once")
                match references[name]:
                    case ClosenessUnscored() as unscored:
                        return unscored
                    case str(reference):
                        return Translated(chrf(_read_at_the_end(played), reference), ceilings[name], true_words[name])

    def _answered(self, answer: Translation | None) -> None:
        self._failed = self._failed or answer is None


def with_references(
    reading: Translating, answer_keys: "Mapping[str, Sequence[AnswerLine]]", shelf: HomeShelf, folder: str
) -> TranslatingWithReferences:
    """A reference translation is made once and kept in `folder` for every later run (#532); one not in Korean is
    kept nowhere, as chrF can't catch a wrong reference."""
    references: dict[str, str | ClosenessUnscored] = {}
    ceilings: dict[str, float | CeilingUnscored] = {}
    true_words: dict[str, float | TrueWordsUnscored] = {}
    for name, answer_key in answer_keys.items():
        words = _said(answer_key)
        kept = f"{folder}reference-translations/{name}.txt"
        if kept in shelf.names(f"{folder}reference-translations/"):
            references[name] = shelf.get(kept).decode()
        elif (made := asyncio.run(reading.reference.translate(ToTranslate(words, KOREAN, (), "")))) is None:
            references[name] = ClosenessUnscored(
                f"{name}'s reference translation got no whole answer, so its Translation closeness isn't scored"
            )
        elif not _korean(made.text):
            references[name] = ClosenessUnscored(
                f"{name}'s reference translation came back not in Korean, so it wasn't kept and its Translation "
                "closeness isn't scored"
            )
        else:
            shelf.put(kept, made.text.encode())
            references[name] = made.text
        if isinstance(reference := references[name], str):
            at_once = asyncio.run(reading.translator.translate(ToTranslate(words, KOREAN, (), "")))
            ceilings[name] = _chrf_or(
                None if at_once is None else at_once.text,
                reference,
                CeilingUnscored(
                    f"{name}'s Answer key translated all at once got no whole answer, so its all-at-once ceiling "
                    "isn't scored"
                ),
            )
            true_words[name] = _chrf_or(
                asyncio.run(_true_words_read(answer_key, reading)),
                reference,
                TrueWordsUnscored(
                    f"{name}'s Answer key translated live got no whole answer at least once, so its live translation "
                    "of the true words isn't scored"
                ),
            )
    return TranslatingWithReferences(reading, references, ceilings, true_words)


def _chrf_or[Unscored](translated: str | None, reference: str, unscored: Unscored) -> float | Unscored:
    return unscored if translated is None else chrf(translated, reference)


def _said(answer_key: "Sequence[AnswerLine]") -> str:
    turns = sorted(answer_key, key=lambda line: line.start_s)
    return "\n".join(" ".join(word.text for word in line.words) for line in turns)


async def _true_words_read(answer_key: "Sequence[AnswerLine]", reading: Translating) -> str | None:
    """The Answer key's words played into Bubbles as said and translated live, as in a session (#534)."""
    clock = SteppedClock.moved_only_by_steps()
    answers: list[Translation | None] = []
    translator = timed_on(reading.clock, _Counted(reading.translator, answers.append))(clock)
    bubbles = Bubbles(translator, clock, reading.bubble_dials, lambda _language, _bubble: None)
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
    if None in answers:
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


class _Counted:
    def __init__(self, translator: Translator, answered: Callable[[Translation | None], None]) -> None:
        self._translator = translator
        self._answered = answered

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._translator.translate(asked)
        self._answered(answer)
        return answer
