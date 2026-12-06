"""Measures (ADRs 142 and 143): every Measure the Bench scores a Test clip on, each described once; a Test clip's
and a Scenario's results, which hold them; and what a Bench run found, every Scenario's results and each clip not
scored.

A Measure is described by its name, which is its field in a clip's and a Scenario's results; how it is read from a
played clip's one record, `PlayedClip`; the counts behind it, which code that doesn't have the measure doesn't have
either; ADR 100's limit on it, if it carries one; and how the summary says it. A Scenario's figure of a Measure is the
mean of its clips', but for the headline, pooled over all its words; and its results total one count, the Overheard
copies' words. Results hold every Measure in `MEASURES`, in its order, and a translated run's, those of
`TRANSLATED_MEASURES` (spec #470), so a run read as heard is scored as before. Adding a Measure is one entry in
`MEASURES`, or `TRANSLATED_MEASURES`, which adds it to every result and to the summary; where a result is written down
is the results file's own business."""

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
    """A Test clip whose Recorded hearing replayed but whose Transcript couldn't be scored, and why (ADR 142)."""

    why: str


@dataclass(frozen=True)
class PlayedClip:
    """One Test clip played from its Recorded hearing and scored: the one record every Measure, and every count behind
    one, is read from. Its `name`; its `score`; what a room of ROOM_PHONES Phones would cost an hour on one GPU of the
    kind of `card` that heard it, in dollars (ADR 100); the largest gap, in samples, between where a beat fell and
    where its Recorded hearing kept it, and whether it passed half the limit (ADR 141); and how its `translation`
    went, with its `reader`'s score once every translation answered, or None (spec #470)."""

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
        """Test clip `name`'s record, from its score, its `reader`'s, and how it was `played_back` from its Recorded
        hearing."""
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
    """A Measure the summary shows beside the headline, with no limit, as the summary words it: the `phrase` after its
    figure."""

    phrase: str


@dataclass(frozen=True)
class InASentence:
    """A Measure the summary says in a sentence of its own, the headline's, or beside its ADR 100 limit: the
    `sentence` its figure is said in, in place of its {}."""

    sentence: str


@dataclass(frozen=True)
class Limit:
    """ADR 100's limit on a Measure: the `most` it allows, or, when `under`, what it must stay under. A Scenario's figure
    of the Measure passes or breaks it, Scenario by Scenario, with no verdict across them (ADR 140)."""

    most: float
    under: bool = False

    def passed_by(self, value: float) -> bool:
        """Whether a Scenario's `value` of the Measure passes this limit, rather than breaking it."""
        return value < self.most if self.under else value <= self.most


@dataclass(frozen=True, eq=False)
class Measure:
    """One thing the Bench scores a Test clip on: its `name`, its field in a clip's and a Scenario's results; how a
    `figure` of it is written, in place of its {}; how the summary `shown` it, `InASentence` or `Unmarked`; how it is
    `read` from a played clip's record; the `counts` behind it, each a field of a clip's results by its name and how it
    is read from the record; and ADR 100's `limit` on it, if it carries one, which the summary shows it beside, each
    Scenario's figure marked passed or broken by it."""

    name: str
    figure: str
    shown: InASentence | Unmarked
    read: Callable[[PlayedClip], float | None]
    counts: Mapping[str, Callable[[PlayedClip], int]] = field(default_factory=dict)
    limit: Limit | None = None

    @property
    def fields(self) -> tuple[str, ...]:
        """This measure's fields in a clip's results: the measure, then the counts behind it."""
        return (self.name, *self.counts)

    def figure_of(self, value: float | None) -> str:
        """`value` of this measure as the summary writes it, or "—" when it isn't measured."""
        return "—" if value is None else self.figure.format(value)

    def said(self, value: float | None) -> str:
        """`value` of this measure as the summary says it: in its sentence, or with its phrase after it when
        unmarked; "—" in place of its figure when it isn't measured."""
        match self.shown:
            case InASentence(sentence):
                return sentence.format(self.figure_of(value))
            case Unmarked(phrase):
                return f"{self.figure_of(value)} {phrase}"

    def held_said(self, value: float | None) -> str:
        """This measure's limit as the summary says it beside a Scenario's `value`: what ADR 100 allows, then whether
        `value` passed or broke it; unmarked when it isn't measured."""
        assert self.limit is not None, f"{self.name} carries no limit"
        allows = f"ADR 100 allows {'under ' if self.limit.under else ''}{self.figure_of(self.limit.most)}"
        if value is None:
            return allows
        return f"{allows}: {self.limit_mark(value)}"

    def limit_mark(self, value: float) -> str:
        """Whether a Scenario's `value` of this measure "passed" or "broken" its ADR 100 limit."""
        assert self.limit is not None, f"{self.name} carries no limit"
        return "passed" if self.limit.passed_by(value) else "broken"


# A share of the words said, as the summary writes it.
_SHARE = "{:.1%}"
_SECONDS = "{:.2f} s"
# The headline, tcpWER (ADR 142): for a Scenario, the share of all its words that came out wrong, its clips' wrong
# words over all the words they say, not the mean of its clips' (spec #433).
HEADLINE = Measure(
    "tcpwer",
    _SHARE,
    InASentence("{} of words wrong"),
    lambda clip: clip.score.tcpwer,
    counts={"wrong_words": lambda clip: clip.score.wrong_words},
)
# ADR 100's limit on First shown, in hearing's own language: words shown no more than this many seconds after they
# are said.
FIRST_SHOWN_SECONDS_ALLOWED = 1
# First shown (ADR 143): how long after a word is said a Phone first shows it, Live line included, final or not;
# typically, and for the slowest one word in ten. Each is held to ADR 100's limit.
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
# ADR 100's limit on Final, in hearing's own language: words shown final no more than this many seconds after they
# are said.
FINAL_SECONDS_ALLOWED = 3
# Final (ADR 143): how long after a word is said a Phone first shows it final, Live line included; typically, and for the
# slowest one word in ten. Each is held to ADR 100's limit.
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
# ADR 100's limit on Erasure: fewer shown words later lost, for each final word, than this.
ERASURE_ALLOWED = 0.2
# Erasure (ADR 143): the words Phones showed and later lost, for each word the Saved lines end with, held to ADR 100's
# limit, which it must stay under.
ERASURE = Measure(
    "erasure",
    "{:.2f}",
    InASentence("Phones took back {} shown words for each final word"),
    lambda clip: clip.score.erasure,
    counts={"erased_words": lambda clip: clip.score.erased_words, "saved_words": lambda clip: clip.score.saved_words},
    limit=Limit(ERASURE_ALLOWED, under=True),
)
# What a room of Phones costs an hour on one rented GPU, as replay prices it, held to ADR 100's limit. The summary
# names the kinds of Card it was worked out on, as a cost depends on the Card's price and speed (#274).
COST = Measure(
    "dollars_an_hour_for_a_room",
    "${:.2f}",
    InASentence(f"a room of {ROOM_PHONES} Phones costs {{}} an hour"),
    lambda clip: clip.dollars_an_hour_for_a_room,
    limit=Limit(DOLLARS_AN_HOUR_ALLOWED),
)
# Every Measure, in the order results hold them and the summary says them: the headline, greedy tcORC-WER (ADR 142),
# what makes up the headline, the other checks beside it, then First shown, then Final, then Erasure, then the cost.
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
    # Short-reply credit, reported but not limited: how often the turns crediting by voice finds hardest, a second
    # or less, are credited to their speaker's voice.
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
    # Voice changes, reported but not limited (ADR 100): how often a shown Saved line's voice changes, as voices are
    # joined, and how long after a line is first shown its voice last changes.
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
    # Corrections, reported but not limited (ADR 100), and apart from Erasure: how many Saved lines, and words, the
    # Correction pass re-credited, and how long after a line was said, typically and at the slowest (ADR 143).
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
# Translation closeness (spec #470, #532), reported but not limited: how close, by chrF, a reader's translation at a
# clip's end is to its reference translation, Opus's Korean of its Answer key's words; scored only of a clip whose
# translations all answered.
TRANSLATION_CLOSENESS = Measure(
    "translation_closeness",
    "{:.1f}",
    Unmarked("Translation closeness (chrF, out of 100) to Opus's Korean of the Answer key"),
    lambda clip: clip.translation.closeness if isinstance(clip.translation, Translated) else None,
)
# The all-at-once ceiling (#533), reported but not limited: how close, by chrF, the run's translator's Korean of a
# clip's Answer key's words, translated all at once, is to the same reference: the best live translation can expect.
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
# The live translation of the true words (#534), reported but not limited: how close, by chrF, the run's translator's
# Korean of a clip's Answer key's words, played into Bubbles as they were said and translated live, is to the same
# reference. The whole system's closeness below it is what hearing loses; it below the ceiling, what translating live
# loses.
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
# ADR 100's limits on the reader's First shown and Final, in their own language: translated words shown no more than
# 3 s, and shown final no more than 5 s, after their spoken words are said.
READER_FIRST_SHOWN_SECONDS_ALLOWED = 3
READER_FINAL_SECONDS_ALLOWED = 5


def _reader(read: Callable[[ReaderScore], float | None]) -> Callable[[PlayedClip], float | None]:
    """A reader's Measure as `read` from a clip's reader score, None when its translation is unscored."""
    return lambda clip: None if clip.reader is None else read(clip.reader)


def _reader_count(read: Callable[[ReaderScore], int]) -> Callable[[PlayedClip], int]:
    """A count behind a reader's Measure as `read` from a clip's reader score, 0 when its translation is unscored."""
    return lambda clip: 0 if clip.reader is None else read(clip.reader)


# The reader's First shown, Final and Erasure (spec #470), on translated words only, each translated word timed against
# the spoken word at its place in its sentence; only a translated run's results hold them. Each is held to ADR 100's
# limit for the reader.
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
# Every Measure of a translated run, in the order results hold them and the summary says them: every run's, then those
# of translating, Translation closeness and the reader's.
TRANSLATED_MEASURES = (*MEASURES, TRANSLATION_CLOSENESS, TRANSLATION_TRUE_WORDS, TRANSLATION_CEILING, *READER_MEASURES)


def measures_of(translated: bool) -> tuple[Measure, ...]:
    """Every Measure of a run, in order: a `translated` run's, or a run's read as heard."""
    return TRANSLATED_MEASURES if translated else MEASURES


def unmarked(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    """Those of `measures` shown beside the headline."""
    return tuple(measure for measure in measures if isinstance(measure.shown, Unmarked))


def held_to_a_limit(measures: Sequence[Measure]) -> tuple[Measure, ...]:
    """Those of `measures` that carry an ADR 100 limit, which the summary shows each beside it the same way."""
    return tuple(measure for measure in measures if measure.limit is not None)


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's results (ADR 142): its `name`; each Measure of its run, `measures`, in their order, as the
    measure describes it; how many words its Answer key says, `words_said`; each count behind a measure, `counts`, by
    its name; the largest gap, in samples, between where a beat fell and where its Recorded hearing kept it, and
    whether it passed half the limit (ADR 141); the kind of `card` that heard it; how its `translation` went; and
    each person of its Answer key's words, and the names they were shown under, `names`, by the person, for the run's
    Named right and Named wrong."""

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
        """This clip's `measure`."""
        return self.measures[measure]

    @classmethod
    def of(cls, played: PlayedClip) -> "ClipResult":
        """A Test clip's results, each measure of its run, translated or read as heard, and each count behind one read
        from its record, as it was `played`."""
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
    """How a run's voices were named, once for the whole run, its Test clips being one Group's sessions in the order
    played (spec #470), with no ADR 100 limit: of the `returning_words`, said by people of an earlier clip's Answer key,
    `named_right_words` were shown under their speaker's own name at Final, the name their Saved line showed last; and of all the
    `words` of the run's Saved lines that someone said, `named_wrong_words` were ever shown under a name not their
    speaker's."""

    returning_words: int
    named_right_words: int
    words: int
    named_wrong_words: int

    @property
    def named_right(self) -> float | None:
        """Named right: the share of returning people's words shown under their own name; None when nobody returned."""
        return self.named_right_words / self.returning_words if self.returning_words else None

    @property
    def named_wrong(self) -> float | None:
        """Named wrong: the share of all words ever shown under a name not their speaker's; None with no words."""
        return self.named_wrong_words / self.words if self.words else None

    @classmethod
    def of(cls, played: Sequence[ClipResult]) -> "NamesFound":
        """How the voices of the Test clips `played`, in the order played, were named."""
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
    """One Scenario's results: each Measure of its run, `figures`, a Scenario's figure of it over its scored
    `test_clips`, None when none has it; the words of all their Overheard copies, `overheard_copy_words`, None when no
    clip was scored; and each scored clip's results."""

    scenario: str
    figures: Mapping[Measure, float | None]
    overheard_copy_words: int | None
    test_clips: Sequence[ClipResult]

    def __getitem__(self, measure: Measure) -> float | None:
        """This Scenario's figure of `measure`."""
        return self.figures[measure]

    @classmethod
    def of(cls, scenario: str, clips: Sequence[ClipResult], measures: Sequence[Measure]) -> "ScenarioResult":
        """Scenario `scenario`'s results, of each of `measures`, its run's, from its scored `clips`': the headline
        pooled over all their words, all their wrong words over all the words they say, so a longer clip weighs more
        (spec #433); every other measure the mean of the clips' that have it, so every clip weighs the same (ADR
        142)."""
        figures = {measure: _mean(measure, clips) for measure in measures}
        said = sum(clip.words_said for clip in clips)
        figures[HEADLINE] = sum(clip.counts["wrong_words"] for clip in clips) / said if said else None
        overheard = sum(clip.counts["overheard_copy_words"] for clip in clips) if clips else None
        return cls(scenario, figures, overheard, clips)


def _mean(measure: Measure, clips: Sequence[ClipResult]) -> float | None:
    """The mean of `measure` over those of `clips` that have it, or None when none has."""
    there = [value for clip in clips if (value := clip[measure]) is not None]
    return statistics.mean(there) if there else None


@dataclass(frozen=True)
class NotScored:
    """A Test clip of a Scenario that wasn't scored, and why: because its Transcript couldn't be scored, which correct
    scoring never meets, a Bench bug (ADR 142); or, of a scored clip, its translation alone, or only its Translation
    closeness, because its translator gave no answer, never a broken limit (spec #470)."""

    name: str
    scenario: str
    why: str


@dataclass(frozen=True)
class Found:
    """What a Bench run found, for the results file and the summary to lay out: which Test clips it chose, `clips`,
    and how many it played, `played`; what they were `played_with`; its `scenarios`' results, each from its scored
    clips; each clip `not_scored`, and why; whether it `translated`; each scored clip whose translation was
    unscored, `translations_unscored`, and why (spec #470); and how its voices were `named`, over the whole run."""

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
        """Every Measure of the run, in order, as it translated or read as heard."""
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
        """What a run found that chose `clips`, the Test clips named in `by_scenario` by their Scenario's name, each
        `played` as its name says, with what they were `played_with`, in the order `by_scenario` names them, and
        whether it `translated`."""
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
