"""Every Measure the Bench scores a Test clip on (ADRs 142 and 143), and a clip's, a Scenario's and a run's results.

Adding a Measure is one entry in `MEASURES` or `TRANSLATED_MEASURES`, which adds it to every result and the summary."""

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from voicewell.bench.scoring.scoring import ClipScore, ReaderScore
from voicewell.bench.hearings import AsHeard, Translating
from voicewell.bench.scoring.translation_closeness import Scored, Translated, Unanswered, Unscored
from voicewell.hearing import HeardWith


@dataclass(frozen=True)
class ClipResult:
    """One Test clip played and scored (ADR 142): the record every Measure is read from. `reader` is None unless every
    translation answered (spec #470)."""

    name: str
    score: ClipScore
    reader: ReaderScore | None
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str
    translation: AsHeard | Translated | Unanswered

    @property
    def measures(self) -> dict["Measure", float | None]:
        """Each Measure of the clip, by its translation, and its figure, None when the clip has none."""
        measures: tuple[Measure, ...]
        match self.translation:
            case AsHeard():
                measures = MEASURES
            case Translated() | Unanswered():
                measures = TRANSLATED_MEASURES
        return {measure: measure.read(self) for measure in measures}

    @property
    def counts(self) -> dict[str, int]:
        """Every word and line count its Measures are figured from, by its field in the results."""
        return {count: read(self) for measure in self.measures for count, read in measure.counts.items()}

    def __getitem__(self, measure: "Measure") -> float | None:
        return measure.read(self)


@dataclass(frozen=True)
class Unmarked:
    """Shown beside the headline, with no limit, `phrase` after the figure."""

    phrase: str


@dataclass(frozen=True)
class InASentence:
    """Said in a sentence of its own, the figure in place of the `sentence`'s {}."""

    sentence: str


@dataclass(frozen=True)
class Limit:
    """ADR 100's limit on a Measure, passed or broken Scenario by Scenario, with no verdict across them (ADR 140):
    passed by a figure at most `most`, or only under it."""

    most: float
    passed: Literal["at most", "under"]

    def passed_by(self, value: float) -> bool:
        """Whether `value` keeps within the limit."""
        match self.passed:
            case "at most":
                return value <= self.most
            case "under":
                return value < self.most

    def allows(self, figure: str) -> str:
        """What ADR 100 allows, `figure` being the limit as its Measure writes it."""
        match self.passed:
            case "at most":
                return f"ADR 100 allows {figure}"
            case "under":
                return f"ADR 100 allows under {figure}"


def figured(figure: str, value: float | None) -> str:
    """`value` written as `figure` says, or a dash for a figure no clip has."""
    return "—" if value is None else figure.format(value)


@dataclass(frozen=True, eq=False)
class Measure:
    """One thing the Bench scores a Test clip on; `name` is its field in a clip's and a Scenario's results."""

    name: str
    figure: str
    shown: InASentence | Unmarked
    read: Callable[[ClipResult], float | None]
    counts: Mapping[str, Callable[[ClipResult], int]] = field(default_factory=dict)

    def said(self, value: float | None) -> str:
        """`value` as the summary says it, a dash for a figure no clip has."""
        match self.shown:
            case InASentence(sentence):
                return sentence.format(figured(self.figure, value))
            case Unmarked(phrase):
                return f"{figured(self.figure, value)} {phrase}"

    def said_with_its_limit(self, value: float | None) -> str:
        """`value` said, and, for a Measure held to a limit, what the limit allows and whether `value` passed it."""
        return self.said(value)


@dataclass(frozen=True, eq=False, kw_only=True)
class HeldMeasure(Measure):
    """A Measure held to ADR 100's `limit`."""

    limit: Limit

    def said_with_its_limit(self, value: float | None) -> str:
        allows = self.limit.allows(figured(self.figure, self.limit.most))
        if value is None:
            return f"{self.said(value)}; {allows}"
        return f"{self.said(value)}; {allows}: {self.limit_mark(value)}"

    def limit_mark(self, value: float) -> str:
        """ "passed" or "broken", as `value` keeps within the limit or not."""
        return "passed" if self.limit.passed_by(value) else "broken"


_SHARE = "{:.1%}"
_SECONDS = "{:.2f} s"
HEADLINE = Measure(
    "tcpwer",
    _SHARE,
    InASentence("{} of words wrong"),
    lambda clip: clip.score.tcpwer,
    counts={"wrong_words": lambda clip: clip.score.wrong_words},
)
# ADR 100's limits, in seconds after a word is said, in hearing's own language.
FIRST_SHOWN_SECONDS_ALLOWED = 1
FIRST_SHOWN_TYPICAL = HeldMeasure(
    "first_shown_typical_s",
    _SECONDS,
    InASentence("Phones first showed words typically {} after they were said"),
    lambda clip: clip.score.first_shown_typical_s,
    limit=Limit(FIRST_SHOWN_SECONDS_ALLOWED, "at most"),
)
FIRST_SHOWN_SLOWEST = HeldMeasure(
    "first_shown_slowest_s",
    _SECONDS,
    InASentence("Phones first showed the slowest one word in ten {} after it was said"),
    lambda clip: clip.score.first_shown_slowest_s,
    limit=Limit(FIRST_SHOWN_SECONDS_ALLOWED, "at most"),
)
FINAL_SECONDS_ALLOWED = 3
FINAL_TYPICAL = HeldMeasure(
    "final_typical_s",
    _SECONDS,
    InASentence("Phones showed words final typically {} after they were said"),
    lambda clip: clip.score.final_typical_s,
    limit=Limit(FINAL_SECONDS_ALLOWED, "at most"),
)
FINAL_SLOWEST = HeldMeasure(
    "final_slowest_s",
    _SECONDS,
    InASentence("Phones showed the slowest one word in ten final {} after it was said"),
    lambda clip: clip.score.final_slowest_s,
    limit=Limit(FINAL_SECONDS_ALLOWED, "at most"),
)
# ADR 100's limit, in shown words taken back for each final word.
ERASURE_ALLOWED = 0.2
ERASURE = HeldMeasure(
    "erasure",
    "{:.2f}",
    InASentence("Phones took back {} shown words for each final word"),
    lambda clip: clip.score.erasure,
    counts={"erased_words": lambda clip: clip.score.erased_words, "saved_words": lambda clip: clip.score.final_words},
    limit=Limit(ERASURE_ALLOWED, "under"),
)
# In the order results hold them and the summary says them.
MEASURES = (
    HEADLINE,
    Measure(
        "greedy_tcorc_wer",
        _SHARE,
        Unmarked("wrong whoever said them (greedy tcORC-WER)"),
        lambda clip: clip.score.greedy_tcorc_wer,
    ),
    Measure(
        "wrong_person",
        _SHARE,
        Unmarked("credited to the wrong person"),
        lambda clip: clip.score.wrong_person,
    ),
    Measure(
        "missed",
        _SHARE,
        Unmarked("missed"),
        lambda clip: clip.score.missed,
        counts={"missed_words": lambda clip: clip.score.missed_words},
    ),
    # Overheard copies are counted within the extra words (ADR 142).
    Measure(
        "extra",
        _SHARE,
        Unmarked("extra"),
        lambda clip: clip.score.extra,
        counts={"extra_words": lambda clip: clip.score.extra_words},
    ),
    Measure(
        "misheard",
        _SHARE,
        Unmarked("misheard"),
        lambda clip: clip.score.misheard,
        counts={"misheard_words": lambda clip: clip.score.misheard_words},
    ),
    # Of the misheard words, those shown as heard, not guessed: a wrong word that looks sure (spec #709).
    Measure(
        "misheard_as_heard",
        _SHARE,
        Unmarked("misheard and shown as heard, not guessed"),
        lambda clip: clip.score.misheard_as_heard,
        counts={"misheard_as_heard_words": lambda clip: clip.score.misheard_as_heard_words},
    ),
    Measure(
        "overheard_copies",
        _SHARE,
        Unmarked("Overheard copies"),
        lambda clip: clip.score.overheard_copies,
        counts={"overheard_copy_words": lambda clip: clip.score.overheard_copy_words},
    ),
    Measure(
        "short_reply_credit",
        _SHARE,
        Unmarked("of short replies credited to their speaker's voice"),
        lambda clip: clip.score.short_reply_credit,
        counts={
            "short_replies": lambda clip: clip.score.short_replies,
            "short_replies_credited": lambda clip: clip.score.short_replies_credited,
        },
    ),
    Measure(
        "voice_changes_per_100_lines",
        "{:.1f}",
        Unmarked("shown lines' voice changes per 100 Saved lines"),
        lambda clip: clip.score.voice_changes_per_100_lines,
        counts={
            "voice_changes": lambda clip: clip.score.voice_changes,
            "saved_lines": lambda clip: clip.score.saved_lines,
        },
    ),
    Measure(
        "last_voice_change_s",
        _SECONDS,
        Unmarked("from a line first shown to its last voice change"),
        lambda clip: clip.score.last_voice_change_s,
    ),
    Measure(
        "corrected_lines_per_100_lines",
        "{:.1f}",
        Unmarked("Saved lines renamed by a join of two voices per 100 Saved lines"),
        lambda clip: clip.score.corrected_lines_per_100_lines,
        counts={"corrected_lines": lambda clip: clip.score.corrected_lines},
    ),
    Measure(
        "corrected_words_per_100_words",
        "{:.1f}",
        Unmarked("words renamed by a join of two voices per 100 saved words"),
        lambda clip: clip.score.corrected_words_per_100_words,
        counts={"corrected_words": lambda clip: clip.score.corrected_words},
    ),
    Measure(
        "correction_typical_s",
        _SECONDS,
        Unmarked("from a line said to its renaming by a join, typically"),
        lambda clip: clip.score.correction_typical_s,
    ),
    Measure(
        "correction_slowest_s",
        _SECONDS,
        Unmarked("from a line said to its renaming by a join, at the slowest"),
        lambda clip: clip.score.correction_slowest_s,
    ),
    Measure(
        "guessed_right",
        _SHARE,
        Unmarked("of Guessed words right"),
        lambda clip: clip.score.guessed_right,
        counts={
            "guessed_words": lambda clip: clip.score.guessed_words,
            "guessed_right_words": lambda clip: clip.score.guessed_right_words,
        },
    ),
    # A wrong guess is a misheard or an extra word, shown marked as a guess.
    Measure(
        "guessed_wrong",
        _SHARE,
        Unmarked("Guessed words wrong, of words said"),
        lambda clip: clip.score.guessed_wrong,
        counts={"guessed_wrong_words": lambda clip: clip.score.guessed_wrong_words},
    ),
    FIRST_SHOWN_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FINAL_TYPICAL,
    FINAL_SLOWEST,
    ERASURE,
)
# How close the whole system's live translation came to the reference translation (#532).
TRANSLATION_CLOSENESS = Measure(
    "translation_closeness",
    "{:.1f}",
    Unmarked("Translation closeness (chrF, out of 100) to Opus's Korean of the Answer key"),
    lambda clip: _score(clip, lambda translated: translated.closeness),
)
# #533: the best live translation can expect.
TRANSLATION_CEILING = Measure(
    "translation_ceiling",
    "{:.1f}",
    Unmarked("all-at-once ceiling (chrF, out of 100): Haiku's Korean of the Answer key translated all at once"),
    lambda clip: _score(clip, lambda translated: translated.ceiling),
)
# #534: the whole system's closeness below it is what hearing loses; it below the ceiling, what translating live loses.
TRANSLATION_TRUE_WORDS = Measure(
    "translation_true_words",
    "{:.1f}",
    Unmarked("live translation of the true words (chrF, out of 100): Haiku's Korean of the Answer key played live"),
    lambda clip: _score(clip, lambda translated: translated.true_words),
)


def _score(clip: ClipResult, read: Callable[[Translated], Scored | Unscored]) -> float | None:
    match clip.translation:
        case Translated():
            match read(clip.translation):
                case Scored(points):
                    return points
                case Unscored():
                    return None
        case AsHeard() | Unanswered():
            return None


# ADR 100's limits for the reader, in seconds after the spoken words are said.
READER_FIRST_SHOWN_SECONDS_ALLOWED = 3
READER_FINAL_SECONDS_ALLOWED = 5


def _reader(read: Callable[[ReaderScore], float | None]) -> Callable[[ClipResult], float | None]:
    return lambda clip: None if clip.reader is None else read(clip.reader)


def _reader_count(read: Callable[[ReaderScore], int]) -> Callable[[ClipResult], int]:
    return lambda clip: 0 if clip.reader is None else read(clip.reader)


READER_MEASURES = (
    HeldMeasure(
        "reader_first_shown_typical_s",
        _SECONDS,
        InASentence("readers first saw translated words typically {} after they were said"),
        _reader(lambda reader: reader.first_shown_typical_s),
        limit=Limit(READER_FIRST_SHOWN_SECONDS_ALLOWED, "at most"),
    ),
    HeldMeasure(
        "reader_first_shown_slowest_s",
        _SECONDS,
        InASentence("readers first saw the slowest one translated word in ten {} after it was said"),
        _reader(lambda reader: reader.first_shown_slowest_s),
        limit=Limit(READER_FIRST_SHOWN_SECONDS_ALLOWED, "at most"),
    ),
    HeldMeasure(
        "reader_final_typical_s",
        _SECONDS,
        InASentence("readers saw translated words final typically {} after they were said"),
        _reader(lambda reader: reader.final_typical_s),
        limit=Limit(READER_FINAL_SECONDS_ALLOWED, "at most"),
    ),
    HeldMeasure(
        "reader_final_slowest_s",
        _SECONDS,
        InASentence("readers saw the slowest one translated word in ten final {} after it was said"),
        _reader(lambda reader: reader.final_slowest_s),
        limit=Limit(READER_FINAL_SECONDS_ALLOWED, "at most"),
    ),
    HeldMeasure(
        "reader_erasure",
        "{:.2f}",
        InASentence("Phones took back {} shown translated words for each final one"),
        _reader(lambda reader: reader.erasure),
        counts={
            "erased_translated_words": _reader_count(lambda reader: reader.erased_words),
            "translated_words": _reader_count(lambda reader: reader.final_words),
        },
        limit=Limit(ERASURE_ALLOWED, "under"),
    ),
)
TRANSLATED_MEASURES = (*MEASURES, TRANSLATION_CLOSENESS, TRANSLATION_TRUE_WORDS, TRANSLATION_CEILING, *READER_MEASURES)


def measures_of(reading: AsHeard | Translating) -> tuple[Measure, ...]:
    """Every Measure of a run read as `reading` says."""
    match reading:
        case AsHeard():
            return MEASURES
        case Translating():
            return TRANSLATED_MEASURES


def unmarked(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    """Those of `measures` shown beside the headline, in their order."""
    return tuple(measure for measure in measures if isinstance(measure.shown, Unmarked))


def held_to_a_limit(measures: Sequence[Measure]) -> tuple[HeldMeasure, ...]:
    """Those of `measures` held to a limit, in their order."""
    return tuple(measure for measure in measures if isinstance(measure, HeldMeasure))


@dataclass(frozen=True)
class NamesFound:
    """How a run's voices were named, its Test clips being one Group's sessions in the order played (spec
    #470): Named right over the words of people from an earlier clip, shown under their own name at Final; Named
    wrong over every word, ever shown under a name not their speaker's."""

    returning_words: int
    named_right_words: int
    words: int
    named_wrong_words: int

    @property
    def named_right(self) -> float | None:
        return self.named_right_words / self.returning_words if self.returning_words else None

    @property
    def named_wrong(self) -> float | None:
        return self.named_wrong_words / self.words if self.words else None

    @classmethod
    def of(cls, played: Sequence[ClipResult]) -> "NamesFound":
        """How the voices of `played`, in the order played, were named; a person counts as returning from the clip
        after the one they were first in."""
        met: set[str] = set()
        returning = right = words = wrong = 0
        for clip in played:
            for person, named in clip.score.names.items():
                if person in met:
                    returning += named.words
                    right += named.named_right
                words += named.words
                wrong += named.named_wrong
            met |= set(clip.score.names)
        return cls(returning, right, words, wrong)


@dataclass(frozen=True)
class ScenarioResult:
    """One Scenario's results over its scored clips; a figure is None when no clip has it."""

    scenario: str
    figures: Mapping[Measure, float | None]
    overheard_copy_words: int
    test_clips: Sequence[ClipResult]

    def __getitem__(self, measure: Measure) -> float | None:
        return self.figures[measure]

    @classmethod
    def of(cls, scenario: str, clips: Sequence[ClipResult], measures: Sequence[Measure]) -> "ScenarioResult":
        """The headline is pooled over all the clips' words, so a longer clip weighs more (spec #433); every
        other measure is the mean of the clips that have it (ADR 142)."""
        figures = {measure: _mean(measure, clips) for measure in measures}
        said = sum(clip.score.words_said for clip in clips)
        figures[HEADLINE] = sum(clip.counts["wrong_words"] for clip in clips) / said
        overheard = sum(clip.counts["overheard_copy_words"] for clip in clips)
        return cls(scenario, figures, overheard, clips)


def _mean(measure: Measure, clips: Sequence[ClipResult]) -> float | None:
    there = [value for clip in clips if (value := clip[measure]) is not None]
    return statistics.mean(there) if there else None


@dataclass(frozen=True)
class NotScored:
    """A scored clip's translation, or part of it, unscored because its translator gave no answer, never a broken
    limit (spec #470)."""

    name: str
    scenario: str
    why: str


@dataclass(frozen=True)
class Found:
    """What a Bench run found, for the results file and the summary to lay out."""

    played_with: HeardWith
    scenarios: Sequence[ScenarioResult]
    reading: AsHeard | Translating
    translations_unscored: Sequence[NotScored]
    named: NamesFound

    @property
    def measures(self) -> tuple[Measure, ...]:
        return measures_of(self.reading)

    @classmethod
    def of(
        cls,
        by_scenario: Mapping[str, Sequence[str]],
        played_with: HeardWith,
        played: Mapping[str, ClipResult],
        reading: AsHeard | Translating,
    ) -> "Found":
        """What a run read as `reading` found, its clips `played`, by name, and each Scenario's clips named in
        `by_scenario`, in its order."""
        scenarios = [
            ScenarioResult.of(scenario, [played[name] for name in names], measures_of(reading))
            for scenario, names in by_scenario.items()
        ]
        translations_unscored = [
            NotScored(clip.name, result.scenario, why)
            for result in scenarios
            for clip in result.test_clips
            for why in _unscored(clip.translation)
        ]
        named = NamesFound.of([clip for result in scenarios for clip in result.test_clips])
        return cls(played_with, scenarios, reading, translations_unscored, named)


def _unscored(translation: AsHeard | Translated | Unanswered) -> tuple[str, ...]:
    match translation:
        case AsHeard():
            return ()
        case Translated() | Unanswered():
            return translation.unscored


__all__ = [
    "HEADLINE",
    "MEASURES",
    "TRANSLATED_MEASURES",
    "ClipResult",
    "Found",
    "HeldMeasure",
    "Measure",
    "NamesFound",
    "NotScored",
    "ScenarioResult",
    "figured",
    "held_to_a_limit",
    "unmarked",
]
