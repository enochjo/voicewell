"""Who-spoke-when's hand-off to Bubbles in one session: kept as a session hears, then replayed instead of hearing, so
the session plays on as it did, Bubbles, Phones and Trace alike, with nothing heard (ADR 179)."""

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime

from voicewell.clock import Clock
from voicewell.hearing import HeardBeat, Listener
from voicewell.phone_link import AudioFrame, Recording, TimingCheckAnswered
from voicewell.trace import Recorder, Saying, LocalSpeakerAsked, WordsTaken
from voicewell.transcript import EnrolledVoice, Transcript, TranscriptChange


@dataclass(frozen=True)
class Took:
    """The Transcript took a beat at `beat_at` seconds, heard of the Phones named `phones`."""

    phones: tuple[str, ...]
    beat_at: float


@dataclass(frozen=True)
class HeardToTheEnd:
    """The Transcript heard the Phone named `phone` to the end."""

    phone: str


@dataclass(frozen=True)
class Named:
    """The Transcript gave the voice numbered `voice` the Voice name `name`."""

    voice: int
    name: str


@dataclass(frozen=True)
class FollowedElsewhere:
    """The Transcript followed a change made elsewhere to the Group's Enrolled voice `voice_id`, now `voice`."""

    voice_id: str
    voice: EnrolledVoice | None


@dataclass(frozen=True)
class HandedOn:
    """One change who-spoke-when handed on: `at` seconds from the session's start; what it followed; the change; and
    the Trace's moments said making it, in order."""

    at: float
    followed: Took | HeardToTheEnd | Named | FollowedElsewhere
    change: TranscriptChange
    said: tuple[Saying, ...]


@dataclass(frozen=True)
class TimingChecked:
    """Hearing sent the Phone named `phone` the timing check numbered `number`, `at` seconds from the session's start."""

    at: float
    phone: str
    number: int


@dataclass(frozen=True)
class HandOff:
    """Who-spoke-when's hand-off in one session, each in the order it happened. Handed to a session in place of a
    Listener, it is replayed, so the session hears nothing. Timing checks are kept as they decide when Phones answer."""

    handed_on: tuple[HandedOn, ...]
    checked: tuple[TimingChecked, ...]


class KeepingHandOff:
    """`listener`, handed to a session in its place, so the session hears through it and keeps its hand-off."""

    def __init__(self, listener: Listener) -> None:
        self.listener = listener
        self.handed_on: list[HandedOn] = []
        self.checked: list[TimingChecked] = []

    def kept(self) -> HandOff:
        """The hand-off kept so far."""
        return HandOff(tuple(self.handed_on), tuple(self.checked))


# What a session hears through: a Listener; one keeping who-spoke-when's hand-off; or a hand-off it replays instead.
type WhoSpokeWhen = Listener | KeepingHandOff | HandOff


class _NotingRecorder:
    """A Recorder saying each moment to `recorder`, and noting it until taken; each beat's Local speakers and words
    taken go to `recorder` alone, as a hand-off replayed asks of none."""

    def __init__(self, recorder: Recorder) -> None:
        self._recorder = recorder
        self.keeps = recorder.keeps
        self._noted: list[Saying] = []

    def said(self, saying: Saying) -> None:
        self._noted.append(saying)
        self._recorder.said(saying)

    def asked(self, local_speakers: tuple[LocalSpeakerAsked, ...]) -> None:
        self._recorder.asked(local_speakers)

    def took(self, taken: WordsTaken) -> None:
        self._recorder.took(taken)

    def taken(self) -> tuple[Saying, ...]:
        noted, self._noted = tuple(self._noted), []
        return noted


class _CheckingKept(Recording):
    """`recording` as Hearing is handed it, telling `checked` each timing check sent its Phone."""

    # Its own state is `recording`'s, so Recording's own setup, which takes a connection, is skipped.
    def __init__(self, recording: Recording, checked: Callable[[str, int], None]) -> None:  # noqa: PLW0231
        self.name = recording.name
        self.rate = recording.rate
        self.at = recording.at
        self._recording = recording
        self._checked = checked

    def __aiter__(self) -> AsyncIterator[AudioFrame | TimingCheckAnswered]:
        return self._recording.__aiter__()

    async def check_timing(self, number: int) -> None:
        self._checked(self.name, number)
        await self._recording.check_timing(number)


class KeptTranscript:
    """The Transcript `made` with a Recorder saying each moment to `recorder`, keeping each change it makes into
    `hand_off`, timed on `clock` from when it is made, as Hearing times its beats."""

    def __init__(
        self, made: Callable[[Recorder], Transcript], recorder: Recorder, hand_off: KeepingHandOff, clock: Clock
    ) -> None:
        self._noting = _NotingRecorder(recorder)
        self._transcript = made(self._noting)
        self._hand_off = hand_off
        self._clock = clock
        self._started = clock.now()

    def recording_kept(self, recording: Recording) -> Recording:
        """`recording`, each timing check Hearing sends its Phone kept."""
        return _CheckingKept(recording, self._checked)

    def _checked(self, phone: str, number: int) -> None:
        at = (self._clock.now() - self._started).total_seconds()
        self._hand_off.checked.append(TimingChecked(at, phone, number))

    def _kept(self, followed: Took | HeardToTheEnd | Named | FollowedElsewhere, change: TranscriptChange) -> None:
        at = (self._clock.now() - self._started).total_seconds()
        self._hand_off.handed_on.append(HandedOn(at, followed, change, self._noting.taken()))

    def take(self, heard: HeardBeat) -> TranscriptChange:
        change = self._transcript.take(heard)
        self._kept(Took(tuple(each.phone for each in heard.heard), heard.beat.at), change)
        return change

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        change = self._transcript.heard_to_the_end(phone)
        self._kept(HeardToTheEnd(phone), change)
        return change

    def hear_in(self, source_languages: frozenset[str]) -> None:
        self._transcript.hear_in(source_languages)

    def name(self, voice: int, name: str) -> TranscriptChange:
        change = self._transcript.name(voice, name)
        self._kept(Named(voice, name), change)
        return change

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> TranscriptChange:
        change = self._transcript.changed_elsewhere(voice_id, voice)
        self._kept(FollowedElsewhere(voice_id, voice), change)
        return change


class ReplayedWhoSpokeWhen:
    """Who-spoke-when replayed from `hand_off`, hearing nothing: each change Hearing caused is handed to `handed` as audio
    arrives or a Recording ends, as Hearing would, once `clock` is at its moment from `started`; each other is answered
    when the session asks it again. Its Trace's moments are said to `recorder` as each is handed on."""

    def __init__(
        self,
        hand_off: HandOff,
        clock: Clock,
        started: datetime,
        recorder: Recorder,
        handed: Callable[[HandedOn], None],
    ) -> None:
        self._heard = [each for each in hand_off.handed_on if isinstance(each.followed, Took | HeardToTheEnd)]
        self._checks: dict[str, list[TimingChecked]] = {}
        for check in hand_off.checked:
            self._checks.setdefault(check.phone, []).append(check)
        self._asked = [each for each in hand_off.handed_on if not isinstance(each.followed, Took | HeardToTheEnd)]
        self._clock = clock
        self._started = started
        self._recorder = recorder
        self._handed = handed
        # Set as audio arrives or a Recording ends; what is due is then handed on by a task of its own, as Hearing does,
        # until every Recording has ended.
        self._arrived = asyncio.Event()
        self._recording = 0
        self._handing: asyncio.Task[None] | None = None

    async def record(self, recording: Recording) -> None:
        """Takes `recording` to its end, hearing none of it, handing on what is due as its audio arrives and ends."""
        self._recording += 1
        if self._handing is None:
            self._handing = asyncio.create_task(self._hand_on())
        try:
            # As Hearing does, it sends the Phone each timing check due once it taps and as each of its arrivals does.
            await self._checked(recording)
            async for _ in recording:
                await self._checked(recording)
                self._arrived.set()
        finally:
            self._recording -= 1
            self._arrived.set()

    async def lost(self) -> None:
        """Never returns: a replay is never lost."""
        await asyncio.Event().wait()

    async def heard_everything(self) -> None:
        """Returns once every change that followed hearing is handed on; called once every Recording has ended."""
        if self._handing is not None:
            await self._handing
        assert not self._heard, "every change heard was handed on by the time the last Recording ended"

    async def _checked(self, recording: Recording) -> None:
        now = (self._clock.now() - self._started).total_seconds()
        checks = self._checks.get(recording.name, [])
        while checks and checks[0].at <= now:
            await recording.check_timing(checks.pop(0).number)

    async def _hand_on(self) -> None:
        while self._heard and self._recording:
            await self._arrived.wait()
            self._arrived.clear()
            self._due()

    def _due(self) -> None:
        now = (self._clock.now() - self._started).total_seconds()
        while self._heard and self._heard[0].at <= now:
            each = self._heard.pop(0)
            self._said(each)
            self._handed(each)

    def _said(self, each: HandedOn) -> None:
        for saying in each.said:
            self._recorder.said(saying)

    def _asked_again(self, followed: Named | FollowedElsewhere) -> TranscriptChange:
        each = self._asked.pop(0)
        assert each.followed == followed, f"replayed {each.followed!r}, but the session asked {followed!r}"
        self._said(each)
        return each.change

    def take(self, heard: HeardBeat) -> TranscriptChange:
        raise AssertionError("a replay hears nothing, so is handed no beat")

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        raise AssertionError("a replay hears nothing, so hears no Phone to the end")

    def hear_in(self, source_languages: frozenset[str]) -> None:
        pass

    def name(self, voice: int, name: str) -> TranscriptChange:
        return self._asked_again(Named(voice, name))

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> TranscriptChange:
        return self._asked_again(FollowedElsewhere(voice_id, voice))
