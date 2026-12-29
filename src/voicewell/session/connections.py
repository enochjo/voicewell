import asyncio
import logging
import secrets
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from contextlib import contextmanager

from starlette.routing import BaseRoute, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect, WebSocketDisconnected

from voicewell.session.listener import RecordingId
from voicewell.session.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    TappedToRecord,
    ToPhone,
    read_arrival,
    read_from_phone,
    read_tap,
    sound_heard,
)
from voicewell.session.phones import Phones
from voicewell.shared.tasks import first_done
from voicewell.shared.wire import written

log = logging.getLogger(__name__)


class ArrivingRecording:
    def __init__(self, recording_id: RecordingId, tapped: TappedToRecord, websocket: WebSocket) -> None:
        self.id = recording_id
        self.rate = tapped.rate
        self.at = tapped.at
        self._websocket = websocket
        self._samples: int | None = None

    def followed_by(self, tapped: TappedToRecord) -> None:
        self._samples = max(0, round((tapped.at - self.at) * self.rate))

    async def __aiter__(self) -> AsyncIterator[array[int]]:
        taken = 0
        async for sent in self._websocket.iter_bytes():
            sound = sound_heard(sent)
            yield sound if self._samples is None else sound[: max(0, self._samples - taken)]
            taken += len(sound)
            if self._samples is not None and taken >= self._samples:
                return


class _TextConnection:
    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self.audio_key = secrets.token_urlsafe(16)
        self._told: asyncio.Queue[ToPhone] = asyncio.Queue()
        self._gone = asyncio.Event()

    def tell(self, message: ToPhone) -> None:
        self._told.put_nowait(message)

    async def told_all(self) -> None:
        await first_done(self._told.join(), self._gone.wait())

    async def send_told(self) -> None:
        try:
            with _until_it_closes():
                while True:
                    message = await self._told.get()
                    await self._websocket.send_text(written(message))
                    self._told.task_done()
        finally:
            self._gone.set()


class _Doors:
    def __init__(self, phones: Phones, record: Callable[[ArrivingRecording], Awaitable[None]]) -> None:
        self._phones = phones
        self._record = record
        self._last_recordings: dict[str, ArrivingRecording | None] = {}

    async def talk(self, websocket: WebSocket) -> None:
        with _until_it_closes():
            await websocket.accept()
            phone = _TextConnection(websocket)
            arrived = read_arrival(await websocket.receive_text())
            if arrived is None or not await self._phones.let_in(arrived.key, phone):
                await websocket.close()
                return
            await self._talk(phone, websocket)

    async def _talk(self, phone: _TextConnection, websocket: WebSocket) -> None:
        self._last_recordings[phone.audio_key] = None
        try:
            async with asyncio.TaskGroup() as talking:
                sending = talking.create_task(phone.send_told())
                async for text in websocket.iter_text():
                    message = read_from_phone(text)
                    if message is not None:
                        self._phones.heard_from(phone, message)
                sending.cancel()
        finally:
            self._phones.left(phone)

    async def hear(self, websocket: WebSocket) -> None:
        with _until_it_closes():
            await websocket.accept()
            tapped = read_tap(await websocket.receive_text())
            if tapped is None or tapped.audio_key not in self._last_recordings:
                log.warning("A Recording is refused, as its first message doesn't let it in")
                await websocket.close()
                return
            last = self._last_recordings[tapped.audio_key]
            if last is not None:
                last.followed_by(tapped)
            recording_id = RecordingId(tapped.audio_key, 1 if last is None else last.id.number + 1)
            recording = self._last_recordings[tapped.audio_key] = ArrivingRecording(recording_id, tapped, websocket)
            await self._record(recording)


def phone_connections(phones: Phones, record: Callable[[ArrivingRecording], Awaitable[None]]) -> list[BaseRoute]:
    doors = _Doors(phones, record)
    return [WebSocketRoute(TEXT_PATH, doors.talk), WebSocketRoute(AUDIO_PATH, doors.hear)]


@contextmanager
def _until_it_closes() -> Generator[None, None, None]:
    try:
        yield
    except (WebSocketDisconnect, WebSocketDisconnected):
        return
