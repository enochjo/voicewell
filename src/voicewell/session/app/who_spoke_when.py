"""Who said what in one session, followed as it happens: every Recording heard into the session's Transcript, each
change handed on as it is made."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from voicewell.session.group_voices import EnrolledVoice
from voicewell.session.hearing import HeardBeat, Hearing, Listener
from voicewell.session.trace import Recorder
from voicewell.session.transcript import Dials, Transcript, TranscriptChange
from voicewell.shared.clock import Clock
from voicewell.shared.phone_link import Recording


@dataclass(frozen=True)
class Beginning:
    """A session beginning now, hearing no Source language yet, whose Group remembers `enrolled`. `changed` is told each
    change to the Transcript, in the order made, with how far the session has heard by then, in seconds from its start:
    the least any Phone still being heard was heard to, or infinity with none left to hear."""

    clock: Clock
    dials: Dials
    enrolled: tuple[EnrolledVoice, ...]
    recorder: Recorder
    changed: Callable[[TranscriptChange, float], None]


class Following(Protocol):
    """Who-spoke-when of one session, from when it began."""

    async def record(self, recording: Recording) -> None:
        """Takes `recording`, which starts now, until it ends."""
        ...

    async def lost(self) -> None:
        """Returns once nothing more can be heard, so the session is lost; never otherwise."""
        ...

    async def heard_everything(self) -> None:
        """Returns once every change is handed on, or the session is lost. Called once every Recording has ended."""
        ...

    def hear_in(self, source_languages: frozenset[str]) -> None:
        """From the next beat on, the session's Source languages are `source_languages`."""
        ...

    def name(self, voice: int, name: str) -> None:
        """Gives the Voice numbered `voice` the Voice name `name`, its change handed on before this returns."""
        ...

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        """Follows a change made elsewhere to the Group's Enrolled voice `voice_id`, now `voice`, or forgotten if None,
        its change here handed on before this returns."""
        ...


class WhoSpokeWhen(Protocol):
    """What a session learns who said what from."""

    def begin(self, session: Beginning) -> Following:
        """Who-spoke-when of `session`, followed from now on."""
        ...


@dataclass(frozen=True)
class HeardThrough:
    """Who-spoke-when as `listener` hears it, as every real session's is."""

    listener: Listener

    def begin(self, session: Beginning) -> Following:
        return _Heard(self.listener, session)


class _Heard:
    # Hearing hands it each beat, the Transcript answers with what that changed.

    def __init__(self, listener: Listener, session: Beginning) -> None:
        self._changed = session.changed
        self._transcript = Transcript(frozenset(), session.dials, session.enrolled, session.recorder)
        self.hear_in = self._transcript.hear_in
        hearing = Hearing(listener, session.clock, self)
        self.record = hearing.record
        self.lost = hearing.lost
        self.heard_everything = hearing.heard_everything
        # The latest beat each Phone still being heard was heard at, by its name. A session has heard up to the least of
        # these, so a Phone whose audio lags can't end its speaker's Bubble before their words arrive.
        self._heard_to: dict[str, float] = {}

    def take(self, heard: HeardBeat) -> None:
        self._heard_to |= {phone.phone: heard.beat.at for phone in heard.heard}
        self._hand_on(self._transcript.take(heard))

    def heard_to_the_end(self, phone: str) -> None:
        self._heard_to.pop(phone, None)
        self._hand_on(self._transcript.heard_to_the_end(phone))

    def name(self, voice: int, name: str) -> None:
        self._hand_on(self._transcript.name(voice, name))

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        self._hand_on(self._transcript.changed_elsewhere(voice_id, voice))

    def _hand_on(self, change: TranscriptChange) -> None:
        self._changed(change, min(self._heard_to.values(), default=math.inf))
