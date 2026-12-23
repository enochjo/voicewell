"""Scores one played Clip whole against its Reference, word by word."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.scoring.alignment import TimedWord, Unit, any_voice, person_by_voice
from voicewell.benchmark.scoring.first_showings import first_showings
from voicewell.benchmark.viewer_file import SpeakerVoices, WrongWord
from voicewell.played_table import PlayedTable


@dataclass(frozen=True)
class ClipScore:
    """One Clip scored whole: its words said and the wrong words tcpWER counts. Its said words shown wrong, in the order
    said: as tcpWER counts them, deletions or substitutions, unless counted right with words free to be any voice's,
    then shown as another person's; who is who, so counted; each Saved line's Latency, of its words shown right, by its
    place as saved; and its words shown that nobody said, with words free to be any voice's."""

    words_said: int
    wrong_words: int
    said_wrong: tuple[WrongWord, ...]
    firsts_by_line: tuple[tuple[float, ...], ...]
    who_is_who: tuple[SpeakerVoices, ...]
    words_inserted: int

    @property
    def deletions(self) -> float:
        """Of its words said, the share shown under no Voice at all, whichever they would go under, to four places."""
        deletions = sum(wrong.kind == "deletion" for wrong in self.said_wrong)
        return round(deletions / self.words_said, 4)

    @property
    def insertions(self) -> float:
        """Its words shown that nobody said, under whichever Voice, as a share of its words said, to four places."""
        return round(self.words_inserted / self.words_said, 4)


def score(played: PlayedTable, clip: Clip) -> ClipScore:
    """`clip` as `played`, read as heard, scored by one tcpWER alignment (tcpCER in a language scored in characters). A
    Reference with no words left is a bug."""
    language = clip.source_languages[0]
    # Each side's every word keeps its own timing, unlike CHiME-8's, spread evenly over a line up to 20 s long; so each is
    # cleaned up alone, and only clean-ups that join words differ.
    said_words = [(number, turn.speaker, word) for number, turn in enumerate(clip.reference) for word in turn.words]
    said = [TimedWord(speaker, word.text, word.start_s, word.end_s) for _, speaker, word in said_words]
    # A Saved line's id is its place as saved.
    in_order = sorted(enumerate(played.saved), key=lambda numbered: numbered[1].words[0].start)
    shown_words = [(line, place) for line, saved in in_order for place in range(len(saved.words))]
    shown = [
        TimedWord(f"voice {saved.voice}", word.text, word.start, word.end)
        for _, saved in in_order
        for word in saved.words
    ]
    shown_at = first_showings(played)
    aligned = person_by_voice(said, shown, language)
    right_whoever, inserted = any_voice(said, shown, language)

    def said_wrong(person: Unit, voice: Unit | None, whoever: str | None) -> WrongWord:
        """`person`, wrong as aligned to `voice`, and `whoever` the Voice that showed it right with words free to be any
        Voice's, or None."""
        turn, _, word = said_words[person.word]
        if whoever is not None:
            return WrongWord("speaker confusion", turn, person.text, word.start_s, word.end_s, person.text, whoever)
        if voice is None:
            return WrongWord("deletion", turn, person.text, word.start_s, word.end_s, "", None)
        under = shown[voice.word].whose
        return WrongWord("substitution", turn, person.text, word.start_s, word.end_s, voice.text, under)

    # Each said word's units, aligned in the order said.
    units: Counter[int] = Counter()
    # Each unit tcpWER counts wrong, by its word's place among the words said and its own in the word.
    wrong: dict[tuple[int, int], WrongWord] = {}
    firsts_by_line: list[list[float]] = [[] for _ in played.saved]
    for person, voice in aligned:
        if person is None:
            continue
        unit = person.word, units[person.word]
        units[person.word] += 1
        if voice is not None and person.text == voice.text:
            showed = shown_words[voice.word]
            firsts_by_line[showed[0]].append(shown_at[showed] - said[person.word].end)
        else:
            wrong[unit] = said_wrong(person, voice, right_whoever.get(unit))
    assert units, "a Reference always has words"
    return ClipScore(
        units.total(),
        len(wrong) + sum(person is None for person, _ in aligned),
        tuple(said for _, said in sorted(wrong.items())),
        tuple(tuple(firsts) for firsts in firsts_by_line),
        _who_is_who([speaker for _, speaker, _ in said_words], right_whoever),
        inserted,
    )


def _who_is_who(speakers: Sequence[str], right: Mapping[tuple[int, int], str]) -> tuple[SpeakerVoices, ...]:
    """Each of `speakers`, the speaker of each said word, matched to the voices `right` gives each said word's parts
    shown right under: a voice is the speaker's most of whose words it showed, the first said on a tie."""
    order = list(dict.fromkeys(speakers))
    shown = Counter((speakers[said_word], voice) for (said_word, _), voice in right.items())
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
