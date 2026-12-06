"""Translating on the Bench (spec #470): how a run's Stand-in Phones read, the words as heard or translated into
Korean, `scripts/bench --translate`; the small translation a translated run checks first; each Test clip's reference
translation, made once and kept, and its all-at-once ceiling; and how each Test clip's translations went, its
Translation closeness among it, an error making them Unscored, never a broken limit."""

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

# The Reading language every Stand-in Phone of a translated run reads (spec #470): Korean, as ISO 639-3 and ISO 15924
# write it.
KOREAN = "kor_Hang"
# What a translated run asks to have translated before it plays, to find out it can translate at all.
_CHECK = ToTranslate("Good morning, everyone.", KOREAN, (), "")
# chrF's longest character n-gram, and its beta, how many times recall weighs as much as precision: the standard
# chrF's (Popović 2015).
_CHRF_LONGEST = 6
_CHRF_BETA = 2


@dataclass(frozen=True)
class AsHeard:
    """A run whose Stand-in Phones read the words as heard, so nothing is translated, with no internet: every run
    without `--translate`."""


AS_HEARD = AsHeard()


@dataclass(frozen=True)
class Translating:
    """A translated run, `--translate`: every Stand-in Phone reads Korean, translated by `translator`, live, each
    translation taking as long on a Test clip's session's clock as it took on `clock`, the Mac's (spec #470); its
    Bubbles made by `bubble_dials`: today's, TODAYS_BUBBLE_DIALS, for the owner's runs; and each Test clip's reference
    translation made by `reference`, Opus for the owner's runs (#532), as `with_references` makes them."""

    translator: Translator
    clock: Clock
    bubble_dials: BubbleDials
    reference: Translator


@dataclass(frozen=True)
class TranslatingWithReferences:
    """A translated run once `with_references` has made what each of its Test clips is scored against, read as
    `translating` says: each clip's reference translation, `references`; its all-at-once ceiling, `ceilings`; and its
    live translation of the true words, `true_words`; each by the clip's name, or why it has none."""

    translating: Translating
    references: Mapping[str, "str | ClosenessUnscored"]
    ceilings: Mapping[str, "float | CeilingUnscored"]
    true_words: Mapping[str, "float | TrueWordsUnscored"]


@dataclass(frozen=True)
class Translated:
    """A Test clip of a translated run whose every translation answered: its Translation closeness, `closeness`, how
    close, by chrF, out of 100, what its reader read translated at its end is to its reference translation, Opus's
    Korean of its Answer key's words (#532); and its all-at-once `ceiling`, how close the run's translator's Korean of
    those words, translated all at once, is to the same reference, the best live translation can expect, or why it
    has none (#533)."""

    closeness: float
    ceiling: "float | CeilingUnscored"
    # How close the run's translator's Korean of the Answer key's words, played into Bubbles as they were said and
    # translated live as in a session, is to the same reference, or why it has none (#534).
    true_words: "float | TrueWordsUnscored"


@dataclass(frozen=True)
class TrueWordsUnscored:
    """A Test clip whose Answer key's words, translated live, got no answer at least once, and `why`, in plain
    English: only its live translation of the true words isn't scored (#534)."""

    why: str


@dataclass(frozen=True)
class CeilingUnscored:
    """A Test clip whose Answer key's words, translated all at once, got no answer, and `why`, in plain English: only
    its all-at-once ceiling isn't scored (#533)."""

    why: str


@dataclass(frozen=True)
class ClosenessUnscored:
    """A Test clip of a translated run whose every translation answered but which has no reference translation, as it
    came back not Korean or not at all, and `why`, in plain English: what its reader saw is scored, its Translation
    closeness isn't (#532)."""

    why: str


@dataclass(frozen=True)
class TranslationUnscored:
    """A Test clip of a translated run some of whose translations gave no answer, and `why`, in plain English: what
    its reader saw is not scored, nor its Translation closeness, so a failure never reads as a broken limit
    (spec #470)."""

    why: str


def checked(reading: AsHeard | Translating) -> Stopped | None:
    """Stopped, saying why, when `reading` translates and its translator can't translate one small sentence: no
    internet, Anthropic down or the key refused; otherwise None, a run reading as heard asking nothing."""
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
    """How one Test clip's Stand-in Phones read, as its run's `reading` says; and, once it has played, how its
    translations went."""

    def __init__(self, reading: AsHeard | TranslatingWithReferences) -> None:
        self._reading = reading
        self._failed = False

    @property
    def reads_in(self) -> str | None:
        """The Reading language every Stand-in Phone reads, or None, as heard."""
        match self._reading:
            case AsHeard():
                return None
            case TranslatingWithReferences():
                return KOREAN

    @property
    def bubble_dials(self) -> BubbleDials:
        """The dials the clip's session's Bubbles are made by."""
        match self._reading:
            case AsHeard():
                return TODAYS_BUBBLE_DIALS
            case TranslatingWithReferences(translating=Translating(bubble_dials=bubble_dials)):
                return bubble_dials

    def translator(self, session_clock: SteppedClock) -> Translator:
        """The translator of the clip's session, on its `session_clock`."""
        match self._reading:
            case AsHeard():
                # Nobody reads another language, so it is never asked.
                return FakeTranslator(session_clock, delay=0)
            case TranslatingWithReferences(translating=Translating(translator, clock)):
                return timed_on(clock, _Counted(translator, self._answered))(session_clock)

    def translation(
        self, name: str, played: PlayedTable
    ) -> AsHeard | Translated | ClosenessUnscored | TranslationUnscored:
        """How the translations of the clip, named `name`, went, once it has `played`: its Translation closeness, to
        its reference translation; its closeness alone Unscored, saying why, when it has none; or its whole
        translation Unscored, saying why, when any live translation gave no answer."""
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
    """`reading` knowing the reference translation of each Test clip whose Answer key is `answer_keys`, by its name,
    of its words, one line per turn, in the order said: the one kept in `folder` on `shelf`, the folder of the clips'
    set, or, when none is, one made now by `reading`'s reference translator, asked for plain, faithful Korean, and
    kept there, so it is made once (#532). One that comes back not Korean, most of its letters not Hangul, or not at
    all, is kept nowhere: its clip has instead why its Translation closeness isn't scored. Each clip with a reference
    has its all-at-once ceiling too: its Answer key's words translated all at once by `reading`'s translator, scored
    against the reference, or why not, when that gets no answer (#533); and its live translation of the true words,
    its Answer key played into Bubbles as said and translated live, as `_true_words_read` reads it, scored against
    the reference, or why not, when any of those translations gets no answer (#534)."""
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
    """How close `translated` is to `reference`, by chrF, or `unscored` when there is no translation."""
    return unscored if translated is None else chrf(translated, reference)


def _said(answer_key: "Sequence[AnswerLine]") -> str:
    """Every word of `answer_key`, one line per turn, in the order the turns began."""
    turns = sorted(answer_key, key=lambda line: line.start_s)
    return "\n".join(" ".join(word.text for word in line.words) for line in turns)


async def _true_words_read(answer_key: "Sequence[AnswerLine]", reading: Translating) -> str | None:
    """What a reader reads at the end of `answer_key`'s words played into Bubbles made by `reading`'s dials as they
    were said and translated live by `reading`'s translator, timed as `timed_on` times it, as in a session (#534):
    each turn a Live line of its speaker's voice, each word shown final at the first beat of hearing after it is said,
    the turn saved at the first after its last word. None when any translation got no answer."""
    clock = SteppedClock.moved_only_by_steps()
    answers: list[Translation | None] = []
    translator = timed_on(reading.clock, _Counted(reading.translator, answers.append))(clock)
    bubbles = Bubbles(translator, clock, reading.bubble_dials, lambda _language, _bubble: None)
    bubbles.read_in(frozenset({KOREAN}))
    turns = sorted(answer_key, key=lambda line: line.start_s)
    voices = {speaker: number for number, speaker in enumerate(dict.fromkeys(turn.speaker for turn in turns))}
    # How many of each turn's words are shown, one more once it is saved.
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
    """Whether most of `text`'s letters are Hangul, so an English answer never becomes the yardstick (#515)."""
    letters = [letter for letter in text if letter.isalpha()]
    return sum("HANGUL" in unicodedata.name(letter, "") for letter in letters) * 2 > len(letters)


def _read_at_the_end(played: PlayedTable) -> str:
    """What a reader of a `played` clip read translated at its end, every Bubble's translated words, in order, on its
    Host's Phone; as every Stand-in Phone reads Korean, and none leaves early, each reads the same."""
    last = next(iter(played.shown.values()))[-1]
    return "\n".join(bubble.translated for bubble in last.bubbles)


def chrf(hypothesis: str, reference: str) -> float:
    """chrF (Popović 2015), out of 100: how many character n-grams, of 1 to _CHRF_LONGEST characters, spaces left out,
    `hypothesis` shares with `reference`, as their precision and recall averaged over the lengths both have, then
    weighed into one F-score, recall _CHRF_BETA times as much as precision; 0 when either is too short to have any."""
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
    """A Translator answering as `translator` does, telling `answered` of each answer, None for each failure."""

    def __init__(self, translator: Translator, answered: Callable[[Translation | None], None]) -> None:
        self._translator = translator
        self._answered = answered

    async def translate(self, asked: ToTranslate) -> Translation | None:
        answer = await self._translator.translate(asked)
        self._answered(answer)
        return answer
