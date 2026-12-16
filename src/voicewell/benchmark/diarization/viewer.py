"""A played Diarization side's Clips as its Viewer file keeps them, and which of a row's scores the Viewer shows
first."""

from collections.abc import Sequence

from voicewell.benchmark.diarization.kept_clips import Clip
from voicewell.benchmark.diarization.metrics import COVERAGE, MEANINGS, PURITY, SPEAKER_COUNT_ERROR, ClipFigures
from voicewell.benchmark.metric import counted, median_and_slowest
from voicewell.benchmark.viewer_file import (
    ScoredMetric,
    ScoredRow,
    ShownFigure,
    ShownLine,
    SpeakerVoices,
    ViewerClip,
    ViewerPhone,
    WrongWord,
)
from voicewell.played_table import PlayedTable


def viewed_clip(
    clip: Clip,
    name: str,
    condition: str,
    played: PlayedTable,
    row: ScoredRow,
    said_wrong: Sequence[WrongWord],
    firsts_by_line: Sequence[Sequence[float]],
    who_is_who: Sequence[SpeakerVoices],
) -> ViewerClip:
    """`clip`, `played` in `condition`, as the Viewer shows it under `name`, scored by `row`, with the words it was
    shown wrong and who is who; each Saved line's median wait, of `firsts_by_line` in the order saved, never slow."""
    lines = [
        ShownLine(
            f"voice {line.voice}",
            " ".join(word.text for word in line.words),
            line.words[0].start,
            line.words[-1].end,
            median_and_slowest(firsts)["median_s"],
            False,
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
    )


def viewed_row(figures: ClipFigures, turns: int, words_said: int, wrong_words: int) -> ScoredRow:
    """A Clip's figures as the Viewer shows them, beside its Reference turns and its words said and shown wrong;
    Purity only where its figures hold it."""
    shares = tuple(
        ScoredMetric(metric, MEANINGS[metric], (ShownFigure("share", percent_said(share), False),), None)
        for metric, share in ((COVERAGE, figures.coverage), (PURITY, figures.purity))
        if share is not None
    )
    count = ScoredMetric(
        SPEAKER_COUNT_ERROR,
        MEANINGS[SPEAKER_COUNT_ERROR],
        (ShownFigure("shown", count_said(figures.speakers, figures.voices), False),),
        None,
    )
    metrics = (*shares, count)
    return ScoredRow(figures.name, turns, words_said, wrong_words, metrics, metrics)


def percent_said(share: float | None) -> str:
    """A share as said, to a tenth of a percent, such as 72.7%, or none."""
    return "none" if share is None else f"{round(100 * share, 1):g}%"


def count_said(speakers: float, voices: float) -> str:
    """Speakers against Voices shown, as Speaker count error says them, such as "1 speaker, 7 voices"."""
    return f"{counted(speakers, 'speaker')}, {counted(voices, 'voice')}"
