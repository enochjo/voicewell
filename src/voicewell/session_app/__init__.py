"""The Session app: the app a session runs in, on the GPU started for that session (ADR 130).

It is put together in one place, its constructor, by whoever runs a session: the session's GPU startup, for a GPU and
for the Mac, and playing a table, for the Bench and the session tests, each handing it its Listener, its clock, its
Group's voices, its Spoken languages, the dials its Transcript is made by, its translator and the Recorder it tells
each key moment, for the Intestines. It offers its jobs to
them, and through them to the Front desk asks' GPU end (ADR 131) and to the
Phone link (ADR 111). It knows neither the Front desk asks nor the Shared secret.
"""

import dataclasses
import math
import secrets
from collections.abc import Iterable

from voicewell import group_voices, transcript
from voicewell.bubbles import BubbleDials, BubbleGone, BubbleNow, Bubbles, GuessedWord, SaidWord, Speech
from voicewell.bubbles.translator import Translator
from voicewell.clock import Clock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import DROWNED_WORD, DrownedWord, HeardBeat, Hearing, Listener
from voicewell.intestines import Recorder
from voicewell.phone_link import (
    Admission,
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Bubble,
    BubbleEnded,
    Corrected,
    FromPhoneOnText,
    GuestsPhone,
    HostsPhone,
    LineSaved,
    LiveLine,
    LiveLineEnded,
    NameVoice,
    Phone,
    ReadingLanguageChosen,
    Recording,
    ShownWord,
    VoiceChanged,
    UNCHOSEN_READING_LANGUAGE,
    VoiceNamed,
)
from voicewell.transcript import Dials, LiveLineHeard, SavedLine, Transcript, TranscriptChange

__all__ = ["ENGLISH", "LineRenamed", "SessionApp"]

# The Spoken languages every session is held to today: English alone, as Voicewell is tuned for first (ADR 100).
ENGLISH = frozenset({"eng_Latn"})
# A Bubble's voice while it shows none, before its first Saved line (ADR 167).
_NO_VOICE = 0


class SessionApp:
    """One session, from its start until its GPU is ended, hearing every Phone through `listener`, on the session's
    clock started from `clock` now, its Saved lines and Live lines made by a new Transcript held to `spoken_languages`
    and made by `dials` (ADR 167), its Group's Remembered voices kept by `voices`, of the Group it is told at start.

    It sits between Hearing and the Transcript: each beat Hearing hears is handed to the Transcript, which answers with
    what it saved there, how its Live lines changed and which voices of Saved lines changed. It keeps every Phone it
    lets in until the Phone link says the Phone has left, and sends each one every Live line as it opens, changes and
    ends, every Saved line as it is saved, replacing its Live line, and every change of a Saved line's voice as it
    changes, by joining, so a Stand-in Phone records each, and when, for the Bench (ADRs 111, 167).

    A Phone may ask to name a voice. The Transcript, handed its Group's Remembered voices at the start, decides who is
    who; each voice's Voice name, as it is given, is told every Phone, and the Group's whole set of Remembered voices is
    kept each time it changes: as a voice is named and as a named voice's pooled speech grows, so a session that ends
    early, however it ends, loses none of it (spec #470).

    Each Phone reads in the Reading language it chose, English until it chooses. It hands Bubbles each Live line's
    words as they change, its Saved lines and voice changes, shown as heard in every Spoken language read and
    translated through `translator` into every other Reading language read, its Bubbles made by `bubble_dials`, and
    sends each Phone every Bubble in its Reading language as it changes (ADR 165). Each Drowned word Bubbles has guessed
    becomes its Guessed word in its Saved line, marked guessed, and the line is sent again to every Phone (spec #709).

    Its Transcript and Bubbles tell `recorder` each key moment as it happens, for the Intestines (spec #625)."""

    def __init__(
        self,
        listener: Listener,
        clock: Clock,
        voices: GroupVoices,
        spoken_languages: frozenset[str],
        dials: Dials,
        bubble_dials: BubbleDials,
        translator: Translator,
        recorder: Recorder,
    ) -> None:
        self._unused_host_passes: set[str] = set()
        # One invite for the whole session, so every Phone the Host shares it with gets in (ADR 132).
        self._invite = secrets.token_urlsafe(16)
        self._voices = voices
        remembered = tuple(transcript.RememberedVoice(voice.name, voice.voiceprint) for voice in voices.remembered())
        self._transcript = Transcript(spoken_languages, dials, remembered, recorder)
        # Each voice's Voice name, as told Phones, by its number.
        self._names: dict[int, str] = {}
        # Every Saved line so far, as sent to Phones, in the order saved, each line's id its place here.
        self._saved: list[LineSaved] = []
        # The same lines as the Transcript saved them.
        self._lines: list[SavedLine] = []
        # Every Saved line a join renamed, as it renamed it, in order; and the latest beat taken, on the session's
        # clock.
        self._renamed: list[LineRenamed] = []
        self._latest_beat = 0.0
        # Every Live line shown now, as last sent to Phones, by its id.
        self._live: dict[int, LiveLine] = {}
        # Every Phone let in that hasn't left, each reached through the Phone link, with its Reading language.
        self._phones: dict[Phone, str] = {}
        # How far the session has heard each Phone still being heard, by its name: the latest beat it was heard at, in
        # seconds on its clock. Bubbles end by the least of these, so a Phone whose audio lags the others can't end its
        # speaker's Bubble before their words arrive.
        self._heard_to: dict[str, float] = {}
        self._bubbles = Bubbles(
            translator, clock, bubble_dials, self._bubble_changed, recorder, spoken_languages, self._guessed
        )
        self._hearing = Hearing(listener, clock, self)

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which lets the one Phone that first arrives with it into the session as the Host's Phone."""
        host_pass = secrets.token_urlsafe(16)
        self._unused_host_passes.add(host_pass)
        return host_pass

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Keeps the PhoneJobs promise: a Phone arriving with an unused Host pass is the Host's Phone, and is told so
        with the session's invite; one arriving with the session's invite is a Guest's Phone, and is told so; any other
        is refused. Each Phone let in is told where it opens its audio connection with its state, then every Saved
        line so far, in the order saved, every Live line shown now, every voice's Voice name, and every Bubble so far
        in English, the Reading language it reads until it chooses.
        """
        match arrival:
            case ArrivalWithHostPass(host_pass) if host_pass in self._unused_host_passes:
                self._unused_host_passes.remove(host_pass)
                phone.tell(HostsPhone(self._invite, phone.audio_path))
            case ArrivalWithInvite(invite) if invite == self._invite:
                phone.tell(GuestsPhone(phone.audio_path))
            case _:
                return Admission.REFUSED
        told: list[LineSaved | LiveLine | VoiceNamed] = [*self._saved, *self._live.values()]
        told.extend(VoiceNamed(voice, name) for voice, name in self._names.items())
        for message in told:
            phone.tell(message)
        self._phones[phone] = UNCHOSEN_READING_LANGUAGE
        self._reading_changed()
        for bubble in self._bubbles.shown_in(UNCHOSEN_READING_LANGUAGE):
            phone.tell(_sent(bubble))
        return Admission.LET_IN

    def left(self, phone: Phone) -> None:
        """Keeps the PhoneJobs promise: the Phone is no longer kept."""
        del self._phones[phone]
        self._reading_changed()

    def heard_from(self, phone: Phone, message: FromPhoneOnText) -> None:
        """Keeps the PhoneJobs promise: a Phone's ask to name a voice is handed to the Transcript, whichever Phone
        asks; a Phone that chose a Reading language reads in it from now on, and is sent every Bubble in it so far."""
        match message:
            case NameVoice(voice, name):
                self._changed(self._transcript.name(voice, name))
            case ReadingLanguageChosen(language):
                self._phones[phone] = language
                self._reading_changed()
                for bubble in self._bubbles.shown_in(language):
                    phone.tell(_sent(bubble))

    async def record(self, recording: Recording) -> None:
        """Keeps the PhoneJobs promise: every Recording is heard into the session's Transcript."""
        await self._hearing.record(recording)

    async def lost(self) -> None:
        """Keeps the PhoneJobs promise: the session is lost once hearing fails, such as when its Listener does
        (ADR 163)."""
        await self._hearing.lost()

    async def heard_everything(self) -> None:
        """Returns once hearing has finished, every Saved line sent to each Phone still kept: once every Recording has
        ended and been heard to the end, or the session is lost, and every Bubble shows the translation of all its
        saved words whole. Called once every Recording so far has ended."""
        await self._hearing.heard_everything()
        self._bubbles.heard_everything()
        await self._told_all()

    async def translated_everything(self) -> None:
        """Returns once every translation asked for so far has answered, each Bubble it changed sent to each Phone
        still kept that reads it."""
        await self._bubbles.translated_everything()
        await self._told_all()

    async def _told_all(self) -> None:
        # What is told each Phone is only on its way: it is sent before this returns.
        for phone in list(self._phones):
            await phone.told_all()

    def saved(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, as the Transcript saved it, in the order saved, in the voice it has now: each
        line's place is its id in the lines its Phones are sent."""
        return tuple(self._lines)

    def renamed(self) -> tuple["LineRenamed", ...]:
        """Every Saved line a join of two voices renamed so far, in the order renamed, with when."""
        return tuple(self._renamed)

    def take(self, heard: HeardBeat) -> None:
        """Keeps the Transcribing promise: the Transcript takes what was heard at the beat."""
        for phone in heard.heard:
            self._heard_to[phone.phone] = heard.beat.at
        self._latest_beat = max(self._latest_beat, heard.beat.at)
        self._changed(self._transcript.take(heard))

    def heard_to_the_end(self, phone: str) -> None:
        """Keeps the Transcribing promise: the Transcript saves what is left of the Phone named `phone`."""
        self._heard_to.pop(phone, None)
        self._changed(self._transcript.heard_to_the_end(phone))

    def _changed(self, change: TranscriptChange) -> None:
        told: list[LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed] = []
        renamed: list[int] = []
        # Lines saved before are changed before the lines saved now are added, which the Transcript gives in the
        # voice they have now.
        for joined in change.voices_changed:
            self._renamed += [
                LineRenamed(dataclasses.replace(line, voice=joined.voice), self._latest_beat)
                for line in self._lines
                if line.voice == joined.was
            ]
            renamed += [number for number, line in enumerate(self._lines) if line.voice == joined.was]
            self._lines = [
                dataclasses.replace(line, voice=joined.voice) if line.voice == joined.was else line
                for line in self._lines
            ]
            self._saved = [
                dataclasses.replace(line, voice=joined.voice) if line.voice == joined.was else line
                for line in self._saved
            ]
            told.append(VoiceChanged(joined.was, joined.voice))
            self._names.pop(joined.was, None)
        for named in change.names:
            self._names[named.voice] = named.name
            told.append(VoiceNamed(named.voice, named.name))
        if change.remembered is not None:
            self._voices.keep(group_voices.RememberedVoice(voice.name, voice.voiceprint) for voice in change.remembered)
        self._lines.extend(change.saved)
        for live in change.live:
            self._live[live.id] = LiveLine(
                live.id, _shown(word.said for word in live.final), _shown(live.provisional), live.said_at
            )
            told.append(self._live[live.id])
        for ended in change.ended:
            del self._live[ended]
            told.append(LiveLineEnded(ended))
        for line in change.saved:
            self._live.pop(line.live_line, None)
            sent = _line_sent(len(self._saved), line)
            self._saved.append(sent)
            told.append(sent)
        for message in told:
            for phone in self._phones:
                phone.tell(message)
        rebuilt: dict[str, list[int]] = {}
        for joined in change.voices_changed:
            for language, bubbles in self._bubbles.joined(joined.was, joined.voice).items():
                rebuilt.setdefault(language, []).extend(bubbles)
        # Then every Phone is told which Saved lines the join renamed, and which Bubbles in its Reading language it
        # made one, each sent again just before, so it highlights them for a moment (spec #709).
        if renamed or rebuilt:
            for phone, reads_in in self._phones.items():
                phone.tell(Corrected(tuple(renamed), tuple(dict.fromkeys(rebuilt.get(reads_in, ())))))
        # A line saved now is said before any Live line changed now.
        self._bubbles.heard(
            [
                *(_saved_speech(line) for line in change.saved),
                *(_live_speech(live) for live in change.live),
                *(Speech.ended(ended) for ended in change.ended),
            ],
            # With no Phone left to hear, nothing more of anyone's speech can arrive.
            min(self._heard_to.values(), default=math.inf),
        )

    def _guessed(self, words: tuple[GuessedWord, ...]) -> None:
        # Each Drowned word guessed is its guess in its Saved line from now on, marked guessed, sent again to every
        # Phone.
        changed: dict[int, None] = {}
        number_of = {line.live_line: number for number, line in enumerate(self._lines)}
        for each in words:
            number = number_of[each.line]
            line = self._lines[number]
            said = line.words[each.place]
            assert isinstance(said.said, DrownedWord), "only a Drowned word is guessed"
            self._lines[number] = dataclasses.replace(
                line,
                words=(
                    *line.words[: each.place],
                    dataclasses.replace(said, said=dataclasses.replace(said.said, guess=each.word)),
                    *line.words[each.place + 1 :],
                ),
            )
            changed[number] = None
        for number in changed:
            self._saved[number] = _line_sent(number, self._lines[number])
            for phone in self._phones:
                phone.tell(self._saved[number])

    def _reading_changed(self) -> None:
        self._bubbles.read_in(frozenset(self._phones.values()))

    def _bubble_changed(self, language: str, bubble: BubbleNow | BubbleGone) -> None:
        for phone, reads_in in self._phones.items():
            if reads_in == language:
                phone.tell(_sent(bubble))


@dataclasses.dataclass(frozen=True)
class LineRenamed:
    """A Saved line saved before, `line` as it is now, its words unchanged, renamed at the beat at `at` on the
    session's clock, as its voice was joined into another, by sound or by Voice name."""

    line: SavedLine
    at: float


def _saved_speech(line: SavedLine) -> Speech:
    """The Saved line `line` as Bubbles are handed it."""
    return Speech(
        line=line.live_line,
        voice=line.voice,
        said_at=line.words[0].start,
        words=tuple(word.said for word in line.words),
        final=len(line.words),
        saved=True,
        ends_at=line.words[-1].end,
    )


def _live_speech(live: LiveLineHeard) -> Speech:
    """The Live line `live`, as it is now, as Bubbles are handed it."""
    return Speech(
        line=live.id,
        voice=live.voice,
        said_at=live.said_at,
        words=(*(word.said for word in live.final), *live.provisional),
        final=len(live.final),
        saved=False,
        ends_at=live.ends_at,
    )


def _sent(bubble: BubbleNow | BubbleGone) -> Bubble | BubbleEnded:
    """`bubble`'s change as a Phone is sent it."""
    match bubble:
        case BubbleNow(id, voice, translated, spoken, heard):
            return Bubble(id, _NO_VOICE if voice is None else voice, _shown(translated), _shown(spoken), _shown(heard))
        case BubbleGone(id):
            return BubbleEnded(id)


def _line_sent(number: int, line: SavedLine) -> LineSaved:
    """`line`, the `number`th Saved line, as Phones are sent it."""
    return LineSaved(number, line.voice, _shown(word.said for word in line.words), line.words[0].start, line.live_line)


def _shown(words: Iterable[SaidWord]) -> tuple[ShownWord, ...]:
    """`words` as a Phone shows them: each word heard as heard; each Drowned word as DROWNED_WORD, in grey; and each
    Guessed word as its guess, marked guessed (ADR 111, spec #709)."""
    return tuple(
        ShownWord(word, "heard")
        if isinstance(word, str)
        else ShownWord(DROWNED_WORD, "drowned")
        if word.guess is None
        else ShownWord(word.guess, "guessed")
        for word in words
    )
