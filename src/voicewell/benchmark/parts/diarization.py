"""The Diarization benchmark: the 2×2 played in English alone, translating nothing, every Clip by Cross-validation, scored
by Coverage, Purity and Speaker count error, with what is only reported beside them; and how its kept results are read."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE, cross_validated, cross_validation_said
from voicewell.benchmark.parts.metric import Judged, Kept, Metric, beside, counted, number_said, percent_said
from voicewell.benchmark.parts.part import Identity, Metrics, Playing, ToPlay
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.stored_outputs.on_shelf import NEVER_ASKED, PlayedBack
from voicewell.benchmark.viewer_file import ScoredMetric, ShownFigure, ViewerClause
from voicewell.played_table import Received
from voicewell.session.hearing import Heard
from voicewell.shared.phone_link import VoiceChanged

# Its name, as scripts/bench is asked for it and a run's results keep it.
DIARIZATION: Final = "diarization"


class _SpeakerCountError(Metric):
    """The one Metric a Clip keeps as two counts beside its name, `speakers` and `voices`, and whose figures are said as
    counts of Voices beside how many Speakers talked."""

    def shown(self, clip: Kept) -> ScoredMetric:
        return ScoredMetric(self.name, self.meaning, (ShownFigure("shown", self._counts_said(clip)),))

    def condition_said(self, then: Kept | None, condition: Kept) -> str:
        speakers = counted(condition[self.name]["speakers"], "speaker")
        median = beside(then, condition, lambda kept: _voices(kept.get(self.name, {}).get("voices_median")))
        farthest = beside(then, condition, lambda kept: _voices(kept.get(self.name, {}).get("voices_farthest")))
        return f"{self.name}: {speakers}, median {median}, farthest {farthest}"

    def clip_said(self, then: Kept | None, clip: Kept) -> str:
        return beside(then, clip, self._counts_said)

    @staticmethod
    def _counts_said(clip: Kept) -> str:
        """Speakers against Voices shown, such as "1 speaker, 7 voices"."""
        return f"{counted(clip['speakers'], 'speaker')}, {_voices(clip['voices'])}" if "voices" in clip else "none"


def _voices(voices: float | None) -> str:
    return "none" if voices is None else counted(voices, "voice")


_COUNT_ERROR = "Speaker count error"
# A share better higher; and Voices better nearer the Speakers who talked.
_HIGHER = Judged({"median": "median", "minimum": "minimum"}, lambda share, _condition: -share)
_NEARER_THE_SPEAKERS = Judged(
    {"voices_median": "median voices", "voices_farthest": "farthest voices"},
    lambda voices, condition: abs(voices - condition[_COUNT_ERROR]["speakers"]),
)
_COVERAGE = Metric(
    "Coverage",
    "Of each Speaker's speech, the share in the one Voice holding most of it; low means a person was split.",
    percent_said,
    _HIGHER,
)
_PURITY = Metric(
    "Purity",
    "Of each Voice's speech, the share said by the one Speaker who said most of it; low means people merged.",
    percent_said,
    _HIGHER,
)
_SPEAKER_COUNT_ERROR = _SpeakerCountError(
    _COUNT_ERROR,
    "How many Voices were shown against how many Speakers really talked.",
    number_said,
    _NEARER_THE_SPEAKERS,
)
# Reported, with no target, as the words shown move: tcpWER's wrong words as a share of words said; words said that no
# Phone showed; and words shown nobody said.
_WORD_ERROR_RATE = Metric(
    "Word error rate",
    "Of the words said, the share shown wrong, missed or under the wrong Voice, with words added.",
    percent_said,
    None,
)
_DELETIONS = Metric(
    "Deletions",
    "Of the words said, the share shown on no Phone under any Voice; high means words were dropped.",
    percent_said,
    None,
)
_INSERTIONS = Metric(
    "Insertions",
    "Words shown that nobody said, as a share of the words said; high means wrong words were added.",
    percent_said,
    None,
)
# Reported, with no target: how often a reader sees lines move to another Voice, the cost of Voices correcting themselves.
_VOICE_CHANGES = Metric(
    "Voice changes",
    "How many times a reader saw lines already shown move to another Voice; high means flicker.",
    number_said,
    None,
    of_a_clip="seen",
)

DIARIZATION_METRICS = Metrics(
    Identity(DIARIZATION, SOURCE_LANGUAGE, None),
    (_COVERAGE, _PURITY, _SPEAKER_COUNT_ERROR, _WORD_ERROR_RATE, _DELETIONS, _INSERTIONS, _VOICE_CHANGES),
    {},
    lambda now: ["- Stored model outputs were replayed; nothing was translated.", f"- {cross_validation_said(now)}"],
)

type _Spans = list[tuple[float, float]]


@dataclass(frozen=True)
class DiarizationFigures:
    """One Clip's figures of the Diarization benchmark: its name, how many Speakers talked and Voices were shown, its
    Coverage, and on a Clip of several Speakers its Purity, as shares, else None; its words as scored; and how often its
    first Phone's reader saw lines move to another Voice."""

    name: str
    speakers: int
    voices: int
    coverage: float
    purity: float | None
    scored: ClipScore
    voice_changes: int

    @property
    def clauses(self) -> tuple[ViewerClause, ...]:
        return ()

    def written(self) -> dict[str, Any]:
        """As a run's results keep it: Purity only where held."""
        return {
            "name": self.name,
            "speakers": self.speakers,
            "voices": self.voices,
            _COVERAGE.name: self.coverage,
            **({} if self.purity is None else {_PURITY.name: self.purity}),
            _WORD_ERROR_RATE.name: round(self.scored.wrong_words / self.scored.words_said, 4),
            _DELETIONS.name: self.scored.deletions,
            _INSERTIONS.name: self.scored.insertions,
            _VOICE_CHANGES.name: self.voice_changes,
        }


class DiarizationBenchmark:
    """The Diarization benchmark, in English alone, which never translates; every Clip played with the Voice decision
    and the word scorer fitted on the other Clips, by Cross-validation (ADR 181)."""

    metrics = DIARIZATION_METRICS

    def playing(self, run: ToPlay) -> Playing[DiarizationFigures]:
        """It measures who-spoke-when itself, so always plays it, never taking a cached hand-off."""
        fits = cross_validated(run.stored_outputs, run.code, run.config, run.clips)
        kept = fits.kept({play: clip.name for play, clip in run.plays.items()})
        return Playing(
            dials=lambda clip: fits.dials(clip, run.config),
            translator=NEVER_ASKED,
            answered_after_s=0.0,
            reader=None,
            hand_offs=None,
            finished=lambda figures: (figures, kept),
        )

    def figures(self, clip: Clip, back: PlayedBack, scored: ClipScore) -> DiarizationFigures:
        """Each Phone's Turns given the Voice holding most of the Saved lines' words said in them at the end, or none,
        against the Reference's Speakers."""
        host = next(iter(back.table.received))
        # Only what its reader saw while the Clip played, not the merges the Voice names given at the end make.
        played = [each for each in back.table.received[host] if each.at <= back.table.shown[host][-1].at]
        speakers = {
            speaker: _joined((turn.start_s, turn.end_s) for turn in clip.reference if turn.speaker == speaker)
            for speaker in dict.fromkeys(turn.speaker for turn in clip.reference)
        }
        words = [(word.start, word.end, line.voice) for line in back.table.saved for word in line.words]
        given: dict[int, list[tuple[float, float]]] = {}
        for start, end in _turns(back.heard):
            held: dict[int, float] = {}
            for word_start, word_end, voice in words:
                held[voice] = held.get(voice, 0.0) + max(0.0, min(end, word_end) - max(start, word_start))
            if held and max(held.values()) > 0:
                given.setdefault(max(held, key=lambda voice: held[voice]), []).append((start, end))
        voices = {
            voice: _joined(given.get(voice, ())) for voice in dict.fromkeys(line.voice for line in back.table.saved)
        }
        shared = [[_overlap(said, shown) for shown in voices.values()] for said in speakers.values()]
        coverage = _share(sum(max(row, default=0.0) for row in shared), speakers.values())
        purity = None
        if len(speakers) > 1:
            purity = _share(sum(max(column) for column in zip(*shared, strict=True)), voices.values())
        return DiarizationFigures(
            clip.name,
            len(speakers),
            len(voices),
            coverage,
            purity,
            scored,
            _voice_changes(played),
        )

    def condition(self, clips: Sequence[DiarizationFigures]) -> dict[str, Any]:
        """Coverage and Purity's median and minimum, the median Voices and the farthest from the Speakers, the Word error
        rate pooled over the Clips, and the median of each figure besides."""
        voices = [clip.voices for clip in clips]
        speakers = clips[0].speakers
        figures: dict[str, Any] = {}
        for metric, shares in (
            (_COVERAGE.name, [clip.coverage for clip in clips]),
            (_PURITY.name, [clip.purity for clip in clips if clip.purity is not None]),
        ):
            if shares:
                figures[metric] = {"median": round(float(np.median(shares)), 4), "minimum": min(shares)}
        figures[_SPEAKER_COUNT_ERROR.name] = {
            "speakers": speakers,
            "voices_median": float(np.median(voices)),
            # The farthest from the Speakers there were, more Voices being the worse of two as far.
            "voices_farthest": max(voices, key=lambda shown: (abs(shown - speakers), shown)),
        }
        wrong, said = sum(clip.scored.wrong_words for clip in clips), sum(clip.scored.words_said for clip in clips)
        figures[_WORD_ERROR_RATE.name] = {"pooled": round(wrong / said, 4)}
        figures[_DELETIONS.name] = {"median": round(float(np.median([clip.scored.deletions for clip in clips])), 4)}
        figures[_INSERTIONS.name] = {"median": round(float(np.median([clip.scored.insertions for clip in clips])), 4)}
        figures[_VOICE_CHANGES.name] = {"median": float(np.median([clip.voice_changes for clip in clips]))}
        return figures


def _voice_changes(received: Iterable[Received]) -> int:
    """How many times a Phone that `received` so saw lines already shown move to another Voice."""
    return sum(isinstance(each.message, VoiceChanged) and bool(each.message.lines) for each in received)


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
