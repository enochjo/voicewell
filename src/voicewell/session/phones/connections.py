"""The two web connections of each Phone: whether it is let in, what it says, what it is told and each Recording it makes."""

import asyncio
import logging
import secrets
from array import array
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

from starlette.routing import BaseRoute, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from voicewell.session.phones import Phones
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    NOT_LET_IN,
    TEXT_PATH,
    Arrived,
    TappedToRecord,
    TimingCheck,
    TimingCheckAnswered,
    ToPhone,
    read_from_phone,
    read_from_recorder,
    sound_heard,
)
from voicewell.shared.wire import written

log = logging.getLogger(__name__)


class ArrivingRecording:
    """One Phone's Recording as it arrives on its audio connection, `websocket`, from `tapped` until the connection closes or
    all its Phone heard before it tapped again is here, under a `name` no other in the session has."""

    def __init__(self, name: str, tapped: TappedToRecord, websocket: WebSocket) -> None:
        self.name = name
        # The rate the Phone records at, in samples a second, and what its own clock read at the first sample, in seconds.
        self.rate = tapped.rate
        self.at = tapped.at
        self._websocket = websocket
        # How many samples it has in all, once its Phone has tapped again.
        self._samples: int | None = None

    def followed_by(self, tapped: TappedToRecord) -> None:
        """Its Phone tapped again, as `tapped` says. A Phone makes one Recording at a time, so this one holds what was heard
        before then, which may still be on its way, and nothing after, so no Phone is ever heard twice."""
        self._samples = max(0, round((tapped.at - self.at) * self.rate))

    async def __aiter__(self) -> AsyncIterator[array[int] | TimingCheckAnswered]:
        """Each stretch of its sound and each answer to a timing check, in the order they arrive."""
        taken = 0
        while self._samples is None or taken < self._samples:
            message = await self._websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes") is not None:
                sound = sound_heard(message["bytes"])
                yield sound if self._samples is None else sound[: max(0, self._samples - taken)]
                taken += len(sound)
            elif message.get("text") is not None and isinstance(
                answer := read_from_recorder(message["text"]), TimingCheckAnswered
            ):
                yield answer

    async def check_timing(self, number: int) -> None:
        """Sends the Phone a timing check numbered `number`, whose answer arrives among its sound."""
        await self._websocket.send_text(written(TimingCheck(number)))


class _TextConnection:
    # A Phone, as `Phones` reaches it over its text connection.

    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self.audio_key = secrets.token_urlsafe(16)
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
                    await self._websocket.send_text(written(message))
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


def phone_connections(
    phones: Phones, record: Callable[[ArrivingRecording], Coroutine[Any, Any, None]]
) -> list[BaseRoute]:
    """The routes where Phones reach the session: each lets a Phone in to `phones` and passes on what it says, or has `record`
    hear a Recording until it ends. A connection whose first message doesn't let it in is closed with NOT_LET_IN."""
    audio_keys: set[str] = set()
    # Every name a Recording has been given, so none is given twice.
    names: set[str] = set()
    # The last Recording started with each audio key.
    recordings: dict[str, ArrivingRecording] = {}

    async def talk(websocket: WebSocket) -> None:
        await websocket.accept()
        phone = _TextConnection(websocket)
        try:
            first = read_from_phone(await websocket.receive_text())
        except WebSocketDisconnect:
            return
        if not isinstance(first, Arrived) or not await phones.let_in(first.key, phone):
            await websocket.close(NOT_LET_IN)
            return
        audio_keys.add(phone.audio_key)
        sending = asyncio.create_task(phone.send_told())
        try:
            while True:
                message = read_from_phone(await websocket.receive_text())
                if message is not None:
                    phones.heard_from(phone, message)
        except WebSocketDisconnect:
            # The Phone went away; nothing of it is kept.
            return
        finally:
            sending.cancel()
            phones.left(phone)

    async def hear(websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            tapped = read_from_recorder(await websocket.receive_text())
        except WebSocketDisconnect:
            return
        if (
            not isinstance(tapped, TappedToRecord)
            or tapped.audio_key not in audio_keys
            or (name := tapped.name or secrets.token_urlsafe(8)) in names
        ):
            log.warning("A Recording is refused, as its first message doesn't let it in")
            await websocket.close(NOT_LET_IN)
            return
        names.add(name)
        if (last := recordings.get(tapped.audio_key)) is not None:
            last.followed_by(tapped)
        recording = recordings[tapped.audio_key] = ArrivingRecording(name, tapped, websocket)
        await record(recording)

    return [WebSocketRoute(TEXT_PATH, talk), WebSocketRoute(AUDIO_PATH, hear)]
