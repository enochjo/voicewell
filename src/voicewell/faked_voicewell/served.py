import asyncio
import logging
import tempfile
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import override

import httpx2
from starlette.requests import Request

from voicewell.faked_voicewell.on_phones import OWNER, OnPhones, Room, Script, SkippingClock, build_phone_page, remember
from voicewell.faked_voicewell.someone import ID_TOKEN_PATH
from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.main import assembled
from voicewell.front_desk.website.asks import NOT_PAID, PAID
from voicewell.gpus.runpod.fake import CardWithoutDisk
from voicewell.hosting.groups import Group
from voicewell.hosting.phone_page import PHONE_PAGE
from voicewell.session import Outside, Session
from voicewell.session.listener.fake import FakeListener
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import SessionOrder
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.settings import log_to_output, read_settings

GIFT = Decimal("5.00")
_CHECKOUTS = "/faked/checkout"
_CHECKOUT_PAGE = """<!doctype html>
<html lang="en">
  <head><meta name="viewport" content="width=device-width, initial-scale=1" /><title>A fake Stripe</title></head>
  <body>
    <h1>A fake Stripe</h1>
    <form method="post"><button>Pay</button></form>
    <p><a href="{not_paid}">Back</a></p>
  </body>
</html>
"""
_STRIPES_FEE_CENTS = 59
_CARDS = (
    CardWithoutDisk("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX A4500", Decimal("0.25"), 20, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX A5000", Decimal("0.27"), 24, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX 4000 Ada Generation", Decimal("0.28"), 20, "NVIDIA"),
    CardWithoutDisk("NVIDIA GeForce RTX 3090", Decimal("0.50"), 24, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX PRO 4000 Blackwell", Decimal("0.57"), 24, "NVIDIA"),
    CardWithoutDisk("NVIDIA A40", Decimal("0.59"), 48, "NVIDIA"),
    CardWithoutDisk("NVIDIA L4", Decimal("0.69"), 24, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX A6000", Decimal("0.69"), 48, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb", Decimal("0.69"), 24, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX PRO 4500 Blackwell", Decimal("0.72"), 32, "NVIDIA"),
    CardWithoutDisk("NVIDIA L40", Decimal("0.82"), 48, "NVIDIA"),
    CardWithoutDisk("NVIDIA GeForce RTX 4090", Decimal("0.89"), 24, "NVIDIA"),
    CardWithoutDisk("NVIDIA RTX PRO 5000 Blackwell", Decimal("0.96"), 48, "NVIDIA"),
    CardWithoutDisk("NVIDIA GeForce RTX 5090", Decimal("1.12"), 32, "NVIDIA"),
)

GOOGLES_SCRIPT = b"https://accounts.google.com/gsi/client"


def email_of(phone: str) -> str:
    return f"{phone}@voicewell.test"


class ServedVoicewell(OnPhones, FakedVoicewell):
    def __init__(self, clock: Clock, disk: Path, address: str, *, conversation: Sequence[tuple[str, str]]) -> None:
        OnPhones.__init__(self, clock, address, conversation)
        FakedVoicewell.__init__(self, clock, disk, self._session)
        self.outside = replace(self.outside, phone_page=PHONE_PAGE, owner_email=email_of(OWNER))
        self.cloudflare.leads_to(address)
        self.runpod.offers(*_CARDS)
        self.owner_runs("cap", "1")
        self.stripe.test_mode = True
        self.stripe.checkout_pages = address.replace("localhost", "127.0.0.1") + _CHECKOUTS

    @override
    async def _voicewell_answers(self, phone: str, request: Request) -> httpx2.Response:
        if request.url.path == ID_TOKEN_PATH:
            return httpx2.Response(200, text=await self._signed_in_as(phone))
        if str(request.url) in self.stripe.checkouts:
            return await self._stripe_answers(request)
        answer = await Line(self).asks(request.method, path=request.url.path, body=await request.body(), headers={})
        return httpx2.Response(
            answer.status_code,
            headers=answer.headers,
            content=answer.content.replace(GOOGLES_SCRIPT, b"/faked/google.js"),
        )

    async def _stripe_answers(self, request: Request) -> httpx2.Response:
        if request.method == "GET":
            return httpx2.Response(200, html=_CHECKOUT_PAGE.replace("{not_paid}", self.address + NOT_PAID))
        await self.is_paid_at(str(request.url))
        return httpx2.Response(httpx2.codes.SEE_OTHER, headers={"location": self.address + PAID}, text="Paid")

    async def is_paid_at(self, checkout: str) -> None:
        await self.told_by_stripe(self.stripe.pay(checkout, _STRIPES_FEE_CENTS))

    async def _signed_in_as(self, phone: str) -> str:
        person = GoogleAccount(f"google-{phone}", phone, email_of(phone))
        token = self.google.signed(person)
        accounts = assembled(self.outside).accounts
        if person.email not in {account.email for account in accounts.every()}:
            await accounts.sign_in(token)
            self.owner_runs("gift", person.email, str(GIFT), "to", "try", "Voicewell", "with")
        return token

    def remembers(self, group: Group, people: Sequence[str]) -> None:
        remember(assembled(self.outside).groups, group, people)

    async def _session(self, settings: Mapping[str, str]) -> None:
        order = read_settings(settings, SessionOrder)
        clock = SkippingClock(self._clock)
        script = Script(clock)
        outside = Outside(
            FakeListener(script.said),
            FakeWriter(self._clock, delay=0),
            FrontDeskOverTheWeb(order, lambda: Line(self)),
            clock,
        )
        session = Session(outside, order.keys, end_by=order.end_by)
        self._room = room = Room(session.web, clock, script)
        try:
            async with asyncio.TaskGroup() as together:
                talking = together.create_task(self.talk(room))
                await session.run()
                talking.cancel()
        finally:
            if self._room is room:
                self._room = None


@asynccontextmanager
async def served(port: int, conversation: Sequence[tuple[str, str]]) -> AsyncGenerator[ServedVoicewell, None]:
    build_phone_page()
    log_to_output(logging.WARNING)
    listening = listens(port)
    with tempfile.TemporaryDirectory() as disk:
        address = f"http://localhost:{port_of(listening)}"
        voicewell = ServedVoicewell(SystemClock(), Path(disk), address, conversation=conversation)
        await voicewell.opens()
        try:
            async with serving(voicewell, listening, tls=None):
                yield voicewell
        finally:
            await voicewell.closes()
