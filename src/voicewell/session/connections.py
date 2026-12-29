import asyncio
import logging
import secrets
from collections.abc import Awaitable, Callable, Generator
from contextlib import contextmanager

from starlette.routing import BaseRoute, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect, WebSocketDisconnected

from voicewell.session.hearing import Hearing
from voicewell.session.ids import AudioKey
from voicewell.session.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    ToPhone,
    read_arrival,
    read_from_phone,
    read_tap,
    sound_heard,
)
from voicewell.session.phones import Phones
from voicewell.session.taps import Taps
from voicewell.shared.tasks import first_done
from voicewell.shared.wire import Unreadable, written

log = logging.getLogger(__name__)


class _TextConnection:
    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self.audio_key = AudioKey(secrets.token_urlsafe(16))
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
    def __init__(self, begun: Callable[[], Awaitable[Phones]], hearing: Hearing) -> None:
        self._begun = begun
        self._hearing = hearing
        self._taps = Taps()

    async def talk(self, websocket: WebSocket) -> None:
        with _until_it_closes():
            await websocket.accept()
            phone = _TextConnection(websocket)
            arrived = read_arrival(await websocket.receive_text())
            phones = await self._begun()
            if isinstance(arrived, Unreadable) or not phones.let_in(arrived.key, phone):
                await websocket.close()
                return
            self._taps.let_in(phone.audio_key)
            try:
                await _talk(phone, websocket, phones)
            finally:
                phones.left(phone)

    async def hear(self, websocket: WebSocket) -> None:
        with _until_it_closes():
            await websocket.accept()
            tapped = read_tap(await websocket.receive_text())
            recording = None if isinstance(tapped, Unreadable) else self._taps.tapped(tapped)
            if isinstance(tapped, Unreadable) or recording is None:
                log.warning("A Recording is refused, as its first message doesn't let it in")
                await websocket.close()
                return
            try:
                async for sent in websocket.iter_bytes():
                    self._hearing.arrived(recording.id, recording.takes(sound_heard(sent)), rate=tapped.rate)
                    if recording.is_whole:
                        return
            finally:
                self._hearing.leave(recording.id)


async def _talk(phone: _TextConnection, websocket: WebSocket, phones: Phones) -> None:
    async with asyncio.TaskGroup() as talking:
        sending = talking.create_task(phone.send_told())
        async for text in websocket.iter_text():
            message = read_from_phone(text)
            if not isinstance(message, Unreadable):
                phones.heard_from(phone, message)
        sending.cancel()


def phone_connections(begun: Callable[[], Awaitable[Phones]], hearing: Hearing) -> list[BaseRoute]:
    doors = _Doors(begun, hearing)
    return [WebSocketRoute(TEXT_PATH, doors.talk), WebSocketRoute(AUDIO_PATH, doors.hear)]


@contextmanager
def _until_it_closes() -> Generator[None, None, None]:
    try:
        yield
    except (WebSocketDisconnect, WebSocketDisconnected):
        return
