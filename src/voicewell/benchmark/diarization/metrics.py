"""The Diarization benchmark's three Metrics, by the standard definition over speech time: Coverage, Purity and
Speaker count error, for each Clip as it played, then for each Condition as the median and minimum, and the Voice count
farthest from the Speakers. Purity is not kept where a Clip has one Speaker, as it is then 100% whatever happened. No figure passes or fails."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from voicewell.benchmark.timed_turns import Turn
from voicewell.hearing import Heard
from voicewell.played_table import SavedLine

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


@dataclass(frozen=True)
class ClipFigures:
    """One Clip's figures as it played: its name, how many Speakers talked and Voices were shown, its Coverage, and
    on a Clip of several Speakers its Purity, as shares; else None."""

    name: str
    speakers: int
    voices: int
    coverage: float
    purity: float | None

    def written(self) -> dict[str, Any]:
        """As a side's results keep it."""
        written: dict[str, Any] = {"name": self.name, "speakers": self.speakers, "voices": self.voices}
        written[COVERAGE] = self.coverage
        if self.purity is not None:
            written[PURITY] = self.purity
        return written


def clip_figures(
    name: str, reference: Sequence[Turn], saved: Sequence[SavedLine], heard: Iterable[Heard]
) -> ClipFigures:
    """The figures of the Clip `name`, by its `reference`, against the Turns `heard` of each Phone, each given the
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
    return ClipFigures(name, len(speakers), len(voices), coverage, purity)


def condition_figures(condition: str, clips: Sequence[ClipFigures]) -> dict[str, Any]:
    """The Condition `condition` as a side's results keep it: each of its Clips' figures; Coverage and Purity as the
    median and minimum across them; and the median Voices and the Voices farthest from the Speakers."""
    voices = [clip.voices for clip in clips]
    speakers = clips[0].speakers
    figures: dict[str, Any] = {"condition": condition, "clips": [clip.written() for clip in clips]}
    for metric, of in ((COVERAGE, lambda clip: clip.coverage), (PURITY, lambda clip: clip.purity)):
        shares = [share for share in map(of, clips) if share is not None]
        if shares:
            figures[metric] = {"median": round(float(np.median(shares)), 4), "minimum": min(shares)}
    figures[SPEAKER_COUNT_ERROR] = {
        "speakers": speakers,
        "voices_median": float(np.median(voices)),
        # The farthest from the Speakers there were, more Voices being the worse of two as far.
        "voices_farthest": max(voices, key=lambda shown: (abs(shown - speakers), shown)),
    }
    return figures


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
