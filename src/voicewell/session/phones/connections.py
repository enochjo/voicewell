import asyncio
import logging
import secrets
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable

from starlette.routing import BaseRoute, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect, WebSocketDisconnected

from voicewell.session.phones import Phones
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    NOT_LET_IN,
    TEXT_PATH,
    TappedToRecord,
    TimingCheck,
    TimingCheckAnswered,
    ToPhone,
    ToRecorder,
    read_arrival,
    read_from_phone,
    read_tap,
    read_timing_answer,
    sound_heard,
)
from voicewell.shared.wire import written

log = logging.getLogger(__name__)


async def _sent(websocket: WebSocket, message: ToPhone | ToRecorder) -> bool:
    try:
        await websocket.send_text(written(message))
    except (WebSocketDisconnect, WebSocketDisconnected):
        return False
    return True


async def _refuse(websocket: WebSocket) -> None:
    try:
        await websocket.close(NOT_LET_IN)
    except WebSocketDisconnect:
        return


class ArrivingRecording:
    def __init__(self, name: str, tapped: TappedToRecord, websocket: WebSocket) -> None:
        self.name = name
        self.rate = tapped.rate
        self.at = tapped.at
        self._websocket = websocket
        self._samples: int | None = None

    def followed_by(self, tapped: TappedToRecord) -> None:
        self._samples = max(0, round((tapped.at - self.at) * self.rate))

    async def __aiter__(self) -> AsyncIterator[array[int] | TimingCheckAnswered]:
        taken = 0
        while self._samples is None or taken < self._samples:
            message = await self._websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes") is not None:
                sound = sound_heard(message["bytes"])
                yield sound if self._samples is None else sound[: max(0, self._samples - taken)]
                taken += len(sound)
            elif (answer := read_timing_answer(message["text"])) is not None:
                yield answer

    async def check_timing(self, number: int) -> None:
        await _sent(self._websocket, TimingCheck(number))


class _TextConnection:
    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self.audio_key = secrets.token_urlsafe(16)
        self._told: asyncio.Queue[ToPhone] = asyncio.Queue()
        self._gone = False

    def tell(self, message: ToPhone) -> None:
        if not self._gone:
            self._told.put_nowait(message)

    async def told_all(self) -> None:
        await self._told.join()

    async def send_told(self) -> None:
        try:
            while True:
                message = await self._told.get()
                try:
                    if not await _sent(self._websocket, message):
                        return
                finally:
                    self._told.task_done()
        finally:
            self._gone = True
            while not self._told.empty():
                self._told.get_nowait()
                self._told.task_done()


class _Doors:
    def __init__(self, phones: Phones, record: Callable[[ArrivingRecording], Awaitable[None]]) -> None:
        self._phones = phones
        self._record = record
        self._audio_keys: set[str] = set()
        self._names: set[str] = set()
        self._recordings: dict[str, ArrivingRecording] = {}

    async def talk(self, websocket: WebSocket) -> None:
        await websocket.accept()
        phone = _TextConnection(websocket)
        try:
            arrived = read_arrival(await websocket.receive_text())
        except WebSocketDisconnect:
            return
        if arrived is None or not await self._phones.let_in(arrived.key, phone):
            await _refuse(websocket)
            return
        self._audio_keys.add(phone.audio_key)
        try:
            async with asyncio.TaskGroup() as talking:
                sending = talking.create_task(phone.send_told())
                await self._hear_until_gone(phone, websocket)
                sending.cancel()
        finally:
            self._phones.left(phone)

    async def _hear_until_gone(self, phone: _TextConnection, websocket: WebSocket) -> None:
        try:
            while True:
                message = read_from_phone(await websocket.receive_text())
                if message is not None:
                    self._phones.heard_from(phone, message)
        except WebSocketDisconnect:
            return

    async def hear(self, websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            tapped = read_tap(await websocket.receive_text())
        except WebSocketDisconnect:
            return
        if (
            tapped is None
            or tapped.audio_key not in self._audio_keys
            or (name := tapped.name or secrets.token_urlsafe(8)) in self._names
        ):
            log.warning("A Recording is refused, as its first message doesn't let it in")
            await _refuse(websocket)
            return
        self._names.add(name)
        if (last := self._recordings.get(tapped.audio_key)) is not None:
            last.followed_by(tapped)
        recording = self._recordings[tapped.audio_key] = ArrivingRecording(name, tapped, websocket)
        await self._record(recording)


def phone_connections(phones: Phones, record: Callable[[ArrivingRecording], Awaitable[None]]) -> list[BaseRoute]:
    doors = _Doors(phones, record)
    return [WebSocketRoute(TEXT_PATH, doors.talk), WebSocketRoute(AUDIO_PATH, doors.hear)]
