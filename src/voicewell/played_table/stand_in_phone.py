"""The Stand-in Phone, a Phone played by code instead of a person through the Phone link's own messages, reacting to them
as the Phone page does."""

import dataclasses
import json
import typing
from array import array
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import TypeAliasType

from voicewell.played_table.connection import ClosedAs, ClosedBySession, Connection
from voicewell.shared.phone_link.audio_frame import AudioFrame
from voicewell.shared.phone_link.messages import (
    Bubble,
    BubbleEnded,
    Corrected,
    EndSession,
    GuestsPhone,
    HostsPhone,
    LineSaved,
    LiveLine,
    LiveLineEnded,
    NameVoice,
    PhoneState,
    TargetLanguageChosen,
    TimingCheck,
    ToPhone,
    ToRecorder,
    VoiceChanged,
    VoiceNamed,
)
from voicewell.shared.phone_link.phones_duties import PhoneRecorder, bubbles_shown
from voicewell.shared.phone_link.reading_rule import read_exactly

# A line a Phone shows: a Saved line, or a Live line still being heard.
type LineShown = LineSaved | LiveLine
# A message about a line a Phone is sent.
type LineSent = LineShown | LiveLineEnded | VoiceChanged


def _lines_shown(received: Iterable[LineSent]) -> tuple[LineShown, ...]:
    """The lines a Phone shows from every line message it was sent so far, in the order they arrived. They are in the
    order said; among lines said at the same moment, Saved lines come first, each kind in the order of its ids."""
    saved: dict[int, LineSaved] = {}
    live: dict[int, LiveLine] = {}
    for line in received:
        match line:
            case LineSaved():
                saved[line.id] = line
                live.pop(line.live_line, None)
            case LiveLine():
                live[line.id] = line
            case LiveLineEnded():
                live.pop(line.id, None)
            case VoiceChanged(was, voice, lines):
                saved = {
                    number: dataclasses.replace(one, voice=voice) if one.voice == was and number in lines else one
                    for number, one in saved.items()
                }
    shown: list[LineShown] = [*saved.values(), *live.values()]
    return tuple(sorted(shown, key=lambda line: (line.said_at, isinstance(line, LiveLine), line.id)))


@dataclass(frozen=True)
class Shown:
    """What a Phone showed from `at`, in seconds on the session's clock from its start, until it next showed something
    else: its Saved and Live lines, in order; the Voice names it was told, by voice number; its Bubbles, in its Target
    language; and the Saved lines and Bubbles, by id, it highlights for a moment as a correction changed them."""

    at: float
    lines: tuple[LineShown, ...]
    names: Mapping[int, str] = field(default_factory=dict)
    bubbles: tuple[Bubble, ...] = ()
    corrected: tuple[int, ...] = ()
    bubbles_corrected: tuple[int, ...] = ()


@dataclass(frozen=True)
class Received:
    """A message a Phone was sent on its text connection, `message`, and `at`, in seconds on the session's clock from
    the session's start, the moment it arrived, as the Phone looked."""

    at: float
    message: ToPhone

    @staticmethod
    def read_message(sent: object) -> ToPhone:
        """`sent`, a message as it was sent, read back as the Phone page reads it, failing on one that is no message."""
        message = read_exactly(json.dumps(sent), ToPhone)
        if message is None:
            raise ValueError(f"{sent} is no message a Phone is sent")
        return typing.cast(ToPhone, message)


class StandInPhone:
    """A Phone played by code, joined to a session's web interface in memory as a Phone page joins it, and reacting as
    the page does: what it can't read it drops, and once either connection is closed it lets go of both. It sends only
    what its Phone recorder's duties allow, and records what it showed, and from when, on the session's clock, starting
    from `told`, the state it was let in with."""

    def __init__(
        self,
        open_at: Callable[[str, TypeAliasType], Awaitable[Connection]],
        text: Connection,
        told: PhoneState,
        now: Callable[[], float],
    ) -> None:
        # Opens a connection at a path under the Session address, which the session sends messages of one type on.
        self._open_at = open_at
        self._text = text
        self._audio: Connection | None = None
        # Its Phone recorder, once it has tapped to record.
        self._recorder: PhoneRecorder | None = None
        self.told = told
        self._now = now
        # What it has shown, and from when, in order: nothing, from when it was let in, at first.
        self._shown: list[Shown] = [Shown(now(), ())]
        # Every message it was sent on its text connection, in arrival order: its state, as it was let in, at first.
        self._received: list[Received] = [Received(self._shown[0].at, told)]

    async def open_audio_at(self, path: str) -> None:
        """Opens this Phone's audio connection at `path`, under the Session address, rather than where its state
        says. One the session refuses is closed by it, which settled() waits for and timing_checks() then reports."""
        self._audio = await self._open_at(path, ToRecorder)

    @property
    def _audio_connection(self) -> Connection:
        assert self._audio is not None, "a Stand-in Phone used its audio connection before opening it"
        return self._audio

    def _session_lost(self) -> ClosedAs | None:
        """How the session closed either of its connections, the text one first as the page hears of it first, or None
        while it has closed neither, having shown each line that has arrived."""
        lost = self._text.closed_as()
        if lost is None:
            self._show(self._text.waiting())
        if lost is None and self._audio is not None:
            lost = self._audio.closed_as()
        return lost

    def _show(self, told: list[object]) -> None:
        """Shows each line, Voice name and Bubble in `told`, what arrived on its text connection since it last looked,
        in order: a voice's name as last told."""
        # The page takes its state only while joining; told it again, it fails, so the Stand-in Phone does too.
        assert not any(isinstance(message, HostsPhone | GuestsPhone) for message in told), (
            f"the session told a Phone its state again: {told}"
        )
        self._received.extend(Received(self._now(), typing.cast(ToPhone, message)) for message in told)
        last = self._shown[-1]
        lines = _lines_shown(
            [
                *last.lines,
                *(each for each in told if isinstance(each, LineSaved | LiveLine | LiveLineEnded | VoiceChanged)),
            ]
        )
        names = {**last.names, **{named.voice: named.name for named in told if isinstance(named, VoiceNamed)}}
        bubbles = bubbles_shown(
            [*last.bubbles, *(message for message in told if isinstance(message, Bubble | BubbleEnded))]
        )
        corrected = tuple(line for message in told if isinstance(message, Corrected) for line in message.lines)
        bubbles_corrected = tuple(one for message in told if isinstance(message, Corrected) for one in message.bubbles)
        if (lines, names, bubbles) != (last.lines, last.names, last.bubbles) or corrected or bubbles_corrected:
            self._shown.append(Shown(self._now(), lines, names, bubbles, corrected, bubbles_corrected))

    @property
    def shown(self) -> tuple[Shown, ...]:
        """What this Phone has shown, and from when, in order, from when it was let in until now, or until it left: it
        shows every line that has arrived by when it last looked, and looks now."""
        self.look()
        return tuple(self._shown)

    @property
    def received(self) -> tuple[Received, ...]:
        """Every message this Phone was sent on its text connection, and when it arrived, in arrival order, from its
        state as it was let in until now, or until it left; it looks now."""
        self.look()
        return tuple(self._received)

    def look(self) -> None:
        """Looks now, unless it has left, showing every line and Bubble that has arrived."""
        if not self.left:
            self._session_lost()

    async def let_go_if_lost(self) -> bool:
        """Whether it has left; once the session has closed either of its connections, it lets go of both, as the
        page does, and has left."""
        if not self.left and self._session_lost() is not None:
            await self.leave()
        return self.left

    async def tap(self, rate: float, at: float) -> None:
        """Taps to record, its mic recording at `rate` from when its own clock read `at`, and says so first."""
        self._recorder, tapped = PhoneRecorder.tap_to_record(rate, at)
        await self._audio_connection.send(tapped)

    async def record(self, samples: array[int]) -> None:
        """Sends `samples`, the next stretch its mic heard, numbered on by its Phone recorder."""
        assert self._recorder is not None, "a Stand-in Phone recorded before it tapped to record"
        self._recorder, first_sample = self._recorder.heard(len(samples))
        if len(samples):
            await self._audio_connection.send(AudioFrame(first_sample, samples))

    def lose(self, count: int) -> None:
        """Numbers on by its Phone recorder the next `count` samples its mic heard, which are lost on the way, as
        Missing audio is, and never arrive."""
        assert self._recorder is not None, "a Stand-in Phone recorded before it tapped to record"
        self._recorder, _ = self._recorder.heard(count)

    async def speak(self, language: str) -> None:
        """Tells the session its reader chose `language` as My language, returning once dealt with; as the page does, it
        keeps the Bubbles it shows."""
        await self._text.send(TargetLanguageChosen(language))
        await self._text.settled()

    async def name_voice(self, voice: int, name: str) -> None:
        """Asks the session, as a person at the Phone would, to give the voice numbered `voice` the Voice name `name`,
        and returns once the session has dealt with it."""
        await self._text.send(NameVoice(voice, name))
        await self._text.settled()

    async def end_session(self) -> None:
        """Asks the session to end for everyone, as a person at the Phone confirming End would, and returns once the
        session has dealt with it."""
        await self._text.send(EndSession())
        await self._text.settled()

    async def answer(self, check: TimingCheck, at: float) -> None:
        """Answers `check`, when its own clock reads `at`."""
        await self._audio_connection.send(PhoneRecorder.answer_timing_check(check, at))

    async def settled(self) -> None:
        """Returns once the session has dealt with everything this Phone has sent on its audio connection so far."""
        await self._audio_connection.settled()

    @property
    def closed(self) -> tuple[ClosedAs, ...]:
        """How the session has closed each of this Phone's connections it has closed, its text connection's first."""
        ends = (self._text, self._audio)
        return tuple(closed for end in ends if end is not None and (closed := end.closed_as()) is not None)

    def timing_checks(self) -> list[TimingCheck]:
        """Every timing check the session has sent this Phone that it hasn't yet collected, in the order sent. Raises
        ClosedBySession once the session has closed either of its connections."""
        if (lost := self._session_lost()) is not None:
            raise ClosedBySession(lost)
        return typing.cast(list[TimingCheck], self._audio_connection.waiting())

    @property
    def left(self) -> bool:
        """Whether this Phone has left."""
        return self._text.let_go

    async def stop_recording(self) -> None:
        """Stops recording, closing its audio connection once the session is done with it, but stays, showing every
        line it is sent, until it leaves."""
        await self._audio_connection.let_go_of()

    async def leave(self) -> None:
        """Leaves as a Phone going away does, closing its audio connection and then its text connection, each once the
        session is done with it."""
        if self._text.closed_as() is None:
            self._show(self._text.waiting())
        if self._audio is not None:
            await self._audio.let_go_of()
        await self._text.let_go_of()
