"""Scores one played Clip whole against its Reference, word by word."""

import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.scoring.alignment import TimedWord, Unit, any_voice, person_by_voice
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Played
from voicewell.session.bubbles import BubblesChanged, WordAt
from voicewell.session.transcript import Line

__all__ = ["ClipScore", "WrongBy", "WrongWord", "score"]

# How a word said was shown wrong: not at all, as another word, or right but under another Speaker's Voice.
type WrongBy = Literal["deletion", "substitution", "speaker_confusion"]


@dataclass(frozen=True)
class WrongWord:
    """A word said that a Clip's reader was shown wrong, `by` how: its Reference turn, counted from 0; the word as said, cleaned
    up as scored, and when, on the first Phone's Recording; and what was shown in its place and under which Voice, by its
    number, nothing and None for a deletion."""

    by: WrongBy
    turn: int
    said: str
    start_s: float
    end_s: float
    shown: str
    voice: int | None


@dataclass(frozen=True)
class ShownLine:
    """A Saved line: its Voice's number and its words; when they were heard, on the first Phone's Recording; and how long after it
    was said a word of it shown right first showed on any Phone, at the median, in seconds, None with no word shown right."""

    voice: int
    words: str
    start_s: float
    end_s: float
    appeared_after_s: float | None


@dataclass(frozen=True)
class SpeakerVoices:
    """A Speaker of a Clip, as scoring matched them with words free to be any Voice's: the number of each Voice most of whose
    words shown right they said, the one showing most of theirs first; and how many of their words were shown right, under
    any Voice. Two or more Voices are one person split; no Voice and no word, never shown."""

    speaker: str
    voices: tuple[int, ...]
    words_shown: int


@dataclass(frozen=True)
class ClipScore:
    """One Clip scored whole: its words said, and the wrong words tcpWER counts. Its said words shown wrong, in the order said, as
    tcpWER counts them, unless right with words free to be any Voice's, so shown as another person's; its Saved lines, in the
    order heard; who is who; and its words shown that nobody said, with words free to be any Voice's."""

    words_said: int
    wrong_words: int
    said_wrong: tuple[WrongWord, ...]
    lines: tuple[ShownLine, ...]
    who_is_who: tuple[SpeakerVoices, ...]
    words_inserted: int

    @property
    def deletions(self) -> float:
        """Of its words said, the share shown under no Voice at all, whichever they would go under, to four places."""
        return round(sum(wrong.by == "deletion" for wrong in self.said_wrong) / self.words_said, 4)

    @property
    def insertions(self) -> float:
        """Its words shown that nobody said, under whichever Voice, as a share of its words said, to four places."""
        return round(self.words_inserted / self.words_said, 4)


def score(played: Played, clip: Clip) -> ClipScore:
    """`clip` as `played`, read as heard, scored by one tcpWER alignment (tcpCER in a language scored in characters). A
    Reference with no words left is a bug."""
    language = clip.source_languages[0]
    # Each side's every word keeps its own timing, unlike CHiME-8's, spread evenly over a line up to 20 s long; so each is
    # cleaned up alone, and only clean-ups that join words differ.
    said_words = [(number, turn.speaker, word) for number, turn in enumerate(clip.reference) for word in turn.words]
    said = [TimedWord(speaker, word.text, word.start_s, word.end_s) for _, speaker, word in said_words]
    lines = sorted(played.saved, key=lambda line: line.words[0].start)
    shown_words = [(line, WordAt(line.id, place)) for line in lines for place in range(len(line.words))]
    shown = [
        TimedWord(str(line.voice), word.text, word.start, word.end)
        for line, at in shown_words
        for word in [line.words[at.place]]
    ]
    aligned = person_by_voice(said, shown, language)
    right_whoever, inserted = any_voice(said, shown, language)

    def said_wrong(person: Unit, voice: Unit | None, whoever: str | None) -> WrongWord:
        """`person`, wrong as aligned to `voice`, and `whoever` the Voice that showed it right with words free to be any
        Voice's, or None."""
        turn, _, word = said_words[person.word]
        if whoever is not None:
            return WrongWord(
                "speaker_confusion", turn, person.text, word.start_s, word.end_s, person.text, int(whoever)
            )
        if voice is None:
            return WrongWord("deletion", turn, person.text, word.start_s, word.end_s, "", None)
        under = shown_words[voice.word][0].voice
        return WrongWord("substitution", turn, person.text, word.start_s, word.end_s, voice.text, under)

    # Each said word's units, aligned in the order said.
    units: Counter[int] = Counter()
    # Each unit tcpWER counts wrong, by its word's place among the words said and its own in the word.
    wrong: dict[tuple[int, int], WrongWord] = {}
    first_shown = _first_shown(played, lines, language)
    # How long after it was said each word shown right first showed, by its line.
    waits: dict[int, list[float]] = {line.id: [] for line in lines}
    for person, voice in aligned:
        if person is None:
            continue
        unit = person.word, units[person.word]
        units[person.word] += 1
        if voice is None or person.text != voice.text:
            wrong[unit] = said_wrong(person, voice, right_whoever.get(unit))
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
    """When each word of the Saved `lines` first showed, as it was saved, to readers of `language`, theirs."""
    texts = {WordAt(line.id, place): word.text for line in lines for place, word in enumerate(line.words)}
    first: dict[WordAt, float] = {}
    for each in played.happened:
        if isinstance(each.event, BubblesChanged) and each.event.language == language:
            for bubble in each.event.bubbles:
                for at, text in zip(bubble.words_at, (*bubble.final, *bubble.partial), strict=True):
                    if texts.get(at) == text:
                        first.setdefault(at, each.at)
    return first


def _shown_line(line: Line, waits: Sequence[float]) -> ShownLine:
    assert line.voice is not None, "a Saved line has its Voice's number"
    after = round(statistics.median(waits), 3) if waits else None
    return ShownLine(line.voice, " ".join(line.texts), line.words[0].start, line.words[-1].end, after)


def _who_is_who(speakers: Sequence[str], right: Mapping[tuple[int, int], str]) -> tuple[SpeakerVoices, ...]:
    """Each of `speakers`, the Speaker of each said word, matched to the Voices `right` gives each said word's parts shown right
    under: a Voice is the Speaker's most of whose words it showed, the first said on a tie."""
    order = list(dict.fromkeys(speakers))
    shown = Counter((speakers[said_word], int(voice)) for (said_word, _), voice in right.items())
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
            sum(count for (whose, _), count in shown.items() if whose == speaker),
        )
        for speaker in order
    )
