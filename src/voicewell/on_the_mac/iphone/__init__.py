import asyncio
import fcntl
import hashlib
import json
import re
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from pathlib import Path
from typing import Literal

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from voicewell.on_the_mac.web import listens, serving

__all__ = ["SHOWS_WITHIN", "FromTheTab", "IPhone", "on_the_iphone"]

NAME = "Voicewell slim"
MISSING = f"""There is no simulated iPhone named "{NAME}" on this Mac. Make it with:
  simslim create "iPhone 15 Pro" --name "{NAME}"
  simslim on <the udid that prints> --no-boot"""
START = Path(__file__).with_name("start.sh")
TURN = Path("/tmp/voicewell-iphone")
FINGER = Path("/tmp/voicewell-finger")
PORT = 47123
ANSWERS_WITHIN = 1
STARTS_WITHIN = 120
SHOWS_WITHIN = 20
STILL_WITHIN = 1.5

type FromTheTab = Literal["far-from", "near", "beside"]


class NotOnTheScreen(Exception):
    pass


class IPhone:
    def __init__(self, udid: str, finger: "_Finger") -> None:
        self._udid = udid
        self._finger = finger

    async def opens(self, address: str) -> None:
        await self._does("open", address)

    async def taps(self, name: str) -> None:
        await self._does("tap", name)

    async def types(self, words: str) -> None:
        await self._does("type", words)

    async def swipes(self, way: Literal["up", "down"]) -> None:
        await self._does("swipe", way)

    async def scrolls(self, words: str, to: FromTheTab) -> None:
        await self._does(to, words)

    async def reloads(self) -> None:
        await self._does("reload", "ReloadButton")

    async def sees(self, words: str, within: float = SHOWS_WITHIN) -> None:
        await self._does("see", words, within)

    async def copied(self) -> str:
        return (await _run("xcrun", "simctl", "pbpaste", self._udid)).decode()

    async def pictured(self, file: Path) -> None:
        await self._does("picture", await asyncio.to_thread(_room_for, file), STILL_WITHIN)

    async def _does(self, does: str, what: str, within: float = SHOWS_WITHIN) -> None:
        self._finger.asks.put_nowait({"does": does, "what": what, "within": within})
        if screen := await asyncio.wait_for(self._finger.said.get(), within + STARTS_WITHIN):
            says = dict.fromkeys(re.findall(r"label: '(.*?)'(?:,|$)", screen, re.MULTILINE))
            raise NotOnTheScreen("\n  ".join([f'Can\'t {does} "{what}". The screen has:', *says]))


class _Finger:
    def __init__(self) -> None:
        self.asks: asyncio.Queue[dict[str, str | float] | None] = asyncio.Queue()
        self.said: asyncio.Queue[str] = asyncio.Queue()

    @asynccontextmanager
    async def at(self, path: str, within: float) -> AsyncIterator[None]:
        async with serving(Starlette(routes=[Route(path, self._next, methods=["POST"])]), listens(PORT)):
            try:
                await asyncio.wait_for(self.said.get(), within)
                yield
            finally:
                self.asks.put_nowait(None)

    async def _next(self, request: Request) -> Response:
        self.said.put_nowait((await request.body()).decode())
        ask = await self.asks.get()
        if ask is None:
            self.asks.put_nowait(None)
            return Response(status_code=503)
        return JSONResponse(ask)


@asynccontextmanager
async def _finger_on(udid: str) -> AsyncIterator[_Finger]:
    made_of = hashlib.sha256(b"".join(file.read_bytes() for file in (START, START.with_name("finger.swift"))))
    asks_at = f"/{made_of.hexdigest()}"
    async with AsyncExitStack() as stack:
        finger = _Finger()
        try:
            await stack.enter_async_context(finger.at(asks_at, ANSWERS_WITHIN))
        except TimeoutError:
            await _run(str(START), str(FINGER), f"http://127.0.0.1:{PORT}{asks_at}", udid)
            finger = _Finger()
            try:
                await stack.enter_async_context(finger.at(asks_at, STARTS_WITHIN))
            except TimeoutError:
                print((FINGER / "log").read_text()[-3000:], file=sys.stderr)
                raise
        yield finger


def on_the_iphone[Done](does: Callable[[IPhone], Awaitable[Done]]) -> Done:
    async def done() -> Done:
        async with _the_iphone() as iphone:
            return await does(iphone)

    with _turn():
        return asyncio.run(done())


@contextmanager
def _turn() -> Iterator[None]:
    with TURN.open("a") as turn:
        try:
            fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Waiting for the iPhone, which another run is using.", file=sys.stderr, flush=True)
            fcntl.flock(turn, fcntl.LOCK_EX)
        yield


@asynccontextmanager
async def _the_iphone() -> AsyncIterator[IPhone]:
    devices = json.loads(await _run("xcrun", "simctl", "list", "devices", "available", "-j"))["devices"]
    udid = next((one["udid"] for some in devices.values() for one in some if one["name"] == NAME), None)
    if udid is None:
        raise SystemExit(MISSING)
    await _run("xcrun", "simctl", "bootstatus", udid, "-b")
    keyboard = ("com.apple.keyboard.preferences", "AutomaticMinimizationEnabled", "-bool", "NO")
    await _run("xcrun", "simctl", "spawn", udid, "defaults", "write", *keyboard)
    await _run("xcrun", "simctl", "status_bar", udid, "override", "--time", "9:41")
    async with _finger_on(udid) as finger:
        yield IPhone(udid, finger)


def _room_for(picture: Path) -> str:
    picture.parent.mkdir(parents=True, exist_ok=True)
    return str(picture.absolute())


async def _run(*command: str) -> bytes:
    running = await asyncio.create_subprocess_exec(*command, stdin=DEVNULL, stdout=PIPE, stderr=PIPE)
    printed, complained = await running.communicate()
    if running.returncode:
        raise RuntimeError(f"{' '.join(command)} failed: {complained.decode()[-2000:]}")
    return printed
