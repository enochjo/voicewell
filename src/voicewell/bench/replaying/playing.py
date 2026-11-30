"""Playing one Test clip through a whole session on the Mac (spec #58): the session put together as every session is,
on the stepped clock on the audio's own time, with the clip's simulated Phones played by Stand-in Phones, which enter it
through the Phone link exactly as Phones do."""

import math
import zlib
from array import array

import numpy as np
from starlette.applications import Starlette

from voicewell.bench.replaying.test_clip_set import PHONE_RATE, SimulatedPhone, Span, TestClip
from voicewell.clock import SteppedClock
from voicewell.hearing import Listener
from voicewell.phone_link import (
    AudioFrame,
    StandInPhone,
    StandInPhones,
    TappedToRecord,
    TimingCheckAnswered,
    phone_connections,
)
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.transcript import SavedLine

# How often each simulated Phone sends what it has heard since it last sent, in seconds, as a Phone page does.
SENDS_EVERY_SECONDS = 0.1


async def play(
    clip: TestClip, listener: Listener, round_trip_seconds: Span
) -> tuple[tuple[SavedLine, ...], tuple[str, ...]]:
    """The Transcript of a session that hears `clip` through `listener`, from the clip's start to its end, and the
    names of the clip's Phones in the order they tapped to record.

    The session's clock runs on the clip's own time, as the first Phone hears it. The clip's Phones are seated as
    Stand-in Phones, the first as the Host's Phone. Each taps to record when the clip says, sends its audio on
    its own made-up clock every tenth of a second, never sending its Missing audio, and answers each timing check from
    its own clock after a round trip drawn from `round_trip_seconds`. Every Phone leaves at the clip's end.
    """
    clock = SteppedClock()
    session = SessionApp(listener, clock, ENGLISH)
    tapped: list[str] = []
    async with StandInPhones(Starlette(routes=phone_connections(session))) as stand_ins:
        seated = await stand_ins.seat(await session.give_host_pass(), len(clip.phones))
        phones = [
            _Playing(simulated, stand_in, round_trip_seconds, f"{clip.name} {simulated.name}", tapped)
            for simulated, stand_in in zip(clip.phones, seated, strict=True)
        ]
        # The first Phone records the whole clip from its start, on the clip's own clock.
        end = phones[0].seconds
        now, sends = 0.0, 0
        while now <= end:
            for phone in phones:
                await phone.catch_up(sends * SENDS_EVERY_SECONDS, now)
            for phone in phones:
                await phone.answer_timing_checks(now)
            then = min([(sends + 1) * SENDS_EVERY_SECONDS, *(phone.next_answer for phone in phones)])
            if then == (sends + 1) * SENDS_EVERY_SECONDS:
                sends += 1
            await clock.sleep(then - now)
            now = then
    return await session.transcript_so_far(), tuple(tapped)


class _Playing:
    """One simulated Phone as its Stand-in Phone plays it: tapping, sending what it has heard, and answering timing
    checks."""

    def __init__(
        self, phone: SimulatedPhone, stand_in: StandInPhone, round_trip: Span, name: str, tapped: list[str]
    ) -> None:
        self._phone = phone
        # Every Phone's name once it taps, in order.
        self._tapped = tapped
        self._stand_in = stand_in
        self._round_trip = round_trip
        self._random = np.random.default_rng(zlib.crc32(name.encode()))
        self._audio = phone.audio()
        self._sent = 0
        # Each timing check's answer, by when it arrives at the session.
        self._answers: list[tuple[float, TimingCheckAnswered]] = []

    @property
    def next_answer(self) -> float:
        """When the next answer to a timing check arrives at the session, or never."""
        return min((at for at, _ in self._answers), default=math.inf)

    @property
    def seconds(self) -> float:
        """How long the Phone recorded, in seconds of its own clock."""
        return len(self._audio) / PHONE_RATE

    async def catch_up(self, sent_at: float, now: float) -> None:
        """Taps once the clip reaches its tap by the latest send, at `sent_at`, then sends everything heard since,
        up to then, but its Missing audio; and every answer to a timing check that has arrived by `now`."""
        if sent_at < self._phone.joins_at_s:
            return
        if self._phone.name not in self._tapped:
            self._tapped.append(self._phone.name)
            await self._stand_in.send(TappedToRecord(PHONE_RATE, self._phone.taps_at_s))
        heard = min(len(self._audio), self._phone.samples_heard_by(sent_at))
        sending = np.ones(heard - self._sent, dtype=bool)
        for start_s, end_s in self._phone.missing:
            sending[
                max(0, round(start_s * PHONE_RATE) - self._sent) : max(0, round(end_s * PHONE_RATE) - self._sent)
            ] = False
        # Each run of samples sent, as one stretch of the Recording.
        edges = np.flatnonzero(np.diff(np.concatenate([[False], sending, [False]]).astype(int)))
        for first, after in zip(edges[::2], edges[1::2], strict=True):
            samples = array("h", self._audio[self._sent + first : self._sent + after].tobytes())
            await self._stand_in.send(AudioFrame(self._sent + int(first), samples))
        self._sent = heard
        due = [answer for at, answer in self._answers if at <= now]
        self._answers = [(at, answer) for at, answer in self._answers if at > now]
        for answer in due:
            await self._stand_in.send(answer)

    async def answer_timing_checks(self, now: float) -> None:
        """Answers every timing check the session has sent by `now`, each arriving back after its own round trip."""
        await self._stand_in.settled()
        for check in self._stand_in.timing_checks():
            round_trip = float(self._random.uniform(*self._round_trip))
            answered_at = now + float(self._random.uniform(0, round_trip))
            self._answers.append((now + round_trip, TimingCheckAnswered(check.number, self._phone.clock(answered_at))))
