"""Playing one Test clip through a whole session on the Mac (spec #58): the session put together as every session is,
on the stepped clock on the audio's own time, with the clip's simulated Phones entering it through the Phone link
exactly as Phones do."""

import asyncio
import json
import math
import zlib
from array import array
from typing import Any

import numpy as np
from starlette.applications import Starlette
from starlette.types import Message

from voicewell.bench.replaying.test_clip_set import PHONE_RATE, SimulatedPhone, Span, TestClip
from voicewell.clock import SteppedClock
from voicewell.hearing import Listener
from voicewell.phone_link import (
    ArrivalWithHostPass,
    ArrivalWithInvite,
    AudioFrame,
    TappedToRecord,
    TimingCheckAnswered,
    as_sent,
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

    The session's clock runs on the clip's own time, as the first Phone hears it. The first Phone arrives as the Host's
    Phone with a Host pass, and each other Phone with the invite the Host's Phone is told. Each taps to record when
    the clip says, sends its audio on its own made-up clock every tenth of a second, never sending its Missing audio,
    and answers each timing check from its own clock after a round trip drawn from `round_trip_seconds`. Every Phone
    leaves at the clip's end.
    """
    clock = SteppedClock()
    session = SessionApp(listener, clock, ENGLISH)
    web = Starlette(routes=phone_connections(session))
    connections: list[_Connection] = []
    tapped: list[str] = []
    try:
        hosts_phone = await _Connection.open(web, ArrivalWithHostPass(await session.give_host_pass()).path)
        connections.append(hosts_phone)
        told = await hosts_phone.told()
        audio_paths = [told["audio_path"]]
        for _ in clip.phones[1:]:
            guests_phone = await _Connection.open(web, ArrivalWithInvite(told["invite"]).path)
            connections.append(guests_phone)
            audio_paths.append((await guests_phone.told())["audio_path"])
        phones = []
        for simulated, path in zip(clip.phones, audio_paths, strict=True):
            connection = await _Connection.open(web, path)
            connections.append(connection)
            phones.append(_Playing(simulated, connection, round_trip_seconds, f"{clip.name} {simulated.name}", tapped))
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
    finally:
        for connection in connections:
            await connection.close()
    return await session.transcript_so_far(), tuple(tapped)


class _Playing:
    """One simulated Phone as it plays: tapping, sending what it has heard, and answering timing checks."""

    def __init__(
        self, phone: SimulatedPhone, connection: "_Connection", round_trip: Span, name: str, tapped: list[str]
    ) -> None:
        self._phone = phone
        # Every Phone's name once it taps, in order.
        self._tapped = tapped
        self._connection = connection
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
            await self._connection.send_json(as_sent(TappedToRecord(PHONE_RATE, self._phone.taps_at_s)))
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
            await self._connection.send_bytes(AudioFrame(self._sent + int(first), samples).written())
        self._sent = heard
        due = [answer for at, answer in self._answers if at <= now]
        self._answers = [(at, answer) for at, answer in self._answers if at > now]
        for answer in due:
            await self._connection.send_json(as_sent(answer))

    async def answer_timing_checks(self, now: float) -> None:
        """Answers every timing check the session has sent by `now`, each arriving back after its own round trip."""
        await self._connection.settled()
        for check in self._connection.waiting():
            round_trip = float(self._random.uniform(*self._round_trip))
            answered_at = now + float(self._random.uniform(0, round_trip))
            self._answers.append(
                (now + round_trip, TimingCheckAnswered(check["number"], self._phone.clock(answered_at)))
            )


class _Connection:
    """One connection a Phone opens to the session's web interface at a path, made in this event loop as a Phone's
    browser makes it. Closing it closes it as a Phone going away does, once the session is done with it."""

    def __init__(self, web: Starlette, path: str) -> None:
        address, _, query = path.partition("?")
        self._scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "server": ("session.voicewell.bench", 443),
            "client": ("simulated-phone", 1),
            "root_path": "",
            "path": address,
            "raw_path": address.encode(),
            "query_string": query.encode(),
            "headers": [],
            "subprotocols": [],
        }
        self._web = web
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        self._serving: asyncio.Task[None] | None = None
        # Whether the session has taken a message it may not yet have dealt with: it has once it asks for the next.
        self._session_dealing = False

    @classmethod
    async def open(cls, web: Starlette, path: str) -> "_Connection":
        connection = cls(web, path)
        await connection._to_session.put({"type": "websocket.connect"})
        connection._serving = asyncio.create_task(
            connection._web(connection._scope, connection._receive, connection._from_session.put)
        )
        assert (await connection._from_session.get())["type"] == "websocket.accept"
        return connection

    async def _receive(self) -> Message:
        if self._session_dealing:
            self._to_session.task_done()
        message = await self._to_session.get()
        self._session_dealing = True
        return message

    async def told(self) -> Any:
        """The next message the session sends, which a Phone let in is always sent."""
        message = await self._from_session.get()
        assert message["type"] == "websocket.send", f"a simulated Phone wasn't let in: {message}"
        return json.loads(message["text"])

    def waiting(self) -> list[Any]:
        """Every message the session has sent and the Phone hasn't yet read."""
        messages = []
        while not self._from_session.empty():
            messages.append(json.loads(self._from_session.get_nowait()["text"]))
        return messages

    async def settled(self) -> None:
        """Returns once the session has dealt with everything sent on this connection so far."""
        await self._to_session.join()

    async def send_json(self, message: dict[str, object]) -> None:
        await self._to_session.put({"type": "websocket.receive", "text": json.dumps(message)})

    async def send_bytes(self, data: bytes) -> None:
        await self._to_session.put({"type": "websocket.receive", "bytes": data})

    async def close(self) -> None:
        await self._to_session.put({"type": "websocket.disconnect", "code": 1000})
        assert self._serving is not None
        await self._serving
