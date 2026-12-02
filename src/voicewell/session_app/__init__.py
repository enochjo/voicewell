"""The Session app: the app a session runs in, on the GPU started for that session (ADR 130).

It is put together in one place, its constructor, by whoever runs a session: the session's GPU startup, for a GPU and
for the Mac, and playing a table, for the Bench and the session tests, each handing it its Listener, its clock and its
Spoken languages. It offers its jobs to them, and through them to the Front desk asks' GPU end (ADR 131) and to the
Phone link (ADR 111). It knows neither the Front desk asks nor the Shared secret.
"""

import secrets

from voicewell.clock import Clock
from voicewell.hearing import Hearing, Listener
from voicewell.phone_link import (
    Admission,
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    GuestsPhone,
    HostsPhone,
    Phone,
    Recording,
)
from voicewell.transcript import SavedLine, Transcript

__all__ = ["ENGLISH", "SessionApp"]

# The Spoken languages every session is held to today: English alone, as Voicewell is tuned for first (ADR 100).
ENGLISH = frozenset({"eng_Latn"})


class SessionApp:
    """One session, from its start until its GPU is ended, hearing every Phone through `listener`, on the session's
    clock started from `clock` now, its transcription held to the scripts of `spoken_languages`, each written as its
    ISO 639-3 code and its script's ISO 15924 code, such as "eng_Latn" or "kor_Hang" (ADR 121)."""

    def __init__(self, listener: Listener, clock: Clock, spoken_languages: frozenset[str]) -> None:
        self._unused_host_passes: set[str] = set()
        # One invite for the whole session, so every Phone the Host shares it with gets in (ADR 132).
        self._invite = secrets.token_urlsafe(16)
        self._transcript = Transcript(spoken_languages)
        self._hearing = Hearing(listener, clock, self._transcript)

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which lets the one Phone that first arrives with it into the session as the Host's Phone."""
        host_pass = secrets.token_urlsafe(16)
        self._unused_host_passes.add(host_pass)
        return host_pass

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Keeps the PhoneJobs promise: a Phone arriving with an unused Host pass is the Host's Phone, and is told so
        with the session's invite; one arriving with the session's invite is a Guest's Phone, and is told so; any other
        is refused. Each Phone let in is told where it opens its audio connection with its state.
        """
        match arrival:
            case ArrivalWithHostPass(host_pass) if host_pass in self._unused_host_passes:
                self._unused_host_passes.remove(host_pass)
                await phone.tell(HostsPhone(self._invite, phone.audio_path))
                return Admission.HOSTS_PHONE
            case ArrivalWithInvite(invite) if invite == self._invite:
                await phone.tell(GuestsPhone(phone.audio_path))
                return Admission.GUESTS_PHONE
            case _:
                return Admission.REFUSED

    async def record(self, recording: Recording) -> None:
        """Keeps the PhoneJobs promise: every Recording is heard into the session's Transcript."""
        await self._hearing.record(recording)

    async def lost(self) -> None:
        """Keeps the PhoneJobs promise: the session is lost once hearing fails, such as when its Listener does
        (ADR 120)."""
        await self._hearing.lost()

    async def transcript_so_far(self) -> tuple[SavedLine, ...]:
        """The session's Transcript so far: every Saved line made from what was heard, in the order said."""
        return self._transcript.so_far()
