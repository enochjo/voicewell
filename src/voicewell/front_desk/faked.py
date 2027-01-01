from collections.abc import Callable, Coroutine, Mapping
from contextlib import AsyncExitStack
from dataclasses import asdict
from pathlib import Path
from typing import override
from urllib.parse import urlencode

import httpx2
from starlette.types import ASGIApp

from voicewell.front_desk.accounts.google.fake import FakeGoogleSignIn
from voicewell.front_desk.command import desk_command
from voicewell.front_desk.credits.stripe.fake import FakeStripe, StripesCall
from voicewell.front_desk.main import STRIPE_PATH, Outside, assembled
from voicewell.front_desk.sessions.cloudflare.fake import FakeCloudflare
from voicewell.front_desk.website.asks import Buy
from voicewell.gpus.runpod.fake import FakeRunPod
from voicewell.hosting.page_asks import AccountShown, Member, Money, SignInMark
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf.fake import FakeHomeShelf

ADDRESS = "https://voicewell.test"


def money_in(shown: AccountShown) -> Money:
    assert shown.money is not None, "the Front desk shows an Account its money"
    return shown.money


def members_in(shown: AccountShown) -> tuple[Member, ...]:
    assert shown.members is not None, "the Front desk shows a Group's Members"
    return shown.members


def buy_form(sign_in: SignInMark, offer: int) -> str:
    return urlencode(asdict(Buy(sign_in, str(offer))))


class FakedVoicewell:
    def __init__(
        self, clock: Clock, disk: Path, program: Callable[[Mapping[str, str]], Coroutine[object, object, None]]
    ) -> None:
        self.runpod = FakeRunPod(clock, program=program)
        self.cloudflare = FakeCloudflare(clock)
        self.google = FakeGoogleSignIn("voicewell-client")
        self.stripe = FakeStripe(test_mode=False)
        self.shelf = FakeHomeShelf(clock)
        self.outside = Outside(
            clock=clock,
            runpod=self.runpod,
            cloudflare=self.cloudflare,
            google=self.google,
            stripe=self.stripe,
            shelf=self.shelf,
            disk=disk,
            phone_page=disk,
            owner_email="owner@voicewell.test",
            address=ADDRESS,
        )
        self._app: ASGIApp | None = None
        self._stops = AsyncExitStack[bool | None]()

    @property
    def is_open(self) -> bool:
        return self._app is not None

    async def opens(self) -> None:
        desk = assembled(self.outside)
        await self._stops.enter_async_context(desk.running())
        self._app = desk.web_app()

    async def closes(self) -> None:
        self._app = None
        await self._stops.aclose()

    def owner_runs(self, *words: str) -> str:
        return desk_command(words, assembled(self.outside))

    async def told_by_stripe(self, called: StripesCall) -> int:
        return (await Line(self).asks("POST", path=STRIPE_PATH, body=called.body, headers=called.headers)).status_code

    async def carried(self, request: httpx2.Request) -> httpx2.Response:
        if self._app is None:
            raise httpx2.ConnectError("the Front desk is closed")
        answer = await httpx2.ASGITransport(self._app).handle_async_request(request)
        await answer.aread()
        return answer


class Line(httpx2.AsyncBaseTransport):
    def __init__(self, voicewell: FakedVoicewell) -> None:
        self._voicewell = voicewell
        self.cut = False
        self.answers_to_lose = 0

    async def asks(self, method: str, *, path: str, body: bytes | str, headers: Mapping[str, str]) -> httpx2.Response:
        return await self.handle_async_request(httpx2.Request(method, ADDRESS + path, content=body, headers=headers))

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if self.cut:
            raise httpx2.ConnectError("the line is cut")
        answer = await self._voicewell.carried(request)
        if self.answers_to_lose:
            self.answers_to_lose -= 1
            raise httpx2.ReadTimeout("the Front desk's answer was lost")
        return answer
