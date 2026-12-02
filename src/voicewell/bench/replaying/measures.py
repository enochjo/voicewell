"""Measures (ADRs 66, 71, 75): every Measure the Bench scores a Test clip on, each described once, and a Test clip's
and a Scenario's results, which hold them.

A Measure is described by its name, which is its field in a clip's and a Scenario's results; the counts behind it,
which code that doesn't have the measure doesn't have either; how a Scenario's mean of it is taken; whether a move in
it can be marked a Real move, which only the headline's and speed's can (ADR 66); and how the summary names it.
Results hold every Measure in `MEASURES`, in its order, and are read by measure name, by whichever version of the code
wrote them (ADR 75): a measure written results lack is not measured, and one this code doesn't know is left out. So
adding a Measure to `MEASURES` adds it to every result, written and read, to every comparison and to the summary."""

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from voicewell.bench.replaying.scoring import ClipScore

if TYPE_CHECKING:
    from voicewell.bench.replaying.replay import PlayedBack, Unheard
    from voicewell.bench.replaying.sides import Unscored


@dataclass(frozen=True)
class Marked:
    """A Measure whose moves are marked real or not (ADR 66), as the summary words it: the `sentence` its figure is
    said in, in place of its {}; how a `difference` of it is written, in its `unit`, once multiplied by `scale`."""

    sentence: str
    difference: str
    unit: str
    scale: int = 1


@dataclass(frozen=True)
class Unmarked:
    """A Measure shown without a mark, beside the headline (ADR 66), as the summary words it: the `phrase` after its
    figure; whether, in a Scenario's line of a run without main, it `opens_a_clause`, after a semicolon, rather than
    following a comma; and the measure it counts a part of, if any, `within`, after whose words it is said, in
    brackets."""

    phrase: str
    opens_a_clause: bool = False
    within: "Measure | None" = None


@dataclass(frozen=True)
class OnItsOwn:
    """A Measure the summary shows in a part of its own, neither marked nor beside the headline, as the cost, held to
    its limit rather (ADR 76)."""


@dataclass(frozen=True)
class Total:
    """A count behind a Measure, named `count`, that a Scenario's results total over its clips, as the summary words
    one of it, `one`, and more, `many`."""

    count: str
    one: str
    many: str

    def counted(self, total: int) -> str:
        """`total` of this count in words, as "1 Overheard copy" or "6 Overheard copies"."""
        return f"{total} {self.one if total == 1 else self.many}"


@dataclass(frozen=True, eq=False)
class Measure:
    """One thing the Bench scores a Test clip on: its `name`, its field in a clip's and a Scenario's results; how the
    summary `named` it when main's code doesn't have it yet (ADR 75), and how a `figure` of it is written, in place of
    its {}; how the summary `shown` it, as `Marked`, `Unmarked` or `OnItsOwn`; the `counts` behind it, each a field of a
    clip's results and of its ClipScore, which code that doesn't have the measure doesn't have either (ADR 75); the
    count behind it, if any, a Scenario's results `total` over its clips; and whether its value is the Recorded
    hearing's own, `of_the_hearing`, rather than its ClipScore's, each by its name."""

    name: str
    named: str
    figure: str
    shown: Marked | Unmarked | OnItsOwn
    counts: tuple[str, ...] = ()
    total: Total | None = None
    of_the_hearing: bool = False

    @property
    def fields(self) -> tuple[str, ...]:
        """This measure's fields in a clip's results: the measure, then the counts behind it."""
        return (self.name, *self.counts)

    def taken(self, scored: ClipScore, played_back: "PlayedBack") -> float | None:
        """This measure of a Test clip, from its score and how it was `played_back` from its Recorded hearing."""
        value: float | None = getattr(played_back if self.of_the_hearing else scored, self.name)
        return value

    def scenario_mean(self, clips: Iterable["ClipResult"]) -> float | None:
        """A Scenario's mean of this measure: the mean over those of its scored `clips` that have it, so every clip
        weighs the same (ADR 66), or None when none has."""
        there = [value for clip in clips if (value := clip[self]) is not None]
        return statistics.mean(there) if there else None

    def figure_of(self, value: float | None) -> str:
        """`value` of this measure as the summary writes it, or "—" when it isn't measured."""
        return "—" if value is None else self.figure.format(value)

    def said(self, value: float | None) -> str:
        """`value` of this measure as the summary says it: in its sentence when it is marked, with its phrase after it
        when unmarked, and alone otherwise; "—" in place of its figure when it isn't measured."""
        match self.shown:
            case Marked(sentence):
                return sentence.format(self.figure_of(value))
            case Unmarked(phrase, _, _):
                return f"{self.figure_of(value)} {phrase}"
            case OnItsOwn():
                return self.figure_of(value)

    def moved_said(self, difference: float, low: float, high: float) -> str:
        """A move of this measure, marked real or not, as the summary says it after main's figure: its `difference`,
        and its 95% range from `low` to `high`, in its unit, in brackets. Only a Marked measure's moves are marked."""
        match self.shown:
            case Marked(_, written, unit, scale):
                return (
                    f"({written.format(difference * scale)} {unit}; 95% range {written.format(low * scale)} to "
                    f"{written.format(high * scale)} {unit})"
                )
            case Unmarked() | OnItsOwn():
                raise AssertionError(f"{self.name}'s moves are never marked")


# A share of the words said, as the summary writes it.
_SHARE = "{:.1%}"
_SECONDS = "{:.2f} s"
# The headline, tcpWER (ADR 66).
HEADLINE = Measure(
    "tcpwer",
    "the words wrong by tcpWER",
    _SHARE,
    Marked("{} of words wrong", "{:+.1f}", "points", scale=100),
    counts=("wrong_words",),
)
# Speed (ADR 66): the typical delay from a word being said to it becoming final, and the slowest one word in ten.
TYPICAL_SPEED = Measure(
    "speed_median_s",
    "typical speed",
    _SECONDS,
    Marked("words became final typically {} after being said", "{:+.2f}", "s"),
)
SLOWEST_SPEED = Measure(
    "speed_90th_percentile_s",
    "the slowest one word in ten's speed",
    _SECONDS,
    Marked("the slowest one word in ten became final {} after being said", "{:+.2f}", "s"),
)
# Extra words, which Overheard copies are counted within (ADR 66).
_EXTRA = Measure("extra", "the extra words", _SHARE, Unmarked("extra"), counts=("extra_words",))
# ADR 76's limit on cost: a room of ROOM_PHONES Phones on one rented GPU at no more than DOLLARS_AN_HOUR_ALLOWED to
# the Host. Set here alone, beside the Measure held to it; replaying and the summary read them from here.
ROOM_PHONES = 10
DOLLARS_AN_HOUR_ALLOWED = 1
# What a room of ROOM_PHONES Phones costs an hour on one rented GPU, held to ADR 76's limit.
COST = Measure("dollars_an_hour_for_a_room", "the cost per hour for a room", "${:.2f}", OnItsOwn(), of_the_hearing=True)
# Every Measure, in the order results hold them and the summary says them: the headline, greedy tcORC-WER (ADR 71),
# what makes up the headline, then speed, then the cost.
MEASURES = (
    HEADLINE,
    Measure("greedy_tcorc_wer", "greedy tcORC-WER", _SHARE, Unmarked("wrong whoever said them (greedy tcORC-WER)")),
    Measure("wrong_person", "the words credited to the wrong person", _SHARE, Unmarked("credited to the wrong person")),
    Measure("missed", "the words missed", _SHARE, Unmarked("missed", opens_a_clause=True), counts=("missed_words",)),
    _EXTRA,
    Measure("misheard", "the words misheard", _SHARE, Unmarked("misheard"), counts=("misheard_words",)),
    Measure(
        "overheard_copies",
        "the Overheard copies",
        _SHARE,
        Unmarked("Overheard copies", within=_EXTRA),
        counts=("overheard_copy_words",),
        total=Total("overheard_copy_words", "Overheard copy", "Overheard copies"),
    ),
    Measure(
        "wrong_phone",
        "wrong Phone choices",
        _SHARE,
        Unmarked("taken from a Phone other than the one that heard its speaker best", opens_a_clause=True),
        counts=("wrong_phone_words",),
    ),
    TYPICAL_SPEED,
    SLOWEST_SPEED,
    COST,
)
# The measures whose moves are marked real or not, the headline and speed: marking every number would mark one in
# twenty by luck (ADR 66).
MARKED = tuple(measure for measure in MEASURES if isinstance(measure.shown, Marked))
# The measures shown without a mark, beside the headline.
UNMARKED = tuple(measure for measure in MEASURES if isinstance(measure.shown, Unmarked))


def beside_the_headline(result: "ScenarioResult") -> str:
    """Each measure of `result` shown without a mark, as a Scenario's line of a run without main says them: in clauses
    split by semicolons, each measure counted within another said after it in brackets."""
    said = ""
    for measure in UNMARKED:
        match measure.shown:
            case Unmarked(_, opens_a_clause, None):
                if said:
                    said += "; " if opens_a_clause else ", "
                said += measure.said(result[measure])
                said += "".join(
                    f" ({part.said(result[part])})"
                    for part in UNMARKED
                    if isinstance(part.shown, Unmarked) and part.shown.within is measure
                )
            case Unmarked():
                # Said in brackets after the measure it is counted within.
                continue
            case Marked() | OnItsOwn():
                raise AssertionError(f"{measure.name} is shown with a mark or on its own")
    return said


def speed_said(result: "ScenarioResult") -> str:
    """A Scenario's speed in a sentence of its own, as a Scenario's line of a run without main says it: both speed
    measures' figures, or that no word was right."""
    if result[TYPICAL_SPEED] is None:
        return "No word was right, so speed can't be told."
    return (
        f"{_opening(TYPICAL_SPEED.said(result[TYPICAL_SPEED]))}, and the slowest one in ten "
        f"{SLOWEST_SPEED.figure_of(result[SLOWEST_SPEED])} after."
    )


def speeds_said(mine: "ClipResult", theirs: "ClipResult") -> str:
    """A Test clip's speed on the branch, `mine`, beside main's, `theirs`, in a sentence of its own, as a Quick look's
    line says it: both speed measures' figures, "—" on main's for one its code doesn't have yet (ADR 75); or that no
    word was right on one side."""
    if mine[TYPICAL_SPEED] is None or (theirs[TYPICAL_SPEED] is None and TYPICAL_SPEED not in theirs.not_measured):
        return "No word was right on one side, so speed can't be told apart."
    return (
        f"{_opening(TYPICAL_SPEED.said(mine[TYPICAL_SPEED]))} against {TYPICAL_SPEED.figure_of(theirs[TYPICAL_SPEED])}, "
        f"and the slowest one in ten {SLOWEST_SPEED.figure_of(mine[SLOWEST_SPEED])} against "
        f"{SLOWEST_SPEED.figure_of(theirs[SLOWEST_SPEED])}."
    )


def _opening(said: str) -> str:
    """`said` as it opens a sentence, its first letter a capital."""
    return said[:1].upper() + said[1:]


class Unreadable(Exception):
    """A side's scores were written without what this code must read in them, as a Test clip's name or Card, so they
    can't be read at all (ADR 75)."""


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's results (ADR 66): its `name`; each of `MEASURES`, `measures`, in `MEASURES`' order, as the
    measure describes it; how many words its Answer key says, `words_said`; each count behind a measure, `counts`, by
    its name; the largest gap, in samples, between where a beat fell and where its Recorded hearing kept it, and
    whether it passed half the limit (ADR 68); and the kind of `card` that heard it. Each measure `not_measured`, and
    each count behind it, is None, as the code that played the clip doesn't have it yet (ADR 75). Only a scored clip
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
        # A measure not measured has no value, nor does a count behind it (ADR 75).
        assert all(
            self.measures[measure] is None and all(self.counts[count] is None for count in measure.counts)
            for measure in self.not_measured
        ), self

    def __getitem__(self, measure: Measure) -> float | None:
        """This clip's `measure`."""
        return self.measures[measure]

    @classmethod
    def of(cls, name: str, scored: ClipScore, played_back: "PlayedBack") -> "ClipResult":
        """Test clip `name`'s results from its score and how it was `played_back` from its Recorded hearing."""
        replayed = played_back.replayed
        return cls(
            name=name,
            measures={measure: measure.taken(scored, played_back) for measure in MEASURES},
            words_said=scored.words_said,
            counts={count: getattr(scored, count) for measure in MEASURES for count in measure.counts},
            largest_place_gap_samples=replayed.largest_place_gap,
            place_gap_warning=replayed.near_the_limit,
            card=played_back.card,
        )

    def as_results(self) -> dict[str, object]:
        """This clip's results as a results file holds them, each measure not measured, and each count behind it, as
        null (ADR 75), which `read` reads back."""
        return {
            "name": self.name,
            **{measure.name: value for measure, value in self.measures.items()},
            "words_said": self.words_said,
            **self.counts,
            "largest_place_gap_samples": self.largest_place_gap_samples,
            "place_gap_warning": self.place_gap_warning,
            "card": self.card,
        }

    def as_written(self) -> dict[str, object]:
        """This clip's results as a side writes them in its answer: as the results file holds them, with the names of
        the measures not measured, which `read` reads back."""
        return self.as_results() | {"not_measured": [measure.name for measure in self.not_measured]}

    @classmethod
    def read(cls, written: Mapping[str, Any]) -> "ClipResult":
        """A scored Test clip's results, as a side's answer or a results file holds them, written by any version of
        this code (ADR 75): each measure it lacks, or a count behind it, or names not measured, is not measured;
        whatever this code doesn't know is left out. Raises Unreadable when it lacks anything else a result holds."""
        listed = written.get("not_measured", ())
        unmeasured = tuple(
            measure for measure in MEASURES if measure.name in listed or not set(measure.fields) <= written.keys()
        )
        if missing := sorted(_BESIDE_THE_MEASURES - written.keys()):
            raise Unreadable(f"a Test clip's result without {missing}")
        return cls(
            name=written["name"],
            measures={measure: None if measure in unmeasured else written[measure.name] for measure in MEASURES},
            words_said=written["words_said"],
            counts={
                count: None if measure in unmeasured else written[count]
                for measure in MEASURES
                for count in measure.counts
            },
            largest_place_gap_samples=written["largest_place_gap_samples"],
            place_gap_warning=written["place_gap_warning"],
            card=written["card"],
            not_measured=unmeasured,
        )


# What a clip's results hold besides its measures, which every version of this code writes.
_BESIDE_THE_MEASURES = {"name", "words_said", "largest_place_gap_samples", "place_gap_warning", "card"}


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

    def as_results(self) -> dict[str, object]:
        """This Scenario's results as a results file holds them, each clip's as `ClipResult.as_results` writes it."""
        return {
            "scenario": self.scenario,
            **{measure.name: value for measure, value in self.means.items()},
            **self.totals,
            "test_clips": [clip.as_results() for clip in self.test_clips],
        }


def not_measured(outcomes: Iterable["ClipResult | Unheard | Unscored"]) -> list[Measure]:
    """Each measure the code that played `outcomes`, one side's, doesn't have yet, as its scored clips say, in the
    order of `MEASURES` (ADR 75)."""
    missing = {measure for outcome in outcomes if isinstance(outcome, ClipResult) for measure in outcome.not_measured}
    return [measure for measure in MEASURES if measure in missing]


__all__ = [
    "COST",
    "HEADLINE",
    "MARKED",
    "MEASURES",
    "SLOWEST_SPEED",
    "TYPICAL_SPEED",
    "UNMARKED",
    "ClipResult",
    "Marked",
    "Measure",
    "OnItsOwn",
    "ScenarioResult",
    "Total",
    "Unmarked",
    "Unreadable",
    "beside_the_headline",
    "not_measured",
    "speed_said",
    "speeds_said",
]
