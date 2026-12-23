"""Who-spoke-when's hand-off to Bubbles in one session: kept as a session hears, then replayed instead of hearing, so
the session plays on as it did, Bubbles, Phones and Trace alike, with nothing heard (ADR 180). No real session does
either."""

import asyncio
import dataclasses
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass

from voicewell.session.app.who_spoke_when import Beginning, Following, HeardThrough
from voicewell.session.group_voices import EnrolledVoice
from voicewell.session.hearing import Listener
from voicewell.session.trace import LocalSpeakerAsked, Recorder, Saying, WordsTaken
from voicewell.session.transcript import TranscriptChange
from voicewell.shared.clock import Clock
from voicewell.shared.phone_link import AudioFrame, Recording, TimingCheckAnswered

# What a session asked of who-spoke-when: to give the voice so numbered a Voice name; or to follow a change made
# elsewhere to the Enrolled voice of that id, as it is now.
type Asked = tuple[int, str] | tuple[str, EnrolledVoice | None]


@dataclass(frozen=True)
class HandedOn:
    """One change who-spoke-when handed on: `at` seconds from the session's start; what `asked` for it, or None as it
    followed hearing; the change, and how far the session had heard; and the Trace's moments said making it, in
    order."""

    at: float
    asked: Asked | None
    change: TranscriptChange
    heard_to: float
    said: tuple[Saying, ...]


@dataclass(frozen=True)
class TimingChecked:
    """Hearing sent the Phone named `phone` the timing check numbered `number`, `at` seconds from the session's start."""

    at: float
    phone: str
    number: int


@dataclass(frozen=True)
class HandOff:
    """Who-spoke-when's hand-off in one session, each in the order it happened. A session handed it replays it, so
    hears nothing. Timing checks are kept as they decide when Phones answer."""

    handed_on: tuple[HandedOn, ...]
    checked: tuple[TimingChecked, ...]

    def begin(self, session: Beginning) -> Following:
        return _Replayed(self, session)


class KeepingHandOff:
    """Who-spoke-when as `listener` hears it, keeping the hand-off of the one session it is handed to."""

    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self._kept: _Kept | None = None

    def begin(self, session: Beginning) -> Following:
        self._kept = _Kept(self._listener, session)
        return self._kept

    def kept(self) -> HandOff:
        """The hand-off kept so far, once its session has begun."""
        assert self._kept is not None, "a hand-off is kept only of a session that has begun"
        return HandOff(tuple(self._kept.handed_on), tuple(self._kept.checked))


class _Kept:
    # Hears as a real session does, keeping each change on its way to `changed` and each timing check on its way out.

    def __init__(self, listener: Listener, session: Beginning) -> None:
        self.handed_on: list[HandedOn] = []
        self.checked: list[TimingChecked] = []
        # What the session is asking now, None while it asks nothing.
        self._asking: Asked | None = None
        self._changed = session.changed
        self._seconds = _seconds_from_now(session.clock)
        self._noting = _NotingRecorder(session.recorder)
        kept = dataclasses.replace(session, recorder=self._noting, changed=self._hand_on)
        self._heard = HeardThrough(listener).begin(kept)
        self.lost = self._heard.lost
        self.heard_everything = self._heard.heard_everything
        self.hear_in = self._heard.hear_in

    async def record(self, recording: Recording) -> None:
        await self._heard.record(_CheckingKept(recording, self._checked))

    def name(self, voice: int, name: str) -> None:
        self._asking = (voice, name)
        self._heard.name(voice, name)
        self._asking = None

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        self._asking = (voice_id, voice)
        self._heard.changed_elsewhere(voice_id, voice)
        self._asking = None

    def _hand_on(self, change: TranscriptChange, heard_to: float) -> None:
        self.handed_on.append(HandedOn(self._seconds(), self._asking, change, heard_to, self._noting.taken()))
        self._changed(change, heard_to)

    def _checked(self, phone: str, number: int) -> None:
        self.checked.append(TimingChecked(self._seconds(), phone, number))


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


class _Replayed:
    # Hands on each change that followed hearing as audio arrives or a Recording ends, as Hearing would, once the clock
    # is at its moment; and each other when the session asks for it again.

    def __init__(self, hand_off: HandOff, session: Beginning) -> None:
        self._heard = [each for each in hand_off.handed_on if each.asked is None]
        self._asked = [each for each in hand_off.handed_on if each.asked is not None]
        self._checks: dict[str, list[TimingChecked]] = {}
        for check in hand_off.checked:
            self._checks.setdefault(check.phone, []).append(check)
        self._seconds = _seconds_from_now(session.clock)
        self._recorder = session.recorder
        self._changed = session.changed
        # Set as audio arrives or a Recording ends; what is due is then handed on by a task of its own, as Hearing does,
        # until every Recording has ended.
        self._arrived = asyncio.Event()
        self._recording = 0
        self._handing: asyncio.Task[None] | None = None

    async def record(self, recording: Recording) -> None:
        self._recording += 1
        if self._handing is None:
            self._handing = asyncio.create_task(self._hand_on_as_due())
        try:
            # As Hearing does, it sends the Phone each timing check due once it taps and as each of its arrivals does.
            await self._check_timing(recording)
            async for _ in recording:
                await self._check_timing(recording)
                self._arrived.set()
        finally:
            self._recording -= 1
            self._arrived.set()

    async def lost(self) -> None:
        # A replay is never lost.
        await asyncio.Event().wait()

    async def heard_everything(self) -> None:
        if self._handing is not None:
            await self._handing
        assert not self._heard, "every change heard was handed on by the time the last Recording ended"

    def hear_in(self, source_languages: frozenset[str]) -> None:
        pass

    def name(self, voice: int, name: str) -> None:
        self._ask_again((voice, name))

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> None:
        self._ask_again((voice_id, voice))

    def _ask_again(self, asking: Asked) -> None:
        each = self._asked.pop(0)
        assert each.asked == asking, f"replayed {each.asked!r}, but the session asked {asking!r}"
        self._hand_on(each)

    async def _check_timing(self, recording: Recording) -> None:
        checks = self._checks.get(recording.name, [])
        now = self._seconds()
        while checks and checks[0].at <= now:
            await recording.check_timing(checks.pop(0).number)

    async def _hand_on_as_due(self) -> None:
        while self._heard and self._recording:
            await self._arrived.wait()
            self._arrived.clear()
            now = self._seconds()
            while self._heard and self._heard[0].at <= now:
                self._hand_on(self._heard.pop(0))

    def _hand_on(self, each: HandedOn) -> None:
        for saying in each.said:
            self._recorder.said(saying)
        self._changed(each.change, each.heard_to)


def _seconds_from_now(clock: Clock) -> Callable[[], float]:
    """What tells how many seconds `clock` has moved on since this was called."""
    started = clock.now()
    return lambda: (clock.now() - started).total_seconds()
