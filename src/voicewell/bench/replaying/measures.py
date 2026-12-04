"""Measures (ADRs 142 and 143): every Measure the Bench scores a Test clip on, each described once; a Test clip's
and a Scenario's results, which hold them; and what a Bench run found, every Scenario's results and each clip not
scored.

A Measure is described by its name, which is its field in a clip's and a Scenario's results; how it is read from a
played clip's one record, `PlayedClip`; the counts behind it, which code that doesn't have the measure doesn't have
either; ADR 100's limit on it, if it carries one; and how the summary says it. A Scenario's figure of a Measure is the
mean of its clips', but for the headline, pooled over all its words; and its results total one count, the Overheard
copies' words. Results hold every Measure in `MEASURES`, in its order. Adding a Measure is one entry in `MEASURES`,
which adds it to every result and to the summary; where a result is written down is the results file's own
business."""

import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell.bench.replaying.replay import DOLLARS_AN_HOUR_ALLOWED, ROOM_PHONES, PlayedBack
from voicewell.bench.replaying.scoring import ClipScore
from voicewell.bench.run_record import Clips


@dataclass(frozen=True)
class Unscored:
    """A Test clip whose Recorded hearing replayed but whose Transcript couldn't be scored, and why (ADR 142)."""

    why: str


@dataclass(frozen=True)
class PlayedClip:
    """One Test clip played from its Recorded hearing and scored: the one record every Measure, and every count behind
    one, is read from. Its `name`; its `score`; what a room of ROOM_PHONES Phones would cost an hour on one GPU of the
    kind of `card` that heard it, in dollars (ADR 100); and the largest gap, in samples, between where a beat fell and
    where its Recorded hearing kept it, and whether it passed half the limit (ADR 141)."""

    name: str
    score: ClipScore
    dollars_an_hour_for_a_room: float
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str

    @classmethod
    def of(cls, name: str, scored: ClipScore, played_back: PlayedBack) -> "PlayedClip":
        """Test clip `name`'s record, from its score and how it was `played_back` from its Recorded hearing."""
        replayed = played_back.replayed
        return cls(
            name=name,
            score=scored,
            dollars_an_hour_for_a_room=played_back.dollars_an_hour_for_a_room,
            largest_place_gap_samples=replayed.largest_place_gap,
            place_gap_warning=replayed.near_the_limit,
            card=played_back.card,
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
    FIRST_SHOWN_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FINAL_TYPICAL,
    FINAL_SLOWEST,
    ERASURE,
    COST,
)
# The measures shown beside the headline.
UNMARKED = tuple(measure for measure in MEASURES if isinstance(measure.shown, Unmarked))
# The measures that carry an ADR 100 limit, which the summary shows each beside it the same way.
HELD_TO_A_LIMIT = tuple(measure for measure in MEASURES if measure.limit is not None)


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's results (ADR 142): its `name`; each of `MEASURES`, `measures`, in `MEASURES`' order, as the
    measure describes it; how many words its Answer key says, `words_said`; each count behind a measure, `counts`, by
    its name; the largest gap, in samples, between where a beat fell and where its Recorded hearing kept it, and
    whether it passed half the limit (ADR 141); and the kind of `card` that heard it."""

    name: str
    measures: Mapping[Measure, float | None]
    words_said: int
    counts: Mapping[str, int]
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str

    def __post_init__(self) -> None:
        assert list(self.measures) == list(MEASURES), self
        assert list(self.counts) == [count for measure in MEASURES for count in measure.counts], self

    def __getitem__(self, measure: Measure) -> float | None:
        """This clip's `measure`."""
        return self.measures[measure]

    @classmethod
    def of(cls, played: PlayedClip) -> "ClipResult":
        """A Test clip's results, each measure and each count behind one read from its record, as it was `played`."""
        return cls(
            name=played.name,
            measures={measure: measure.read(played) for measure in MEASURES},
            words_said=played.score.words_said,
            counts={count: read(played) for measure in MEASURES for count, read in measure.counts.items()},
            largest_place_gap_samples=played.largest_place_gap_samples,
            place_gap_warning=played.place_gap_warning,
            card=played.card,
        )


@dataclass(frozen=True)
class ScenarioResult:
    """One Scenario's results: each of `MEASURES`, `figures`, a Scenario's figure of it over its scored `test_clips`,
    None when none has it; the words of all their Overheard copies, `overheard_copy_words`, None when no clip was
    scored; and each scored clip's results."""

    scenario: str
    figures: Mapping[Measure, float | None]
    overheard_copy_words: int | None
    test_clips: Sequence[ClipResult]

    def __getitem__(self, measure: Measure) -> float | None:
        """This Scenario's figure of `measure`."""
        return self.figures[measure]

    @classmethod
    def of(cls, scenario: str, clips: Sequence[ClipResult]) -> "ScenarioResult":
        """Scenario `scenario`'s results from its scored `clips`': the headline pooled over all their words, all their
        wrong words over all the words they say, so a longer clip weighs more (spec #433); every other measure the
        mean of the clips' that have it, so every clip weighs the same (ADR 142)."""
        figures = {measure: _mean(measure, clips) for measure in MEASURES}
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
    """A Test clip of a Scenario that wasn't scored because its Transcript couldn't be scored, which correct scoring
    never meets, a Bench bug (ADR 142), and why."""

    name: str
    scenario: str
    why: str


@dataclass(frozen=True)
class Found:
    """What a Bench run found, for the results file and the summary to lay out: which Test clips it chose, `clips`,
    and how many it played, `played`; what they were `played_with`; its `scenarios`' results, each from its scored
    clips; and each clip `not_scored`, and why."""

    clips: Clips
    played: int
    played_with: Mapping[str, object]
    scenarios: Sequence[ScenarioResult]
    not_scored: Sequence[NotScored]

    @classmethod
    def of(
        cls,
        clips: Clips,
        by_scenario: Mapping[str, Sequence[str]],
        played_with: Mapping[str, object],
        played: Mapping[str, ClipResult | Unscored],
    ) -> "Found":
        """What a run found that chose `clips`, the Test clips named in `by_scenario` by their Scenario's name, each
        `played` as its name says, with what they were `played_with`."""
        scenarios, not_scored = [], []
        for scenario, names in by_scenario.items():
            scored = []
            for name in names:
                match played[name]:
                    case Unscored(why):
                        not_scored.append(NotScored(name, scenario, why))
                    case ClipResult() as result:
                        scored.append(result)
            scenarios.append(ScenarioResult.of(scenario, scored))
        return cls(clips, sum(len(names) for names in by_scenario.values()), played_with, scenarios, not_scored)


__all__ = [
    "COST",
    "HEADLINE",
    "HELD_TO_A_LIMIT",
    "MEASURES",
    "UNMARKED",
    "ClipResult",
    "Found",
    "Limit",
    "Measure",
    "NotScored",
    "PlayedClip",
    "ScenarioResult",
]
