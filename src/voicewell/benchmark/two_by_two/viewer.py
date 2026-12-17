"""A played side's Clips as its Viewer file keeps them, and which of a row's scores the Viewer shows
first."""

from collections.abc import Sequence

from voicewell.benchmark.two_by_two.kept_clips import Clip
from voicewell.benchmark.two_by_two.metrics import (
    COVERAGE,
    LATENCY,
    MEANINGS,
    NORMALIZED_ERASURE,
    PURITY,
    QUALITY_ESTIMATE,
    SPEAKER_COUNT_ERROR,
    DiarizationFigures,
    ShownClause,
    TranslationFigures,
    median_and_worst,
)
from voicewell.benchmark.metric import counted, median_and_slowest, number_said
from voicewell.benchmark.viewer_file import (
    ScoredMetric,
    ScoredRow,
    ShownFigure,
    ShownLine,
    SpeakerVoices,
    ViewerClause,
    ViewerClip,
    ViewerPhone,
    WrongWord,
)
from voicewell.played_table import PlayedTable, Received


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
    clauses: Sequence[ShownClause],
) -> ViewerClip:
    """`clip`, `played` in `condition`, as the Viewer shows it under `name`, scored by `row`, with its reader and
    Clauses; each Saved line's median wait, of `firsts_by_line` in the order saved, never slow."""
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
        tuple(reader),
        viewed_clauses(clauses),
    )


def viewed_clauses(clauses: Sequence[ShownClause]) -> tuple[ViewerClause, ...]:
    """Each of `clauses` as the Viewer shows it."""
    return tuple(
        ViewerClause(
            clause.said,
            clause.first,
            clause.final,
            clause.from_s,
            clause.to_s,
            clause.shown_at,
            clause.latency_s,
            clause.first_estimate,
            clause.final_estimate,
        )
        for clause in clauses
    )


def viewed_row(
    figures: DiarizationFigures | TranslationFigures, turns: int, words_said: int, wrong_words: int
) -> ScoredRow:
    """A Clip's figures as the Viewer shows them, its part's Metrics alone, beside its Reference turns and its words said
    and shown wrong; Purity only where held; Latency and the Quality estimate as median and worst over its Clauses."""
    metrics = _diarization_row(figures) if isinstance(figures, DiarizationFigures) else _translation_row(figures)
    return ScoredRow(figures.name, turns, words_said, wrong_words, metrics, metrics)


def _diarization_row(figures: DiarizationFigures) -> tuple[ScoredMetric, ...]:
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
    return (*shares, count)


def _translation_row(figures: TranslationFigures) -> tuple[ScoredMetric, ...]:
    latency = median_and_worst(figures.latencies)
    seconds = ScoredMetric(
        LATENCY,
        MEANINGS[LATENCY],
        tuple(
            ShownFigure(said, "none" if value is None else f"{number_said(value)} s", False)
            for said, value in (("median", latency["median_s"]), ("worst", latency["worst_s"]))
        ),
        None,
    )
    normalized_erasure = ScoredMetric(
        NORMALIZED_ERASURE,
        MEANINGS[NORMALIZED_ERASURE],
        (ShownFigure("share", number_said(figures.normalized_erasure), False),),
        None,
    )
    estimates = figures.written()[QUALITY_ESTIMATE]
    estimate = ScoredMetric(
        QUALITY_ESTIMATE,
        MEANINGS[QUALITY_ESTIMATE],
        tuple(ShownFigure(said, number_said(estimates[said]), False) for said in ("median", "worst")),
        None,
    )
    return (seconds, normalized_erasure, estimate)


def percent_said(share: float | None) -> str:
    """A share as said, to a tenth of a percent, such as 72.7%, or none."""
    return "none" if share is None else f"{round(100 * share, 1):g}%"


def count_said(speakers: float, voices: float) -> str:
    """Speakers against Voices shown, as Speaker count error says them, such as "1 speaker, 7 voices"."""
    return f"{counted(speakers, 'speaker')}, {counted(voices, 'voice')}"
