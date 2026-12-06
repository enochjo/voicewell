"""Every Measure the Bench scores a Test clip on (ADRs 142 and 143), and a clip's, a Scenario's and a run's results.

Adding a Measure is one entry in `MEASURES` or `TRANSLATED_MEASURES`, which adds it to every result and the summary."""

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell.bench.replaying.replay import DOLLARS_AN_HOUR_ALLOWED, ROOM_PHONES, PlayedBack
from voicewell.bench.replaying.scoring import ClipScore, NamedWords, ReaderScore
from voicewell.bench.replaying.translating import (
    AsHeard,
    CeilingUnscored,
    ClosenessUnscored,
    Translated,
    TranslationUnscored,
    TrueWordsUnscored,
)
from voicewell.bench.run_record import Clips


@dataclass(frozen=True)
class Unscored:
    """A Test clip whose Recorded hearing replayed but whose Transcript couldn't be scored (ADR 142)."""

    why: str


@dataclass(frozen=True)
class PlayedClip:
    """One Test clip played and scored: the record every Measure is read from. `reader` is None unless every
    translation answered (spec #470)."""

    name: str
    score: ClipScore
    reader: ReaderScore | None
    dollars_an_hour_for_a_room: float
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str
    translation: AsHeard | Translated | ClosenessUnscored | TranslationUnscored

    @classmethod
    def of(cls, name: str, scored: ClipScore, reader: ReaderScore | None, played_back: PlayedBack) -> "PlayedClip":
        replayed = played_back.replayed
        return cls(
            name=name,
            score=scored,
            reader=reader,
            dollars_an_hour_for_a_room=played_back.dollars_an_hour_for_a_room,
            largest_place_gap_samples=replayed.largest_place_gap,
            place_gap_warning=replayed.near_the_limit,
            card=played_back.card,
            translation=played_back.translation,
        )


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
    """ADR 100's limit on a Measure, passed or broken Scenario by Scenario, with no verdict across them (ADR 140)."""

    most: float
    under: bool = False

    def passed_by(self, value: float) -> bool:
        return value < self.most if self.under else value <= self.most


@dataclass(frozen=True, eq=False)
class Measure:
    """One thing the Bench scores a Test clip on; `name` is its field in a clip's and a Scenario's results."""

    name: str
    figure: str
    shown: InASentence | Unmarked
    read: Callable[[PlayedClip], float | None]
    counts: Mapping[str, Callable[[PlayedClip], int]] = field(default_factory=dict)
    limit: Limit | None = None

    @property
    def fields(self) -> tuple[str, ...]:
        return (self.name, *self.counts)

    def figure_of(self, value: float | None) -> str:
        return "—" if value is None else self.figure.format(value)

    def said(self, value: float | None) -> str:
        match self.shown:
            case InASentence(sentence):
                return sentence.format(self.figure_of(value))
            case Unmarked(phrase):
                return f"{self.figure_of(value)} {phrase}"

    def held_said(self, value: float | None) -> str:
        assert self.limit is not None, f"{self.name} carries no limit"
        allows = f"ADR 100 allows {'under ' if self.limit.under else ''}{self.figure_of(self.limit.most)}"
        if value is None:
            return allows
        return f"{allows}: {self.limit_mark(value)}"

    def limit_mark(self, value: float) -> str:
        assert self.limit is not None, f"{self.name} carries no limit"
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
FIRST_SHOWN_TYPICAL = Measure(
    "first_shown_typical_s",
    _SECONDS,
    InASentence("Phones first showed words typically {} after they were said"),
    lambda clip: clip.score.first_shown_typical_s,
    limit=Limit(FIRST_SHOWN_SECONDS_ALLOWED),
)
FIRST_SHOWN_SLOWEST = Measure(
    "first_shown_slowest_s",
    _SECONDS,
    InASentence("Phones first showed the slowest one word in ten {} after it was said"),
    lambda clip: clip.score.first_shown_slowest_s,
    limit=Limit(FIRST_SHOWN_SECONDS_ALLOWED),
)
FINAL_SECONDS_ALLOWED = 3
FINAL_TYPICAL = Measure(
    "final_typical_s",
    _SECONDS,
    InASentence("Phones showed words final typically {} after they were said"),
    lambda clip: clip.score.final_typical_s,
    limit=Limit(FINAL_SECONDS_ALLOWED),
)
FINAL_SLOWEST = Measure(
    "final_slowest_s",
    _SECONDS,
    InASentence("Phones showed the slowest one word in ten final {} after it was said"),
    lambda clip: clip.score.final_slowest_s,
    limit=Limit(FINAL_SECONDS_ALLOWED),
)
ERASURE_ALLOWED = 0.2
ERASURE = Measure(
    "erasure",
    "{:.2f}",
    InASentence("Phones took back {} shown words for each final word"),
    lambda clip: clip.score.erasure,
    counts={"erased_words": lambda clip: clip.score.erased_words, "saved_words": lambda clip: clip.score.saved_words},
    limit=Limit(ERASURE_ALLOWED, under=True),
)
COST = Measure(
    "dollars_an_hour_for_a_room",
    "${:.2f}",
    InASentence(f"a room of {ROOM_PHONES} Phones costs {{}} an hour"),
    lambda clip: clip.dollars_an_hour_for_a_room,
    limit=Limit(DOLLARS_AN_HOUR_ALLOWED),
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
        Unmarked("Saved lines re-credited by the Correction pass per 100 Saved lines"),
        lambda clip: clip.score.corrected_lines_per_100_lines,
        counts={"corrected_lines": lambda clip: clip.score.corrected_lines},
    ),
    Measure(
        "corrected_words_per_100_words",
        "{:.1f}",
        Unmarked("words moved by the Correction pass per 100 saved words"),
        lambda clip: clip.score.corrected_words_per_100_words,
        counts={"corrected_words": lambda clip: clip.score.corrected_words},
    ),
    Measure(
        "correction_typical_s",
        _SECONDS,
        Unmarked("from a line said to its correction, typically"),
        lambda clip: clip.score.correction_typical_s,
    ),
    Measure(
        "correction_slowest_s",
        _SECONDS,
        Unmarked("from a line said to its correction, at the slowest"),
        lambda clip: clip.score.correction_slowest_s,
    ),
    FIRST_SHOWN_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FINAL_TYPICAL,
    FINAL_SLOWEST,
    ERASURE,
    COST,
)
# Spec #470, #532.
TRANSLATION_CLOSENESS = Measure(
    "translation_closeness",
    "{:.1f}",
    Unmarked("Translation closeness (chrF, out of 100) to Opus's Korean of the Answer key"),
    lambda clip: clip.translation.closeness if isinstance(clip.translation, Translated) else None,
)
# #533: the best live translation can expect.
TRANSLATION_CEILING = Measure(
    "translation_ceiling",
    "{:.1f}",
    Unmarked("all-at-once ceiling (chrF, out of 100): Haiku's Korean of the Answer key translated all at once"),
    lambda clip: (
        clip.translation.ceiling
        if isinstance(clip.translation, Translated) and isinstance(clip.translation.ceiling, float)
        else None
    ),
)
# #534: the whole system's closeness below it is what hearing loses; it below the ceiling, what translating live loses.
TRANSLATION_TRUE_WORDS = Measure(
    "translation_true_words",
    "{:.1f}",
    Unmarked("live translation of the true words (chrF, out of 100): Haiku's Korean of the Answer key played live"),
    lambda clip: (
        clip.translation.true_words
        if isinstance(clip.translation, Translated) and isinstance(clip.translation.true_words, float)
        else None
    ),
)
# ADR 100's limits for the reader, in seconds after the spoken words are said.
READER_FIRST_SHOWN_SECONDS_ALLOWED = 3
READER_FINAL_SECONDS_ALLOWED = 5


def _reader(read: Callable[[ReaderScore], float | None]) -> Callable[[PlayedClip], float | None]:
    return lambda clip: None if clip.reader is None else read(clip.reader)


def _reader_count(read: Callable[[ReaderScore], int]) -> Callable[[PlayedClip], int]:
    return lambda clip: 0 if clip.reader is None else read(clip.reader)


READER_MEASURES = (
    Measure(
        "reader_first_shown_typical_s",
        _SECONDS,
        InASentence("readers first saw translated words typically {} after they were said"),
        _reader(lambda reader: reader.first_shown_typical_s),
        limit=Limit(READER_FIRST_SHOWN_SECONDS_ALLOWED),
    ),
    Measure(
        "reader_first_shown_slowest_s",
        _SECONDS,
        InASentence("readers first saw the slowest one translated word in ten {} after it was said"),
        _reader(lambda reader: reader.first_shown_slowest_s),
        limit=Limit(READER_FIRST_SHOWN_SECONDS_ALLOWED),
    ),
    Measure(
        "reader_final_typical_s",
        _SECONDS,
        InASentence("readers saw translated words final typically {} after they were said"),
        _reader(lambda reader: reader.final_typical_s),
        limit=Limit(READER_FINAL_SECONDS_ALLOWED),
    ),
    Measure(
        "reader_final_slowest_s",
        _SECONDS,
        InASentence("readers saw the slowest one translated word in ten final {} after it was said"),
        _reader(lambda reader: reader.final_slowest_s),
        limit=Limit(READER_FINAL_SECONDS_ALLOWED),
    ),
    Measure(
        "reader_erasure",
        "{:.2f}",
        InASentence("Phones took back {} shown translated words for each final one"),
        _reader(lambda reader: reader.erasure),
        counts={
            "erased_translated_words": _reader_count(lambda reader: reader.erased_words),
            "translated_words": _reader_count(lambda reader: reader.translated_words),
        },
        limit=Limit(ERASURE_ALLOWED, under=True),
    ),
)
TRANSLATED_MEASURES = (*MEASURES, TRANSLATION_CLOSENESS, TRANSLATION_TRUE_WORDS, TRANSLATION_CEILING, *READER_MEASURES)


def measures_of(translated: bool) -> tuple[Measure, ...]:
    return TRANSLATED_MEASURES if translated else MEASURES


def unmarked(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    return tuple(measure for measure in measures if isinstance(measure.shown, Unmarked))


def held_to_a_limit(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    return tuple(measure for measure in measures if measure.limit is not None)


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's results (ADR 142); `names` feeds the run's Named right and Named wrong."""

    name: str
    measures: Mapping[Measure, float | None]
    words_said: int
    counts: Mapping[str, int]
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str
    translation: AsHeard | Translated | ClosenessUnscored | TranslationUnscored
    names: Mapping[str, NamedWords]

    def __post_init__(self) -> None:
        measures = measures_of(not isinstance(self.translation, AsHeard))
        assert list(self.measures) == list(measures), self
        assert list(self.counts) == [count for measure in measures for count in measure.counts], self

    def __getitem__(self, measure: Measure) -> float | None:
        return self.measures[measure]

    @classmethod
    def of(cls, played: PlayedClip) -> "ClipResult":
        measures = measures_of(not isinstance(played.translation, AsHeard))
        return cls(
            name=played.name,
            measures={measure: measure.read(played) for measure in measures},
            words_said=played.score.words_said,
            counts={count: read(played) for measure in measures for count, read in measure.counts.items()},
            largest_place_gap_samples=played.largest_place_gap_samples,
            place_gap_warning=played.place_gap_warning,
            card=played.card,
            translation=played.translation,
            names=played.score.names,
        )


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
        met: set[str] = set()
        returning = right = words = wrong = 0
        for clip in played:
            for person, named in clip.names.items():
                if person in met:
                    returning += named.words
                    right += named.named_right
                words += named.words
                wrong += named.named_wrong
            met |= set(clip.names)
        return cls(returning, right, words, wrong)


@dataclass(frozen=True)
class ScenarioResult:
    """One Scenario's results over its scored clips; a figure is None when no clip has it."""

    scenario: str
    figures: Mapping[Measure, float | None]
    overheard_copy_words: int | None
    test_clips: Sequence[ClipResult]

    def __getitem__(self, measure: Measure) -> float | None:
        return self.figures[measure]

    @classmethod
    def of(cls, scenario: str, clips: Sequence[ClipResult], measures: Sequence[Measure]) -> "ScenarioResult":
        """The headline is pooled over all the clips' words, so a longer clip weighs more (spec #433); every
        other measure is the mean of the clips that have it (ADR 142)."""
        figures = {measure: _mean(measure, clips) for measure in measures}
        said = sum(clip.words_said for clip in clips)
        figures[HEADLINE] = sum(clip.counts["wrong_words"] for clip in clips) / said if said else None
        overheard = sum(clip.counts["overheard_copy_words"] for clip in clips) if clips else None
        return cls(scenario, figures, overheard, clips)


def _mean(measure: Measure, clips: Sequence[ClipResult]) -> float | None:
    there = [value for clip in clips if (value := clip[measure]) is not None]
    return statistics.mean(there) if there else None


@dataclass(frozen=True)
class NotScored:
    """A clip not scored, a Bench bug (ADR 142); or a scored clip's translation, or part of it, unscored because
    its translator gave no answer, never a broken limit (spec #470)."""

    name: str
    scenario: str
    why: str


@dataclass(frozen=True)
class Found:
    """What a Bench run found, for the results file and the summary to lay out."""

    clips: Clips
    played: int
    played_with: Mapping[str, object]
    scenarios: Sequence[ScenarioResult]
    not_scored: Sequence[NotScored]
    translated: bool
    translations_unscored: Sequence[NotScored]
    named: NamesFound

    @property
    def measures(self) -> tuple[Measure, ...]:
        return measures_of(self.translated)

    @classmethod
    def of(
        cls,
        clips: Clips,
        by_scenario: Mapping[str, Sequence[str]],
        played_with: Mapping[str, object],
        played: Mapping[str, ClipResult | Unscored],
        translated: bool,
    ) -> "Found":
        scenarios, not_scored, translations_unscored = [], [], []
        for scenario, names in by_scenario.items():
            scored = []
            for name in names:
                match played[name]:
                    case Unscored(why):
                        not_scored.append(NotScored(name, scenario, why))
                    case ClipResult() as result:
                        scored.append(result)
                        match result.translation:
                            case (
                                ClosenessUnscored(why)
                                | TranslationUnscored(why)
                                | Translated(_, CeilingUnscored(why), _)
                                | Translated(_, _, TrueWordsUnscored(why))
                            ):
                                translations_unscored.append(NotScored(name, scenario, why))
                            case _:
                                pass
            scenarios.append(ScenarioResult.of(scenario, scored, measures_of(translated)))
        played_count = sum(len(names) for names in by_scenario.values())
        named = NamesFound.of([clip for result in scenarios for clip in result.test_clips])
        return cls(clips, played_count, played_with, scenarios, not_scored, translated, translations_unscored, named)


__all__ = [
    "COST",
    "HEADLINE",
    "MEASURES",
    "TRANSLATED_MEASURES",
    "ClipResult",
    "Found",
    "Limit",
    "Measure",
    "NamesFound",
    "NotScored",
    "PlayedClip",
    "ScenarioResult",
    "held_to_a_limit",
    "unmarked",
]
