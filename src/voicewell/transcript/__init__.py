"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Each person is transcribed once, from the Phone chosen for them before the speech model hears it
(ADR 120); each word is taken from the Grid run that heard it in the middle of its window (ADR 121) and is written only
in the scripts of the Spoken languages (ADR 121)."""

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import regex

from voicewell.hearing import (
    Beat,
    BeatToHear,
    Guesses,
    HeardBeat,
    MissingAudio,
    SpeakerTurn,
    Voiceprint,
)
from voicewell.transcript.loudness import Loudness, TurnLoudness
from voicewell.transcript.voices import TemporaryVoices

__all__ = ["ChosenAtBeat", "SavedLine", "Transcript", "TranscriptChange", "Word"]

# The ISO 15924 codes that name a mix of scripts, such as Japanese's, each with the Unicode scripts it mixes.
UNICODE_SCRIPTS_OF_MIXES = {
    "Jpan": ("Hani", "Hira", "Kana"),
    "Kore": ("Hang", "Hani"),
    "Hans": ("Hani",),
    "Hant": ("Hani",),
    "Hrkt": ("Hira", "Kana"),
}

# A Saved line is cut where its speech pauses this long, in seconds. An untuned starting value
# (docs/research/picking-settings.md: a line closes 0.7 s into a pause).
PAUSE_SECONDS = 0.7
# The longest line length: a Saved line is cut before a word that would take it past this many seconds from its first
# word's start. An unmeasured starting value.
LONGEST_LINE_SECONDS = 20.0
# How long, in seconds, turns and the Phones chosen at each beat are remembered. Longer than any word, than a beat's
# window and than LONGEST_LINE_SECONDS.
REMEMBERED_SECONDS = 60.0


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, with when it was said, from `start` to `end`, and when it became `final`, all on the
    session's clock, the audio's own, in seconds from the session's start (ADR 142); and the name of the Phone it was
    taken from."""

    text: str
    start: float
    end: float
    final: float
    phone: str


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech: its words in the order said, which never change once saved, and the
    Temporary voice credited with it, numbered from 1 in the order voices were first credited."""

    voice: int
    words: tuple[Word, ...]


@dataclass(frozen=True)
class TranscriptChange:
    """What the Transcript changed at one beat, or when a Phone was heard to the end: the Saved lines saved then, in
    the order said, each saved once and never changed after."""

    saved: tuple[SavedLine, ...]


class Transcript:
    """The Saved lines made from the beats it is handed, each answered with what it changed, held to
    `spoken_languages`; and, before each beat is heard, the choice of which Phones' Grid runs the speech model hears
    there. It is asked and handed beats as Hearing's Transcribing promise says, by whoever hands them on from Hearing.

    The Spoken languages are each written as its ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn"
    or "kor_Hang". From the speech model's guesses over each stretch of a Grid run's window, the likeliest is taken
    whose every letter is in one of their scripts or is one every script shares, such as a digit or punctuation; a
    stretch with no such guess is heard as nothing (ADR 121). A word becomes final at the beat whose Grid run heard its
    start in the middle stretch of its window.

    Who is talking is decided by sound, whichever Phone hears them (ADR 121), as Temporary voices tell: what a turn's
    voiceprint sounds like, if anyone, and whether two turns' sound like one person's. Each of a Phone's Diarizer
    turns is credited to the voice it sounds like when a word is first heard in it, or to a voice of its own if it
    sounds like none, and its voiceprint is pooled into the voice's.

    Each person is transcribed once (ADR 120). Before a beat is heard, each voice whose turns heard so far have it
    talking in the beat's middle stretch, or less than a pause before it, is chosen the Phone, of those about to be
    heard there, where such a turn of its rises furthest above the Phone's Background noise level: its mean level
    while that voice talks there alone, or while it talks at all if never alone. Turns talking then that sound like
    no voice, but sound like each other, are one new person's, chosen the Phone where their turn rises furthest. So
    is the Phone, of the rest, whose level over the middle stretch rises furthest above its Background noise level,
    for anyone starting to talk. At each beat a voice's words are kept from one Phone only: the one chosen for it or, for a voice not chosen for, the first transcribed Phone that heard it, those chosen for
    new people or anyone starting to talk first. A word is credited to the voice of a turn it falls in on its Phone,
    of those whose words are kept there the one whose turn started last, so a reply inside someone's turn is theirs.
    A word in no turn is credited as if it fell in the turn on its Phone nearest it, since the Diarizer's turns start
    and end a little off the words; on a Phone with no turn heard yet, it is kept for no one, as only a turn's
    voiceprint says who is talking (ADR 121).

    A Saved line is one Temporary voice's kept words, in the order said, cut at a pause, before its longest line
    length, at Missing audio in the Phone its last word came from, or where another voice's word is kept from that
    Phone. It is saved once it is cut, once a pause after it is certain on that Phone, or once that Phone has been
    heard to the end. Only final words are saved.
    """

    def __init__(self, spoken_languages: frozenset[str]) -> None:
        # Unicode's Common and Inherited scripts hold what every script shares: the word break, digits, punctuation
        # and accents.
        scripts = ["Zyyy", "Zinh"]
        for language in spoken_languages:
            script = language.rpartition("_")[2]
            scripts.extend(UNICODE_SCRIPTS_OF_MIXES.get(script, (script,)))
        self._written_in_spoken_scripts = regex.compile(
            "[" + "".join(rf"\p{{sc={script}}}" for script in scripts) + "]*"
        )
        self._phones: dict[str, _Phone] = {}
        # Every Temporary voice a turn is credited to, and each voice's number once a word is kept for it.
        self._voices = TemporaryVoices()
        self._numbers: dict[int, int] = {}
        # Each open line, by its Temporary voice.
        self._lines: dict[int, _Line] = {}
        # What was chosen at each beat, by its place on the Hearing grid. A Phone heard late is chosen for at a beat
        # after the other Phones were, and adds to what was chosen there (ADR 120).
        self._chosen: dict[Beat, ChosenAtBeat] = {}

    def choose(self, to_hear: BeatToHear) -> "ChosenAtBeat":
        """As the Transcribing promise's choose: the Phone chosen for each voice talking, and the one for anyone
        starting to talk."""
        for levels in to_hear.levels:
            self._phone(levels.phone).loudness.add(levels)
        beat = to_hear.beat
        chosen = self._chosen.setdefault(beat, ChosenAtBeat())
        # Each voice talking, with how far it rises on the Phone about to be heard that it rises furthest on; and each
        # turn talking that sounds like no voice, with how far it rises and its Phone.
        loudest_for: dict[int, tuple[float, str]] = {}
        unknown: list[tuple[float, str, Voiceprint]] = []
        for levels in to_hear.levels:
            phone = self._phones[levels.phone]
            for turn in phone.turns_between(beat.middle_from - PAUSE_SECONDS, beat.middle_to):
                voice = turn.voice if turn.voice is not None else self._voices.sounds_like(turn.voiceprint)
                rise = phone.loudness.rise(turn.loudness)
                if voice is None:
                    unknown.append((rise, levels.phone, turn.voiceprint))
                elif rise > loudest_for.get(voice, (-math.inf, ""))[0]:
                    loudest_for[voice] = (rise, levels.phone)
        transcribed: set[str] = set()
        for voice, (_, name) in sorted(loudest_for.items()):
            if voice not in chosen.kept_from:
                chosen.kept_from[voice] = name
                transcribed.add(name)
        # Turns sounding like no voice but like each other are one new person's, heard loudest on the first of them; of
        # turns as loud, on the Phone about to be heard first.
        loudest_first = sorted(unknown, key=lambda turn: -turn[0])
        for name in TemporaryVoices.new_people([(name, voiceprint) for _, name, voiceprint in loudest_first]):
            chosen.for_anyone.append(name)
            transcribed.add(name)
        if rest := [levels.phone for levels in to_hear.levels if levels.phone not in transcribed]:
            phones = self._phones
            loudest = max(rest, key=lambda name: phones[name].loudness.rise_over(beat.middle_from, beat.middle_to))
            chosen.for_anyone.append(loudest)
            transcribed.add(loudest)
        chosen.transcribed |= transcribed
        return chosen

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        """As the Transcribing promise's heard_to_the_end, answering with what it changed: saves the lines whose last
        word came from `phone`."""
        return TranscriptChange(tuple(self._save_where(lambda line: line.phone == phone)))

    def take(self, chosen: "ChosenAtBeat", heard_beat: HeardBeat) -> TranscriptChange:
        """As the Transcribing promise's take, answering with what it changed at the beat."""
        saved: list[SavedLine] = []
        beat = heard_beat.beat
        for heard in heard_beat.heard:
            self._phone(heard.phone).add_turns(heard.turns)
        kept: list[_Kept] = []
        first = [*chosen.for_anyone, *(heard.phone for heard in heard_beat.heard)]
        for heard in sorted(heard_beat.heard, key=lambda heard: first.index(heard.phone)):
            phone = self._phones[heard.phone]
            for word in self._words(heard.guesses, final=beat.at, phone=heard.phone):
                if not beat.middle_from <= word.start < beat.middle_to:
                    continue
                # Each turn the word falls in, or nearest it, is credited once a word is heard in it (ADR 121).
                turns = phone.turns_between(word.start, word.end) or phone.turns_nearest(word.start, word.end)
                for turn in turns:
                    if turn.voice is None:
                        turn.voice = self._voices.credit(turn.voiceprint)
                if voice := self._kept_voice(word, turns, chosen):
                    kept.append(_Kept(word, voice))
        heard_in_order: list[_Kept | MissingAudio] = [*kept, *heard_beat.missing]
        for kept_or_gap in sorted(heard_in_order, key=lambda kept_or_gap: kept_or_gap.start):
            match kept_or_gap:
                case MissingAudio(phone=missing_from):
                    saved += self._save_where(lambda line: line.phone == missing_from)
                case _Kept(word, voice):
                    saved += self._save_where(lambda line: line.phone == word.phone and line.voice != voice)
                    saved += self._save_where(lambda line: line.voice == voice and line.cut_before(word))
                    self._numbers.setdefault(voice, len(self._numbers) + 1)
                    self._lines.setdefault(voice, _Line(voice)).words.append(word)
        heard_here = {heard.phone for heard in heard_beat.heard}
        saved += self._save_where(
            lambda line: line.phone in heard_here and beat.middle_to - line.words[-1].end >= PAUSE_SECONDS
        )
        for forgotten in [place for place in self._chosen if place.at < beat.at - REMEMBERED_SECONDS]:
            del self._chosen[forgotten]
        return TranscriptChange(tuple(sorted(saved, key=lambda line: line.words[0].start)))

    def _phone(self, name: str) -> "_Phone":
        return self._phones.setdefault(name, _Phone())

    @staticmethod
    def _kept_voice(word: Word, turns: Sequence["_Turn"], chosen: "ChosenAtBeat") -> int | None:
        """The Temporary voice `word` is credited to, of the voices of `turns`, the credited turns it falls in or is
        nearest on its Phone: of those whose words are kept from its Phone, the one whose turn started last; or None
        when there is none. Each of those voices not yet kept from any Phone at this beat is kept from this one, in
        `chosen`."""
        # Each voice talking over the word here, with when its turn started.
        started: dict[int, float] = {}
        for turn in turns:
            assert turn.voice is not None, "a turn a word falls in is credited"
            started[turn.voice] = max(turn.start, started.get(turn.voice, turn.start))
        kept_here = chosen.keep_from(word.phone, started)
        return max(kept_here, key=lambda voice: started[voice], default=None)

    def _words(self, window: Sequence[Guesses], final: float, phone: str) -> list[Word]:
        """The words the Phone named `phone` heard, written from the guesses over `window`'s stretches, in order, each becoming
        `final` then."""
        words: list[Word] = []
        text, start, end, picked_before = "", 0.0, 0.0, ""
        for stretch in window:
            picked = next(
                (
                    guess.spelling
                    for guess in stretch.likeliest
                    if self._written_in_spoken_scripts.fullmatch(guess.spelling)
                ),
                "",
            )
            if picked == " " and text:
                words.append(Word(text, start, end, final, phone))
                text = ""
            elif picked not in ("", " "):
                if not text:
                    start = stretch.start
                if picked != picked_before:
                    text += picked
                end = stretch.end
            picked_before = picked
        if text:
            words.append(Word(text, start, end, final, phone))
        return words

    def _save_where(self, cut: Callable[["_Line"], bool]) -> list[SavedLine]:
        """Saves every open line `cut` holds true for, and gives them."""
        saved = []
        for line in [line for line in self._lines.values() if cut(line)]:
            saved.append(SavedLine(self._numbers[line.voice], tuple(line.words)))
            del self._lines[line.voice]
        return saved


@dataclass
class ChosenAtBeat:
    """Keeps the BeatChoice promise: what was chosen at one beat, however many times it was chosen at, which only the
    Transcript reads."""

    # The Phone each voice's words are kept from, and the Phones chosen for new people and then anyone starting to
    # talk, in the order their words are kept first.
    kept_from: dict[int, str] = field(default_factory=dict)
    for_anyone: list[str] = field(default_factory=list)
    # Every Phone transcribed at the beat, those about to be heard included.
    transcribed: frozenset[str] = frozenset()

    def keep_from(self, phone: str, voices: Iterable[int]) -> list[int]:
        """Keeps the words of each of `voices` not yet kept from any Phone at this beat from `phone`, the first
        transcribed Phone that heard it (ADR 120); and gives those of `voices` whose words are kept from `phone`."""
        kept_here = []
        for voice in voices:
            self.kept_from.setdefault(voice, phone)
            if self.kept_from[voice] == phone:
                kept_here.append(voice)
        return kept_here


class _Kept(NamedTuple):
    """A word kept, and the Temporary voice it is credited to."""

    word: Word
    voice: int

    @property
    def start(self) -> float:
        return self.word.start


@dataclass
class _Line:
    """One Temporary voice's open line: its words so far, in the order said."""

    voice: int
    words: list[Word] = field(default_factory=list)

    @property
    def phone(self) -> str:
        """The Phone its last word was taken from."""
        return self.words[-1].phone

    def cut_before(self, word: Word) -> bool:
        """Whether the line ends before its voice's next kept word, `word`: after a pause, past the longest line length,
        or where a Phone heard late keeps a word said before the line's last."""
        last = self.words[-1]
        return (
            word.start - last.end >= PAUSE_SECONDS
            or word.end - self.words[0].start > LONGEST_LINE_SECONDS
            or word.start < last.start
        )


@dataclass
class _Turn:
    """One of a Phone's Diarizer turns, its pieces heard at each beat joined, on the session's clock: the voiceprint of
    its latest piece, how loud it was, and the Temporary voice it is credited to once a word is heard in it."""

    start: float
    end: float
    voiceprint: Voiceprint
    loudness: TurnLoudness = field(default_factory=TurnLoudness)
    voice: int | None = None


@dataclass
class _Phone:
    """What the Transcript remembers of one Phone."""

    loudness: Loudness = field(default_factory=Loudness)
    # Each Diarizer speaker's turns, joined where one follows straight on from another. The speaker tells only where
    # one turn ends and the next starts.
    turns: dict[int, list[_Turn]] = field(default_factory=dict)

    def add_turns(self, turns: Sequence[SpeakerTurn]) -> None:
        """Adds `turns`, heard here at a beat, with how loud they were."""
        for turn in turns:
            joined = self.turns.setdefault(turn.speaker, [])
            if joined and joined[-1].end >= turn.start:
                joined[-1].end = max(joined[-1].end, turn.end)
                joined[-1].voiceprint = turn.voiceprint
            else:
                joined.append(_Turn(turn.start, turn.end, turn.voiceprint))
            joined[:] = [kept for kept in joined if kept.end > turn.end - REMEMBERED_SECONDS]
            others = [
                (other.start, other.end)
                for speaker, kept in self.turns.items()
                if speaker != turn.speaker
                for other in kept
            ]
            self.loudness.hear_turn(joined[-1].loudness, turn.start, turn.end, others)

    def turns_between(self, start: float, end: float) -> list[_Turn]:
        """The turns partly within the stretch from `start` to `end`."""
        return [turn for joined in self.turns.values() for turn in joined if turn.start < end and start < turn.end]

    def turns_nearest(self, start: float, end: float) -> list[_Turn]:
        """The one turn nearest the stretch from `start` to `end`, or none when no turn was heard here."""
        everyone = [turn for joined in self.turns.values() for turn in joined]
        return sorted(everyone, key=lambda turn: max(turn.start - end, start - turn.end))[:1]
