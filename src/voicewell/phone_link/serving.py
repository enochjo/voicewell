"""Serving Phone connections at the Session app's end: asking the Session app whether each Phone is let in, and
handing it each Recording as it arrives (ADRs 111, 120)."""

import asyncio
import enum
import logging
import secrets
import typing
from collections.abc import AsyncIterator, Coroutine
from typing import Any, Protocol
from urllib.parse import urlencode

from starlette.routing import BaseRoute, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from voicewell.phone_link.audio_frame import AudioFrame
from voicewell.phone_link.closes import SERVER_FAILED, Close
from voicewell.phone_link.messages import (
    RATES,
    READING_LANGUAGES,
    FromPhone,
    FromPhoneOnText,
    ReadingLanguageChosen,
    TappedToRecord,
    TimingCheck,
    TimingCheckAnswered,
    ToPhone,
)
from voicewell.phone_link.paths_and_arrivals import (
    AUDIO_CONNECTION_PATH,
    PHONES_NAME,
    TEXT_CONNECTION_PATH,
    Arrival,
    read_arrival,
)
from voicewell.phone_link.reading_rule import as_sent, read_exactly

log = logging.getLogger(__name__)


class Admission(enum.Enum):
    """The Session app's answer about a Phone that connects: let in, or refused. What it is let in as, it is told by
    the Session app itself."""

    LET_IN = enum.auto()
    REFUSED = enum.auto()


class Phone(Protocol):
    """One Phone in the session, as the Session app reaches it through the Phone link."""

    @property
    def audio_path(self) -> str:
        """Where this Phone alone opens its audio connection, under the Session address, once it is let in."""
        ...

    def tell(self, message: ToPhone) -> None:
        """Sends `message` to this Phone, over its text connection, after everything told it before, without waiting
        for it to arrive, so a slow Phone holds nothing up. Once the Phone has gone, nothing told it reaches it."""
        ...

    async def told_all(self) -> None:
        """Returns once everything told this Phone so far has been sent to it, or it has gone."""
        ...


def _read_from_phone(text: str) -> FromPhone | None:
    # Anything else a Phone sends as text, JSON or not, is no message the Phone link defines, and is dropped.
    return typing.cast(FromPhone | None, read_exactly(text, FromPhone))


class Recording:
    """One Phone's Recording as it arrives, from the tap to record until the Phone goes away: its Phone's name, its
    rate, the time on the Phone's own clock at its first sample, its stretches of audio in the order heard, and the
    Phone's answers to the timing checks it is sent."""

    def __init__(self, name: str, tapped: TappedToRecord, websocket: WebSocket) -> None:
        # The name its Phone gave on its audio connection's path, or, as a Phone page gives none, one made for it: a
        # name no other Recording in the session has.
        self.name = name
        # The rate the Phone records at, in samples a second, and when its own clock heard the first sample, in
        # seconds, as its TappedToRecord states them.
        self.rate = int(tapped.rate)
        self.at = tapped.at
        self._websocket = websocket

    async def __aiter__(self) -> AsyncIterator[AudioFrame | TimingCheckAnswered]:
        """Each stretch of the Recording and each answer to a timing check, in the order they arrive, ending when the
        Phone's audio connection does."""
        while True:
            message = await self._websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes") is not None:
                yield AudioFrame.read(message["bytes"])
            elif message.get("text") is not None and isinstance(
                answer := _read_from_phone(message["text"]), TimingCheckAnswered
            ):
                yield answer

    async def check_timing(self, number: int) -> None:
        """Sends the Phone a TimingCheck numbered `number`, whose answer arrives among the Recording's stretches."""
        await self._websocket.send_json(as_sent(TimingCheck(number)))


class PhoneJobs(Protocol):
    """The jobs the Session app offers the Phone link, handed to it when it is built (ADR 111): the one question about
    each Phone that connects, that a Phone let in has left, hearing each Recording, and what a Phone let in sends on its
    text connection."""

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Whether the Phone arriving with `arrival` is let in or refused. The Session app tells a Phone it lets in
        its state first, then may tell it other things, through `phone` from this call on, until `left` is called with
        it, and tells a refused one nothing.
        """
        ...

    def left(self, phone: Phone) -> None:
        """The Phone let in as `phone` has left: its text connection has ended, so nothing more reaches it. Called
        once for each Phone let in, after its admission."""
        ...

    async def record(self, recording: Recording) -> None:
        """Hears `recording`, one let-in Phone's audio from its tap to record, returning once the Recording ends."""
        ...

    async def lost(self) -> None:
        """Returns once the session is lost, and never otherwise."""
        ...

    def heard_from(self, phone: Phone, message: FromPhoneOnText) -> None:
        """The Phone let in as `phone` sent `message` on its text connection, a Reading language chosen always one of
        READING_LANGUAGES. Called in the order its messages arrive, between its admission and `left`."""
        ...


class _TextConnection:
    def __init__(self, websocket: WebSocket, audio_key: str) -> None:
        self._websocket = websocket
        self.audio_path = f"{AUDIO_CONNECTION_PATH}?{urlencode({'key': audio_key})}"
        self._told: asyncio.Queue[ToPhone] = asyncio.Queue()
        # Whether the Phone has gone, so nothing more told it is kept to send.
        self._gone = False

    def tell(self, message: ToPhone) -> None:
        if not self._gone:
            self._told.put_nowait(message)

    async def told_all(self) -> None:
        await self._told.join()

    async def send_told(self) -> None:
        """Sends everything told, in order, as it is told, until the Phone goes away; then lets go of whatever is
        still to send, so nobody waits for it."""
        try:
            while True:
                message = await self._told.get()
                try:
                    await self._websocket.send_json(as_sent(message))
                except WebSocketDisconnect:
                    # The Phone went away; its text connection's reading hears of it and says it left.
                    return
                finally:
                    self._told.task_done()
        finally:
            self._gone = True
            while not self._told.empty():
                self._told.get_nowait()
                self._told.task_done()


def phone_connections(jobs: PhoneJobs) -> list[BaseRoute]:
    """The routes of the session's web interface where Phones connect: each text connection at the path an Arrival
    gives, and each audio connection at the path its Phone's audio_path gives.

    Each Phone that connects on its text connection is asked about through `jobs`, once. One refused is closed as
    NOT_LET_IN. One let in stays connected until it goes, each message it sends there handed to `jobs`
    as it arrives, and `jobs` is then told it left. On its audio connection,
    everything before its TappedToRecord is dropped, and from then on its Recording is handed to `jobs` to hear, as it
    arrives, named as a Phone that names itself names it, or by a name made for it. An audio connection at any other key, or naming its
    Recording as an earlier audio connection did, is closed as NOT_LET_IN, and so is one whose TappedToRecord states a
    rate not in RATES, with one App log entry naming its Recording and the rate. Once the session is lost, as `jobs` says,
    every connection is dropped, those opened later too (ADR 120).
    """
    audio_keys: set[str] = set()
    # Every name a Recording has been given, so none is given twice.
    names: set[str] = set()

    async def serve_text(websocket: WebSocket) -> None:
        await websocket.accept()
        await _unless_lost(jobs, websocket, talk(websocket))

    async def serve_audio(websocket: WebSocket) -> None:
        await websocket.accept()
        await _unless_lost(jobs, websocket, record(websocket))

    async def talk(websocket: WebSocket) -> None:
        audio_key = secrets.token_urlsafe(16)
        phone = _TextConnection(websocket, audio_key)
        admission = await jobs.admit(read_arrival(websocket.query_params), phone)
        if admission is Admission.REFUSED:
            await websocket.close(Close.NOT_LET_IN.value)
            return
        audio_keys.add(audio_key)
        sending = asyncio.create_task(phone.send_told())
        try:
            while True:
                # Anything else a Phone sends there, JSON or not, is no message the Phone link defines, and is dropped.
                message = read_exactly(await websocket.receive_text(), FromPhoneOnText)
                # Nor is a Reading language not offered, so a Phone can't have the session pay to translate into it.
                if isinstance(message, ReadingLanguageChosen) and message.language not in READING_LANGUAGES:
                    message = None
                if message is not None:
                    jobs.heard_from(phone, typing.cast(FromPhoneOnText, message))
        except WebSocketDisconnect:
            # The Phone went away; nothing of it is kept.
            return
        finally:
            sending.cancel()
            jobs.left(phone)

    async def record(websocket: WebSocket) -> None:
        name = websocket.query_params.get(PHONES_NAME) or secrets.token_urlsafe(8)
        if websocket.query_params.get("key") not in audio_keys or name in names:
            await websocket.close(Close.NOT_LET_IN.value)
            return
        names.add(name)
        # Audio before the tap is never heard (story 5 of #58), so it is dropped unread.
        tapped = None
        while tapped is None:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") is not None and isinstance(
                read := _read_from_phone(message["text"]), TappedToRecord
            ):
                tapped = read
        if tapped.rate not in RATES:
            log.warning(
                "The Recording of %s is refused: it states a rate of %s samples a second", name, f"{tapped.rate:,}"
            )
            await websocket.close(Close.NOT_LET_IN.value)
            return
        await jobs.record(Recording(name, tapped, websocket))

    return [WebSocketRoute(TEXT_CONNECTION_PATH, serve_text), WebSocketRoute(AUDIO_CONNECTION_PATH, serve_audio)]


async def _unless_lost(jobs: PhoneJobs, websocket: WebSocket, serving: Coroutine[Any, Any, None]) -> None:
    """Serves the accepted `websocket` with `serving` until it is done, unless the session is lost first, when serving
    stops and the connection is dropped. Serving runs in the connection's own task, so connections are dealt with in
    the order their messages arrive."""
    connection = asyncio.current_task()
    assert connection is not None
    lost = False

    async def watch() -> None:
        nonlocal lost
        await jobs.lost()
        lost = True
        connection.cancel()

    watching = asyncio.create_task(watch())
    try:
        await serving
    except asyncio.CancelledError:
        if not lost:
            raise
        connection.uncancel()
        await websocket.close(SERVER_FAILED)
    finally:
        watching.cancel()
