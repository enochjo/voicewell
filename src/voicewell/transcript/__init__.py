"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Each person is transcribed once, from the Phone chosen for them before the speech model hears it
(ADR 120); each word is taken from the Grid run that heard it in the middle of its window (ADR 121) and is written only
in the scripts of the Spoken languages (ADR 121)."""

import dataclasses
import itertools
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import regex

from voicewell.hearing import (
    Beat,
    BeatToHear,
    Guesses,
    Heard,
    HeardBeat,
    MissingAudio,
    SpeakerTurn,
    Voiceprint,
)
from voicewell.intestines import Recorder, Saying
from voicewell.transcript.loudness import Loudness, TurnLoudness
from voicewell.transcript.voices import (
    JOINING_LINE,
    RECOGNISING_LINE,
    ROOM_REMOVED_LINE,
    SAME_VOICE_LINE,
    RememberedVoice,
    TemporaryVoices,
)
from voicewell.transcript.word_statistics import BEAM, KEPT_GUESSES, WEIGHT, WORD_BONUS, WordStatistics

__all__ = [
    "TODAYS_DIALS",
    "ChosenAtBeat",
    "Correction",
    "Dials",
    "LiveLineHeard",
    "RememberedVoice",
    "SavedLine",
    "Transcript",
    "TranscriptChange",
]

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
# How much further, in decibels above its Background noise level, another Phone must hear a voice than its current
# Phone does for the voice to move to it: "clearly" further. Tuned on the Tuning clip set against wrong Phone choices and
# the headline, from a starting value of 6 (ADR 120, #429).
CLEARLY_FURTHER_DECIBELS = 8.0
# How near, in decibels above their Background noise levels, a voice's chosen Phone and the next Phone that hears it
# furthest must hear it for both to be transcribed and the more confident words kept: a close call. Tuned on the Tuning
# clip set against cost and the headline: the starting value, kept (ADR 120, #429).
CLOSE_CALL_DECIBELS = 3.0
# A turn that sounds like no voice is credited to its louder twin's voice, a turn another Phone hears louder over
# the same stretch, if each covers at least this share of the other: the Louder twin's overlap line. Half was the middle
# of 0.3, 0.5 and 0.7 tried on the Quick look's clips, 0.3 breaking a Big table clip and 0.7 losing Short replies' gain
# (#521), and was checked on more clips before it was kept (#535).
LOUDER_TWIN_COVER = 0.5
# How far back, in seconds, the Correction pass re-decides who said each Saved line: lines whose first word was said
# longer ago change only by joining (#524).
CORRECTION_SECONDS = 120.0


@dataclass(frozen=True)
class Dials:
    """The seven guessed values the Transcript is made by (spec #423), each today's unless given: a session runs on
    today's, TODAYS_DIALS, and only a played table may be given others, to try them. `word_weight`, `word_bonus`,
    `kept_guesses` and `beam` are word statistics' dials (ADR 122): how much the word list weighs against the speech
    model, the bonus each word earns, how many of the speech model's guesses at each stretch are kept, at most as many
    as Guesses hold, and how many candidate texts the search keeps, each of those two a whole number of at least 1.
    `clearly_further` and `close_call` are the margins, in decibels, of CLEARLY_FURTHER_DECIBELS and
    CLOSE_CALL_DECIBELS (ADR 120), and `joining_line` the Joining line, a likeness from -1 to 1 (ADR 121)."""

    word_weight: float = WEIGHT
    word_bonus: float = WORD_BONUS
    kept_guesses: int = KEPT_GUESSES
    beam: int = BEAM
    clearly_further: float = CLEARLY_FURTHER_DECIBELS
    close_call: float = CLOSE_CALL_DECIBELS
    joining_line: float = JOINING_LINE


# Today's values of every dial, the ones every session runs on.
TODAYS_DIALS = Dials()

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
    Temporary voice credited with it, numbered from 1 in the order voices were first credited; and the Live line it
    replaces, `live_line`, whose final words are its words."""

    voice: int
    words: tuple[Word, ...]
    live_line: int


@dataclass(frozen=True)
class LiveLineHeard:
    """One Live line as it is now: its `id`, numbered from 0 in the order Live lines open; its `final` words so far,
    which its Saved line will have; the words heard after them that may still change, `provisional`; when it was
    said, `said_at`, on the session's clock: its first word's start, or, before its first word, when its person was
    first heard talking; and when its last word heard, final or not, ended, `ends_at`, on the session's clock, or its
    `said_at` before its first word. With no words, it is someone heard talking whose words aren't heard yet. It
    belongs to one Temporary voice, `voice`, its number, or None while that voice has no number or the line sounds
    like no voice yet: an early guess, never shown, as a Phone's Live line shows no voice, but by which Bubbles follow
    one person's speech (ADR 121)."""

    id: int
    final: tuple[Word, ...]
    provisional: tuple[str, ...]
    said_at: float
    voice: int | None
    ends_at: float


@dataclass(frozen=True)
class VoiceChange:
    """Every Saved line saved before, credited to the Temporary voice numbered `was`, is credited to the one numbered
    `voice` from now on, as the two were joined; its words and edges are unchanged."""

    was: int
    voice: int


@dataclass(frozen=True)
class Correction:
    """A Saved line saved before, re-credited by the Correction pass at `at` on the session's clock: `line`, as it is
    now, its words unchanged, credited to another Temporary voice; or a piece of one the pass split at a speaker change,
    the first keeping the line's Live line, so its id, and each other with a Live line of its own, so a new id."""

    line: SavedLine
    at: float


@dataclass(frozen=True)
class VoiceName:
    """The Temporary voice numbered `voice` has the Voice name `name` from now on."""

    voice: int
    name: str


@dataclass(frozen=True)
class TranscriptChange:
    """What the Transcript changed at one beat, when a Phone was heard to the end, or when a voice was named: the
    Saved lines saved then, in the order said, each saved once and never changed after but for its voice, each
    replacing its Live line; each Live line that opened or changed then, as it is now, in the order of its ids; each
    Live line that ended then with no word final, so no Saved line replaces it, by its id; the voice of each Saved line
    saved before then that changed then, in the order it changed; the Voice name of each voice whose name changed
    then, those changed by a voice change after it; and, if they changed then, the session's Group's Remembered voices,
    the whole set, as they are to be kept now, else None; and each Saved line saved before that the Correction pass
    re-credited or split then, in its new voice."""

    saved: tuple[SavedLine, ...]
    live: tuple[LiveLineHeard, ...]
    ended: tuple[int, ...]
    voices_changed: tuple[VoiceChange, ...]
    names: tuple[VoiceName, ...]
    remembered: tuple[RememberedVoice, ...] | None
    corrected: tuple[Correction, ...] = ()


class Transcript:
    """The Saved lines made from the beats it is handed, each answered with what it changed, held to
    `spoken_languages` and made by `dials`; and, before each beat is heard, the choice of which Phones' Grid runs the speech model hears
    there. It is asked and handed beats as Hearing's Transcribing promise says, by whoever hands them on from Hearing.

    The Spoken languages are each written as its ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn"
    or "kor_Hang". Of the speech model's guesses over each stretch of a Grid run's window, only those are kept whose
    every letter is in one of their scripts or is one every script shares, such as a digit or punctuation; a stretch
    with no such guess is heard as nothing (ADR 121). The Grid run's words are decoded from the guesses kept with word
    statistics, so a guess that spells a likelier word wins over one the speech model was only a little surer of
    (ADR 122). A word becomes final at the beat whose Grid run heard its
    start in the middle stretch of its window.

    Who is talking is decided by sound, whichever Phone hears them (ADR 121), as Temporary voices tell: what a turn's
    voiceprint sounds like, if anyone, and whether two turns' sound like one person's. Each of a Phone's Diarizer
    turns is credited to the voice it sounds like when a word is first heard in it, and its voiceprint is pooled into
    the voice's, or else to a voice of its own. But first, at each beat, every turn not yet credited that sounds like
    no voice is credited to its Louder twin's voice, if it has one, without pooling its voiceprint, a far Phone's of a
    person sounding like the room: the voice of a credited turn on another Phone that rises further above that Phone's
    Background noise level, each covering at least LOUDER_TWIN_COVER of the other in time, of those the one covering
    most (#535). As the turn has no voice yet, this never joins two Voice names.

    Each person is transcribed once (ADR 120). Before a beat is heard, each voice whose turns heard so far have it
    talking in the beat's middle stretch, or less than a pause before it, is chosen the Phone, of those about to be
    heard there, where such a turn of its rises furthest above the Phone's Background noise level: its mean level
    while that voice talks there alone, or while it talks at all if never alone; but a voice keeps its current Phone,
    the one it was chosen last, while such a turn rises there and no other Phone's rises its `dials`' clearly further
    margin further. When the next Phone it rises furthest on rises within their close-call margin of the one chosen, a close
    call, that Phone is transcribed too, in the same Shared trip, and the voice's words at the beat are kept from
    whichever of the two the speech model is more confident on: the one whose words in the beat's middle stretch, of
    turns that are or sound like that voice's, score higher on average, each word by the likeliest guess at each
    stretch it was said over; of two as confident, the one chosen. Turns talking then that sound like
    no voice, but sound like each other, are one new person's, chosen the Phone where their turn rises furthest. So
    is the Phone, of the rest, whose level over the middle stretch rises furthest above its Background noise level,
    for anyone starting to talk. At each beat a voice's words are kept from one Phone only: the one chosen for it or, for a voice not chosen for, the first transcribed Phone that heard it, those chosen for
    new people or anyone starting to talk first. As one person may be two voices on two Phones, a word heard said at the
    same time on two transcribed Phones is kept once, in Saved and Live lines, under the voice pooled from more turns,
    as a person's duplicate voice on a far Phone is usually the newer; of two pooled from as many, from the Phone where its
    turn rises furthest above its Background noise level; of two as far, the one whose words are kept first. A word is credited to the voice of a turn it falls in on its Phone,
    of those whose words are kept there the one whose turn started last, so a reply inside someone's turn is theirs.
    A word in no turn is credited as if it fell in the turn on its Phone nearest it, since the Diarizer's turns start
    and end a little off the words; on a Phone with no turn heard yet, it is kept for no one, as only a turn's
    voiceprint says who is talking (ADR 121).

    A Saved line is one Temporary voice's kept words, in the order said, cut at a pause, before its longest line
    length, at Missing audio in the Phone its last word came from, or where another voice's word is kept from that
    Phone. It is saved once it is cut, once a pause after it is certain on that Phone, or once that Phone has been
    heard to the end. Only final words are saved.

    After each beat is taken, two voices whose pooled speech clearly sounds alike, as Temporary voices tell, are
    joined into one, the one pooled from fewer turns into the other (ADR 121). Each Saved line already saved in the
    joined voice changes to the other's, its words and edges unchanged; those saved at that beat are given in it. The
    joined voice's open line goes on as the other's, or is saved there in the other's if that has an open line too.

    A voice may be given a Voice name by its number, as Temporary voices name it: one name is one person, so the same
    name given to two voices joins them as joining by sound does, and two voices with names of their own are never
    joined by sound. After each beat, a voice with no name whose pooled speech sounds like one of the Group's
    Remembered voices takes its name, as Temporary voices recognise it. It answers each change with the Voice names
    that changed, by voice number, and with the session's Group's Remembered voices, as Temporary voices keep them,
    whenever they change (spec #470).

    After each beat is taken, the Correction pass re-decides who said each Saved line whose first word was said less
    than CORRECTION_SECONDS ago, as `_correct` says, answering with each line saved before that it re-credited, its
    words unchanged, or split at a speaker change the Diarizer marked (ADR 121).

    Each Saved line is first a Live line, shown without its voice (ADR 121): its voice's final words so far, then the
    words a transcribed Phone heard of that voice past its Grid run's own stretch, credited as final words are but
    without crediting a turn, which may still change. Words its open line would be cut before start the voice's next
    Live line, as do words of a turn that sounds like no voice yet. A voice heard talking past a transcribed Phone's
    own stretch with no Live line opens one with no words. Each beat a Phone is heard, every Live line of it shows
    what was heard there; one with no word final that is heard with no words and no talking there ends. Its Saved
    line replaces it once saved, with the words it showed as final.
    """

    def __init__(
        self,
        spoken_languages: frozenset[str],
        dials: Dials,
        remembered: tuple[RememberedVoice, ...],
        recorder: Recorder,
    ) -> None:
        # Unicode's Common and Inherited scripts hold what every script shares: the word break, digits, punctuation
        # and accents.
        scripts = ["Zyyy", "Zinh"]
        for language in spoken_languages:
            script = language.rpartition("_")[2]
            scripts.extend(UNICODE_SCRIPTS_OF_MIXES.get(script, (script,)))
        self._written_in_spoken_scripts = regex.compile(
            "[" + "".join(rf"\p{{sc={script}}}" for script in scripts) + "]*"
        )
        self._dials = dials
        # Told each key moment as it happens, for the Intestines.
        self._recorder = recorder
        self._word_statistics = WordStatistics(dials.word_weight, dials.word_bonus, dials.kept_guesses, dials.beam)
        self._phones: dict[str, _Phone] = {}
        # Every Temporary voice a turn is credited to, and each voice's number once a word is kept for it.
        self._voices = TemporaryVoices(dials.joining_line, remembered)
        self._numbers: dict[int, int] = {}
        # Each voice's Voice name as last given, by its number; and the Group's Remembered voices as last given.
        self._names_given: dict[int, str] = {}
        self._remembered_given = remembered
        # Each open line, by its Temporary voice.
        self._lines: dict[int, _Line] = {}
        # Each Live line with no word final yet, by the Temporary voice it is of, or by the turn it is of while that
        # sounds like no voice; how many Live lines have opened; and each Live line as last given, by its id.
        self._pending: dict[int | _Turn, _Pending] = {}
        self._live_opened = 0
        self._live_given: dict[int, LiveLineHeard] = {}
        # What was chosen at each beat, by its place on the Hearing grid. A Phone heard late is chosen for at a beat
        # after the other Phones were, and adds to what was chosen there (ADR 120).
        self._chosen: dict[Beat, ChosenAtBeat] = {}
        # The Phone each voice was last chosen, its current Phone.
        self._current: dict[int, str] = {}
        # Each Saved line the Correction pass may still re-credit, in the order saved.
        self._recent: list[_Recent] = []

    def choose(self, to_hear: BeatToHear) -> "ChosenAtBeat":
        """As the Transcribing promise's choose: the Phone chosen for each voice talking, and the one for anyone
        starting to talk."""
        for levels in to_hear.levels:
            self._phone(levels.phone).loudness.add(levels)
        beat = to_hear.beat
        chosen = self._chosen.setdefault(beat, ChosenAtBeat())
        # Each voice talking, with how far it rises on each Phone about to be heard that hears it, in the order they
        # are about to be heard; and each turn talking that sounds like no voice, with how far it rises and its Phone.
        rises_for: dict[int, dict[str, float]] = {}
        unknown: list[tuple[float, str, Voiceprint]] = []
        for levels in to_hear.levels:
            phone = self._phones[levels.phone]
            for turn in phone.turns_between(beat.middle_from - PAUSE_SECONDS, beat.middle_to):
                voice = turn.voice if turn.voice is not None else self._voices.sounds_like(turn.voiceprint)
                rise = phone.loudness.rise(turn.loudness)
                if voice is None:
                    unknown.append((rise, levels.phone, turn.voiceprint))
                else:
                    rises = rises_for.setdefault(voice, {})
                    rises[levels.phone] = max(rise, rises.get(levels.phone, -math.inf))
        transcribed: set[str] = set()
        for voice, rises in sorted(rises_for.items()):
            if voice not in chosen.kept_from:
                # The Phone it rises furthest on, of Phones as far the first about to be heard; but its current Phone
                # while that hears it and no other rises clearly further (ADR 120).
                name = max(rises, key=lambda name: rises[name])
                current = self._current.get(voice)
                if current in rises and rises[name] - rises[current] < self._dials.clearly_further:
                    name = current
                chosen.kept_from[voice] = name
                self._current[voice] = name
                transcribed.add(name)
                # On a close call the next Phone it rises furthest on is transcribed too.
                others = [other for other in rises if other != name]
                runner_up = max(others, key=lambda other: rises[other], default=None)
                if runner_up is not None and abs(rises[name] - rises[runner_up]) < self._dials.close_call:
                    chosen.close_calls[voice] = runner_up
                    transcribed.add(runner_up)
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
        word came from `phone`, and ends its Live lines with no word final."""
        if self._recorder.keeps and phone in self._phones:
            # Each speaker's last turn ends with the Recording.
            self._said_turns_found(phone, [joined[-1] for joined in self._phones[phone].turns.values() if joined])
        ended = [pending.id for pending in self._pending.values() if pending.phone == phone]
        self._pending = {one: pending for one, pending in self._pending.items() if pending.phone != phone}
        saved = self._save_where(lambda line: line.phone == phone, lambda _: "the Recording's end")
        self._remember(saved)
        return self._change(saved, ended)

    def take(self, chosen: "ChosenAtBeat", heard_beat: HeardBeat) -> TranscriptChange:
        """As the Transcribing promise's take, answering with what it changed at the beat."""
        saved: list[SavedLine] = []
        beat = heard_beat.beat
        # Whether the Recorder keeps moments: only then is any work done to say one.
        keeps = self._recorder.keeps
        for heard in heard_beat.heard:
            ended_turns = self._phone(heard.phone).add_turns(heard.turns)
            if keeps:
                self._said_turns_found(heard.phone, ended_turns)
        heard_words = {heard.phone: self._words(heard.guesses, beat, heard.phone) for heard in heard_beat.heard}
        self._settle_close_calls(chosen, beat, heard_words)
        # The Live lines with no word final that end at the beat.
        ended: list[int] = []
        # Each turn that sounds like no voice, on any Phone, with a Louder twin, is credited to its twin's voice before
        # the beat's words are, its voiceprint not pooled: a far Phone's would drag the voice towards the room (#521).
        twins = [
            (name, turn, twin)
            for name, phone in self._phones.items()
            for joined in phone.turns.values()
            for turn in joined
            if turn.voice is None
            and (twin := self._louder_twin(name, turn)) is not None
            and self._voices.sounds_like(turn.voiceprint) is None
        ]
        for name, turn, (twins_voice, cover) in twins:
            if keeps:
                self._said_credited(
                    name,
                    turn,
                    twins_voice,
                    f"its Louder twin's voice: it sounded like no voice, and a louder turn on another Phone covered "
                    f"{cover:.2f} of it, at or above the Louder twin cover {LOUDER_TWIN_COVER}",
                )
            self._credit(turn, twins_voice, ended)
        kept: list[_Kept] = []
        # The words each Phone heard at the beat that fed a Live line, by Phone and Live line, each whether final.
        fed: dict[tuple[str, int], list[tuple[str, bool]]] = {}
        # The words each Phone heard past its Grid run's own stretch, which may still change, up to any Missing audio
        # there, past which they are of a later line.
        past_its_stretch: list[Word] = []
        first = [*chosen.for_anyone, *(heard.phone for heard in heard_beat.heard)]
        in_order = sorted(heard_beat.heard, key=lambda heard: first.index(heard.phone))
        for heard in in_order:
            phone = self._phones[heard.phone]
            for word, _ in heard_words[heard.phone]:
                missing_before = any(
                    gap.phone == word.phone and beat.middle_to <= gap.start < word.start for gap in heard_beat.missing
                )
                if word.start >= beat.middle_to and not missing_before:
                    past_its_stretch.append(word)
                if not beat.middle_from <= word.start < beat.middle_to:
                    continue
                # Each turn the word falls in, or nearest it, is credited once a word is heard in it (ADR 121).
                turns = phone.turns_of(word)
                for turn in turns:
                    if turn.voice is None:
                        credited, likeness = self._voices.credit(turn.voiceprint, heard.phone)
                        if keeps:
                            new = likeness is None or likeness < SAME_VOICE_LINE
                            self._said_credited(heard.phone, turn, credited, _why_credited(likeness), new=new)
                        self._credit(turn, credited, ended)
                if voice := self._kept_voice(word, turns, chosen):
                    rise = max(phone.loudness.rise(turn.loudness) for turn in turns if turn.voice == voice)
                    kept.append(_Kept(word, voice, rise))
        copies = self._overheard_copies([(one.word, self._copy_preference(one.voice, one.rise)) for one in kept])
        kept = [one for one in kept if one.word not in copies]
        in_its_stretch = [gap for gap in heard_beat.missing if gap.start < beat.middle_to]
        heard_in_order: list[_Kept | MissingAudio] = [*kept, *in_its_stretch]
        for kept_or_gap in sorted(heard_in_order, key=lambda kept_or_gap: kept_or_gap.start):
            match kept_or_gap:
                case MissingAudio(phone=missing_from):
                    saved += self._save_where(lambda line: line.phone == missing_from, lambda _: "Missing audio")
                case _Kept(word, voice):
                    saved += self._save_where(
                        lambda line: line.phone == word.phone and line.voice != voice, lambda _: "a change of speaker"
                    )
                    saved += self._save_where(
                        lambda line: line.voice == voice and line.cut_before(word), lambda line: line.cut_reason(word)
                    )
                    self._numbers.setdefault(voice, max(self._numbers.values(), default=0) + 1)
                    if voice not in self._lines:
                        self._lines[voice] = _Line(voice, self._live_line_of(voice))
                    self._lines[voice].words.append(word)
                    if keeps:
                        fed.setdefault((word.phone, self._lines[voice].live), []).append((word.text, True))
        heard_here = {heard.phone for heard in heard_beat.heard}
        saved += self._save_where(
            lambda line: line.phone in heard_here and beat.middle_to - line.words[-1].end >= PAUSE_SECONDS,
            lambda _: f"a pause after its last word, at least the pause of {PAUSE_SECONDS} s",
        )
        for forgotten in [place for place in self._chosen if place.at < beat.at - REMEMBERED_SECONDS]:
            del self._chosen[forgotten]
        joins = self._voices.join()
        recognised = self._voices.recognise()
        if keeps:
            for voice, name, likeness in recognised:
                self._recorder.said(
                    Saying(
                        "Who said it",
                        None,
                        f'recognised as "{name}"',
                        f'{self._called(voice)} was recognised as the Remembered voice "{name}": '
                        f"{likeness:.2f} alike, at or above the Recognising line {RECOGNISING_LINE}.",
                    )
                )
        voices_changed = self._join(joins, saved, ended)
        self._remember(saved)
        corrected = self._correct(beat.at, saved)
        ended += self._hear_live_lines(beat, chosen, in_order, past_its_stretch, fed)
        if keeps:
            self._said_heard(beat, fed, saved)
        return self._change(saved, ended, voices_changed, corrected)

    def name(self, voice: int, name: str) -> TranscriptChange:
        """Gives the Temporary voice numbered `voice` the Voice name `name`, as Temporary voices name a voice, and
        answers with what it changed. A number no voice has now, such as one just joined into another, names nobody."""
        named = [one for one, number in self._numbers.items() if number == voice and one in self._voices]
        saved: list[SavedLine] = []
        ended: list[int] = []
        voices_changed = [] if not named else self._join(self._voices.name(named[0], name), saved, ended)
        self._remember(saved)
        return self._change(saved, ended, voices_changed)

    def _join(
        self, joins: list[tuple[int, int, float | None]], saved: list[SavedLine], ended: list[int]
    ) -> list[VoiceChange]:
        """Makes each of `joins`, Temporary voices' joins, the joined voice's turns, choices and open line going on as
        the other's, and gives the voice change of each Saved line saved before; `saved`, the Saved lines saved now,
        are given in the voice they are now, and `ended` gains each Live line of the joined voice with no word final
        that ends, as the other voice has a Live line of its own. Each join that changes a voice shown is said to the
        Recorder, with how alike the two were, or that they were joined by their Voice name."""
        changed: list[VoiceChange] = []
        for joined, into, likeness in joins:
            for phone in self._phones.values():
                for turns in phone.turns.values():
                    for turn in turns:
                        if turn.voice == joined:
                            turn.voice = into
            for recent in self._recent:
                if recent.heard_as == joined:
                    recent.heard_as = into
            for chosen_then in self._chosen.values():
                runner_up = chosen_then.close_calls.pop(joined, None)
                if joined in chosen_then.kept_from:
                    # A close call goes with the Phone it was a close call against, if that is the one kept.
                    if into not in chosen_then.kept_from and runner_up is not None:
                        chosen_then.close_calls[into] = runner_up
                    chosen_then.kept_from.setdefault(into, chosen_then.kept_from.pop(joined))
            if joined in self._current:
                self._current.setdefault(into, self._current.pop(joined))
            if (line := self._lines.pop(joined, None)) is not None:
                if into in self._lines:
                    saved.append(SavedLine(self._numbers[joined], tuple(line.words), line.live))
                    if self._recorder.keeps:
                        self._said_saved(line, "its voice joined another that was talking")
                else:
                    line.voice = into
                    self._lines[into] = line
            if (pending := self._pending.pop(joined, None)) is not None:
                if into in self._pending or into in self._lines:
                    ended.append(pending.id)
                else:
                    self._pending[into] = pending
            was = self._numbers.get(joined)
            if was is None:
                continue
            if into not in self._numbers:
                self._numbers[into] = was
                continue
            now = self._numbers[into]
            saved[:] = [dataclasses.replace(line, voice=now) if line.voice == was else line for line in saved]
            for recent in self._recent:
                if recent.line.voice == was:
                    recent.line = dataclasses.replace(recent.line, voice=now)
            changed = [VoiceChange(change.was, now) if change.voice == was else change for change in changed]
            changed.append(VoiceChange(was, now))
            if not self._recorder.keeps:
                continue
            why = (
                "both were given one Voice name"
                if likeness is None
                else f"{likeness:.2f} alike, at least the Joining line {self._dials.joining_line}"
            )
            self._recorder.said(
                Saying("Cleanup", None, "voices joined", f"Voice {was} was joined into Voice {now}: {why}.")
            )
        return changed

    def _remember(self, saved: Sequence[SavedLine]) -> None:
        """Keeps `saved`, the Saved lines saved now, for the Correction pass, each as heard by the voice numbered as
        it is."""
        alive = self._numbered_voices()
        self._recent += [_Recent(line, alive[line.voice]) for line in saved]

    def _numbered_voices(self) -> dict[int, int]:
        """Each voice not joined into another that has a number, by its number."""
        return {number: voice for voice, number in self._numbers.items() if voice in self._voices}

    def _correct(self, at: float, saved: list[SavedLine]) -> list[Correction]:
        """The Correction pass, at `at` on the session's clock: re-decides who said each Saved line whose first word
        was said less than CORRECTION_SECONDS ago, from the voice it was heard as, and gives each line saved before
        that it re-credits; `saved`, the lines saved now, are given in the voice decided. A line goes to its Louder
        twin's voice with hindsight, the voice of the louder twin of most of its words, if that voice is pooled from
        more turns; then to the voice Temporary voices credit that voice's recent lines to by Room-removed likeness. A
        line whose first word was said more than REMEMBERED_SECONDS ago, its turns forgotten, skips both turn-based
        steps, as a line and as a piece, and goes straight to that voice.
        Its words never change, and a line is never re-credited between two voices of different Voice names.

        A line is split at each speaker change the Diarizer marked inside it, if its pieces, each credited on its own,
        would not all go to one voice: a piece goes first to its Louder twin's voice with hindsight, as a line does,
        then to the voice its own turns are likeliest by Room-removed likeness, if at least ROOM_REMOVED_LINE, then as
        a line does. Each piece is a Saved line of its own from then on, the first keeping the line's id and the rest
        given new ones; its words are the line's, only the line's edges move at the change."""
        self._recent = [recent for recent in self._recent if recent.line.words[0].start >= at - CORRECTION_SECONDS]
        in_hindsight = self._voices.in_hindsight()
        alive = self._numbered_voices()
        names = self._voices.named()
        now = {line.live_line for line in saved}
        keeps = self._recorder.keeps

        def decided(recent: _Recent) -> tuple[int, str]:
            """The voice `recent` goes to, and why, in plain words, for the Intestines, said only if the Recorder keeps
            moments."""
            heard_as = recent.heard_as
            why = []
            # Past REMEMBERED_SECONDS its turns are forgotten, and the nearest turn left may be anyone's later one.
            remembered = recent.line.words[0].start >= at - REMEMBERED_SECONDS
            twin = self._louder_twin_in_hindsight(recent) if remembered else None
            if twin is not None and self._voices.turns(twin) > self._voices.turns(heard_as):
                if keeps:
                    why.append(
                        f"by Louder twin: most of its words' Louder twin was heard as a voice pooled from"
                        f" {self._voices.turns(twin)} turns, more than the {self._voices.turns(heard_as)} of its own"
                    )
                heard_as = twin
            elif (
                remembered
                and recent.piece
                and (alike := self._voices.sounds_like_with_rooms_removed(self._turns_of(recent))) is not None
            ):
                heard_as, likeness = alike
                if keeps:
                    why.append(
                        f"its own turns are {likeness:.2f} alike another voice with rooms removed, at least the"
                        f" Room-removed line {ROOM_REMOVED_LINE}"
                    )
            # A voice with no number yet has no line to show, so a line goes only to a numbered one: a voice made for a
            # turn whose words were all kept under another voice, as a far Phone's copy, hundreds of times a Quick look.
            numbered = (in_hindsight[heard_as], heard_as, in_hindsight[recent.heard_as], recent.heard_as)
            voice = next(voice for voice in numbered if voice in self._numbers)
            source = heard_as if voice == in_hindsight[heard_as] else recent.heard_as
            if keeps and voice != source and (pair := self._voices.room_removed_likeness(source, voice)) is not None:
                held = "at least" if pair >= ROOM_REMOVED_LINE else "through a voice alike both, though below"
                why.append(
                    f"its voice and Voice {self._numbers[voice]} are {pair:.2f} alike with rooms removed, {held}"
                    f" the Room-removed line {ROOM_REMOVED_LINE}"
                )
            was = alive[recent.line.voice]
            if was in names and voice in names and names[was] != names[voice]:
                return was, "never between two voices of different Voice names"
            return voice, "; then ".join(why) or "back to the voice it was heard as"

        split: set[int] = set()
        for recent in [recent for recent in self._recent if not recent.piece]:
            pieces = [
                _Recent(dataclasses.replace(recent.line, words=words), recent.heard_as, piece=True)
                for words in self._at_speaker_changes(recent.line.words)
            ]
            decisions = [decided(piece)[0] for piece in pieces]
            if len(set(decisions)) < 2:
                continue
            if keeps:
                into = ", ".join(
                    f'"{_words_of(piece.line)}" to Voice {self._numbers[voice]}'
                    for piece, voice in zip(pieces, decisions, strict=True)
                )
                self._recorder.said(
                    Saying(
                        "Cleanup",
                        recent.line.words[-1].phone,
                        "split",
                        f'Saved line {recent.line.live_line}, "{_words_of(recent.line)}", was split at a speaker change'
                        f" into {len(pieces)} lines: {into}.",
                    )
                )
            for piece in pieces[1:]:
                piece.line = dataclasses.replace(piece.line, live_line=self._open_live_line())
            at_place = next(place for place, kept in enumerate(self._recent) if kept is recent)
            self._recent[at_place : at_place + 1] = pieces
            split |= {id(piece) for piece in pieces}
            if recent.line.live_line in now:
                at_place = [line.live_line for line in saved].index(recent.line.live_line)
                saved[at_place : at_place + 1] = [piece.line for piece in pieces]
                now |= {piece.line.live_line for piece in pieces}
        corrections = []
        for recent in self._recent:
            voice, why = decided(recent)
            if voice == alive[recent.line.voice] and id(recent) not in split:
                continue
            was = recent.line.voice
            recent.line = dataclasses.replace(recent.line, voice=self._numbers[voice])
            if recent.line.live_line in now:
                saved[:] = [recent.line if line.live_line == recent.line.live_line else line for line in saved]
            else:
                corrections.append(Correction(recent.line, at))
                if keeps and id(recent) not in split:
                    self._recorder.said(
                        Saying(
                            "Cleanup",
                            recent.line.words[-1].phone,
                            "re-credited",
                            f'Saved line {recent.line.live_line}, "{_words_of(recent.line)}", was re-credited from Voice'
                            f" {was} to Voice {recent.line.voice}: {why}.",
                        )
                    )
        return corrections

    def _at_speaker_changes(self, words: Sequence[Word]) -> list[tuple[Word, ...]]:
        """`words`, a line's, in pieces cut between each two words the Diarizer marked a speaker change between: on the
        Phone of either, each falls in a turn, and no speaker's turn holds both."""
        pieces = [[words[0]]]
        for before, after in itertools.pairwise(words):
            marked = any(
                (one := self._phones[phone].speakers_between(before.start, before.end))
                and (other := self._phones[phone].speakers_between(after.start, after.end))
                and not one & other
                for phone in {before.phone, after.phone}
            )
            if marked:
                pieces.append([])
            pieces[-1].append(after)
        return [tuple(piece) for piece in pieces]

    def _turns_of(self, recent: "_Recent") -> list[tuple[Voiceprint, str]]:
        """The Voiceprint of each turn `recent`'s words fell in on their Phone credited to the voice it was heard as,
        once each, with that Phone."""
        turns = {
            id(turn): (turn.voiceprint, word.phone)
            for word in recent.line.words
            for turn in self._phones[word.phone].turns_of(word)
            if turn.voice == recent.heard_as
        }
        return list(turns.values())

    def _louder_twin_in_hindsight(self, recent: "_Recent") -> int | None:
        """The voice of the Louder twin of most of `recent`'s words, of the turns each fell in on its Phone credited to
        the voice it was heard as, if another; else None."""
        twins: dict[int | None, int] = {}
        for word in recent.line.words:
            turns = [turn for turn in self._phones[word.phone].turns_of(word) if turn.voice == recent.heard_as]
            voices = {self._louder_twins_voice(word.phone, turn) for turn in turns} - {None}
            twin = next(iter(voices)) if len(voices) == 1 else None
            twins[twin] = twins.get(twin, 0) + 1
        twin = max(twins, key=lambda voice: twins[voice])
        return twin if twin != recent.heard_as and twins[twin] * 2 > len(recent.line.words) else None

    def _credit(self, turn: "_Turn", voice: int, ended: list[int]) -> None:
        """Credits `turn` to `voice`. A Live line opened for the turn's words is its voice's now, unless its voice has
        one; then it ends, and `ended` gains it."""
        turn.voice = voice
        if (pending := self._pending.pop(turn, None)) is not None:
            if voice in self._pending:
                ended.append(pending.id)
            else:
                self._pending[voice] = pending

    def _louder_twins_voice(self, name: str, turn: "_Turn") -> int | None:
        """The voice of `turn`'s louder twin, `turn` being on the Phone named `name`: of the credited turns on other
        Phones rising further above their Background noise level than it does on its own, the one covering the most of
        it, and of it, if each covers at least LOUDER_TWIN_COVER of the other; else None."""
        twin = self._louder_twin(name, turn)
        return None if twin is None else twin[0]

    def _louder_twin(self, name: str, turn: "_Turn") -> tuple[int, float] | None:
        """The voice `_louder_twins_voice` gives, with how much its twin and `turn` cover each other; else None."""
        rise = self._phones[name].loudness.rise(turn.loudness)
        twins = [
            (_mutual_cover(turn, other), other.voice)
            for other_name, phone in self._phones.items()
            if other_name != name
            for other in phone.turns_between(turn.start, turn.end)
            if other.voice is not None and phone.loudness.rise(other.loudness) > rise
        ]
        cover, voice = max(twins, default=(0.0, None))
        return (voice, cover) if voice is not None and cover >= LOUDER_TWIN_COVER else None

    def _called(self, voice: int) -> str:
        """What Phones call `voice`: its number, once a word is kept for it; until then, its Temporary voice number."""
        return f"Voice {self._numbers[voice]}" if voice in self._numbers else f"Temporary voice {voice}"

    def _said_turns_found(self, phone: str, turns: Sequence["_Turn"]) -> None:
        for turn in turns:
            self._recorder.said(
                Saying(
                    "Who said it",
                    phone,
                    "turn found",
                    f"The Diarizer marked a turn from {turn.start:.1f} s to {turn.end:.1f} s.",
                )
            )

    def _said_credited(self, phone: str, turn: "_Turn", voice: int, why: str, *, new: bool = False) -> None:
        to = "a new voice" if new else self._called(voice)
        unshown = ", a voice no Phone shows yet," if not new and voice not in self._numbers else ""
        self._recorder.said(
            Saying(
                "Who said it",
                phone,
                f"credited to {to}",
                f"The turn from {turn.start:.1f} s to {turn.end:.1f} s was credited to {to}{unshown}: {why}.",
            )
        )

    def _settle_close_calls(
        self, chosen: "ChosenAtBeat", beat: Beat, heard_words: dict[str, list[tuple[Word, float]]]
    ) -> None:
        """Keeps each close call's voice's words at `beat` from whichever of its two Phones heard here the speech model
        is more confident on, by the words each heard, `heard_words`; of two as confident, the one chosen."""
        for voice, runner_up in list(chosen.close_calls.items()):
            first = chosen.kept_from[voice]
            if first not in heard_words and runner_up not in heard_words:
                continue
            del chosen.close_calls[voice]
            if first in heard_words and runner_up in heard_words:
                confident = {
                    phone: self._confidence(voice, phone, beat, heard_words[phone]) for phone in (first, runner_up)
                }
                if confident[runner_up] > confident[first]:
                    chosen.kept_from[voice] = runner_up

    def _confidence(self, voice: int, phone: str, beat: Beat, words: Sequence[tuple[Word, float]]) -> float:
        """How confident the speech model is of what the Phone named `phone` heard `voice` say in `beat`'s middle
        stretch, of `words`, each with how confident the speech model is of it: their mean, or -inf if it heard none."""
        heard_on = self._phones[phone]
        scores = []
        for word, score in words:
            if beat.middle_from <= word.start < beat.middle_to:
                turns = heard_on.turns_of(word)
                voices = {
                    turn.voice if turn.voice is not None else self._voices.sounds_like(turn.voiceprint)
                    for turn in turns
                }
                if voice in voices:
                    scores.append(score)
        return sum(scores) / len(scores) if scores else -math.inf

    def _live_line_of(self, voice: int) -> int:
        """The id of the Live line `voice`'s next open line is: the one opened for it with no word final yet, or a
        new one."""
        pending = self._pending.pop(voice, None)
        return pending.id if pending is not None else self._open_live_line()

    def _open_live_line(self) -> int:
        self._live_opened += 1
        return self._live_opened - 1

    def _hear_live_lines(
        self,
        beat: Beat,
        chosen: "ChosenAtBeat",
        heard: Sequence[Heard],
        past_its_stretch: Sequence[Word],
        fed: dict[tuple[str, int], list[tuple[str, bool]]],
    ) -> list[int]:
        """Shows on each Live line what was heard of it at `beat` past each transcribed Phone's own stretch, of the
        Phones `heard` in the order their words are kept, adding each word to `fed` by its Phone and Live line; and gives the ids of the Live lines with no word final that
        end, heard here with nothing."""

        # Who each turn is of: its voice, the voice it sounds like, or, sounding like none, the turn itself.
        def whose(turn: _Turn) -> int | _Turn:
            voice = turn.voice if turn.voice is not None else self._voices.sounds_like(turn.voiceprint)
            return voice if voice is not None else turn

        def kept_from(one: int | _Turn, phone: str) -> bool:
            # A voice's words are kept from the Phone chosen for it at the beat, if any (ADR 120).
            return not isinstance(one, int) or chosen.kept_from.get(one, phone) == phone

        # The words each one is heard saying, from the first Phone they are kept from, and when each one heard talking
        # on a transcribed Phone, with no words, is heard from, and where.
        words: dict[int | _Turn, list[Word]] = {}
        preferences: list[tuple[Word, tuple[int, float]]] = []
        talking: dict[int | _Turn, tuple[float, str]] = {}
        for word in past_its_stretch:
            heard_on = self._phones[word.phone]
            turns = heard_on.turns_of(word)
            started = {whose(turn): turn.start for turn in sorted(turns, key=lambda turn: turn.start)}
            kept_here = [one for one in started if kept_from(one, word.phone)]
            one = max(kept_here, key=lambda one: started[one], default=None)
            if one is not None and (one not in words or words[one][0].phone == word.phone):
                words.setdefault(one, []).append(word)
                rise = max(heard_on.loudness.rise(turn.loudness) for turn in turns if whose(turn) == one)
                preferences.append((word, self._copy_preference(one, rise)))
        copies = self._overheard_copies(preferences)
        words = {one: kept for one, said in words.items() if (kept := [word for word in said if word not in copies])}
        for heard_phone in heard:
            if heard_phone.phone in chosen.transcribed:
                for turn in self._phones[heard_phone.phone].turns_between(beat.middle_to, beat.at):
                    if kept_from(one := whose(turn), heard_phone.phone):
                        talking.setdefault(one, (max(turn.start, beat.middle_to), heard_phone.phone))
        heard_here = {heard_phone.phone for heard_phone in heard}
        for line in self._lines.values():
            if line.phone in heard_here:
                line.provisional = ()
        still_heard: set[int | _Turn] = set()
        for one in sorted({*words, *talking}, key=lambda one: words[one][0].start if one in words else talking[one][0]):
            heard_words = words.get(one, [])
            open_line = self._lines.get(one) if isinstance(one, int) else None
            if open_line is not None and not (heard_words and open_line.cut_before(heard_words[0])):
                open_line.provisional = tuple(heard_words)
                if self._recorder.keeps:
                    for word in heard_words:
                        fed.setdefault((word.phone, open_line.live), []).append((word.text, False))
                continue
            said_at, phone = (heard_words[0].start, heard_words[0].phone) if heard_words else talking[one]
            live = self._pending[one].id if one in self._pending else self._open_live_line()
            if self._recorder.keeps:
                for word in heard_words:
                    fed.setdefault((word.phone, live), []).append((word.text, False))
            self._pending[one] = _Pending(live, said_at, phone, tuple(heard_words))
            still_heard.add(one)
        return [
            self._pending.pop(one).id
            for one, pending in list(self._pending.items())
            if pending.phone in heard_here and one not in still_heard
        ]

    def _change(
        self,
        saved: list[SavedLine],
        ended: Sequence[int],
        voices_changed: Sequence[VoiceChange] = (),
        corrected: Sequence[Correction] = (),
    ) -> TranscriptChange:
        """What changed: `saved`, each replacing its Live line; every Live line that changed since last given; the
        Live lines that `ended`; `voices_changed`; every voice's Voice name that changed since last given; and the
        Group's Remembered voices, if they changed since last given."""
        for line in saved:
            self._live_given.pop(line.live_line, None)
        for live_line in ended:
            self._live_given.pop(live_line, None)
        now = [
            LiveLineHeard(
                line.live,
                tuple(line.words),
                tuple(word.text for word in line.provisional),
                line.words[0].start,
                self._numbers[line.voice],
                (line.provisional or line.words)[-1].end,
            )
            for line in self._lines.values()
        ] + [
            LiveLineHeard(
                pending.id,
                (),
                tuple(word.text for word in pending.provisional),
                pending.said_at,
                self._numbers.get(one) if isinstance(one, int) else None,
                pending.provisional[-1].end if pending.provisional else pending.said_at,
            )
            for one, pending in self._pending.items()
        ]
        changed = [live for live in now if self._live_given.get(live.id) != live]
        for live in changed:
            self._live_given[live.id] = live
        names = {self._numbers[voice]: name for voice, name in self._voices.named().items() if voice in self._numbers}
        renamed = [VoiceName(voice, name) for voice, name in names.items() if self._names_given.get(voice) != name]
        self._names_given = names
        remembered = self._voices.remembered()
        kept = None if remembered == self._remembered_given else remembered
        self._remembered_given = remembered
        return TranscriptChange(
            tuple(sorted(saved, key=lambda line: line.words[0].start)),
            tuple(sorted(changed, key=lambda live: live.id)),
            tuple(ended),
            tuple(voices_changed),
            tuple(renamed),
            kept,
            tuple(corrected),
        )

    def _phone(self, name: str) -> "_Phone":
        return self._phones.setdefault(name, _Phone())

    def _copy_preference(self, one: "int | _Turn", rise: float) -> tuple[int, float]:
        """How strongly a word heard of `one`, a voice or a turn that sounds like no voice yet, is kept over the same
        word heard at the same time on another Phone, the higher the more: first how many turns the voice is pooled
        from, none for a turn of no voice, then `rise`, how far its turn rises above its Phone's Background noise level
        (#498)."""
        # shortcut: when the two copies really are two people's, the one heard over more turns keeps the word however
        # much louder the other was; joining a person's two voices sooner would remove the need (#498).
        return (self._voices.turns(one) if isinstance(one, int) else 0, rise)

    @staticmethod
    def _overheard_copies(preferences: Sequence[tuple[Word, tuple[int, float]]]) -> set[Word]:
        """Of `preferences`, words each with how strongly it is kept over a copy: how many turns its voice is pooled
        from, then how far its turn rises above its Phone's Background noise level; the Overheard copies: each word
        another Phone heard said at the same time and kept more strongly there, of two as strong the one later in
        `preferences`, in the order words are kept (ADR 120)."""
        # shortcut: two people saying the same word at the same moment keep it once, rare enough to accept (#497).
        return {
            word
            for at, (word, preference) in enumerate(preferences)
            for other_at, (other, other_preference) in enumerate(preferences)
            if other.phone != word.phone
            and other.text == word.text
            and other.start < word.end
            and word.start < other.end
            and (other_preference, -other_at) > (preference, -at)
        }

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

    def _words(self, window: Sequence[Guesses], beat: Beat, phone: str) -> list[tuple[Word, float]]:
        """The words the Phone named `phone` heard, decoded with word statistics from the guesses over `window`'s
        stretches written in the Spoken languages' scripts, in order, each becoming final at `beat`; each with how
        confident the speech model is of it: the mean score of the likeliest such guess at each stretch it was said
        over. Says each word in the beat's own stretch that word statistics picked over the speech model's top guess."""
        words = []
        for text, start, end, top in self._word_statistics.words(window, self._in_spoken_scripts, self._recorder.keeps):
            if top is not None and text != top.text and beat.middle_from <= start < beat.middle_to:
                self._recorder.said(
                    Saying(
                        "Hearing",
                        phone,
                        f"word picked: {text}",
                        f'Word statistics picked "{text}" ({top.word_sureness:.0%} sure) over the speech model\'s top guess '
                        f'"{top.text}" ({top.sureness:.0%} sure), said at {start:.1f} s: the word list finds it likelier.',
                    )
                )
            final = beat.at
            scores = [
                next((guess.score for guess in stretch.likeliest if self._in_spoken_scripts(guess.spelling)), -math.inf)
                for stretch in window
                if start <= stretch.start and stretch.end <= end
            ]
            words.append((Word(text, start, end, final, phone), sum(scores) / len(scores)))
        return words

    def _in_spoken_scripts(self, spelling: str) -> bool:
        return self._written_in_spoken_scripts.fullmatch(spelling) is not None

    def _save_where(self, cut: Callable[["_Line"], bool], why: Callable[["_Line"], str]) -> list[SavedLine]:
        """Saves every open line `cut` holds true for, and gives them; `why` says why a line was cut, asked only if the
        Recorder keeps moments."""
        saved = []
        for line in [line for line in self._lines.values() if cut(line)]:
            saved.append(SavedLine(self._numbers[line.voice], tuple(line.words), line.live))
            del self._lines[line.voice]
            if self._recorder.keeps:
                self._said_saved(line, why(line))
        return saved

    def _said_heard(
        self, beat: Beat, fed: dict[tuple[str, int], list[tuple[str, bool]]], saved: Sequence[SavedLine]
    ) -> None:
        """Says, for each Phone and Live line in `fed`, the words it heard of the line at `beat`, labelled with the
        whole line as it is now, so a bar of a line's beats shows it growing."""
        lines = {line.live: [word.text for word in (*line.words, *line.provisional)] for line in self._lines.values()}
        lines |= {pending.id: [word.text for word in pending.provisional] for pending in self._pending.values()}
        lines |= {line.live_line: [word.text for word in line.words] for line in saved}
        for (phone, live), words in fed.items():
            finals = " ".join(text for text, final in words if final)
            rest = " ".join(text for text, final in words if not final)
            self._recorder.said(
                Saying(
                    "Hearing",
                    phone,
                    " ".join(lines.get(live) or [text for text, _ in words]),
                    f"The Grid run at the beat at {beat.at:.1f} s heard, for Live line {live}: "
                    + "; ".join(
                        part
                        for part in (finals and f'"{finals}", now final', rest and f'"{rest}", which may still change')
                        if part
                    )
                    + ".",
                    live,
                )
            )

    def _said_saved(self, line: "_Line", why: str) -> None:
        said = f'Live line {line.live}, "{_words_of(line)}", was saved: {why}.'
        self._recorder.said(Saying("Lines", line.phone, "saved line", said))


@dataclass
class ChosenAtBeat:
    """Keeps the BeatChoice promise: what was chosen at one beat, however many times it was chosen at, which only the
    Transcript reads."""

    # The Phone each voice's words are kept from, and the Phones chosen for new people and then anyone starting to
    # talk, in the order their words are kept first.
    kept_from: dict[int, str] = field(default_factory=dict)
    for_anyone: list[str] = field(default_factory=list)
    # Each voice on a close call, with the second Phone transcribed for it, until its words are kept from one of the
    # two.
    close_calls: dict[int, str] = field(default_factory=dict)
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
    """A word kept, the Temporary voice it is credited to, and how far that voice's turn rises above its Phone's
    Background noise level."""

    word: Word
    voice: int
    rise: float

    @property
    def start(self) -> float:
        return self.word.start


@dataclass
class _Line:
    """One Temporary voice's open line, which is its Live line `live`: its words so far, in the order said, all final;
    and the words heard after them that may still change."""

    voice: int
    live: int
    words: list[Word] = field(default_factory=list)
    provisional: tuple[Word, ...] = ()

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

    def cut_reason(self, word: Word) -> str:
        """Why the line ends before `word`, one it is `cut_before`, in plain words, for the Intestines."""
        if (pause := word.start - self.words[-1].end) >= PAUSE_SECONDS:
            return f"a pause of {pause:.1f} s before the next word, at least the pause of {PAUSE_SECONDS} s"
        if (length := word.end - self.words[0].start) > LONGEST_LINE_SECONDS:
            return f"the next word would make it {length:.1f} s long, past the longest line length {LONGEST_LINE_SECONDS} s"
        return "a Phone heard late kept a word said before its last"


@dataclass(frozen=True)
class _Pending:
    """A Live line `id` with no word final yet, said from `said_at`, heard on the Phone named `phone`: the words heard
    of it so far, which may still change, or none while its person is only heard talking."""

    id: int
    said_at: float
    phone: str
    provisional: tuple[Word, ...]


@dataclass
class _Recent:
    """A Saved line the Correction pass may still re-credit, as it is now, and the Temporary voice it was heard as: the
    voice its words were credited to, or the one that voice was joined into; and whether it is a `piece` of a line
    split at a speaker change, credited on its own."""

    line: SavedLine
    heard_as: int
    piece: bool = False


def _words_of(line: "SavedLine | _Line") -> str:
    """`line`'s words, as said."""
    return " ".join(word.text for word in line.words)


def _why_credited(likeness: float | None) -> str:
    """Why a turn was credited as it was by sound, `likeness` like the likeliest voice, None if there was none."""
    if likeness is None:
        return "there was no voice yet for it to sound like"
    if likeness < SAME_VOICE_LINE:
        return (
            f"it sounded like no voice, the likeliest {likeness:.2f} alike, below the Same-voice line {SAME_VOICE_LINE}"
        )
    return f"it sounded like it, {likeness:.2f} alike, at or above the Same-voice line {SAME_VOICE_LINE}"


def _mutual_cover(one: "_Turn", other: "_Turn") -> float:
    """The smaller of the shares of `one` and of `other` that the two overlap in time: 1 for the same stretch."""
    overlap = min(one.end, other.end) - max(one.start, other.start)
    return max(0.0, overlap) / max(one.end - one.start, other.end - other.start)


# Compared as itself, so a turn may name the Live line opened for its words.
@dataclass(eq=False)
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

    def add_turns(self, turns: Sequence[SpeakerTurn]) -> list[_Turn]:
        """Adds `turns`, heard here at a beat, with how loud they were, and gives each turn whose end is now known: one
        its speaker's next turn starts after, so nothing follows on from it."""
        ended = []
        for turn in turns:
            joined = self.turns.setdefault(turn.speaker, [])
            if joined and joined[-1].end >= turn.start:
                joined[-1].end = max(joined[-1].end, turn.end)
                joined[-1].voiceprint = turn.voiceprint
            else:
                ended += joined[-1:]
                joined.append(_Turn(turn.start, turn.end, turn.voiceprint))
            joined[:] = [kept for kept in joined if kept.end > turn.end - REMEMBERED_SECONDS]
            others = [
                (other.start, other.end)
                for speaker, kept in self.turns.items()
                if speaker != turn.speaker
                for other in kept
            ]
            self.loudness.hear_turn(joined[-1].loudness, turn.start, turn.end, others)
        return ended

    def turns_between(self, start: float, end: float) -> list[_Turn]:
        """The turns partly within the stretch from `start` to `end`."""
        return [turn for joined in self.turns.values() for turn in joined if turn.start < end and start < turn.end]

    def speakers_between(self, start: float, end: float) -> set[int]:
        """The Diarizer speakers with a turn partly within the stretch from `start` to `end`."""
        return {speaker for speaker, turns in self.turns.items() if any(t.start < end and start < t.end for t in turns)}

    def turns_of(self, word: Word) -> list[_Turn]:
        """The turns `word` falls partly within, or else the one turn nearest it; none when no turn was heard."""
        return self.turns_between(word.start, word.end) or self.turns_nearest(word.start, word.end)

    def turns_nearest(self, start: float, end: float) -> list[_Turn]:
        """The one turn nearest the stretch from `start` to `end`, or none when no turn was heard here."""
        everyone = [turn for joined in self.turns.values() for turn in joined]
        return sorted(everyone, key=lambda turn: max(turn.start - end, start - turn.end))[:1]
