import bisect
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from voicewell.benchmark.machine.players import played_in_parallel
from voicewell.benchmark.stored_outputs.on_shelf import NothingTranslated
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip, Turn, Word
from voicewell.played_table import Happened
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config
from voicewell.session.transcript.events import LocalSpeakerAsked, SpeakersAsked, WordsTaken
from voicewell.session.transcript.voice_decision import Pooled
from voicewell.session.transcript.word_scorer import HeardWord


@dataclass(frozen=True)
class LocalSpeakerExample:
    beat: int
    phone: str
    speaker: int
    pooled: Pooled
    stretches: tuple[tuple[float, float], ...]
    said_by: str | None


@dataclass(frozen=True)
class SpeakersRow:
    weighed: tuple[tuple[HeardWord, ...], ...]
    said: tuple[Word, ...]


@dataclass(frozen=True)
class TrainingExamples:
    clip: str
    language: str
    local_speakers: tuple[LocalSpeakerExample, ...]
    rows: tuple[SpeakersRow, ...]


def training_examples(clips: Sequence[Clip], transcripts: Transcripts, config: Config) -> tuple[TrainingExamples, ...]:
    by_name = {clip.name: clip for clip in clips}

    async def of(name: str, _: Translator) -> TrainingExamples:
        return _examples_of(by_name[name], await transcripts.of(by_name[name], config))

    return tuple(
        played_in_parallel(
            list(by_name), config.how_a_run_plays.players, each_at_once=1, translator=NothingTranslated(), play=of
        )
    )


def _examples_of(clip: Clip, told: Sequence[Happened]) -> TrainingExamples:
    reference = clip.reference
    stretches: dict[tuple[str, int], dict[float, float]] = defaultdict(dict)
    so_far: list[tuple[int, LocalSpeakerAsked, tuple[tuple[float, float], ...]]] = []
    for beat, asked in enumerate(each.event for each in told if isinstance(each.event, SpeakersAsked)):
        for one in asked.local_speakers:
            heard = stretches[one.phone, one.speaker]
            heard[one.start] = one.end
            so_far.append((beat, one, tuple(sorted(heard.items()))))
    said_by = {local: _said_by(sorted(heard.items()), reference) for local, heard in stretches.items()}
    return TrainingExamples(
        clip.name,
        clip.source_languages[0],
        tuple(
            LocalSpeakerExample(
                beat,
                one.phone,
                one.speaker,
                Pooled(np.array(one.summed), one.seconds),
                heard,
                said_by[one.phone, one.speaker],
            )
            for beat, one, heard in so_far
        ),
        _rows_of([each.event for each in told if isinstance(each.event, WordsTaken)], reference),
    )


def _rows_of(taken: Sequence[WordsTaken], reference: Sequence[Turn]) -> tuple[SpeakersRow, ...]:
    said = sorted(((turn.speaker, word) for turn in reference for word in turn.words), key=lambda said: said[1].start_s)
    starts = [word.start_s for _, word in said]

    def whose(word: HeardWord) -> str:
        if (speaker := _said_by([(word.start, word.end)], reference)) is not None:
            return speaker
        place = bisect.bisect_left(starts, word.middle)
        near = [said[i] for i in (place - 1, place) if 0 <= i < len(said)]
        return min(near, key=lambda one: abs((one[1].start_s + one[1].end_s) / 2 - word.middle))[0]

    rows: dict[str, list[list[HeardWord]]] = defaultdict(list)
    if said:
        for beat in taken:
            theirs: dict[str, list[HeardWord]] = defaultdict(list)
            for word in beat.words:
                theirs[whose(word)].append(word)
            for speaker, words in theirs.items():
                rows[speaker].append(words)
    return tuple(
        SpeakersRow(
            tuple(tuple(words) for words in weighed),
            tuple(word for who, word in said if who == speaker),
        )
        for speaker, weighed in sorted(rows.items())
    )


def _said_by(stretches: Sequence[tuple[float, float]], reference: Sequence[Turn]) -> str | None:
    said: dict[str, float] = defaultdict(float)
    for turn in reference:
        for word in turn.words:
            for start, end in stretches:
                overlap = min(end, word.end_s) - max(start, word.start_s)
                if overlap > 0:
                    said[turn.speaker] += overlap
    return max(said, key=lambda speaker: said[speaker]) if said else None
