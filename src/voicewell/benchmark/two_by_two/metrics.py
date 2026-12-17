"""A Clip's Metrics as it played: the Diarization benchmark's Coverage, Purity and Speaker count error over speech time,
per Clip, then per Condition as median and minimum and the Voices farthest off; the Translation benchmark's Latency and
Quality estimate over Clauses and Normalized erasure over a Clip, per Clip and Condition as median and worst. Purity isn't
kept for one Speaker, where it is always 100%. No figure passes or fails."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell.benchmark.timed_turns import Turn
from voicewell.hearing import Heard
from voicewell.played_table import SavedLine

# The Benchmark's two parts by name, as scripts/bench is asked for them and a run's results keep them.
DIARIZATION = "diarization"
TRANSLATION = "translation"
# Each Metric's name, as results.json keeps its figures and the Viewer shows them.
COVERAGE = "Coverage"
PURITY = "Purity"
SPEAKER_COUNT_ERROR = "Speaker count error"
LATENCY = "Latency"
NORMALIZED_ERASURE = "Normalized erasure"
QUALITY_ESTIMATE = "Quality estimate"
# What each Metric tells, said plainly, as the Viewer shows beside it.
MEANINGS = {
    COVERAGE: "Of each Speaker's speech, the share in the one Voice holding most of it; low means a person was split.",
    PURITY: "Of each Voice's speech, the share said by the one Speaker who said most of it; low means people merged.",
    SPEAKER_COUNT_ERROR: "How many Voices were shown against how many Speakers really talked.",
    LATENCY: "Seconds from a Clause's last word until its translation first reached the reader, less Haiku's fixed wait.",
    NORMALIZED_ERASURE: "Characters taken off the reader's screen, over the characters of the final translations.",
    QUALITY_ESTIMATE: "How far MetricX judges each Clause, as first and finally shown, strays in meaning, 0 to 25, lower is better.",
}

type _Spans = list[tuple[float, float]]


@dataclass(frozen=True)
class ShownClause:
    """One Clause the reader was shown: the Final words it translates, `said`; its translation as it `first` showed
    and as it showed last, `final`; when its words were said, from the first's start to the last's end, on the first
    Phone's clock; when its translation first reached the reader, on the session's clock, and its Latency; and each
    form's Quality estimate, None until estimated."""

    said: str
    first: str
    final: str
    from_s: float
    to_s: float
    shown_at: float
    latency_s: float
    first_estimate: float | None = None
    final_estimate: float | None = None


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


@dataclass(frozen=True)
class TranslationFigures:
    """One Clip's figures of the Translation benchmark: its name; each of its Clauses' Latency, in seconds; its
    Normalized erasure, None when no translation showed; and each Clause its reader was shown."""

    name: str
    latencies: tuple[float, ...]
    normalized_erasure: float | None
    clauses: tuple[ShownClause, ...]

    @property
    def estimates(self) -> list[float]:
        """The Quality estimate of each of its Clauses' forms shown, first and final, as far as estimated."""
        return [
            estimate
            for clause in self.clauses
            for estimate in (clause.first_estimate, clause.final_estimate)
            if estimate is not None
        ]

    def written(self) -> dict[str, Any]:
        """As a run's results keep it."""
        return {
            "name": self.name,
            LATENCY: median_and_worst(self.latencies),
            NORMALIZED_ERASURE: self.normalized_erasure,
            QUALITY_ESTIMATE: _median_and_worst_of(self.estimates),
        }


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


def condition_figures(
    condition: str, clips: Sequence[DiarizationFigures] | Sequence[TranslationFigures]
) -> dict[str, Any]:
    """The Condition `condition` as results keep it: its Clips' figures; Coverage and Purity's median and minimum, and
    the median Voices and the farthest from the Speakers; or each translation Metric's median and worst."""
    figures: dict[str, Any] = {"condition": condition, "clips": [clip.written() for clip in clips]}
    diarized = [clip for clip in clips if isinstance(clip, DiarizationFigures)]
    translated = [clip for clip in clips if isinstance(clip, TranslationFigures)]
    if diarized:
        voices = [clip.voices for clip in diarized]
        speakers = diarized[0].speakers
        for metric, of in ((COVERAGE, lambda clip: clip.coverage), (PURITY, lambda clip: clip.purity)):
            shares = [share for share in map(of, diarized) if share is not None]
            if shares:
                figures[metric] = {"median": round(float(np.median(shares)), 4), "minimum": min(shares)}
        figures[SPEAKER_COUNT_ERROR] = {
            "speakers": speakers,
            "voices_median": float(np.median(voices)),
            # The farthest from the Speakers there were, more Voices being the worse of two as far.
            "voices_farthest": max(voices, key=lambda shown: (abs(shown - speakers), shown)),
        }
    if translated:
        figures[LATENCY] = median_and_worst([seconds for clip in translated for seconds in clip.latencies])
        figures[NORMALIZED_ERASURE] = _median_and_worst_of(
            [clip.normalized_erasure for clip in translated if clip.normalized_erasure is not None]
        )
        figures[QUALITY_ESTIMATE] = _median_and_worst_of(
            [estimate for clip in translated for estimate in clip.estimates]
        )
    return figures


def by_condition(results: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The figures of each Condition a run's `results` keep, by the Condition's name."""
    return {condition["condition"]: condition for condition in results["conditions"]}


def median_and_worst(seconds: Sequence[float]) -> dict[str, float | None]:
    """The median and the worst, the longest, of `seconds`, a Latency each; neither when there are none."""
    if not seconds:
        return {"median_s": None, "worst_s": None}
    return {"median_s": round(float(np.median(seconds)), 3), "worst_s": max(seconds)}


def _median_and_worst_of(figures: Sequence[float]) -> dict[str, float | None]:
    """The median and the worst, the highest, of `figures`, lower being better; neither when there are none."""
    if not figures:
        return {"median": None, "worst": None}
    return {"median": round(float(np.median(figures)), 4), "worst": round(max(figures), 4)}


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
