"""The faked Voicewell served to browsers: the shipped Phone page, the Front desk and real sessions in one program, with all
outside them faked, so it needs no account, rents nothing and costs nothing."""

import asyncio
import functools
import itertools
import json
import logging
import subprocess
import tempfile
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx2
from starlette.applications import Starlette
from starlette.requests import HTTPConnection, Request
from starlette.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.main import PHONE_PAGE, assembled
from voicewell.on_the_mac.web import listens, port_of, serving
from voicewell.session import Outside, Session, as_shipped
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing.build import BUILDS
from voicewell.session.hearing.listener.fake import FakeListener, Said
from voicewell.session.watcher import NOBODY
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import log_to_output, read_settings

# How long after someone is told to speak their first word comes, and the pause between two lines, in seconds. By then a
# line is on the script before any phone has sent its sound. Guessed.
SPEAKS_AFTER = 1.0
# How loud every phone hears everyone, as a share of full scale: which of two phones is louder never matters here.
LOUDNESS = 0.1
# What every Account is given when it is made.
GIFT = Decimal("5.00")
# The phone that is the owner's.
OWNER = "owner"

# Opened with a phone's name after it, it makes the browser that phone, then shows what `then` names.
AS = "/faked/as/"
# What Google's sign-in script is on the shipped page, and the fake put in its place.
GOOGLES_SCRIPT = b"https://accounts.google.com/gsi/client"
FAKES = {
    f"/faked/{file}": Path(__file__).with_name(file) for file in ("google.js", "mic.js", "things.js", "no_storage.js")
}


def email_of(phone: str) -> str:
    """Whom the phone `phone` signs in as."""
    return f"{phone}@voicewell.test"


@dataclass(frozen=True)
class Shown:
    """What a page shows, as things.js measures it, and when that page was opened, which no two share."""

    opened: float
    things: list[dict[str, Any]]


@dataclass
class _Phone:
    # One browser: its way to the Front desk, what sends on each connection it has open to the session, who waits for its
    # page to say what it shows, and whether it lets the page keep anything.
    name: str
    line: Line
    connections: set[Send] = field(default_factory=set)
    waiting: list[asyncio.Future[Shown]] = field(default_factory=list)
    keeps: bool = True


@dataclass(frozen=True)
class _Room:
    # Where one session is held: the web app that lets Phones in, when it began, and all said there.
    web: ASGIApp
    clock: Clock
    began: datetime
    script: list[Said]

    def says(self, speaker: str, words: str) -> float:
        """Has `speaker` say `words` next, and answers in how many seconds they will have."""
        now = (self.clock.now() - self.began).total_seconds()
        at = max(now, self.script[-1].end if self.script else 0) + SPEAKS_AFTER
        self.script.append(Said(speaker, at, words, LOUDNESS))
        return self.script[-1].end - now


class ServedVoicewell(FakedVoicewell):
    """The faked Voicewell as a web app, served at `address` to the browsers of a few phones, with real sessions, one at a time.
    In each, `conversation` is said over and over."""

    def __init__(self, clock: Clock, disk: Path, address: str, conversation: Sequence[tuple[str, str]]) -> None:
        super().__init__(clock, disk, self._session)
        self.address = address
        self._clock = clock
        self._conversation = conversation
        self._phones: dict[str, _Phone] = {}
        # Where the newest session is held, until it has ended.
        self._room: _Room | None = None
        self.outside = replace(self.outside, phone_page=PHONE_PAGE, owner_email=email_of(OWNER))
        # Every session answers at the one address, so only one runs at once.
        self.cloudflare.leads_from = lambda _name: address
        self.owner_runs("cap", "1")
        # Test keys: Buy shows only to the owner, and its Checkout page leads nowhere.
        self.stripe.test_mode = True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        cookie = HTTPConnection(scope).cookies.get("phone")
        # Two browsers tried side by side are two people, the first new one the owner.
        names = itertools.chain([OWNER], (f"phone-{number}" for number in itertools.count(2)))
        name = cookie or next(name for name in names if name not in self._phones)
        phone = self._phone(name)
        if scope["type"] == "websocket":
            await self._in_session(phone, scope, receive, send)
            return
        if scope["path"].startswith(AS):
            becomes = RedirectResponse(Request(scope).query_params.get("then", "/"))
            becomes.set_cookie("phone", scope["path"].removeprefix(AS))
            await becomes(scope, receive, send)
            return
        answer = await self._answered(phone, Request(scope, receive))
        answer.set_cookie("phone", name)
        await answer(scope, receive, send)

    def opened_as(self, phone: str, page: str = "/") -> str:
        """The address that opens `page` in a browser as the phone `phone`."""
        return f"{self.address}{AS}{phone}?{urlencode({'then': page})}"

    async def shown_on(self, phone: str) -> Shown:
        """What the page of `phone` shows, measured from now on."""
        told: asyncio.Future[Shown] = asyncio.get_running_loop().create_future()
        self._phone(phone).waiting.append(told)
        return await told

    def _phone(self, name: str) -> _Phone:
        return self._phones.setdefault(name, _Phone(name, Line(self)))

    async def _answered(self, phone: _Phone, request: Request) -> Response:
        path = request.url.path
        if path in FAKES:
            return FileResponse(FAKES[path])
        if path == "/faked/id_token":
            person = GoogleAccount(f"google-{phone.name}", phone.name, email_of(phone.name))
            token = self.google.signed(person)
            accounts = assembled(self.outside).accounts
            if person.email not in {account.email for account in accounts.every()}:
                await accounts.sign_in(token)
                self.owner_runs("gift", person.email, str(GIFT), "to", "try", "Voicewell", "with")
            return PlainTextResponse(token)
        if path == "/faked/things":
            shown = Shown(**json.loads(await request.body()))
            while phone.waiting:
                phone.waiting.pop().set_result(shown)
            return Response(status_code=204)
        try:
            answer = await phone.line.asks(request.method, path, await request.body())
        except httpx2.TransportError:
            # As the proxy before the real Front desk answers.
            return Response(status_code=502)
        kind = answer.headers.get("content-type", "")
        content = answer.content.replace(GOOGLES_SCRIPT, b"/faked/google.js")
        if kind.startswith("text/html"):
            fakes = ["mic.js", "things.js", *([] if phone.keeps else ["no_storage.js"])]
            scripts = "".join(f'<script src="/faked/{fake}"></script>' for fake in fakes)
            content = content.replace(b"<head>", f"<head>{scripts}".encode(), 1)
        # Never kept, or a browser would go on showing the page without the fakes, or with them.
        return Response(content, answer.status_code, {"content-type": kind, "cache-control": "no-store"})

    def says(self, speaker: str, words: str) -> None:
        """`speaker` says `words` next, once whoever is speaking has finished. Every phone whose mic is on hears them."""
        assert self._room is not None, "there is no session to speak in"
        self._room.says(speaker, words)

    async def cut(self, name: str) -> None:
        """From now on the phone `name` reaches neither the Front desk nor its session, what it had open being closed."""
        phone = self._phone(name)
        phone.line.cut = True
        while phone.connections:
            await phone.connections.pop()({"type": "websocket.close", "code": 1001})

    def mend(self, name: str) -> None:
        """The phone `name` reaches them again."""
        self._phone(name).line.cut = False

    def refuses_storage(self, name: str) -> None:
        """Pages the phone `name` opens from now on can't keep anything in it."""
        self._phone(name).keeps = False

    async def _in_session(self, phone: _Phone, scope: Scope, receive: Receive, send: Send) -> None:
        """Connects `phone` to the newest session, or refuses it while none runs, or it is cut off."""

        async def told(message: Message) -> None:
            if send not in phone.connections:
                raise OSError("the phone was cut off")
            await send(message)

        phone.connections.add(send)
        # An app with no routes refuses whatever arrives.
        room = Starlette() if self._room is None or phone.line.cut else self._room.web
        try:
            await room(scope, receive, told)
        finally:
            phone.connections.discard(send)

    async def _session(self, settings: Mapping[str, str]) -> None:
        """Runs the session whose GPU was rented with `settings`, until it has ended."""
        order, how = read_settings(settings, SessionOrder), as_shipped()
        script: list[Said] = []
        outside = Outside(
            FakeListener(script, BUILDS),
            # Its Receipt names the model a real session's does.
            FakeTranslator(self._clock, delay=0, model=how.config.translation.model),
            FrontDeskOverTheWeb(order, lambda: Line(self)),
            self._clock,
            decoding=None,
        )
        began = self._clock.now()
        session = Session(outside, order, how, NOBODY)
        self._room = room = _Room(Starlette(routes=session.routes), self._clock, began, script)
        talking = asyncio.create_task(self._talk(room))
        try:
            await session.run()
        finally:
            talking.cancel()
            if self._room is room:
                self._room = None

    async def _talk(self, room: _Room) -> None:
        for speaker, words in itertools.cycle(self._conversation):
            await self._clock.sleep(room.says(speaker, words))


@functools.cache
def _build_phone_page() -> None:
    # Once a run is enough.
    subprocess.run(["scripts/build-phone-page"], check=True)


@asynccontextmanager
async def served(port: int, conversation: Sequence[tuple[str, str]] = ()) -> AsyncIterator[ServedVoicewell]:
    """The faked Voicewell at `port` of this Mac's, or any free one for 0, until this ends. Its database lasts only until then.
    The Phone page is built first, so what is served is this checkout's."""
    _build_phone_page()
    # Warnings alone, so a session's entry for every Shared trip doesn't bury them.
    log_to_output(logging.WARNING)
    listening = listens(port)
    with tempfile.TemporaryDirectory() as disk:
        address = f"http://localhost:{port_of(listening)}"
        voicewell = ServedVoicewell(SystemClock(), Path(disk), address, conversation)
        await voicewell.opens()
        try:
            async with serving(voicewell, listening):
                yield voicewell
        finally:
            await voicewell.closes()
