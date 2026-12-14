"""A played Hearing side's Test clips as its Watching file keeps them, and which of a row's scores Watching shows
first."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from voicewell.bench.hearing.clip_set import TestClip
from voicewell.bench.measure import Measure, number_said, typical_and_slowest
from voicewell.bench.plan import AskedMeasure
from voicewell.bench.watching_file import (
    ScoredMeasure,
    ScoredRow,
    ShownFigure,
    ShownLine,
    WatchedClip,
    WatchedPhone,
)
from voicewell.played_table import PlayedTable

# The Measure each line's wait is, and the Measures Watching shows first, in this order, each by its first figure,
# where the plan shows them.
_FIRST_SHOWN = "First shown"
_HEADLINE = ("tcpWER", _FIRST_SHOWN, "Final", "Erasure")


def watched_clip(
    clip: TestClip,
    played: PlayedTable,
    firsts_by_line: Sequence[Sequence[float]],
    asked: Sequence[AskedMeasure],
    offered: Mapping[str, Measure[Any]],
) -> WatchedClip:
    """`clip`, `played`, as Watching shows it, its scores, wrong words and who is who not yet given; each Saved line's
    waits, `firsts_by_line` in the order saved, held to First shown's limit, as `asked`, one of `offered`, holds it."""
    first_shown = offered[_FIRST_SHOWN]
    limit = next((each.limit for each in asked if each.name == _FIRST_SHOWN), None)
    lines = []
    for line, firsts in zip(played.saved, firsts_by_line, strict=True):
        typical = typical_and_slowest(firsts)["typical_s"]
        _, beyond = first_shown.held_to({"typical_s": typical}, limit)
        lines.append(
            ShownLine(
                f"voice {line.voice}",
                " ".join(word.text for word in line.words),
                line.words[0].start,
                line.words[-1].end,
                typical,
                beyond["typical_s"],
            )
        )
    return WatchedClip(
        clip.situation,
        clip.name,
        tuple(
            WatchedPhone(
                phone.clock_offset - phone.taps_at_own_clock,
                1 + phone.drift_ppm / 1e6,
                name=phone.name,
                recording_file=str(clip.recording_of(phone)),
                received=played.received[phone.name],
            )
            for phone in clip.phones
        ),
        clip.answer_key,
        (),
        (),
        tuple(sorted(lines, key=lambda line: line.start_s)),
        (),
        played.intestines,
    )


def watched_row(
    row: Mapping[str, Any], asked: Sequence[AskedMeasure], offered: Mapping[str, Measure[Any]]
) -> ScoredRow:
    """A row of a Test clip's results, as the Bench writes it, holding figures for each Measure `asked`, each one of
    `offered`, as Watching shows it."""
    measures = sorted(
        (_scored_measure(row, each, offered[each.name]) for each in asked),
        key=lambda measure: _HEADLINE.index(measure.name) if measure.name in _HEADLINE else len(_HEADLINE),
    )
    headline = tuple(replace(each, figures=each.figures[:1]) for each in measures if each.name in _HEADLINE)
    return ScoredRow(row["row"], row["turns"], row["words_said"], row["wrong_words"], headline, tuple(measures))


def _scored_measure(row: Mapping[str, Any], asked: AskedMeasure, measure: Measure[Any]) -> ScoredMeasure:
    figures = {name: value for name, value in row[asked.name].items() if name != "limit"}
    limit, beyond = measure.held_to(figures, asked.limit)
    return ScoredMeasure(
        asked.name, measure.meaning, tuple(_figure(name, value, beyond[name]) for name, value in figures.items()), limit
    )


def _figure(name: str, value: float | None, beyond: bool) -> ShownFigure:
    return ShownFigure(*figure_said(name, value), beyond)


def figure_said(name: str, value: float | None) -> tuple[str, str]:
    """A figure of a Measure, named as kept, such as typical_s, as said: its name, typical, and its value with its
    unit, 1.7 s, or none."""
    said = name.removesuffix("_s").replace("_", " ")
    if value is None:
        return said, "none"
    return said, f"{number_said(value)}{' s' * name.endswith('_s')}"
