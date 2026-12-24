"""Voicewell on the Mac: the Front desk and its sessions in one program, with RunPod faked, so nothing is rented or
paid for. Run it with scripts/run-on-the-mac, which builds the Phone page first."""

import asyncio
import contextlib
import errno
import logging
import os
import socket
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.types import ASGIApp, Receive, Scope, Send

from voicewell.front_desk.accounts.google.adapter import GoogleTokenInfo
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.database import AccountId
from voicewell.front_desk.main import PHONE_PAGE, FrontDesk, Outside, assembled
from voicewell.front_desk.sessions import GivenToSessions
from voicewell.gpus.runpod.fake import FakeRunPod
from voicewell.session import Outside as OutsideASession
from voicewell.session import Session, as_shipped
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing.build import BUILDS
from voicewell.session.hearing.listener.fake import FakeListener
from voicewell.session.watcher import NOBODY
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.settings import log_to_output, read_settings

FRONT_DESK_PORT = 8080
SESSION_PORT = 8081
FRONT_DESK_ADDRESS = f"http://localhost:{FRONT_DESK_PORT}"
SESSION_ADDRESS = f"http://localhost:{SESSION_PORT}"


@dataclass(frozen=True)
class OnTheMacSettings:
    """The settings Voicewell on the Mac reads, each from the variable of its name in capitals, as the Front desk's."""

    # Voicewell's Google sign-in client, which the Mac's Phone page signs in with, as the Front desk's does.
    google_client_id: str
    # The owner's Google email, as the Front desk's.
    owner_email: str


def main() -> None:
    """Serves the Front desk at http://localhost:8080 and the Session address at http://localhost:8081 until stopped.
    Each session rents from a fake RunPod and hears nothing. Nothing is reachable from other machines."""
    settings = read_settings(os.environ, OnTheMacSettings)
    # Warnings alone, so a session's entry for every Shared trip doesn't bury them.
    log_to_output(logging.WARNING)
    # One server on both ports, so one Ctrl-C stops both. Each port listens on both of the Mac's own addresses,
    # since Safari reaches localhost at the IPv6 one only.
    listening = [
        listen(address, family, port)
        for port in (FRONT_DESK_PORT, SESSION_PORT)
        for address, family in (("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6))
    ]
    print(f"Open {FRONT_DESK_ADDRESS} to try Voicewell. Ctrl-C stops it.")
    # Ctrl-C is how it is stopped, so no failure to show.
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_serve(listening, settings))


async def _serve(listening: list[socket.socket], settings: OnTheMacSettings) -> None:
    """Serves the Front desk and its sessions on `listening` until stopped."""
    clock = SystemClock()
    sessions = SessionsHere(clock)
    desk = front_desk_on_the_mac(clock, sessions, settings)
    website = desk.web_app()

    async def by_port(scope: Scope, receive: Receive, send: Send) -> None:
        app = website if scope["server"][1] == FRONT_DESK_PORT else sessions
        await app(scope, receive, send)

    async with desk.running():
        await uvicorn.Server(uvicorn.Config(by_port, lifespan="off", log_level="warning")).serve(sockets=listening)


class SessionsHere:
    """The program of each GPU rented on the Mac: its session, run inside this one, which hears nothing. Called as a web
    app, it is the Session address, which reaches the newest session, and refuses all that arrives while none runs."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        # An app with no routes refuses whatever arrives.
        self._newest: ASGIApp = Starlette()

    async def run(self, settings: Mapping[str, str]) -> None:
        """Runs the session whose GPU was rented with `settings`, until it has ended."""
        order, how = read_settings(settings, SessionOrder), as_shipped()
        outside = OutsideASession(
            FakeListener([], BUILDS),
            # Hearing nothing, it never translates; yet its Receipt names the model a real session's does.
            FakeTranslator(self._clock, delay=0, model=how.config.translation.model),
            FrontDeskOverTheWeb(order, httpx2.AsyncHTTPTransport),
            self._clock,
            decoding=None,
        )
        session = Session(outside, order, how, NOBODY)
        self._newest = served = Starlette(routes=session.routes)
        try:
            await session.run()
        finally:
            if self._newest is served:
                self._newest = Starlette()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._newest(scope, receive, send)


def front_desk_on_the_mac(clock: Clock, sessions: SessionsHere, settings: OnTheMacSettings) -> FrontDesk:
    """The Front desk, all outside it faked but Google, its GPUs running `sessions`."""
    desk = assembled(
        Outside(
            clock=clock,
            runpod=FakeRunPod(clock, program=sessions.run),
            cloudflare=OneSessionAddress(),
            google=GoogleTokenInfo(settings.google_client_id),
            # Test keys: Buy shows only to the owner, and its Checkout page leads nowhere.
            stripe=FakeStripe(test_mode=True),
            shelf=FakeHomeShelf(clock),
            # The database lasts only while the Mac runs it.
            disk=Path(tempfile.mkdtemp()),
            phone_page=PHONE_PAGE,
            owner_email=settings.owner_email,
            given_to_sessions=GivenToSessions(FRONT_DESK_ADDRESS, anthropic_api_key="none", hf_token="none"),
        )
    )
    # Every session answers at the one Session address, so only one runs at once.
    desk.sessions.cap = 1
    # No Gift can be given by hand here, so one waits for each Account, by the number it will get: they count up from 1.
    for account in range(1, 101):
        desk.credits.give_gift(AccountId(account), 500, "to try Voicewell on the Mac")
    return desk


class OneSessionAddress:
    """Cloudflare on the Mac: every session is reached at the Mac's one Session address, so no tunnel is made or left."""

    def address(self, name: str) -> str:
        return SESSION_ADDRESS

    async def make_tunnel(self, name: str) -> str:
        return "no tunnel"

    async def reaches(self, name: str) -> bool:
        # A session is served before it first calls in, and only then is this asked.
        return True

    async def tunnel_names(self) -> list[str]:
        return []

    async def remove_tunnel(self, name: str) -> None:
        pass


def listen(address: str, family: socket.AddressFamily, port: int) -> socket.socket:
    """Listens at one of the Mac's own addresses; a port already in use, often by an earlier run still going, stops
    the run with a message saying so rather than a traceback."""
    try:
        return socket.create_server((address, port), family=family)
    except OSError as error:
        if error.errno != errno.EADDRINUSE:
            raise
        raise SystemExit(
            f"Port {port} is already in use, perhaps by scripts/run-on-the-mac still running elsewhere. "
            f"Stop whatever holds it (lsof -nP -iTCP:{port} -sTCP:LISTEN shows what), then try again."
        ) from None
