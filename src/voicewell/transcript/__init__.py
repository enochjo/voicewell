"""The Transcript: all of a session's Saved lines in order, each credited to a Temporary voice, made from what Hearing
heard at each beat. Every Phone is transcribed (ADR 163); the word scorer picks what each person said at each spot from
every Phone's words (spec #709), each final once the Grid run that heard it in the middle of its window has (ADR 167),
written only in the scripts of the Spoken languages (ADR 167)."""

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import regex

from voicewell.hearing import Beat, DrownedWord, Heard, HeardBeat, MissingAudio
from voicewell.intestines import Recorder, Saying
from voicewell.transcript.learned_numbers import WORD_SCORER
from voicewell.transcript.lines import SavedLine, Word, words_of
from voicewell.transcript.turns import Phone, Turn
from voicewell.transcript.who_said_it import OnJoin, RememberedVoice, WhoSaidIt
from voicewell.transcript.word_scorer import (
    SPOT_SECONDS,
    Candidate,
    HeardWord,
    Kind,
    Row,
    RowTurn,
    Spot,
    WordScorerNumbers,
    rows_of,
    spots_of,
)
from voicewell.transcript.word_statistics import BEAM, KEPT_GUESSES, WEIGHT, WORD_BONUS, WordStatistics

__all__ = [
    "TODAYS_DIALS",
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
# A word heard, and the middle of a final spot, are forgotten once said this many seconds before the latest beat heard:
# longer than a Phone heard late is likely to lag by. An unmeasured starting value.
FORGOTTEN_SECONDS = 10.0


@dataclass(frozen=True)
class Dials:
    """The guessed values the Transcript is made by (spec #423), each today's unless given: a session runs on today's,
    TODAYS_DIALS, and only a played table may be given others, to try them. `word_weight`, `word_bonus`,
    `kept_guesses` and `beam` are word statistics' dials (ADR 122): how much the word list weighs against the speech
    model, the bonus each word earns, how many of the speech model's guesses at each stretch are kept, at most as many
    as Guesses hold, and how many candidate texts the search keeps, each of those two a whole number of at least 1.
    `word_scorer` is the word scorer's numbers, today's the learned ones (spec #709)."""

    word_weight: float = WEIGHT
    word_bonus: float = WORD_BONUS
    kept_guesses: int = KEPT_GUESSES
    beam: int = BEAM
    word_scorer: WordScorerNumbers = WORD_SCORER

    @classmethod
    def trusting_the_speech_model(cls, sureness: float) -> "Dials":
        """Today's dials but the word scorer's, which shows a word wherever the speech model is at least `sureness`
        sure of it, a chance, and "…" wherever it is not, never "nothing said here", whatever was learned."""
        return cls(word_scorer=WordScorerNumbers.trusting_the_speech_model(sureness))


# Today's values of every dial, the ones every session runs on.
TODAYS_DIALS = Dials()


@dataclass(frozen=True)
class LiveLineHeard:
    """One Live line as it is now: its `id`, numbered from 0 in the order Live lines open; its `final` words so far,
    which its Saved line will have; what was said in the words heard after them that may still change, `provisional`,
    each its spelling or a Drowned word; when it was
    said, `said_at`, on the session's clock: its first word's start, or, before its first word, when its person was
    first heard talking; and when its last word heard, final or not, ended, `ends_at`, on the session's clock, or its
    `said_at` before its first word. With no words, it is someone heard talking whose words aren't heard yet. It
    belongs to one Temporary voice, `voice`, its number, or None while that voice has no number or the line sounds
    like no voice yet: an early guess, never shown, as a Phone's Live line shows no voice, but by which Bubbles follow
    one person's speech (ADR 167)."""

    id: int
    final: tuple[Word, ...]
    provisional: tuple[str | DrownedWord, ...]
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
    the whole set, as they are to be kept now, else None."""

    saved: tuple[SavedLine, ...]
    live: tuple[LiveLineHeard, ...]
    ended: tuple[int, ...]
    voices_changed: tuple[VoiceChange, ...]
    names: tuple[VoiceName, ...]
    remembered: tuple[RememberedVoice, ...] | None


class Transcript:
    """The Saved lines made from the beats it is handed, each answered with what it changed, held to
    `spoken_languages` and made by `dials`. It is handed beats as Hearing's Transcribing promise says, by whoever hands
    them on from Hearing.

    The Spoken languages are each written as its ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn"
    or "kor_Hang". Of the speech model's guesses over each stretch of a Grid run's window, only those are kept whose
    every letter is in one of their scripts or is one every script shares, such as a digit or punctuation; a stretch
    with no such guess is heard as nothing (ADR 167). Every Phone's Grid run is decoded into words from the guesses
    kept with word statistics, so a guess that spells a likelier word wins over one the speech model was only a little
    surer of (ADR 122), with the decoder's runner-up words beside them.

    Who said each turn, and so each word and line, is decided by Who said it, the only part asked about voices
    (#710): at each beat, before the beat's words are picked, its step credits each Diarizer turn heard there, as the
    speaker scorer groups it (spec #709); and after the beat's lines are saved, it joins whole voices and recognises
    Remembered voices, each change of voice carried to the lines.

    Each person's row is every word heard, on any Phone, in a turn of their voice, as the word scorer builds rows, the
    same way it was taught (spec #709); a turn with no voice yet is a row of its own. The word scorer lines each row up
    into spots and shows at each the likeliest of the words heard there, nothing said here, or "…", a Drowned word,
    with its learned numbers. A spot is final once a Grid run at whose beat its middle lies in the middle stretch has
    been heard on a Phone with a word there, whether or not that run heard a word there, and is never picked again; it
    is picked from the words heard there by then, from both Grid runs, so a Phone heard late adds its words only to
    spots not yet final. A spot final in a row of no voice yet is shown nowhere.

    A Saved line is one Temporary voice's final words, in the order said, cut at a pause, before its longest line
    length, at Missing audio in the Phone its last word came from, or where another voice's word is taken from that
    Phone. It is saved once it is cut, once a pause after it is certain on that Phone, or once that Phone has been
    heard to the end. Only final words are saved.

    When Who said it joins two voices, each Saved line already saved in the joined voice changes to the other's, its
    words and edges unchanged; those saved at that beat are given in it. The joined voice's open line goes on as the
    other's, or is saved there in the other's if that has an open line too. A voice may be given a Voice name by its
    number, as Who said it names it. It answers each change with the Voice names that changed, by voice number, and
    with the session's Group's Remembered voices, as Who said it keeps them, whenever they change (spec #470).

    Each Saved line is first a Live line, shown without its voice (ADR 167): its voice's final words so far, then the
    words picked at the spots of its row not yet final, which may still change. Words its open line would be cut
    before start the voice's next Live line, as do words of a turn with no voice yet. A voice heard talking
    past a Phone's own stretch with no Live line opens one with no words. Each beat a Phone is heard, every Live line
    of it shows what was heard there; one with no word final that is heard with no words and no talking there ends.
    Its Saved line replaces it once saved, with the words it showed as final.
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
        # Told each key moment as it happens, for the Intestines.
        self._recorder = recorder
        self._word_statistics = WordStatistics(dials.word_weight, dials.word_bonus, dials.kept_guesses, dials.beam)
        self._word_scorer = dials.word_scorer
        self._phones: dict[str, Phone] = {}
        # Who said each turn and line: the only part of the Transcript asked about voices.
        self._who = WhoSaidIt(remembered, recorder, self._phones)
        # Each voice's Voice name as last given, by its number; and the Group's Remembered voices as last given.
        self._names_given: dict[int, str] = {}
        self._remembered_given = remembered
        # Each open line, by its Temporary voice.
        self._lines: dict[int, _Line] = {}
        # Each Live line with no word final yet, by the Temporary voice it is of, or by the turn it is of while that
        # has no voice yet; how many Live lines have opened; and each Live line as last given, by its id.
        self._pending: dict[int | Turn, _Pending] = {}
        self._live_opened = 0
        self._live_given: dict[int, LiveLineHeard] = {}
        # Every word heard in every Phone's Grid runs not yet picked from or forgotten; the last beat each Phone was
        # heard at, by its name; and the middle of each final spot of each voice's row, in the order final.
        self._heard: list[HeardWord] = []
        self._heard_at: dict[str, Beat] = {}
        self._final_spots: dict[int, list[float]] = {}

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        """As the Transcribing promise's heard_to_the_end, answering with what it changed: saves the lines whose last
        word came from `phone`, and ends its Live lines with no word final."""
        if self._recorder.keeps and phone in self._phones:
            # Each speaker's last turn ends with the Recording.
            self._said_turns_found(phone, [joined[-1] for joined in self._phones[phone].turns.values() if joined])
        ended = [pending.id for pending in self._pending.values() if pending.phone == phone]
        self._pending = {one: pending for one, pending in self._pending.items() if pending.phone != phone}
        saved = self._save_where(lambda line: line.phone == phone, lambda _: "the Recording's end")
        self._who.heard_to_the_end(phone)
        return self._change(saved, ended)

    def take(self, heard_beat: HeardBeat) -> TranscriptChange:
        """As the Transcribing promise's take, answering with what it changed at the beat."""
        saved: list[SavedLine] = []
        beat = heard_beat.beat
        # Whether the Recorder keeps moments: only then is any work done to say one.
        keeps = self._recorder.keeps
        for levels in heard_beat.levels:
            self._phone(levels.phone).loudness.add(levels)
        for heard in heard_beat.heard:
            phone = self._phone(heard.phone)
            ended_turns = phone.add_turns(heard.turns)
            phone.add_chances(heard.chances)
            if keeps:
                self._said_turns_found(heard.phone, ended_turns)
            self._heard_at[heard.phone] = beat
        heard_now = [word for heard in heard_beat.heard for word in self._words(heard, beat)]
        forgotten = beat.at - FORGOTTEN_SECONDS
        self._heard = [word for word in [*self._heard, *heard_now] if word.middle >= forgotten]
        for middles in self._final_spots.values():
            middles[:] = [middle for middle in middles if middle >= forgotten]
        # The Live lines with no word final that end at the beat.
        ended: list[int] = []
        # Who said it credits the turns heard at the beat, as its step says, before the words are picked.
        for turn, credited in self._who.credit_beat(heard_beat.heard):
            self._credited(turn, credited, ended)
        # The words each Phone heard at the beat that fed a Live line, by Phone and Live line, each whether final.
        fed: dict[tuple[str, int], list[tuple[str, bool]]] = {}
        final, provisional = self._picked(beat)
        missing = [gap for gap in heard_beat.missing if gap.start < beat.middle_to]
        heard_in_order: list[_Final | MissingAudio] = [*final, *missing]
        for final_or_gap in sorted(heard_in_order, key=lambda final_or_gap: final_or_gap.start):
            match final_or_gap:
                case MissingAudio(phone=missing_from):
                    saved += self._save_where(lambda line: line.phone == missing_from, lambda _: "Missing audio")
                case _Final(word, voice):
                    saved += self._save_where(
                        lambda line: line.phone == word.phone and line.voice != voice, lambda _: "a change of speaker"
                    )
                    saved += self._save_where(
                        lambda line: line.voice == voice and line.cut_before(word), lambda line: line.cut_reason(word)
                    )
                    self._who.number(voice)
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
        voices_changed: list[VoiceChange] = []
        self._who.settle(beat.at, self._on_join(saved, ended, voices_changed))
        ended += self._hear_live_lines(beat, heard_beat.heard, provisional, fed)
        if keeps:
            self._said_heard(beat, fed, saved)
        return self._change(saved, ended, voices_changed)

    def name(self, voice: int, name: str) -> TranscriptChange:
        """Gives the Temporary voice numbered `voice` the Voice name `name`, as Temporary voices name a voice, and
        answers with what it changed. A number no voice has now, such as one just joined into another, names nobody."""
        saved: list[SavedLine] = []
        ended: list[int] = []
        voices_changed: list[VoiceChange] = []
        self._who.name(voice, name, self._on_join(saved, ended, voices_changed))
        return self._change(saved, ended, voices_changed)

    def _picked(self, beat: Beat) -> tuple[list["_Final"], dict["int | Turn", list[Word]]]:
        """What the word scorer shows, at `beat`, at each spot of every row heard: each word picked at a spot final
        now, with its voice, in the order said, and, at the spots not yet final, each row's words picked, which may
        still change. Each word picked at a spot final now is said to the Recorder.

        A spot is final once a Phone with a word there has been heard at the beat whose middle stretch holds its
        middle. A spot is never final, and its words are forgotten, if a final spot of its row lies within
        SPOT_SECONDS of it, as its words were heard there too late; or if it would be final in a row of no voice
        yet."""
        rows = self._rows()
        final: list[_Final] = []
        provisional: dict[int | Turn, list[Word]] = {}
        picked_from: set[HeardWord] = set()
        for one, spots in zip(rows, spots_of(list(rows.values())), strict=True):
            final_spots = self._final_spots.get(one, []) if isinstance(one, int) else []
            for spot in spots:
                in_the_middle = Beat.hearing_in_its_middle(spot.middle)
                is_final = any(self._heard_at[heard.phone] >= in_the_middle for heard in spot.heard if heard.top)
                if any(abs(middle - spot.middle) <= SPOT_SECONDS for middle in final_spots) or (
                    is_final and not isinstance(one, int)
                ):
                    picked_from.update(spot.heard)
                    continue
                shown = self._word_scorer.shown(spot)
                word = _word(spot, shown, beat.at, self._word_scorer)
                if not is_final:
                    if word is not None:
                        provisional.setdefault(one, []).append(word)
                    continue
                assert isinstance(one, int)
                picked_from.update(spot.heard)
                self._final_spots.setdefault(one, []).append(spot.middle)
                if word is not None:
                    final.append(_Final(word, one))
                    if self._recorder.keeps:
                        self._said_picked(word, shown, spot)
        self._heard = [heard for heard in self._heard if heard not in picked_from]
        return sorted(final, key=lambda one: one.start), provisional

    def _rows(self) -> dict["int | Turn", Row]:
        """Each row heard, by its voice, or by its turn while that has no voice: as the word scorer builds rows from the
        words heard on each Phone not yet picked from, and every turn, each with the Diarizer's chance of two people
        talking at once over it and how far it rises above its Phone's Background noise level."""
        return rows_of(
            self._heard,
            (
                (
                    turn.voice if turn.voice is not None else turn,
                    RowTurn(
                        name,
                        turn.start,
                        turn.end,
                        phone.two_at_once(turn.start, turn.end),
                        phone.loudness.rise(turn.loudness),
                    ),
                )
                for name, phone in self._phones.items()
                for joined in phone.turns.values()
                for turn in joined
            ),
        )

    def _on_join(self, saved: list[SavedLine], ended: list[int], changed: list[VoiceChange]) -> OnJoin:
        """What Who said it tells of each join it makes, carried to the lines: the joined voice's open line goes on as
        the other's, the final spots of its row are the other's, and `changed` gains the voice
        change of each Saved line saved before; `saved`, the Saved lines saved now, are given in the voice they are
        now, and `ended` gains each Live line of the joined voice with no word final that ends, as the other voice has a
        Live line of its own."""

        def joined_into(joined: int, into: int, was: int | None, now: int | None) -> None:
            self._final_spots.setdefault(into, []).extend(self._final_spots.pop(joined, []))
            if (line := self._lines.pop(joined, None)) is not None:
                if into in self._lines:
                    assert was is not None, "a voice with an open line is numbered"
                    saved.append(SavedLine(was, tuple(line.words), line.live))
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
            if was is None or now is None:
                return
            saved[:] = [dataclasses.replace(line, voice=now) if line.voice == was else line for line in saved]
            changed[:] = [VoiceChange(change.was, now) if change.voice == was else change for change in changed]
            changed.append(VoiceChange(was, now))

        return joined_into

    def _credited(self, turn: "Turn", voice: int, ended: list[int]) -> None:
        """`turn` was credited to `voice`: a Live line opened for the turn's words is its voice's now, unless its voice
        has one; then it ends, and `ended` gains it."""
        if (pending := self._pending.pop(turn, None)) is not None:
            if voice in self._pending:
                ended.append(pending.id)
            else:
                self._pending[voice] = pending

    def _said_turns_found(self, phone: str, turns: Sequence["Turn"]) -> None:
        for turn in turns:
            self._recorder.said(
                Saying(
                    "Who said it",
                    phone,
                    "turn found",
                    f"The Diarizer marked a turn from {turn.start:.1f} s to {turn.end:.1f} s.",
                )
            )

    def _said_picked(self, word: Word, shown: Candidate, spot: Spot) -> None:
        """Says the word scorer picked `word`, `shown`, at `spot`, with its chance and those of the rest."""
        heard, nothing = self._word_scorer.weighed(spot)
        others = [f'"{spelling}" ({chance:.0%})' for spelling, chance in heard if spelling != shown.spelling]
        others.append(f"nothing said here ({nothing:.0%})")
        picked = "a Drowned word" if shown.kind is Kind.DROWNED else f'"{word.text}"'
        self._recorder.said(
            Saying(
                "Hearing",
                word.phone,
                f"word picked: {word.text}",
                f"The word scorer picked {picked}, said at {word.start:.1f} s, {self._word_scorer.chance(shown):.0%} likely, "
                f"over {', '.join(others)}.",
            )
        )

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
        heard: Sequence[Heard],
        provisional: Mapping["int | Turn", Sequence[Word]],
        fed: dict[tuple[str, int], list[tuple[str, bool]]],
    ) -> list[int]:
        """Shows on each Live line the words picked at `beat` that may still change, `provisional`, by whose row they
        are in, adding each word to `fed` by its Phone and Live line; opens a Live line with no words for anyone heard
        talking past the Phones `heard`'s own stretch; and gives the ids of the Live lines with no word final that end,
        heard here with nothing."""
        # When each one heard talking past a Phone's own stretch, with no words, is heard from, and where.
        talking: dict[int | Turn, tuple[float, str]] = {}
        for heard_phone in heard:
            for turn in self._phones[heard_phone.phone].turns_between(beat.middle_to, beat.at):
                talking.setdefault(
                    turn.voice if turn.voice is not None else turn, (max(turn.start, beat.middle_to), heard_phone.phone)
                )
        heard_here = {heard_phone.phone for heard_phone in heard}
        for line in self._lines.values():
            if line.phone in heard_here:
                line.provisional = ()
        still_heard: set[int | Turn] = set()
        for one in sorted(
            {*provisional, *talking},
            key=lambda one: provisional[one][0].start if one in provisional else talking[one][0],
        ):
            heard_words = provisional.get(one, [])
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
                tuple(word.said for word in line.provisional),
                line.words[0].start,
                self._number_of(line.voice),
                (line.provisional or line.words)[-1].end,
            )
            for line in self._lines.values()
        ] + [
            LiveLineHeard(
                pending.id,
                (),
                tuple(word.said for word in pending.provisional),
                pending.said_at,
                self._who.number_of(one) if isinstance(one, int) else None,
                pending.provisional[-1].end if pending.provisional else pending.said_at,
            )
            for one, pending in self._pending.items()
        ]
        changed = [live for live in now if self._live_given.get(live.id) != live]
        for live in changed:
            self._live_given[live.id] = live
        names = self._who.names()
        renamed = [VoiceName(voice, name) for voice, name in names.items() if self._names_given.get(voice) != name]
        self._names_given = names
        remembered = self._who.remembered()
        kept = None if remembered == self._remembered_given else remembered
        self._remembered_given = remembered
        return TranscriptChange(
            tuple(sorted(saved, key=lambda line: line.words[0].start)),
            tuple(sorted(changed, key=lambda live: live.id)),
            tuple(ended),
            tuple(voices_changed),
            tuple(renamed),
            kept,
        )

    def _number_of(self, voice: int) -> int:
        """The number of `voice`, one a word is kept for."""
        number = self._who.number_of(voice)
        assert number is not None, "a voice a word is kept for is numbered"
        return number

    def _phone(self, name: str) -> "Phone":
        return self._phones.setdefault(name, Phone())

    def _words(self, heard: Heard, beat: Beat) -> list[HeardWord]:
        """The words the Phone `heard` is of heard in its Grid run at `beat`, decoded with word statistics from the
        guesses written in the Spoken languages' scripts, its top text's and the decoder's runner-ups'."""
        return [
            HeardWord(heard.phone, beat.number, word.text, word.start, word.end, word.top, word.sureness)
            for word in self._word_statistics.words(heard.guesses, self._in_spoken_scripts)
        ]

    def _in_spoken_scripts(self, spelling: str) -> bool:
        return self._written_in_spoken_scripts.fullmatch(spelling) is not None

    def _save_where(self, cut: Callable[["_Line"], bool], why: Callable[["_Line"], str]) -> list[SavedLine]:
        """Saves every open line `cut` holds true for, and gives them; `why` says why a line was cut, asked only if the
        Recorder keeps moments."""
        saved = []
        for line in [line for line in self._lines.values() if cut(line)]:
            saved.append(SavedLine(self._number_of(line.voice), tuple(line.words), line.live))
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
        said = f'Live line {line.live}, "{words_of(line.words)}", was saved: {why}.'
        self._recorder.said(Saying("Lines", line.phone, "saved line", said))


def _word(spot: Spot, shown: Candidate, final: float, scorer: WordScorerNumbers) -> Word | None:
    """The word shown at `spot`, `shown`, final at `final` on the session's clock: a word heard there, said as the Phone
    surest of it heard it; a Drowned word, said over the top texts' words there, from the Phone surest of one, with the
    chances `scorer` gives there; or None for nothing said here."""
    match shown.kind:
        case Kind.NOTHING:
            return None
        case Kind.WORD:
            heard = max(
                (word for word in spot.heard if word.spelling == shown.spelling),
                key=lambda word: (word.sureness, word.top),
            )
            return Word(shown.spelling, heard.start, heard.end, final, heard.phone)
        case Kind.DROWNED:
            tops = [word for word in spot.heard if word.top]
            surest = max(tops, key=lambda word: word.sureness)
            start, end = min(word.start for word in tops), max(word.end for word in tops)
            return Word(DrownedWord(*scorer.weighed(spot)), start, end, final, surest.phone)


class _Final(NamedTuple):
    """A word picked at a spot final now, and the Temporary voice of its row."""

    word: Word
    voice: int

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
        """Whether the line ends before its voice's next word, `word`: after a pause, past the longest line length, or
        where a word picked later was said before the line's last."""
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
        return "a word picked later was said before its last"


@dataclass(frozen=True)
class _Pending:
    """A Live line `id` with no word final yet, said from `said_at`, heard on the Phone named `phone`: the words heard
    of it so far, which may still change, or none while its person is only heard talking."""

    id: int
    said_at: float
    phone: str
    provisional: tuple[Word, ...]
