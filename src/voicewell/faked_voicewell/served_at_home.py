import logging
import tempfile
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import override

import httpx2
from starlette.requests import Request

from voicewell.faked_voicewell.on_phones import OnPhones, Room, Script, SkippingClock, build_phone_page, remember
from voicewell.hosting.groups import Group
from voicewell.hosting.page_asks import START_SESSION, Hosting
from voicewell.hosting.phone_page import PHONE_PAGE
from voicewell.own_machine.main import Outside, OwnMachine, assembled
from voicewell.own_machine.network.fake import FakeNetwork
from voicewell.own_machine.reached import OnTheWifi
from voicewell.session.listener.fake import FakeListener
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.settings import log_to_output
from voicewell.shared.tasks import started
from voicewell.shared.translator import Haiku
from voicewell.shared.wire import read_exactly

__all__ = ["ServedAtHome", "served_at_home"]


class ServedAtHome(OnPhones):
    def __init__(self, clock: Clock, folder: Path, address: str, *, conversation: Sequence[tuple[str, str]]) -> None:
        super().__init__(clock, address, conversation)
        self._script = Script(clock)
        self._sessions_clock = SkippingClock(clock)
        reached = OnTheWifi(folder / "certificates", FakeNetwork("192.168.1.5"), clock, port=443)
        self._on_the_wifi, self._here = (each.removeprefix("http") for each in (reached.addresses[0], address))
        outside = Outside(
            FakeListener(self._script.said),
            FakeWriter(clock, delay=0),
            self._sessions_clock,
            reached,
            folder,
            PHONE_PAGE,
        )
        self.machine: OwnMachine = assembled(outside, Haiku("no-key"))
        self._room = Room(self.machine.web_app, self._sessions_clock, self._script)
        self._web = httpx2.ASGITransport(self.machine.web_app)

    @property
    def host_link(self) -> str:
        return self.machine.host_link.replace(self._on_the_wifi, self._here)

    @override
    async def _voicewell_answers(self, phone: str, request: Request) -> httpx2.Response:
        asked = httpx2.Request(request.method, f"{self.address}{request.url.path}", content=await request.body())
        answer = await self._web.handle_async_request(asked)
        await answer.aread()
        if request.url.path == START_SESSION.path:
            begun = read_exactly(answer.text, START_SESSION.answers)
            if isinstance(begun, Hosting) and begun.host_key in (await request.body()).decode():
                self._script.begins_again()
        return httpx2.Response(
            answer.status_code,
            headers={name: value.replace(self._on_the_wifi, self._here) for name, value in answer.headers.items()},
            content=answer.content.replace(self._on_the_wifi.encode(), self._here.encode()),
        )

    def remembers(self, group: Group, people: Sequence[str]) -> None:
        remember(self.machine.groups, group, people)

    async def talking(self) -> None:
        assert self._room is not None, "there is always a room at home"
        await self.talk(self._room)


@asynccontextmanager
async def served_at_home(
    port: int, conversation: Sequence[tuple[str, str]], *, kept_in: Path | None
) -> AsyncGenerator[ServedAtHome, None]:
    build_phone_page()
    log_to_output(logging.WARNING)
    listening = listens(port)
    address = f"http://localhost:{port_of(listening)}"
    with tempfile.TemporaryDirectory() as passing:
        voicewell = ServedAtHome(SystemClock(), kept_in or Path(passing), address, conversation=conversation)
        async with serving(voicewell, listening, tls=None):
            talking = started(voicewell.talking())
            try:
                yield voicewell
            finally:
                talking.cancel()
                await voicewell.machine.sessions.stop()
