"""The Diarization benchmark: the 2×2 played in English alone, translating nothing, scored by Coverage,
Purity and Speaker count error; and how its kept results are said, marked and judged."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, Final, Self

import numpy as np

from voicewell.benchmark.clips import Clip, Turn
from voicewell.benchmark.comparison import beside, counted, figure_said, number_said, percent_said
from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE, training_examples_in, training_examples_said
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.part import Benchmark, ClauseRule, Identity, MarkedFigure, Metrics, Playing
from voicewell.benchmark.stored_outputs.on_shelf import NEVER_ASKED, PlayedBack
from voicewell.benchmark.viewer.file import BenchmarkPart, ErrorKind, ScoredMetric, ShownFigure, ViewerClause
from voicewell.hearing import Heard
from voicewell.played_table import SavedLine

# Its name, as scripts/bench is asked for it and a run's results keep it.
DIARIZATION: Final = "diarization"
# Each Metric's name, as results.json keeps its figures and the Viewer shows them.
COVERAGE = "Coverage"
PURITY = "Purity"
SPEAKER_COUNT_ERROR = "Speaker count error"
# What each Metric tells, said plainly, as the Viewer shows beside it.
MEANINGS = {
    COVERAGE: "Of each Speaker's speech, the share in the one Voice holding most of it; low means a person was split.",
    PURITY: "Of each Voice's speech, the share said by the one Speaker who said most of it; low means people merged.",
    SPEAKER_COUNT_ERROR: "How many Voices were shown against how many Speakers really talked.",
}

type _Spans = list[tuple[float, float]]


def _voices_off_by(voices: float, condition: Mapping[str, Any]) -> float:
    """How far `voices` is from the Speakers who talked in `condition`."""
    speakers: int = condition[SPEAKER_COUNT_ERROR]["speakers"]
    return abs(voices - speakers)


# Each figure of a Condition the Whole run panel marks: a share better higher, Voices better nearer its Speakers; a
# Condition is judged by its medians.
_MARKED = (
    *(
        MarkedFigure(metric, figure, figure, percent_said, lambda share, _condition: -share, figure == "median")
        for metric in (COVERAGE, PURITY)
        for figure in ("median", "minimum")
    ),
    MarkedFigure(SPEAKER_COUNT_ERROR, "voices_median", "median voices", number_said, _voices_off_by, True),
    MarkedFigure(SPEAKER_COUNT_ERROR, "voices_farthest", "farthest voices", number_said, _voices_off_by, False),
)


@dataclass(frozen=True)
class DiarizationFigures:
    """One Clip's figures of the Diarization benchmark: its name, how many Speakers talked and Voices were shown, its
    Coverage, and on a Clip of several Speakers its Purity, as shares; else None."""

    name: str
    speakers: int
    voices: int
    coverage: float
    purity: float | None

    def written(self) -> dict[str, Any]:
        """As a run's results keep it."""
        written: dict[str, Any] = {"name": self.name, "speakers": self.speakers, "voices": self.voices}
        written[COVERAGE] = self.coverage
        if self.purity is not None:
            written[PURITY] = self.purity
        return written

    @property
    def clauses(self) -> tuple[ViewerClause, ...]:
        """None: the Diarization benchmark translates nothing."""
        return ()

    def shown(self) -> tuple[ScoredMetric, ...]:
        """As the Viewer shows it: Purity only where held."""
        shares = tuple(
            ScoredMetric(metric, MEANINGS[metric], (ShownFigure("share", percent_said(share)),))
            for metric, share in ((COVERAGE, self.coverage), (PURITY, self.purity))
            if share is not None
        )
        count = ScoredMetric(
            SPEAKER_COUNT_ERROR,
            MEANINGS[SPEAKER_COUNT_ERROR],
            (ShownFigure("shown", _count_said(self.speakers, self.voices)),),
        )
        return (*shares, count)


@dataclass(frozen=True)
class DiarizationMetrics(Metrics):
    """The Diarization benchmark's Metrics, as its kept results are read."""

    part: ClassVar[BenchmarkPart] = DIARIZATION

    @classmethod
    def of(cls, results: Mapping[str, Any]) -> Self:
        return cls()

    @property
    def identity(self) -> Identity:
        return Identity(DIARIZATION, None, DIARIZATION)

    @property
    def source(self) -> str:
        return SOURCE_LANGUAGE

    @property
    def target(self) -> None:
        return None

    @property
    def title(self) -> str:
        return "in Diarization"

    @property
    def marked(self) -> tuple[MarkedFigure, ...]:
        return _MARKED

    @property
    def clause_rules(self) -> Mapping[ErrorKind, ClauseRule]:
        return {}

    def said(self, clips: int) -> str:
        return f"**The Diarization benchmark** ({counted(clips, 'Clip')}, each in its Conditions)"

    def condition_said(self, then: dict[str, Any] | None, condition: dict[str, Any]) -> list[str]:
        lines = []
        for metric in (COVERAGE, PURITY):
            if metric in condition:
                median, minimum = (
                    beside(then, condition, figure_said(percent_said, metric, figure))
                    for figure in ("median", "minimum")
                )
                lines.append(f"- {metric}: median {median}, minimum {minimum}")
        count = condition[SPEAKER_COUNT_ERROR]
        median, farthest = (
            beside(then, condition, figure_said(_voices, SPEAKER_COUNT_ERROR, figure))
            for figure in ("voices_median", "voices_farthest")
        )
        lines.append(
            f"- {SPEAKER_COUNT_ERROR}: {counted(count['speakers'], 'speaker')}, median {median}, farthest {farthest}"
        )
        return lines

    def clip_said(self, then: dict[str, Any] | None, clip: dict[str, Any]) -> list[str]:
        shares = [
            f"{metric} {beside(then, clip, figure_said(percent_said, metric))}"
            for metric in (COVERAGE, PURITY)
            if metric in clip
        ]
        return [*shares, beside(then, clip, _count)]

    def run_said(self, now: dict[str, Any]) -> list[str]:
        made, reused = training_examples_in(now)
        # Each Clip's Training set is every Clip but itself.
        others = made + reused - 1
        return [
            "- Stored model outputs were replayed; nothing was translated.",
            f"- Every figure is by Cross-validation: each Clip played with the Voice decisions fitted on the other "
            f"{counted(others, 'Clip')}. {training_examples_said(made, reused)}",
        ]


@dataclass(frozen=True)
class DiarizationBenchmark(Benchmark[DiarizationFigures]):
    """The Diarization benchmark, in English alone, which never translates, so "…" stay unguessed; every Clip played
    with the Voice decisions fitted on the other Clips, by Cross-validation (ADR 181)."""

    @property
    def source(self) -> str:
        return SOURCE_LANGUAGE

    @property
    def cross_validates(self) -> bool:
        # It measures who-spoke-when itself, so always plays it, never taking a cached hand-off.
        return True

    @property
    def metrics(self) -> DiarizationMetrics:
        return DiarizationMetrics()

    def playing(self, mac: Mac) -> Playing[DiarizationFigures]:
        return Playing(NEVER_ASKED, 0.0, None, lambda figures: (figures, {}))

    def figures(self, clip: Clip, back: PlayedBack) -> DiarizationFigures:
        return clip_figures(clip.name, clip.reference, back.table.saved, back.heard)

    def condition(self, name: str, clips: Sequence[DiarizationFigures]) -> dict[str, Any]:
        """Its Clips' figures; Coverage and Purity's median and minimum, and the median Voices and the farthest from the
        Speakers."""
        figures: dict[str, Any] = {"condition": name, "clips": [clip.written() for clip in clips]}
        voices = [clip.voices for clip in clips]
        speakers = clips[0].speakers
        for metric, shares in (
            (COVERAGE, [clip.coverage for clip in clips]),
            (PURITY, [clip.purity for clip in clips if clip.purity is not None]),
        ):
            if shares:
                figures[metric] = {"median": round(float(np.median(shares)), 4), "minimum": min(shares)}
        figures[SPEAKER_COUNT_ERROR] = {
            "speakers": speakers,
            "voices_median": float(np.median(voices)),
            # The farthest from the Speakers there were, more Voices being the worse of two as far.
            "voices_farthest": max(voices, key=lambda shown: (abs(shown - speakers), shown)),
        }
        return figures


def _voices(voices: int | None) -> str:
    return "none" if voices is None else counted(voices, "voice")


def _count(clip: dict[str, Any]) -> str:
    return "none" if "voices" not in clip else _count_said(clip["speakers"], clip["voices"])


def _count_said(speakers: float, voices: float) -> str:
    """Speakers against Voices shown, as Speaker count error says them, such as "1 speaker, 7 voices"."""
    return f"{counted(speakers, 'speaker')}, {counted(voices, 'voice')}"


def clip_figures(
    name: str, reference: Sequence[Turn], saved: Sequence[SavedLine], heard: Iterable[Heard]
) -> DiarizationFigures:
    """The Diarization benchmark's figures of the Clip `name`, by its `reference`, against the Turns `heard` of each Phone, each given the
    Voice that holds most of the Saved lines' words said in it at the end; a Turn with no word shown is no Voice's."""
    speakers = {
        speaker: _joined((turn.start_s, turn.end_s) for turn in reference if turn.speaker == speaker)
        for speaker in dict.fromkeys(turn.speaker for turn in reference)
    }
    words = [(word.start, word.end, line.voice) for line in saved for word in line.words]
    given: dict[int, list[tuple[float, float]]] = {}
    for start, end in _turns(heard):
        held: dict[int, float] = {}
        for word_start, word_end, voice in words:
            held[voice] = held.get(voice, 0.0) + max(0.0, min(end, word_end) - max(start, word_start))
        if held and max(held.values()) > 0:
            given.setdefault(max(held, key=lambda voice: held[voice]), []).append((start, end))
    voices = {voice: _joined(given.get(voice, ())) for voice in dict.fromkeys(line.voice for line in saved)}
    shared = [[_overlap(said, shown) for shown in voices.values()] for said in speakers.values()]
    coverage = _share(sum(max(row, default=0.0) for row in shared), speakers.values())
    purity = None
    if len(speakers) > 1:
        purity = _share(sum(max(column) for column in zip(*shared, strict=True)), voices.values())
    return DiarizationFigures(name, len(speakers), len(voices), coverage, purity)


def _joined(spans: Iterable[tuple[float, float]]) -> _Spans:
    """`spans` as the time they cover, each stretch once, in order."""
    joined: _Spans = []
    for start, end in sorted(spans):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def _turns(heard: Iterable[Heard]) -> list[tuple[float, float]]:
    """Each Phone's Turns in `heard`, its parts at each beat joined where a speaker's next part follows straight on."""
    joined: dict[tuple[str, int], list[list[float]]] = {}
    for one in heard:
        for part in one.turns:
            turns = joined.setdefault((one.phone, part.speaker), [])
            if turns and turns[-1][1] >= part.start:
                turns[-1][1] = max(turns[-1][1], part.end)
            else:
                turns.append([part.start, part.end])
    return [(start, end) for turns in joined.values() for start, end in turns]


def _overlap(one: _Spans, other: _Spans) -> float:
    return sum(
        max(0.0, min(end, other_end) - max(start, other_start))
        for start, end in one
        for other_start, other_end in other
    )


def _share(held: float, of: Iterable[_Spans]) -> float:
    """`held` as a share of all the time `of` covers, to four places; whole when it covers none, as the standard
    definition counts it."""
    total = sum(end - start for spans in of for start, end in spans)
    return round(held / total, 4) if total else 1.0
