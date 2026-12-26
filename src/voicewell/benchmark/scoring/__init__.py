import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.scoring.alignment import TimedWord, Unit, any_voice, person_by_voice
from voicewell.benchmark.test_set import Clip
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


def score(played: Played, clip: Clip) -> ClipScore:
    language = clip.language
    said_words = [(number, turn.speaker, word) for number, turn in enumerate(clip.reference) for word in turn.words]
    said = [TimedWord(speaker, word.text, word.start_s, word.end_s) for _, speaker, word in said_words]
    lines = sorted(played.saved, key=lambda line: line.words[0].start)
    shown_words = [(line, WordAt(line.id, place)) for line in lines for place in range(len(line.words))]
    shown = [
        TimedWord(str(line.voice), word.text, word.start, word.end)
        for line, at in shown_words
        for word in [line.words[at.place]]
    ]
    aligned = person_by_voice(said, shown=shown, language=language)
    right_whoever, inserted = any_voice(said, shown=shown, language=language)

    def said_wrong(person: Unit, *, voice: Unit | None, whoever: str | None) -> WrongWord:
        turn, _, word = said_words[person.word]
        if whoever is not None:
            return WrongWord(
                "speaker_confusion", turn, person.text, word.start_s, word.end_s, person.text, int(whoever)
            )
        if voice is None:
            return WrongWord("deletion", turn, person.text, word.start_s, word.end_s, "", None)
        under = shown_words[voice.word][0].voice
        return WrongWord("substitution", turn, person.text, word.start_s, word.end_s, voice.text, under)

    units: Counter[int] = Counter()
    wrong: dict[tuple[int, int], WrongWord] = {}
    first_shown = _first_shown(played, lines, language)
    waits: dict[int, list[float]] = {line.id: [] for line in lines}
    for person, voice in aligned:
        if person is None:
            continue
        unit = person.word, units[person.word]
        units[person.word] += 1
        if voice is None or person.text != voice.text:
            wrong[unit] = said_wrong(person, voice=voice, whoever=right_whoever.get(unit))
        else:
            _, at = shown_words[voice.word]
            waits[at.line].append(first_shown[at] - said[person.word].end)
    assert units, "a Reference always has words"
    return ClipScore(
        units.total(),
        len(wrong) + sum(person is None for person, _ in aligned),
        tuple(said for _, said in sorted(wrong.items())),
        tuple(_shown_line(line, waits[line.id]) for line in lines),
        _who_is_who([speaker for _, speaker, _ in said_words], right_whoever),
        inserted,
    )


def _first_shown(played: Played, lines: Sequence[Line], language: str) -> dict[WordAt, float]:
    texts = {WordAt(line.id, place): word.text for line in lines for place, word in enumerate(line.words)}
    first: dict[WordAt, float] = {}
    for each in played.happened:
        if isinstance(each.event, BubblesChanged | BubblesCorrected) and each.event.language == language:
            for bubble in each.event.bubbles:
                for at, text in zip(bubble.words_at, (*bubble.final, *bubble.partial), strict=True):
                    if texts.get(at) == text:
                        first.setdefault(at, each.at)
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
