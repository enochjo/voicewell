"""The Session app: the app a session runs in, on the GPU started for that session (ADR 130).

It is put together in one place, its constructor, by whoever runs a session: the session's GPU startup, for a GPU and
for the Mac, and playing a table, for the Bench and the session tests, each handing it its Listener, its clock and its
Spoken languages. It offers its jobs to them, and through them to the Front desk asks' GPU end (ADR 131) and to the
Phone link (ADR 111). It knows neither the Front desk asks nor the Shared secret.
"""

import dataclasses
import secrets
from collections.abc import Iterable

from voicewell.clock import Clock
from voicewell.hearing import BeatToHear, HeardBeat, Hearing, Listener
from voicewell.phone_link import (
    Admission,
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    GuestsPhone,
    HostsPhone,
    LineSaved,
    LiveLine,
    LiveLineEnded,
    Phone,
    Recording,
    VoiceChanged,
)
from voicewell.transcript import ChosenAtBeat, SavedLine, Transcript, TranscriptChange

__all__ = ["ENGLISH", "SessionApp"]

# The Spoken languages every session is held to today: English alone, as Voicewell is tuned for first (ADR 100).
ENGLISH = frozenset({"eng_Latn"})


class SessionApp:
    """One session, from its start until its GPU is ended, hearing every Phone through `listener`, on the session's
    clock started from `clock` now, its transcription held to the scripts of `spoken_languages`, each written as its
    ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn" or "kor_Hang" (ADR 121).

    It sits between Hearing and the Transcript: each beat Hearing hears is handed to the Transcript, which answers with
    what it saved there, how its Live lines changed and which voices of Saved lines changed. It keeps every Phone it
    lets in until the Phone link says the Phone has left, and sends each one every Live line as it opens, changes and
    ends, every Saved line as it is saved, replacing its Live line, and every change of a Saved line's voice as it
    changes, so a Stand-in Phone records each, and when, for the Bench (ADRs 111, 121)."""

    def __init__(self, listener: Listener, clock: Clock, spoken_languages: frozenset[str]) -> None:
        self._unused_host_passes: set[str] = set()
        # One invite for the whole session, so every Phone the Host shares it with gets in (ADR 132).
        self._invite = secrets.token_urlsafe(16)
        self._transcript = Transcript(spoken_languages)
        # Every Saved line so far, as sent to Phones, in the order saved, each line's id its place here.
        self._saved: list[LineSaved] = []
        # The same lines as the Transcript saved them.
        self._lines: list[SavedLine] = []
        # Every Live line shown now, as last sent to Phones, by its id.
        self._live: dict[int, LiveLine] = {}
        # Every Phone let in that hasn't left, each reached through the Phone link.
        self._phones: set[Phone] = set()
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
        line so far, in the order saved, and then every Live line shown now.
        """
        match arrival:
            case ArrivalWithHostPass(host_pass) if host_pass in self._unused_host_passes:
                self._unused_host_passes.remove(host_pass)
                phone.tell(HostsPhone(self._invite, phone.audio_path))
            case ArrivalWithInvite(invite) if invite == self._invite:
                phone.tell(GuestsPhone(phone.audio_path))
            case _:
                return Admission.REFUSED
        lines: list[LineSaved | LiveLine] = [*self._saved, *self._live.values()]
        for line in lines:
            phone.tell(line)
        self._phones.add(phone)
        return Admission.LET_IN

    def left(self, phone: Phone) -> None:
        """Keeps the PhoneJobs promise: the Phone is no longer kept."""
        self._phones.remove(phone)

    async def record(self, recording: Recording) -> None:
        """Keeps the PhoneJobs promise: every Recording is heard into the session's Transcript."""
        await self._hearing.record(recording)

    async def lost(self) -> None:
        """Keeps the PhoneJobs promise: the session is lost once hearing fails, such as when its Listener does
        (ADR 120)."""
        await self._hearing.lost()

    async def heard_everything(self) -> None:
        """Returns once hearing has finished, every Saved line sent to each Phone still kept: once every Recording has
        ended and been heard to the end, or the session is lost. Called once every Recording so far has ended."""
        await self._hearing.heard_everything()
        # A line saved as hearing ends is told each Phone but only on its way: it is sent before this returns.
        for phone in list(self._phones):
            await phone.told_all()

    def saved(self) -> tuple[SavedLine, ...]:
        """Every Saved line so far, as the Transcript saved it, in the order saved, in the voice it has now: each
        line's place is its id in the lines its Phones are sent."""
        return tuple(self._lines)

    def choose(self, beat: BeatToHear) -> ChosenAtBeat:
        """Keeps the Transcribing promise, as the Transcript chooses."""
        return self._transcript.choose(beat)

    def take(self, chosen: ChosenAtBeat, heard: HeardBeat) -> None:
        """Keeps the Transcribing promise: the Transcript takes what was heard at the beat."""
        self._changed(self._transcript.take(chosen, heard))

    def heard_to_the_end(self, phone: str) -> None:
        """Keeps the Transcribing promise: the Transcript saves what is left of the Phone named `phone`."""
        self._changed(self._transcript.heard_to_the_end(phone))

    def _changed(self, change: TranscriptChange) -> None:
        told: list[LineSaved | LiveLine | LiveLineEnded | VoiceChanged] = []
        # Lines saved before are changed before the lines saved now are added, which the Transcript gives in the
        # voice they have now.
        for joined in change.voices_changed:
            self._lines = [
                dataclasses.replace(line, voice=joined.voice) if line.voice == joined.was else line
                for line in self._lines
            ]
            self._saved = [
                dataclasses.replace(line, voice=joined.voice) if line.voice == joined.was else line
                for line in self._saved
            ]
            told.append(VoiceChanged(joined.was, joined.voice))
        self._lines.extend(change.saved)
        for live in change.live:
            self._live[live.id] = LiveLine(
                live.id, _spoken(word.text for word in live.final), _spoken(live.provisional), live.said_at
            )
            told.append(self._live[live.id])
        for ended in change.ended:
            del self._live[ended]
            told.append(LiveLineEnded(ended))
        for line in change.saved:
            self._live.pop(line.live_line, None)
            sent = LineSaved(
                len(self._saved),
                line.voice,
                _spoken(word.text for word in line.words),
                line.words[0].start,
                line.live_line,
            )
            self._saved.append(sent)
            told.append(sent)
        for message in told:
            for phone in self._phones:
                phone.tell(message)


def _spoken(words: Iterable[str]) -> str:
    """`words` as a line shows them, each followed by one space but the last."""
    return " ".join(words)
