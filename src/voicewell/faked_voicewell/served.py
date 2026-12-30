import asyncio
import functools
import itertools
import json
import logging
import subprocess
import tempfile
from array import array
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal, TypedDict
from urllib.parse import urlencode

import httpx2
from starlette.applications import Starlette
from starlette.requests import HTTPConnection, Request
from starlette.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from voicewell.faked_voicewell.held_phone import CLOCK_HIGH, SHOWS_WITHIN_SECONDS, NotOnTheScreen
from voicewell.faked_voicewell.someone import ID_TOKEN_PATH, PHONE_COOKIE, Someone
from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.main import PHONE_PAGE, assembled
from voicewell.gpus import Card
from voicewell.hosting.groups import Group
from voicewell.played_phone import Phone
from voicewell.session import Outside, Session
from voicewell.session.listener import RATE
from voicewell.session.listener.fake import FakeListener, Said
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import EnrolledVoice, KeepVoice, SessionOrder, VoiceId
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.settings import log_to_output, read_settings

_SPEAKS_AFTER_SECONDS = 1.0
_LOUDNESS = 0.1
_STEADY_SOUND = 3000
GIFT = Decimal("5.00")
_OWNER = "owner"
_CARDS = (
    Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA"),
    Card("NVIDIA RTX A5000", Decimal("0.28"), 24, "NVIDIA"),
    Card("NVIDIA A40", Decimal("0.60"), 48, "NVIDIA"),
)

_AS = "/faked/as/"
GOOGLES_SCRIPT = b"https://accounts.google.com/gsi/client"
_FAKES: Mapping[str, Path] = {
    f"/faked/{file}": Path(__file__).with_name(file)
    for file in ("google.js", "mic.js", "things.js", "copied.js", "no_storage.js", "mic_refused_once.js")
}


def email_of(phone: str) -> str:
    return f"{phone}@voicewell.test"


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


class _Phone:
    def __init__(self, name: str, line: Line) -> None:
        self.name = name
        self.line = line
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


def _fakes_loaded_on(phone: _Phone) -> str:
    fakes = ["mic.js", "things.js", "copied.js"]
    fakes += [] if phone.keeps else ["no_storage.js"]
    fakes += [] if phone.allows_mic else ["mic_refused_once.js"]
    return "".join(f'<script src="/faked/{fake}" data-clock-high="{CLOCK_HIGH}"></script>' for fake in fakes)


class _SkippingClock:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._skipped = timedelta(0)

    def now(self) -> datetime:
        return self._clock.now() + self._skipped

    async def sleep(self, seconds: float) -> None:
        await self._clock.sleep(seconds)

    def skips(self, seconds: float) -> None:
        self._skipped += timedelta(seconds=seconds)


class _Script:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._began = clock.now()
        self.said: list[Said] = []

    def says(self, speaker: str, *, words: str) -> float:
        now = (self._clock.now() - self._began).total_seconds()
        at = max(now, self.said[-1].end if self.said else 0) + _SPEAKS_AFTER_SECONDS
        self.said.append(Said(speaker, at, words, _LOUDNESS))
        return self.said[-1].end - now


@dataclass(frozen=True)
class _Room:
    web: ASGIApp
    clock: _SkippingClock
    script: _Script


class ServedVoicewell(FakedVoicewell):
    def __init__(self, clock: Clock, disk: Path, address: str, *, conversation: Sequence[tuple[str, str]]) -> None:
        super().__init__(clock, disk, self._session)
        self.address = address
        self._clock = clock
        self._conversation = conversation
        self._phones: dict[str, _Phone] = {}
        self._room: _Room | None = None
        self.outside = replace(self.outside, phone_page=PHONE_PAGE, owner_email=email_of(_OWNER))
        self.cloudflare.leads_to(address)
        self.runpod.offers(*_CARDS)
        self.owner_runs("cap", "1")
        self.stripe.test_mode = True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        cookie = HTTPConnection(scope).cookies.get(PHONE_COOKIE)
        names = itertools.chain([_OWNER], (f"phone-{number}" for number in itertools.count(2)))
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

    def _phone(self, name: str) -> _Phone:
        return self._phones.setdefault(name, _Phone(name, Line(self)))

    async def _answered(self, phone: _Phone, request: Request) -> Response:
        match request.url.path:
            case path if path in _FAKES:
                blocked = path == "/faked/google.js" and not phone.loads_google
                return Response(status_code=404) if blocked else FileResponse(_FAKES[path])
            case path if path == ID_TOKEN_PATH:
                return PlainTextResponse(await self._signed_in_as(phone))
            case "/faked/things":
                phone.shows(Shown(**json.loads(await request.body())))
                return Response(status_code=204)
            case "/faked/copied":
                phone.copied = (await request.body()).decode()
                return Response(status_code=204)
            case _:
                return await self._front_desk_answers(phone, request)

    async def _signed_in_as(self, phone: _Phone) -> str:
        person = GoogleAccount(f"google-{phone.name}", phone.name, email_of(phone.name))
        token = self.google.signed(person)
        accounts = assembled(self.outside).accounts
        if person.email not in {account.email for account in accounts.every()}:
            await accounts.sign_in(token)
            self.owner_runs("gift", person.email, str(GIFT), "to", "try", "Voicewell", "with")
        return token

    async def _front_desk_answers(self, phone: _Phone, request: Request) -> Response:
        try:
            answer = await phone.line.asks(request.method, path=request.url.path, body=await request.body(), headers={})
        except httpx2.TransportError:
            return Response(status_code=502)
        content = answer.content.replace(GOOGLES_SCRIPT, b"/faked/google.js")
        if answer.headers.get("content-type", "").startswith("text/html"):
            content = content.replace(b"<head>", f"<head>{_fakes_loaded_on(phone)}".encode(), 1)
        del answer.headers["content-length"]
        return Response(content, answer.status_code, {**answer.headers, "cache-control": "no-store"})

    def says(self, speaker: str, *, words: str) -> None:
        assert self._room is not None, "there is no session to speak in"
        self._room.script.says(speaker, words=words)

    async def says_at_once(self, conversation: Sequence[tuple[str, str]], heard_by: Phone) -> None:
        assert self._room is not None, "there is no session to speak in"
        lasts = max(self._room.script.says(speaker, words=words) for speaker, words in conversation)
        self._room.clock.skips(lasts + _SPEAKS_AFTER_SECONDS)
        async with heard_by.records(rate=RATE, at=0.0) as hears:
            await hears(array("h", [_STEADY_SOUND]) * round((lasts + _SPEAKS_AFTER_SECONDS) * RATE))
        await heard_by.reads(conversation[-1][1])

    def remembers(self, group: Group, people: Sequence[str]) -> None:
        groups = assembled(self.outside).groups
        for number, person in enumerate(people):
            groups.change_voice(
                group.id, KeepVoice(EnrolledVoice(VoiceId(str(number)), person, (0.5, 0.25)), version=None)
            )

    async def cut(self, name: str) -> None:
        phone = self._phone(name)
        phone.line.cut = True
        while phone.connections:
            await phone.connections.pop()({"type": "websocket.close", "code": 1001})

    def mend(self, name: str) -> None:
        self._phone(name).line.cut = False

    def refuses_storage(self, name: str) -> None:
        self._phone(name).keeps = False

    def refuses_mic_once(self, name: str) -> None:
        self._phone(name).allows_mic = False

    def blocks_google(self, name: str, *, blocked: bool) -> None:
        self._phone(name).loads_google = not blocked

    async def _in_session(self, phone: _Phone, scope: Scope, *, receive: Receive, send: Send) -> None:

        async def told(message: Message) -> None:
            if send not in phone.connections:
                raise OSError("the phone was cut off")
            await send(message)

        phone.connections.add(send)
        room = Starlette() if self._room is None or phone.line.cut else self._room.web
        try:
            await room(scope, receive, told)
        finally:
            phone.connections.discard(send)

    async def _session(self, settings: Mapping[str, str]) -> None:
        order = read_settings(settings, SessionOrder)
        clock = _SkippingClock(self._clock)
        script = _Script(clock)
        outside = Outside(
            FakeListener(script.said),
            FakeWriter(self._clock, delay=0),
            FrontDeskOverTheWeb(order, lambda: Line(self)),
            clock,
        )
        session = Session(outside, order.keys, end_by=order.end_by)
        self._room = room = _Room(session.web, clock, script)
        try:
            async with asyncio.TaskGroup() as together:
                talking = together.create_task(self._talk(room))
                await session.run()
                talking.cancel()
        finally:
            if self._room is room:
                self._room = None

    async def _talk(self, room: _Room) -> None:
        for speaker, words in itertools.cycle(self._conversation):
            await self._clock.sleep(room.script.says(speaker, words=words))


@functools.cache
def _build_phone_page() -> None:
    subprocess.run(["scripts/build-phone-page"], check=True)


@asynccontextmanager
async def served(port: int, conversation: Sequence[tuple[str, str]]) -> AsyncGenerator[ServedVoicewell, None]:
    _build_phone_page()
    log_to_output(logging.WARNING)
    listening = listens(port)
    with tempfile.TemporaryDirectory() as disk:
        address = f"http://localhost:{port_of(listening)}"
        voicewell = ServedVoicewell(SystemClock(), Path(disk), address, conversation=conversation)
        await voicewell.opens()
        try:
            async with serving(voicewell, listening):
                yield voicewell
        finally:
            await voicewell.closes()
