"""Measures (ADRs 142 and 143): every Measure the Bench scores a Test clip on, each described once, and a Test clip's
and a Scenario's results, which hold them.

A Measure is described by its name, which is its field in a clip's and a Scenario's results; how it is read from a
played clip's one record, `PlayedClip`; the counts behind it, which code that doesn't have the measure doesn't have
either; how a Scenario's mean of it is taken; whether a move in it can be marked a Real move, which only the headline's
and Final's can (ADR 143); ADR 100's limit on it, if it carries one; and how the summary names it. Results hold every
Measure in `MEASURES`, in its order. Adding a Measure is one entry in `MEASURES`, which adds it to every result, to
every comparison and to the summary; where a result is written down is the results file's and a side's answer's own
business."""

import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell.bench.replaying.replay import DOLLARS_AN_HOUR_ALLOWED, ROOM_PHONES, PlayedBack, Unheard
from voicewell.bench.replaying.scoring import ClipScore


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
class Marked:
    """A Measure whose moves are marked real or not (ADR 142), as the summary words it: the `sentence` its figure is
    said in, in place of its {}; how a `difference` of it is written, in its `unit`, once multiplied by `scale`."""

    sentence: str
    difference: str
    unit: str
    scale: int = 1


@dataclass(frozen=True)
class Unmarked:
    """A Measure shown without a mark, beside the headline (ADR 142), as the summary words it: the `phrase` after its
    figure."""

    phrase: str


@dataclass(frozen=True)
class OnlyBesideItsLimit:
    """A Measure the summary shows only beside its ADR 100 limit, neither marked nor beside the headline, as the
    `sentence` its figure is said in, in place of its {}."""

    sentence: str


@dataclass(frozen=True)
class Total:
    """A count behind a Measure, named `count`, that a Scenario's results total over its clips."""

    count: str


@dataclass(frozen=True, eq=False)
class Measure:
    """One thing the Bench scores a Test clip on: its `name`, its field in a clip's and a Scenario's results; how the
    summary `named` it when main's code doesn't have it yet (ADR 142), and how a `figure` of it is written, in place of
    its {}; how the summary `shown` it, as `Marked`, `Unmarked` or `OnlyBesideItsLimit`; how it is `read` from a played
    clip's record; the `counts` behind it, each a field of a clip's results by its name and how it is read from the
    record, which code that doesn't have the measure doesn't have either (ADR 142); the count behind it, if any, a
    Scenario's results `total` over its clips; and ADR 100's `limit` on it, the most it allows, if it carries one, which
    the summary shows it beside."""

    name: str
    named: str
    figure: str
    shown: Marked | Unmarked | OnlyBesideItsLimit
    read: Callable[[PlayedClip], float | None]
    counts: Mapping[str, Callable[[PlayedClip], int]] = field(default_factory=dict)
    total: Total | None = None
    limit: float | None = None

    @property
    def fields(self) -> tuple[str, ...]:
        """This measure's fields in a clip's results: the measure, then the counts behind it."""
        return (self.name, *self.counts)

    def scenario_mean(self, clips: Iterable["ClipResult"]) -> float | None:
        """A Scenario's mean of this measure: the mean over those of its scored `clips` that have it, so every clip
        weighs the same (ADR 142), or None when none has."""
        there = [value for clip in clips if (value := clip[self]) is not None]
        return statistics.mean(there) if there else None

    def figure_of(self, value: float | None) -> str:
        """`value` of this measure as the summary writes it, or "—" when it isn't measured."""
        return "—" if value is None else self.figure.format(value)

    def said(self, value: float | None) -> str:
        """`value` of this measure as the summary says it: in its sentence when it is marked or shown only beside its
        limit, and with its phrase after it when unmarked; "—" in place of its figure when it isn't measured."""
        match self.shown:
            case Marked(sentence) | OnlyBesideItsLimit(sentence):
                return sentence.format(self.figure_of(value))
            case Unmarked(phrase):
                return f"{self.figure_of(value)} {phrase}"

    def moved_said(self, difference: float, low: float, high: float) -> str:
        """A move of this measure, marked real or not, as the summary says it after main's figure: its `difference`,
        and its 95% range from `low` to `high`, in its unit, in brackets. Only a Marked measure's moves are marked."""
        match self.shown:
            case Marked(_, written, unit, scale):
                return (
                    f"({written.format(difference * scale)} {unit}; 95% range {written.format(low * scale)} to "
                    f"{written.format(high * scale)} {unit})"
                )
            case Unmarked() | OnlyBesideItsLimit():
                raise AssertionError(f"{self.name}'s moves are never marked")


# A share of the words said, as the summary writes it.
_SHARE = "{:.1%}"
_SECONDS = "{:.2f} s"
# The headline, tcpWER (ADR 142).
HEADLINE = Measure(
    "tcpwer",
    "the words wrong by tcpWER",
    _SHARE,
    Marked("{} of words wrong", "{:+.1f}", "points", scale=100),
    lambda clip: clip.score.tcpwer,
    counts={"wrong_words": lambda clip: clip.score.wrong_words},
)
# ADR 100's limit on Final, in hearing's own language: words shown final no more than this many seconds after they
# are said.
FINAL_SECONDS_ALLOWED = 3
# Final (ADR 143): how long after a word is said a Phone first shows it final, in a Saved line; typically, and for the
# slowest one word in ten. Each is held to ADR 100's limit.
FINAL_TYPICAL = Measure(
    "final_typical_s",
    "typical Final",
    _SECONDS,
    Marked("Phones showed words final typically {} after they were said", "{:+.2f}", "s"),
    lambda clip: clip.score.final_typical_s,
    limit=FINAL_SECONDS_ALLOWED,
)
FINAL_SLOWEST = Measure(
    "final_slowest_s",
    "the slowest one word in ten's Final",
    _SECONDS,
    Marked("Phones showed the slowest one word in ten final {} after it was said", "{:+.2f}", "s"),
    lambda clip: clip.score.final_slowest_s,
    limit=FINAL_SECONDS_ALLOWED,
)
# What a room of Phones costs an hour on one rented GPU, as replay prices it, held to ADR 100's limit.
COST = Measure(
    "dollars_an_hour_for_a_room",
    "the cost per hour for a room",
    "${:.2f}",
    OnlyBesideItsLimit(f"a room of {ROOM_PHONES} Phones costs {{}} an hour"),
    lambda clip: clip.dollars_an_hour_for_a_room,
    limit=DOLLARS_AN_HOUR_ALLOWED,
)
# Every Measure, in the order results hold them and the summary says them: the headline, greedy tcORC-WER (ADR 142),
# what makes up the headline, then Final, then the cost.
MEASURES = (
    HEADLINE,
    Measure(
        "greedy_tcorc_wer",
        "greedy tcORC-WER",
        _SHARE,
        Unmarked("wrong whoever said them (greedy tcORC-WER)"),
        lambda clip: clip.score.greedy_tcorc_wer,
    ),
    Measure(
        "wrong_person",
        "the words credited to the wrong person",
        _SHARE,
        Unmarked("credited to the wrong person"),
        lambda clip: clip.score.wrong_person,
    ),
    Measure(
        "missed",
        "the words missed",
        _SHARE,
        Unmarked("missed"),
        lambda clip: clip.score.missed,
        counts={"missed_words": lambda clip: clip.score.missed_words},
    ),
    # Overheard copies are counted within the extra words (ADR 142).
    Measure(
        "extra",
        "the extra words",
        _SHARE,
        Unmarked("extra"),
        lambda clip: clip.score.extra,
        counts={"extra_words": lambda clip: clip.score.extra_words},
    ),
    Measure(
        "misheard",
        "the words misheard",
        _SHARE,
        Unmarked("misheard"),
        lambda clip: clip.score.misheard,
        counts={"misheard_words": lambda clip: clip.score.misheard_words},
    ),
    Measure(
        "overheard_copies",
        "the Overheard copies",
        _SHARE,
        Unmarked("Overheard copies"),
        lambda clip: clip.score.overheard_copies,
        counts={"overheard_copy_words": lambda clip: clip.score.overheard_copy_words},
        total=Total("overheard_copy_words"),
    ),
    Measure(
        "wrong_phone",
        "wrong Phone choices",
        _SHARE,
        Unmarked("taken from a Phone other than the one that heard its speaker best"),
        lambda clip: clip.score.wrong_phone,
        counts={"wrong_phone_words": lambda clip: clip.score.wrong_phone_words},
    ),
    FINAL_TYPICAL,
    FINAL_SLOWEST,
    COST,
)
# The measures whose moves are marked real or not, the headline and Final: marking every number would mark one in
# twenty by luck (ADR 142).
MARKED = tuple(measure for measure in MEASURES if isinstance(measure.shown, Marked))
# The measures shown without a mark, beside the headline.
UNMARKED = tuple(measure for measure in MEASURES if isinstance(measure.shown, Unmarked))
# The measures that carry an ADR 100 limit, which the summary shows each beside it the same way.
HELD_TO_A_LIMIT = tuple(measure for measure in MEASURES if measure.limit is not None)


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's results (ADR 142): its `name`; each of `MEASURES`, `measures`, in `MEASURES`' order, as the
    measure describes it; how many words its Answer key says, `words_said`; each count behind a measure, `counts`, by
    its name; the largest gap, in samples, between where a beat fell and where its Recorded hearing kept it, and
    whether it passed half the limit (ADR 141); and the kind of `card` that heard it. Each measure `not_measured`, and
    each count behind it, is None, as the code that played the clip doesn't have it yet (ADR 142). Only a scored clip
    read back from what a side wrote has any not measured."""

    name: str
    measures: Mapping[Measure, float | None]
    words_said: int
    counts: Mapping[str, int | None]
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str
    not_measured: tuple[Measure, ...] = ()

    def __post_init__(self) -> None:
        assert list(self.measures) == list(MEASURES), self
        assert list(self.counts) == [count for measure in MEASURES for count in measure.counts], self
        # A measure not measured has no value, nor does a count behind it (ADR 142).
        assert all(
            self.measures[measure] is None and all(self.counts[count] is None for count in measure.counts)
            for measure in self.not_measured
        ), self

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
    """One Scenario's results: each of `MEASURES`, `means`, as the measure takes a Scenario's mean of its scored
    `test_clips`; each count a measure has a Scenario's results total, `totals`, by its name, summed over the clips
    that counted it, or None when none did; and each scored clip's results."""

    scenario: str
    means: Mapping[Measure, float | None]
    totals: Mapping[str, int | None]
    test_clips: Sequence[ClipResult]

    def __getitem__(self, measure: Measure) -> float | None:
        """This Scenario's mean of `measure`."""
        return self.means[measure]

    @classmethod
    def of(cls, scenario: str, clips: Sequence[ClipResult]) -> "ScenarioResult":
        """Scenario `scenario`'s results from its scored `clips`'."""
        totals = {}
        for measure in MEASURES:
            if measure.total is not None:
                counted = [count for clip in clips if (count := clip.counts[measure.total.count]) is not None]
                totals[measure.total.count] = sum(counted) if counted else None
        return cls(scenario, {measure: measure.scenario_mean(clips) for measure in MEASURES}, totals, clips)


def not_measured(outcomes: Iterable["ClipResult | Unheard | Unscored"]) -> list[Measure]:
    """Each measure the code that played `outcomes`, one side's, doesn't have yet, as its scored clips say, in the
    order of `MEASURES` (ADR 142)."""
    missing = {measure for outcome in outcomes if isinstance(outcome, ClipResult) for measure in outcome.not_measured}
    return [measure for measure in MEASURES if measure in missing]


__all__ = [
    "HEADLINE",
    "HELD_TO_A_LIMIT",
    "MARKED",
    "MEASURES",
    "UNMARKED",
    "ClipResult",
    "Measure",
    "PlayedClip",
    "ScenarioResult",
    "not_measured",
]
