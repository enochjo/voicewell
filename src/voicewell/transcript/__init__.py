"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Each person is transcribed once, from the Phone chosen for them before the speech model hears it
(ADR 78); each word is taken from the Grid run that heard it in the middle of its window (ADR 13) and is written only
in the scripts of the Spoken languages (ADR 12)."""

import bisect
import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import regex

from voicewell.hearing import (
    BeatToHear,
    Guesses,
    HeardBeat,
    HeardToTheEnd,
    Levels,
    MissingAudio,
    SpeakerTurn,
    Voiceprint,
)

__all__ = ["SavedLine", "Transcript", "Word"]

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
# A Phone's Background noise level is this share of the way up its levels over the last BACKGROUND_SECONDS: untuned
# starting values (docs/research/picking-settings.md: the 10th percentile over 120 s).
BACKGROUND_SHARE = 0.1
BACKGROUND_SECONDS = 120.0
# A turn is credited to a Temporary voice whose voiceprint is at least this like the turn's. A starting value, to be
# tuned: the likeness at which 1 in 500 comparisons of a stretch with someone else's 5 s voice sample passes
# (docs/research/voiceprint-models-on-test-clips.md); here a turn is compared with a voice's pooled turns.
SAME_VOICE_LIKENESS = 0.38
# How long, in seconds, turns and the Phones chosen at each beat are remembered. Longer than any word, than a beat's
# window and than LONGEST_LINE_SECONDS.
REMEMBERED_SECONDS = 60.0


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, with when it was said, from `start` to `end`, and when it became `final`, all on the
    session's clock, the audio's own, in seconds from the session's start (ADR 66); and the Phone it was taken from,
    numbered from 1 in the order Phones tapped to record."""

    text: str
    start: float
    end: float
    final: float
    phone: int


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech: its words in the order said, which never change once saved, and the
    Temporary voice credited with it, numbered from 1 in the order voices were first credited."""

    voice: int
    words: tuple[Word, ...]


class Transcript:
    """The Saved lines made so far from the beats Hearing hands it, in order, held to `spoken_languages`; and, before
    each beat is heard, the choice of which Phones' Grid runs the speech model hears there.

    The Spoken languages are each written as its ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn"
    or "kor_Hang". From the speech model's guesses over each stretch of a Grid run's window, the likeliest is taken
    whose every letter is in one of their scripts or is one every script shares, such as a digit or punctuation; a
    stretch with no such guess is heard as nothing (ADR 12). A word becomes final at the beat whose Grid run heard its
    start in the middle stretch of its window.

    Who is talking is decided by sound, whichever Phone hears them (ADR 77). A turn sounds like the Temporary voice
    whose voiceprint is likeliest its own, if at least SAME_VOICE_LIKENESS like it. Each of a Phone's Diarizer turns
    is credited to that voice when a word is first heard in it, or to a voice of its own if it sounds like none, and
    its voiceprint is pooled into the voice's.

    Each person is transcribed once (ADR 78). Before a beat is heard, each voice whose turns heard so far have it
    talking in the beat's middle stretch, or less than a pause before it, is chosen the Phone, of those about to be
    heard there, where such a turn of its rises furthest above the Phone's Background noise level: its mean level
    while that voice talks there alone, or while it talks at all if never alone. Turns talking then that sound like
    no voice, but at least SAME_VOICE_LIKENESS like each other, are one new person's, chosen the Phone where their
    turn rises furthest. So is the Phone, of the rest, whose level over the middle stretch rises furthest above its
    Background noise level, for anyone starting to talk. At each beat a voice's words are kept from one Phone only:
    the one chosen for it or, for a voice not chosen for, the first transcribed Phone that heard it, those chosen for
    new people or anyone starting to talk first. A word is credited to the voice of a turn it falls in on its Phone,
    of those whose words are kept there the one whose turn started last, so a reply inside someone's turn is theirs.
    A word in no turn is credited as if it fell in the turn on its Phone nearest it, since the Diarizer's turns start
    and end a little off the words; on a Phone with no turn heard yet, it is kept for no one, as only a turn's
    voiceprint says who is talking (ADR 77).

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
        self._saved: list[SavedLine] = []
        self._phones: dict[int, _Phone] = {}
        # Each Temporary voice's voiceprint, its turns' pooled, and each voice's number once a word is credited to it.
        self._voiceprints: dict[int, Voiceprint] = {}
        self._numbers: dict[int, int] = {}
        self._voices_made = 0
        # Each open line, by its Temporary voice.
        self._lines: dict[int, _Line] = {}
        # What was chosen at each beat, by when the beat falls.
        self._chosen: dict[float, _Chosen] = {}

    def choose(self, beat: BeatToHear) -> frozenset[int]:
        """Keeps the Transcribing promise: the Phone chosen for each voice talking, and the one for anyone starting to
        talk."""
        for levels in beat.levels:
            self._phone(levels.phone).add_levels(levels)
        chosen = self._chosen.setdefault(beat.at, _Chosen())
        # Each voice talking, with how far it rises on the Phone about to be heard that it rises furthest on; and each
        # turn talking that sounds like no voice, with how far it rises and its Phone.
        loudest_for: dict[int, tuple[float, int]] = {}
        unknown: list[tuple[float, int, Voiceprint]] = []
        for levels in beat.levels:
            phone = self._phones[levels.phone]
            for turn in phone.turns_between(beat.middle_from - PAUSE_SECONDS, beat.middle_to):
                voice = turn.voice if turn.voice is not None else self._sounds_like(turn.voiceprint)
                rise = phone.rise(turn)
                if voice is None:
                    unknown.append((rise, levels.phone, turn.voiceprint))
                elif rise > loudest_for.get(voice, (-math.inf, 0))[0]:
                    loudest_for[voice] = (rise, levels.phone)
        transcribed: set[int] = set()
        for voice, (_, number) in sorted(loudest_for.items()):
            if voice not in chosen.kept_from:
                chosen.kept_from[voice] = number
                transcribed.add(number)
        # Turns sounding like no voice but like each other are one new person's, heard loudest on the first of them.
        loudest_first: list[Voiceprint] = []
        for _, number, voiceprint in sorted(unknown, key=lambda turn: (-turn[0], turn[1])):
            if all(voiceprint.likeness(louder) < SAME_VOICE_LIKENESS for louder in loudest_first):
                loudest_first.append(voiceprint)
                chosen.for_anyone.append(number)
                transcribed.add(number)
        if rest := [levels.phone for levels in beat.levels if levels.phone not in transcribed]:
            loudest = max(rest, key=lambda number: self._phones[number].rise_over(beat.middle_from, beat.middle_to))
            chosen.for_anyone.append(loudest)
            transcribed.add(loudest)
        return frozenset(transcribed)

    def take(self, heard: HeardBeat | HeardToTheEnd) -> None:
        """Keeps the Transcribing promise: adds what was heard at a beat already chosen for, or that a Phone was heard to
        the end."""
        match heard:
            case HeardBeat():
                self._take_beat(heard)
            case HeardToTheEnd(phone):
                self._save_where(lambda line: line.phone == phone)

    def _take_beat(self, beat: HeardBeat) -> None:
        for heard in beat.heard:
            self._phone(heard.phone).add_turns(heard.turns)
        chosen = self._chosen[beat.at]
        kept: list[_Kept] = []
        first = [*chosen.for_anyone, *(heard.phone for heard in beat.heard)]
        for heard in sorted(beat.heard, key=lambda heard: first.index(heard.phone)):
            phone = self._phones[heard.phone]
            for word in self._words(heard.guesses, final=beat.at, phone=heard.phone):
                if beat.middle_from <= word.start < beat.middle_to and (voice := self._credit(phone, word, chosen)):
                    kept.append(_Kept(word, voice))
        heard_in_order: list[_Kept | MissingAudio] = [*kept, *beat.missing]
        for kept_or_gap in sorted(heard_in_order, key=lambda kept_or_gap: kept_or_gap.start):
            match kept_or_gap:
                case MissingAudio(phone=number):
                    self._save_where(lambda line: line.phone == number)
                case _Kept(word, voice):
                    self._save_where(lambda line: line.phone == word.phone and line.voice != voice)
                    self._save_where(lambda line: line.voice == voice and line.cut_before(word))
                    self._numbers.setdefault(voice, len(self._numbers) + 1)
                    self._lines.setdefault(voice, _Line(voice)).words.append(word)
        heard_here = {heard.phone for heard in beat.heard}
        self._save_where(lambda line: line.phone in heard_here and beat.middle_to - line.words[-1].end >= PAUSE_SECONDS)
        for at in [at for at in self._chosen if at < beat.at - REMEMBERED_SECONDS]:
            del self._chosen[at]

    def so_far(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, in the order said."""
        return tuple(sorted(self._saved, key=lambda line: line.words[0].start))

    def _phone(self, number: int) -> "_Phone":
        return self._phones.setdefault(number, _Phone())

    def _credit(self, phone: "_Phone", word: Word, chosen: "_Chosen") -> int | None:
        """The Temporary voice `word`, heard on `phone`, is credited to, or None when its words are kept from another
        Phone at this beat or no turn was heard on `phone`; crediting each turn it is credited by that isn't yet."""
        # Each voice talking over the word here, with when its turn started.
        started: dict[int, float] = {}
        for turn in phone.turns_between(word.start, word.end) or phone.turns_nearest(word.start, word.end):
            if turn.voice is None:
                turn.voice = self._voice_of(turn.voiceprint)
            started[turn.voice] = max(turn.start, started.get(turn.voice, turn.start))
        kept_here = []
        for voice in started:
            if voice not in chosen.kept_from:
                chosen.kept_from[voice] = word.phone
            if chosen.kept_from[voice] == word.phone:
                kept_here.append(voice)
        return max(kept_here, key=lambda voice: started[voice], default=None)

    def _words(self, window: Sequence[Guesses], final: float, phone: int) -> list[Word]:
        """The words Phone `phone` heard, written from the guesses over `window`'s stretches, in order, each becoming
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

    def _sounds_like(self, voiceprint: Voiceprint) -> int | None:
        """The Temporary voice whose voiceprint is likeliest `voiceprint`, if at least SAME_VOICE_LIKENESS like it."""
        likenesses = {voice: voiceprint.likeness(pooled) for voice, pooled in self._voiceprints.items()}
        likeliest = max(likenesses, key=lambda voice: likenesses[voice], default=None)
        return likeliest if likeliest is not None and likenesses[likeliest] >= SAME_VOICE_LIKENESS else None

    def _voice_of(self, voiceprint: Voiceprint) -> int:
        """The Temporary voice a turn sounding like `voiceprint` is credited to, its voiceprint pooled into the voice's."""
        voice = self._sounds_like(voiceprint)
        if voice is None:
            self._voices_made += 1
            voice = self._voices_made
            self._voiceprints[voice] = Voiceprint((0.0,) * len(voiceprint.values))
        self._voiceprints[voice] = self._voiceprints[voice].pooled_with(voiceprint)
        return voice

    def _save_where(self, cut: Callable[["_Line"], bool]) -> None:
        """Saves every open line `cut` holds true for."""
        for line in [line for line in self._lines.values() if cut(line)]:
            self._saved.append(SavedLine(self._numbers[line.voice], tuple(line.words)))
            del self._lines[line.voice]


@dataclass
class _Chosen:
    """What was chosen at one beat: the Phone each voice's words are kept from, and the Phones chosen for new people
    and then anyone starting to talk, in the order their words are kept first."""

    kept_from: dict[int, int] = field(default_factory=dict)
    for_anyone: list[int] = field(default_factory=list)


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
    def phone(self) -> int:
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
class _Powers:
    """Powers, not in decibels, summed with how many were summed."""

    summed: float = 0.0
    counted: int = 0

    def add(self, power: float) -> None:
        self.summed += power
        self.counted += 1


@dataclass
class _Turn:
    """One of a Phone's Diarizer turns, its pieces heard at each beat joined, on the session's clock: the voiceprint of
    its latest piece, its powers while its speaker talked alone and at all, and the Temporary voice it is credited to
    once a word is heard in it."""

    start: float
    end: float
    voiceprint: Voiceprint
    alone: _Powers = field(default_factory=_Powers)
    talking: _Powers = field(default_factory=_Powers)
    voice: int | None = None


class _Power(NamedTuple):
    """A Phone's power, not in decibels, over the stretch from `start` to `end` on the session's clock."""

    start: float
    end: float
    power: float


@dataclass
class _Phone:
    """What the Transcript remembers of one Phone."""

    # Its levels' powers, in the order measured, each with the stretch it was measured over on the session's clock,
    # and its Background noise level, in decibels.
    powers: list[_Power] = field(default_factory=list)
    background: float = 0.0
    # Each Diarizer speaker's turns, joined where one follows straight on from another. The speaker tells only where
    # one turn ends and the next starts.
    turns: dict[int, list[_Turn]] = field(default_factory=dict)

    def add_levels(self, levels: Levels) -> None:
        length = (levels.end - levels.start) / len(levels.decibels)
        self.powers.extend(
            _Power(levels.start + stretch * length, levels.start + (stretch + 1) * length, 10 ** (decibels / 10))
            for stretch, decibels in enumerate(levels.decibels)
        )
        self.powers = [heard for heard in self.powers if heard.end > levels.end - BACKGROUND_SECONDS]
        quiet_first = sorted(heard.power for heard in self.powers)
        self.background = 10 * math.log10(quiet_first[int(BACKGROUND_SHARE * len(quiet_first))])

    def add_turns(self, turns: Sequence[SpeakerTurn]) -> None:
        """Adds `turns`, heard here at a beat, with the powers measured over them."""
        for turn in turns:
            joined = self.turns.setdefault(turn.speaker, [])
            if joined and joined[-1].end >= turn.start:
                joined[-1].end = max(joined[-1].end, turn.end)
                joined[-1].voiceprint = turn.voiceprint
            else:
                joined.append(_Turn(turn.start, turn.end, turn.voiceprint))
            joined[:] = [kept for kept in joined if kept.end > turn.end - REMEMBERED_SECONDS]
            others = [other for speaker, kept in self.turns.items() if speaker != turn.speaker for other in kept]
            heard_in = joined[-1]
            for heard in self._powers_over(turn.start, turn.end):
                heard_in.talking.add(heard.power)
                if not any(other.start < heard.end and heard.start < other.end for other in others):
                    heard_in.alone.add(heard.power)

    def turns_between(self, start: float, end: float) -> list[_Turn]:
        """The turns partly within the stretch from `start` to `end`."""
        return [turn for joined in self.turns.values() for turn in joined if turn.start < end and start < turn.end]

    def turns_nearest(self, start: float, end: float) -> list[_Turn]:
        """The one turn nearest the stretch from `start` to `end`, or none when no turn was heard here."""
        everyone = [turn for joined in self.turns.values() for turn in joined]
        return sorted(everyone, key=lambda turn: max(turn.start - end, start - turn.end))[:1]

    def rise(self, turn: _Turn) -> float:
        """How far `turn` rises above the Background noise level here, in decibels: its mean level while its speaker
        talks alone, or while they talk at all if never alone; -inf where nothing was measured."""
        powers = turn.alone if turn.alone.counted else turn.talking
        if not powers.counted:
            return -math.inf
        return 10 * math.log10(powers.summed / powers.counted) - self.background

    def rise_over(self, start: float, end: float) -> float:
        """How far the mean level from `start` to `end` rises above the Background noise level here, in decibels;
        -inf where nothing was measured."""
        powers = [heard.power for heard in self._powers_over(start, end)]
        return 10 * math.log10(sum(powers) / len(powers)) - self.background if powers else -math.inf

    def _powers_over(self, start: float, end: float) -> list[_Power]:
        """The powers measured over stretches partly within `start` to `end`."""
        first = bisect.bisect_right(self.powers, start, key=lambda heard: heard.end)
        return list(itertools.takewhile(lambda heard: heard.start < end, self.powers[first:]))
