import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.scoring.alignment import TimedWord, Unit, any_voice, person_by_voice
from voicewell.benchmark.test_set import Clip, Word
from voicewell.played_table import Played
from voicewell.session.bubbles import BubblesChanged, BubblesCorrected, WordAt
from voicewell.session.transcript import Line

__all__ = ["ClipScore", "WrongBy", "WrongWord", "score"]

type WrongBy = Literal["deletion", "substitution", "speaker_confusion"]


@dataclass(frozen=True)
class WrongWord:
    by: WrongBy
    turn: int
    said: str
    start_s: float
    end_s: float
    shown: str
    voice: int | None


@dataclass(frozen=True)
class ShownLine:
    voice: int
    words: str
    start_s: float
    end_s: float
    appeared_after_s: float | None


@dataclass(frozen=True)
class SpeakerVoices:
    speaker: str
    voices: tuple[int, ...]
    words_shown: int


@dataclass(frozen=True)
class ClipScore:
    words_said: int
    wrong_words: int
    said_wrong: tuple[WrongWord, ...]
    lines: tuple[ShownLine, ...]
    who_is_who: tuple[SpeakerVoices, ...]
    words_inserted: int

    @property
    def deletions(self) -> float:
        return round(sum(wrong.by == "deletion" for wrong in self.said_wrong) / self.words_said, 4)

    @property
    def insertions(self) -> float:
        return round(self.words_inserted / self.words_said, 4)


@dataclass(frozen=True)
class _SaidWord:
    turn: int
    speaker: str
    word: Word

    @property
    def timed(self) -> TimedWord:
        return TimedWord(self.speaker, self.word.text, self.word.start_s, self.word.end_s)


@dataclass(frozen=True)
class _ShownWord:
    line: Line
    at: WordAt

    @property
    def timed(self) -> TimedWord:
        word = self.line.words[self.at.place]
        return TimedWord(str(self.line.voice), word.text, word.start, word.end)


@dataclass(frozen=True)
class _SaidUnit:
    place: tuple[int, int]
    said: Unit
    shown: Unit | None


def score(played: Played, clip: Clip) -> ClipScore:
    said = [_SaidWord(number, turn.speaker, word) for number, turn in enumerate(clip.reference) for word in turn.words]
    lines = sorted(played.saved, key=lambda line: line.words[0].start)
    shown = [_ShownWord(line, WordAt(line.id, place)) for line in lines for place in range(len(line.words))]
    said_timed, shown_timed = [each.timed for each in said], [each.timed for each in shown]
    aligned = person_by_voice(said_timed, shown=shown_timed, language=clip.language)
    whoever = any_voice(said_timed, shown=shown_timed, language=clip.language)
    units = _said_units(aligned)
    assert units, "a Reference always has words"

    first_shown = _first_shown(played, lines, clip.language)
    waits: dict[int, list[float]] = {line.id: [] for line in lines}
    wrong: list[_SaidUnit] = []
    for unit in units:
        if unit.shown is None or unit.shown.text != unit.said.text:
            wrong.append(unit)
        else:
            at = shown[unit.shown.word].at
            waits[at.line].append(first_shown[at] - said[unit.said.word].word.end_s)
    return ClipScore(
        len(units),
        len(wrong) + sum(person is None for person, _ in aligned),
        tuple(
            _wrong_word(unit, said[unit.said.word], shown, whoever=whoever.right.get(unit.place))
            for unit in sorted(wrong, key=lambda unit: unit.place)
        ),
        tuple(_shown_line(line, waits[line.id]) for line in lines),
        _who_is_who([each.speaker for each in said], whoever.right),
        whoever.inserted,
    )


def _said_units(aligned: Sequence[tuple[Unit | None, Unit | None]]) -> list[_SaidUnit]:
    parts: Counter[int] = Counter()
    units = []
    for person, voice in aligned:
        if person is not None:
            units.append(_SaidUnit((person.word, parts[person.word]), person, voice))
            parts[person.word] += 1
    return units


def _wrong_word(unit: _SaidUnit, said: _SaidWord, shown: Sequence[_ShownWord], *, whoever: str | None) -> WrongWord:
    text, word = unit.said.text, said.word
    if whoever is not None:
        return WrongWord("speaker_confusion", said.turn, text, word.start_s, word.end_s, text, int(whoever))
    if unit.shown is None:
        return WrongWord("deletion", said.turn, text, word.start_s, word.end_s, "", None)
    under = shown[unit.shown.word].line.voice
    return WrongWord("substitution", said.turn, text, word.start_s, word.end_s, unit.shown.text, under)


def _first_shown(played: Played, lines: Sequence[Line], language: str) -> dict[WordAt, float]:
    texts = {WordAt(line.id, place): word.text for line in lines for place, word in enumerate(line.words)}
    bubbles = (
        (each.at, bubble)
        for each in played.happened
        if isinstance(each.event, BubblesChanged | BubblesCorrected) and each.event.language == language
        for bubble in each.event.bubbles
    )
    first: dict[WordAt, float] = {}
    for moment, bubble in bubbles:
        for at, text in zip(bubble.words_at, (*bubble.final, *bubble.partial), strict=True):
            if texts.get(at) == text:
                first.setdefault(at, moment)
    return first


def _shown_line(line: Line, waits: Sequence[float]) -> ShownLine:
    assert line.voice is not None, "a Saved line has its Voice's number"
    appeared_after_s = round(statistics.median(waits), 3) if waits else None
    return ShownLine(line.voice, " ".join(line.texts), line.words[0].start, line.words[-1].end, appeared_after_s)


def _who_is_who(speakers: Sequence[str], right: Mapping[tuple[int, int], str]) -> tuple[SpeakerVoices, ...]:
    order = list(dict.fromkeys(speakers))
    shown = Counter((speakers[said_word], int(voice)) for (said_word, _), voice in right.items())
    words_shown = Counter(speakers[said_word] for said_word, _ in right)
    voices = {voice for _, voice in shown}
    most = {voice: min(order, key=lambda speaker: (-shown[speaker, voice], order.index(speaker))) for voice in voices}
    return tuple(
        SpeakerVoices(
            speaker,
            tuple(
                sorted(
                    (voice for voice in voices if most[voice] == speaker),
                    key=lambda voice: (-shown[speaker, voice], voice),
                )
            ),
            words_shown[speaker],
        )
        for speaker in order
    )
