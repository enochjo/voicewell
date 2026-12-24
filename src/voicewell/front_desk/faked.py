"""Voicewell with everything outside it faked, put together this one way for the Front desk's tests, its random trials and
browsers on the Mac. Each brings its own clock, and what the GPUs run: a made-up session or a real one."""

from collections.abc import Awaitable, Callable, Mapping
from contextlib import AsyncExitStack
from pathlib import Path

import httpx2
from starlette.applications import Starlette

from voicewell.front_desk.accounts.google.fake import FakeGoogleSignIn
from voicewell.front_desk.command import desk_command
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.main import Outside, assembled
from voicewell.front_desk.sessions import GivenToSessions
from voicewell.front_desk.sessions.cloudflare.fake import FakeCloudflare
from voicewell.gpus.runpod.fake import FakeRunPod
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf.fake import FakeHomeShelf

ADDRESS = "https://voicewell.test"


class FakedVoicewell:
    """The real Front desk on `clock`, its database in the folder `disk`, each GPU it rents running `program`, which is given
    the GPU's settings. It is open from `opens` until `closes`, and may open again. Trouble is made on the fakes, which say
    how each may fail, and on each Line."""

    def __init__(self, clock: Clock, disk: Path, program: Callable[[Mapping[str, str]], Awaitable[None]]) -> None:
        self.runpod = FakeRunPod(clock, program=program)
        self.cloudflare = FakeCloudflare(clock)
        self.google = FakeGoogleSignIn("voicewell-client")
        self.stripe = FakeStripe(test_mode=False)
        self.shelf = FakeHomeShelf(clock)
        # What the Front desk opens on, next time it does.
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
            given_to_sessions=GivenToSessions(ADDRESS, "anthropic-key", "hf-token"),
        )
        self._app: Starlette | None = None
        # What stops the one that is open.
        self._stops = AsyncExitStack[bool | None]()

    @property
    def is_open(self) -> bool:
        return self._app is not None

    async def opens(self) -> None:
        """Starts the Front desk's program, for the first time or again, on what the last one left on its disk."""
        app = assembled(self.outside).web_app()
        # As the server that runs it does, which starts its work.
        await self._stops.enter_async_context(app.router.lifespan_context(app))
        self._app = app

    async def closes(self) -> None:
        self._app = None
        await self._stops.aclose()

    def owner_runs(self, *words: str) -> str:
        """What scripts/desk prints, run beside the Front desk, open or not."""
        return desk_command(words, assembled(self.outside))

    async def carried(self, request: httpx2.Request) -> httpx2.Response:
        """The Front desk's answer to `request`, which every Line asks for here. Raises ConnectError while it is closed."""
        if self._app is None:
            raise httpx2.ConnectError("the Front desk is closed")
        answer = await httpx2.ASGITransport(self._app).handle_async_request(request)
        await answer.aread()
        return answer


class Line(httpx2.AsyncBaseTransport):
    """The way to the Front desk of `voicewell` for one Phone, one session or Stripe. Nothing gets through while it is `cut`,
    and the answers to its next `answers_to_lose` asks are lost, though the Front desk did as asked."""

    def __init__(self, voicewell: FakedVoicewell) -> None:
        self._voicewell = voicewell
        self.cut = False
        self.answers_to_lose = 0

    async def asks(
        self, method: str, path: str, body: bytes | str = b"", headers: Mapping[str, str] | None = None
    ) -> httpx2.Response:
        """The Front desk's answer at `path`. Raises TransportError when none comes."""
        return await self.handle_async_request(httpx2.Request(method, ADDRESS + path, content=body, headers=headers))

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if self.cut:
            raise httpx2.ConnectError("the line is cut")
        answer = await self._voicewell.carried(request)
        if self.answers_to_lose:
            self.answers_to_lose -= 1
            raise httpx2.ReadTimeout("the Front desk's answer was lost")
        return answer
