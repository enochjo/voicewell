import asyncio
import functools
import itertools
import json
import subprocess
from abc import ABC, abstractmethod
from array import array
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, TypedDict
from urllib.parse import urlencode

import httpx2
from starlette.applications import Starlette
from starlette.requests import HTTPConnection, Request
from starlette.responses import FileResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from voicewell.faked_voicewell.held_phone import CLOCK_HIGH, SHOWS_WITHIN_SECONDS, NotOnTheScreen
from voicewell.faked_voicewell.someone import PHONE_COOKIE, Someone
from voicewell.faked_voicewell.what_is_said import MISHEARD_AS
from voicewell.hosting.groups import Group, Groups
from voicewell.played_phone import Phone
from voicewell.session.ids import AudioKey
from voicewell.session.listener import RATE
from voicewell.session.listener.fake import Said, nth_recording
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import EnrolledVoice, KeepVoice, VoiceId

_SPEAKS_AFTER_SECONDS = 2.0
_LOUDNESS = 0.1
_STEADY_SOUND = 3000
OWNER = "owner"

_AS = "/faked/as/"
_FAKES: Mapping[str, Path] = {
    f"/faked/{file}": Path(__file__).with_name(file)
    for file in ("google.js", "mic.js", "things.js", "copied.js", "no_storage.js", "mic_refused_once.js")
}


class _Measured(TypedDict):
    id: str
    says: str
    left: float
    top: float
    right: float
    bottom: float


class Words(_Measured):
    kind: Literal["words"]
    lines: list[float]


class Part(_Measured):
    kind: Literal["control", "icon", "surface"]


@dataclass(frozen=True)
class Shown:
    opened: float
    things: Sequence[Words | Part]


class _PagePhone:
    def __init__(self, name: str) -> None:
        self.name = name
        self.is_cut_off = False
        self.connections: set[Send] = set()
        self.keeps = True
        self.allows_mic = True
        self.loads_google = True
        self.copied = ""
        self._waiting: list[asyncio.Future[Shown]] = []

    async def shown(self) -> Shown:
        told: asyncio.Future[Shown] = asyncio.get_running_loop().create_future()
        self._waiting.append(told)
        return await told

    def shows(self, shown: Shown) -> None:
        while self._waiting:
            self._waiting.pop().set_result(shown)


def _fakes_loaded_on(phone: _PagePhone) -> str:
    fakes = ["mic.js", "things.js", "copied.js"]
    fakes += [] if phone.keeps else ["no_storage.js"]
    fakes += [] if phone.allows_mic else ["mic_refused_once.js"]
    return "".join(f'<script src="/faked/{fake}" data-clock-high="{CLOCK_HIGH}"></script>' for fake in fakes)


class SkippingClock:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._skipped = timedelta(0)

    def now(self) -> datetime:
        return self._clock.now() + self._skipped

    async def sleep(self, seconds: float) -> None:
        await self._clock.sleep(seconds)

    def skips(self, seconds: float) -> None:
        self._skipped += timedelta(seconds=seconds)


class Script:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._began = clock.now()
        self.said: list[Said] = []
        self._recorded = Counter[AudioKey]()

    def begins_again(self) -> None:
        self._began = self._clock.now()
        self.said.clear()

    def records_on(self, phone: AudioKey) -> str:
        self._recorded[phone] += 1
        return nth_recording(phone, self._recorded[phone])

    def says(self, speaker: str, *, words: str, heard_by: Mapping[str, float] | float) -> float:
        now = (self._clock.now() - self._began).total_seconds()
        at = max(now, self.said[-1].end if self.said else 0) + _SPEAKS_AFTER_SECONDS
        self.said.append(Said(speaker, at, words, heard_by, misheard_as=MISHEARD_AS.get(words)))
        return self.said[-1].end - now


@dataclass(frozen=True)
class Room:
    web: ASGIApp
    clock: SkippingClock
    script: Script


class OnPhones(ABC):
    def __init__(self, clock: Clock, address: str, conversation: Sequence[tuple[str, str]]) -> None:
        self.address = address
        self._clock = clock
        self._conversation = conversation
        self._phones: dict[str, _PagePhone] = {}
        self._room: Room | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        cookie = HTTPConnection(scope).cookies.get(PHONE_COOKIE)
        names = itertools.chain([OWNER], (f"phone-{number}" for number in itertools.count(2)))
        name = cookie or next(name for name in names if name not in self._phones)
        phone = self._phone(name)
        if scope["type"] == "websocket":
            await self._in_session(phone, scope, receive=receive, send=send)
            return
        if scope["path"].startswith(_AS):
            becomes = RedirectResponse(Request(scope).query_params.get("then", "/"))
            becomes.set_cookie(PHONE_COOKIE, scope["path"].removeprefix(_AS))
            await becomes(scope, receive, send)
            return
        answer = await self._answered(phone, Request(scope, receive))
        answer.set_cookie(PHONE_COOKIE, name)
        await answer(scope, receive, send)

    def opened_as(self, phone: str, *, page: str) -> str:
        return f"{self.address}{_AS}{phone}?{urlencode({'then': page})}"

    def someone(self, name: str) -> Someone:
        return Someone(self.address, name=name, clock=self._clock)

    async def shown_on(self, phone: str) -> Shown:
        try:
            async with asyncio.timeout(SHOWS_WITHIN_SECONDS):
                await self._phone(phone).shown()
                return await self._phone(phone).shown()
        except TimeoutError as silent:
            raise NotOnTheScreen(f"The page showed nothing for {SHOWS_WITHIN_SECONDS} s.") from silent

    def copied_on(self, phone: str) -> str:
        return self._phone(phone).copied

    def _phone(self, name: str) -> _PagePhone:
        return self._phones.setdefault(name, _PagePhone(name))

    async def _answered(self, phone: _PagePhone, request: Request) -> Response:
        match request.url.path:
            case path if path in _FAKES:
                blocked = path == "/faked/google.js" and not phone.loads_google
                return Response(status_code=404) if blocked else FileResponse(_FAKES[path])
            case "/faked/things":
                phone.shows(Shown(**json.loads(await request.body())))
                return Response(status_code=204)
            case "/faked/copied":
                phone.copied = (await request.body()).decode()
                return Response(status_code=204)
            case _:
                return Response(status_code=502) if phone.is_cut_off else await self._page(phone, request)

    async def _page(self, phone: _PagePhone, request: Request) -> Response:
        answer = await self._voicewell_answers(phone.name, request)
        content = answer.content
        if answer.headers.get("content-type", "").startswith("text/html"):
            content = content.replace(b"<head>", f"<head>{_fakes_loaded_on(phone)}".encode(), 1)
        del answer.headers["content-length"]
        return Response(content, answer.status_code, {**answer.headers, "cache-control": "no-store"})

    @abstractmethod
    async def _voicewell_answers(self, phone: str, request: Request) -> httpx2.Response: ...

    def says(self, speaker: str, *, words: str) -> None:
        assert self._room is not None, "there is no session to speak in"
        self._room.script.says(speaker, words=words, heard_by=_LOUDNESS)

    async def says_at_once(self, conversation: Sequence[tuple[str, str]], heard_by: Phone) -> None:
        assert self._room is not None, "there is no session to speak in"
        script = self._room.script
        only = {script.records_on(heard_by.screen.audio_key): _LOUDNESS}
        lasts = max(script.says(speaker, words=words, heard_by=only) for speaker, words in conversation)
        self._room.clock.skips(lasts + _SPEAKS_AFTER_SECONDS)
        async with heard_by.records(rate=RATE, at=0.0) as hears:
            await hears(array("h", [_STEADY_SOUND]) * round((lasts + _SPEAKS_AFTER_SECONDS) * RATE))
        await heard_by.reads(conversation[-1][1])

    async def cut(self, name: str) -> None:
        phone = self._phone(name)
        phone.is_cut_off = True
        while phone.connections:
            await phone.connections.pop()({"type": "websocket.close", "code": 1001})

    def mend(self, name: str) -> None:
        self._phone(name).is_cut_off = False

    def refuses_storage(self, name: str) -> None:
        self._phone(name).keeps = False

    def refuses_mic_once(self, name: str) -> None:
        self._phone(name).allows_mic = False

    def blocks_google(self, name: str, *, blocked: bool) -> None:
        self._phone(name).loads_google = not blocked

    async def _in_session(self, phone: _PagePhone, scope: Scope, *, receive: Receive, send: Send) -> None:

        async def told(message: Message) -> None:
            if send not in phone.connections:
                raise OSError("the phone was cut off")
            await send(message)

        phone.connections.add(send)
        room = Starlette() if self._room is None or phone.is_cut_off else self._room.web
        try:
            await room(scope, receive, told)
        finally:
            phone.connections.discard(send)

    async def talk(self, room: Room) -> None:
        for speaker, words in itertools.cycle(self._conversation):
            await self._clock.sleep(room.script.says(speaker, words=words, heard_by=_LOUDNESS))


def remember(groups: Groups, group: Group, people: Sequence[str]) -> None:
    for number, person in enumerate(people):
        voice = EnrolledVoice(VoiceId(str(number)), person, (0.5, 0.25))
        groups.change_voice(group.id, KeepVoice(voice, based_on=None))


@functools.cache
def build_phone_page() -> None:
    subprocess.run(["scripts/build-phone-page"], check=True)
