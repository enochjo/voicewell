"""Translating on the Bench (spec #470): how a run's Stand-in Phones read, the words as heard or translated into
Korean, `scripts/bench --translate`; the small translation a translated run checks first; and how each Test clip's
translations went, its Translation closeness among it, an error making them Unscored, never a broken limit."""

import asyncio
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from voicewell.bench.run_record import Stopped
from voicewell.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock import Clock
from voicewell.clock.fake import SteppedClock
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials, PlayedTable, timed_on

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
    Bubbles made by `bubble_dials`: today's, TODAYS_BUBBLE_DIALS, for the owner's runs."""

    translator: Translator
    clock: Clock
    bubble_dials: BubbleDials


@dataclass(frozen=True)
class Translated:
    """A Test clip of a translated run whose every translation answered: its Translation closeness, `closeness`, how
    close, by chrF, out of 100, what its reader read translated at its end is to its Saved lines translated all at
    once afterwards, so it scores only what translating live loses, not what hearing got wrong (spec #470)."""

    closeness: float


@dataclass(frozen=True)
class ClosenessUnscored:
    """A Test clip of a translated run whose every translation answered but whose Saved lines got no translation all
    at once, and `why`, in plain English: what its reader saw is scored, its Translation closeness isn't (spec #470)."""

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
        case Translating(translator, _):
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

    def __init__(self, reading: AsHeard | Translating) -> None:
        self._reading = reading
        self._failed = False

    @property
    def reads_in(self) -> str | None:
        """The Reading language every Stand-in Phone reads, or None, as heard."""
        match self._reading:
            case AsHeard():
                return None
            case Translating():
                return KOREAN

    @property
    def bubble_dials(self) -> BubbleDials:
        """The dials the clip's session's Bubbles are made by."""
        match self._reading:
            case AsHeard():
                return TODAYS_BUBBLE_DIALS
            case Translating(bubble_dials=bubble_dials):
                return bubble_dials

    def translator(self, session_clock: SteppedClock) -> Translator:
        """The translator of the clip's session, on its `session_clock`."""
        match self._reading:
            case AsHeard():
                # Nobody reads another language, so it is never asked.
                return FakeTranslator(session_clock, delay=0)
            case Translating(translator, clock):
                return timed_on(clock, _Counted(translator, self._answered))(session_clock)

    def translation(
        self, name: str, played: PlayedTable
    ) -> AsHeard | Translated | ClosenessUnscored | TranslationUnscored:
        """How the translations of the clip, named `name`, went, once it has `played`: its Translation closeness, its
        Saved lines translated all at once by its run's translator; its closeness alone Unscored, saying why, when
        that gives no answer; or its whole translation Unscored, saying why, when any live translation gave none."""
        match self._reading:
            case AsHeard():
                return AS_HEARD
            case Translating(translator, _):
                if self._failed:
                    return TranslationUnscored(f"{name}'s translator gave no whole answer at least once")
                saved = "\n".join(" ".join(word.text for word in line.words) for line in played.saved)
                at_once = asyncio.run(translator.translate(ToTranslate(saved, KOREAN, (), "")))
                if at_once is None:
                    # No answer may be an outage or an answer cut off or unreadable: the port doesn't say which.
                    return ClosenessUnscored(
                        f"{name}'s Saved lines got no translation all at once, as no whole answer came back, so its "
                        "Translation closeness isn't scored"
                    )
                return Translated(chrf(_read_at_the_end(played), at_once.text))

    def _answered(self, answer: Translation | None) -> None:
        self._failed = self._failed or answer is None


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
