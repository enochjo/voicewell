"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Each word is taken from the Grid run that heard it in the middle of its window (ADR 13), is
written only in the scripts of the Spoken languages (ADR 12), and is kept only from the Phone that hears its speaker
best (ADR 17)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import regex

from voicewell.hearing import Guesses, HeardBeat, HeardToTheEnd, Levels, MissingAudio, SpeakerTurn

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
# Two Phones' Diarizer speakers are one Temporary voice when, since the newer was first heard and up to the beat both
# Phones have been heard to, both talk for at least this share of the time either talks. An unmeasured starting value.
LINKED_SHARE = 0.5
# How long, in seconds, what was heard is remembered for picking. Longer than any word and than LONGEST_LINE_SECONDS.
REMEMBERED_SECONDS = 60.0


@dataclass(frozen=True)
class Word:
    """One word of a Saved line, with when it was said, from `start` to `end`, and when it became `final`, all on the
    session's clock, the audio's own, in seconds from the session's start (ADR 66)."""

    text: str
    start: float
    end: float
    final: float


@dataclass(frozen=True)
class SavedLine:
    """One stretch of one person's speech, cut from one Recording: its words in the order said, which never change
    once saved, and the Temporary voice credited with it, numbered from 1 in the order voices were first credited."""

    voice: int
    words: tuple[Word, ...]


class Transcript:
    """The Saved lines made so far from the beats Hearing hands it, in order, held to `spoken_languages`.

    The Spoken languages are each written as its ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn"
    or "kor_Hang". From the speech model's guesses over each stretch of a Grid run's window, the likeliest is taken
    whose every letter is in one of their scripts or is one every script shares, such as a digit or punctuation; a
    stretch with no such guess is heard as nothing (ADR 12). A word becomes final at the beat whose Grid run heard its
    start in the middle stretch of its window.

    Each Diarizer speaker of each Phone is linked to a Temporary voice when first heard saying a word: to the voice of
    another Phone's speaker who, since then and up to the beat both Phones have been heard to, talks for at least
    LINKED_SHARE of the time either talks, the likeliest such, so one person heard by several Phones is one voice,
    however far behind the other a Phone is heard; otherwise to a voice of its own. Two speakers of one
    Phone are never one voice. A word is said by a speaker whose turn it falls in. A speaker's rise on a Phone is how
    far the Phone's mean level over the words it said there alone stands above the Phone's Background noise level;
    until it has said one alone, its level is what it added over the words it said while others talked too, beyond
    their levels alone (ADR 17). A word is kept only
    from a Phone that hears its voice best: none whose speaker of that voice talks over it rises further, and none has
    already kept a word of that voice over it. Of the speakers a Phone hears best over the word, it is credited to the
    one whose turn started last, so a reply inside someone's turn is theirs (ADR 18). Words no Phone hears best, being
    Overheard, are dropped.

    A Saved line is one Phone's kept words, cut at a pause, at a change of Temporary voice, at Missing audio or before
    its longest line length. It is saved once a pause after it is certain, or at once when its voice changes,
    Missing audio cuts it or its Phone has been heard to the end. Only final words are saved.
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
        # Each Phone's speaker's Temporary voice, and each voice's number once a word is credited to it.
        self._voices: dict[tuple[int, int | None], int] = {}
        self._numbers: dict[int, int] = {}

    def take(self, heard: HeardBeat | HeardToTheEnd) -> None:
        """Adds what was heard at the next beat of the Hearing grid, or that a Phone was heard to the end."""
        match heard:
            case HeardBeat():
                self._take_beat(heard)
            case HeardToTheEnd(phone):
                self._save(self._phone(phone))

    def _take_beat(self, beat: HeardBeat) -> None:
        for levels in beat.levels:
            self._phone(levels.phone).add_levels(levels)
        for heard in beat.heard:
            self._phone(heard.phone).add_turns(heard.turns, beat.at)
        owned: dict[int, list[_HeardWord]] = {}
        for heard in beat.heard:
            phone = self._phones[heard.phone]
            owned[heard.phone] = [
                phone.hear(word)
                for word in self._words(heard.guesses, final=beat.at)
                if beat.middle_from <= word.start < beat.middle_to
            ]
        for number, words in owned.items():
            for word in words:
                for speaker in word.speakers:
                    self._link(number, speaker)
        for number, words in owned.items():
            phone = self._phones[number]
            heard_in_order: list[_HeardWord | MissingAudio] = [
                *words,
                *(gap for gap in beat.missing if gap.phone == number),
            ]
            for word_or_gap in sorted(heard_in_order, key=lambda word_or_gap: word_or_gap.start):
                match word_or_gap:
                    case MissingAudio():
                        self._save(phone)
                    case _HeardWord():
                        voice = self._credit(number, word_or_gap)
                        if voice is None:
                            continue
                        kept = word_or_gap.word
                        line = phone.line
                        if line and (
                            voice != phone.voice
                            or kept.start - line[-1].end >= PAUSE_SECONDS
                            or kept.end - line[0].start > LONGEST_LINE_SECONDS
                        ):
                            self._save(phone)
                        phone.voice = voice
                        self._numbers.setdefault(voice, len(self._numbers) + 1)
                        line.append(kept)
                        phone.kept.append(_KeptWord(kept.start, kept.end, voice))
            if phone.line and beat.middle_to - phone.line[-1].end >= PAUSE_SECONDS:
                self._save(phone)

    def so_far(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, in the order said."""
        return tuple(sorted(self._saved, key=lambda line: line.words[0].start))

    def _phone(self, number: int) -> "_Phone":
        return self._phones.setdefault(number, _Phone())

    def _words(self, window: Sequence[Guesses], final: float) -> list[Word]:
        """The words written from the guesses over `window`'s stretches, in order, each becoming `final` then."""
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
                words.append(Word(text, start, end, final))
                text = ""
            elif picked not in ("", " "):
                if not text:
                    start = stretch.start
                if picked != picked_before:
                    text += picked
                end = stretch.end
            picked_before = picked
        if text:
            words.append(Word(text, start, end, final))
        return words

    def _link(self, number: int, speaker: int) -> None:
        """Links Phone `number`'s `speaker` to a Temporary voice, if it isn't linked yet."""
        if (number, speaker) in self._voices:
            return
        phone = self._phones[number]
        turns = phone.turns[speaker]
        since = turns[0].start
        taken = {voice for (other, _), voice in self._voices.items() if other == number}
        shares: dict[int, float] = {}
        for (other, other_speaker), voice in self._voices.items():
            if other != number and other_speaker is not None and voice not in taken:
                other_phone = self._phones[other]
                until = min(phone.heard_to, other_phone.heard_to)
                share = _shared_share(turns, other_phone.turns[other_speaker], since, until)
                shares[voice] = max(share, shares.get(voice, 0.0))
        likeliest = max(shares, key=lambda voice: shares[voice], default=None)
        if likeliest is not None and shares[likeliest] >= LINKED_SHARE:
            self._voices[(number, speaker)] = likeliest
        else:
            self._voices[(number, speaker)] = self._new_voice()

    def _credit(self, number: int, heard: "_HeardWord") -> int | None:
        """The Temporary voice Phone `number`'s `heard` word is credited to, or None when it is Overheard."""
        if not heard.speakers:
            return self._voices.setdefault((number, None), self._new_voice())
        word = heard.word
        best = [speaker for speaker in heard.speakers if self._hears_best(number, speaker, word)]
        if not best:
            return None
        latest = max(best, key=lambda speaker: heard.speakers[speaker])
        return self._voices[(number, latest)]

    def _hears_best(self, number: int, speaker: int, word: Word) -> bool:
        """Whether no other Phone hears Phone `number`'s `speaker` better over `word`."""
        voice = self._voices[(number, speaker)]
        rise = self._phones[number].rise(speaker)
        for (other, other_speaker), other_voice in self._voices.items():
            if other == number or other_voice != voice or other_speaker is None:
                continue
            phone = self._phones[other]
            if any(_over(word, kept.start, kept.end) and kept.voice == voice for kept in phone.kept):
                return False
            if phone.turn_over(other_speaker, word) is not None and phone.rise(other_speaker) > rise:
                return False
        return True

    def _new_voice(self) -> int:
        return len(set(self._voices.values())) + 1

    def _save(self, phone: "_Phone") -> None:
        if not phone.line:
            return
        self._saved.append(SavedLine(self._numbers[phone.voice], tuple(phone.line)))
        phone.line.clear()


@dataclass(frozen=True)
class _HeardWord:
    """A word one Phone heard, and the speakers talking over it there, each with when its turn started."""

    word: Word
    speakers: dict[int, float]

    @property
    def start(self) -> float:
        return self.word.start


class _Power(NamedTuple):
    """A Phone's power, not in decibels, over the stretch from `start` to `end` on the session's clock."""

    start: float
    end: float
    power: float


class _KeptWord(NamedTuple):
    """When a word kept from a Phone was said, and the Temporary voice it was credited to."""

    start: float
    end: float
    voice: int


@dataclass
class _Phone:
    """What the Transcript remembers of one Phone."""

    # Its levels' powers, each with the stretch it was measured over on the session's clock, and its Background noise
    # level, in decibels.
    powers: list[_Power] = field(default_factory=list)
    background: float = 0.0
    # The beat it has been heard up to, on the session's clock.
    heard_to: float = 0.0
    # Each speaker's turns, joined where one follows straight on from another.
    turns: dict[int, list[SpeakerTurn]] = field(default_factory=dict)
    # Each speaker's powers here, summed with how many words they were summed over: over words it said alone, and
    # what it added over words said while others talked too.
    alone: dict[int, tuple[float, int]] = field(default_factory=dict)
    together: dict[int, tuple[float, int]] = field(default_factory=dict)
    # The open line, its Temporary voice, and every word kept from this Phone, with its voice.
    line: list[Word] = field(default_factory=list)
    voice: int = 0
    kept: list[_KeptWord] = field(default_factory=list)

    def add_levels(self, levels: Levels) -> None:
        length = (levels.end - levels.start) / len(levels.decibels)
        self.powers.extend(
            _Power(levels.start + stretch * length, levels.start + (stretch + 1) * length, 10 ** (decibels / 10))
            for stretch, decibels in enumerate(levels.decibels)
        )
        self.powers = [heard for heard in self.powers if heard.end > levels.end - BACKGROUND_SECONDS]
        self.kept = [kept for kept in self.kept if kept.end > levels.end - REMEMBERED_SECONDS]
        quiet_first = sorted(heard.power for heard in self.powers)
        self.background = 10 * math.log10(quiet_first[int(BACKGROUND_SHARE * len(quiet_first))])

    def add_turns(self, turns: Sequence[SpeakerTurn], heard_to: float) -> None:
        """Adds `turns`, heard here at the beat `heard_to`."""
        self.heard_to = heard_to
        for turn in turns:
            joined = self.turns.setdefault(turn.speaker, [])
            if joined and joined[-1].end >= turn.start:
                joined[-1] = SpeakerTurn(turn.speaker, joined[-1].start, max(joined[-1].end, turn.end))
            else:
                joined.append(turn)
            joined[:] = [kept for kept in joined if kept.end > turn.end - REMEMBERED_SECONDS]

    def hear(self, word: Word) -> _HeardWord:
        """`word`, heard here, with its speakers and rise, counted towards their rises here."""
        speakers = {
            speaker: turn.start for speaker in self.turns if (turn := self.turn_over(speaker, word)) is not None
        }
        powers = [heard.power for heard in self.powers if _over(word, heard.start, heard.end)]
        power = sum(powers) / len(powers)
        for speaker in speakers:
            if len(speakers) == 1:
                _add(self.alone, speaker, power)
            else:
                # What the speaker adds over the others as heard alone, at least the Background noise level (ADR 17).
                others = sum(_mean(self.alone, other) for other in speakers if other != speaker and other in self.alone)
                _add(self.together, speaker, max(power - others, 10 ** (self.background / 10)))
        return _HeardWord(word, speakers)

    def rise(self, speaker: int) -> float:
        """How far `speaker`'s words rise above the Background noise level here, in decibels; -inf before any."""
        for powers in (self.alone, self.together):
            if speaker in powers:
                return 10 * math.log10(_mean(powers, speaker)) - self.background
        return -math.inf

    def turn_over(self, speaker: int, word: Word) -> SpeakerTurn | None:
        """`speaker`'s turn that `word` falls in, if any."""
        return next((turn for turn in self.turns.get(speaker, ()) if _over(word, turn.start, turn.end)), None)


def _over(word: Word, start: float, end: float) -> bool:
    """Whether `word` was said partly within the stretch from `start` to `end`."""
    return start < word.end and word.start < end


def _add(powers: dict[int, tuple[float, int]], speaker: int, power: float) -> None:
    summed, words = powers.get(speaker, (0.0, 0))
    powers[speaker] = (summed + power, words + 1)


def _mean(powers: dict[int, tuple[float, int]], speaker: int) -> float:
    summed, words = powers[speaker]
    return summed / words


def _shared_share(turns: Sequence[SpeakerTurn], others: Sequence[SpeakerTurn], since: float, until: float) -> float:
    """Of the time from `since` to `until` that either `turns` or `others` talk, the share both do."""

    def talking(turns: Sequence[SpeakerTurn]) -> float:
        return sum(max(0.0, min(turn.end, until) - max(turn.start, since)) for turn in turns)

    both = sum(
        max(0.0, min(turn.end, other.end, until) - max(turn.start, other.start, since))
        for turn in turns
        for other in others
    )
    either = talking(turns) + talking(others) - both
    return both / either if either else 0.0
