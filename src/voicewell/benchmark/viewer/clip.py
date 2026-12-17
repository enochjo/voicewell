"""A run's Clips as its Viewer file keeps them, and which of a row's scores the Viewer shows
first."""

from collections.abc import Sequence

import numpy as np

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.part import Figures
from voicewell.benchmark.viewer.file import (
    ScoredRow,
    ShownLine,
    SpeakerVoices,
    ViewerClause,
    ViewerClip,
    ViewerPhone,
    WrongWord,
)
from voicewell.played_table import PlayedTable, Received

# The slowest one in ten.
_SLOWEST_PERCENTILE = 90


def viewed_clip(
    clip: Clip,
    name: str,
    condition: str,
    played: PlayedTable,
    row: ScoredRow,
    said_wrong: Sequence[WrongWord],
    firsts_by_line: Sequence[Sequence[float]],
    who_is_who: Sequence[SpeakerVoices],
    reader: Sequence[Received],
    clauses: tuple[ViewerClause, ...],
) -> ViewerClip:
    """`clip`, `played` in `condition`, as the Viewer shows it under `name`, scored by `row`, with its reader and
    Clauses; each Saved line's median wait, of `firsts_by_line` in the order saved."""
    lines = [
        ShownLine(
            f"voice {line.voice}",
            " ".join(word.text for word in line.words),
            line.words[0].start,
            line.words[-1].end,
            median_and_slowest(firsts)["median_s"],
        )
        for line, firsts in zip(played.saved, firsts_by_line, strict=True)
    ]
    return ViewerClip(
        condition,
        name,
        tuple(
            ViewerPhone(
                phone.clock_offset - phone.taps_at_own_clock,
                1 + phone.drift_ppm / 1e6,
                name=phone.name,
                recording_file=str(clip.recording_of(phone)),
                received=played.received[phone.name],
            )
            for phone in clip.phones
        ),
        clip.reference,
        (row,),
        tuple(said_wrong),
        tuple(sorted(lines, key=lambda line: line.start_s)),
        tuple(who_is_who),
        played.trace,
        tuple(reader),
        clauses,
    )


def viewed_row(figures: Figures, turns: int, words_said: int, wrong_words: int) -> ScoredRow:
    """A Clip's figures as the Viewer shows them, its part's Metrics alone, beside its Reference turns and its words said
    and shown wrong."""
    return ScoredRow(figures.name, turns, words_said, wrong_words, figures.shown())


def median_and_slowest(seconds: Sequence[float]) -> dict[str, float | None]:
    """The median, and the slowest one in ten, of `seconds`; neither when there are none."""
    if not seconds:
        return {"median_s": None, "slowest_s": None}
    return {
        "median_s": round(float(np.median(seconds)), 3),
        "slowest_s": round(float(np.percentile(seconds, _SLOWEST_PERCENTILE)), 3),
    }
