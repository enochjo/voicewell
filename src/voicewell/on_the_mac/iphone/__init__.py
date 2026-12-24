"""The one simulated iPhone, and a finger on it: opening a page in its Safari, tapping what is named there, and picturing the
whole screen. It is slimmed to fit the Mac's memory. It and the finger are left on afterwards, as starting them takes long."""

import asyncio
import fcntl
import hashlib
import json
import re
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Literal

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from voicewell.on_the_mac.web import listens, serving

__all__ = ["SHOWS_WITHIN", "IPhone", "the_iphone"]

NAME = "Voicewell slim"
MISSING = f"""There is no simulated iPhone named "{NAME}" on this Mac. Make it with:
  simslim create "iPhone 15 Pro" --name "{NAME}"
  simslim on <the udid that prints> --no-boot"""
START = Path(__file__).with_name("start.sh")
# Whoever holds this file's lock has the iPhone, whichever checkout they run from.
TURN = Path("/tmp/voicewell-iphone")
# Where the finger is built, and the port of this Mac's it asks at, whichever checkout it is from.
FINGER = Path("/tmp/voicewell-finger")
PORT = 47123
# How long, in seconds, a finger already there may take to answer, a new one to start, anything to show, and a picture to
# stand still. Guessed.
ANSWERS_WITHIN = 1
STARTS_WITHIN = 120
SHOWS_WITHIN = 20
STILL_WITHIN = 1.5


class NotOnTheScreen(Exception):
    """What was to be found never showed. The message lists what did."""


class IPhone:
    """The iPhone while its turn is ours. Everything on its screen is found by the words a person would know it by."""

    def __init__(self, udid: str, finger: "_Finger") -> None:
        self._udid = udid
        self._finger = finger

    async def opens(self, address: str) -> None:
        await self._does("open", address)

    async def taps(self, name: str) -> None:
        """Taps the button, link or field called exactly `name`, once it shows."""
        await self._does("tap", name)

    async def types(self, words: str) -> None:
        """Types `words` on the keyboard, once it is up."""
        await self._does("type", words)

    async def swipes(self, way: Literal["up", "down"]) -> None:
        """Swipes the page "up" or "down"."""
        await self._does("swipe", way)

    async def reloads(self) -> None:
        """Loads the page again, with Safari's own button."""
        await self._does("reload", "ReloadButton")

    async def sees(self, words: str, within: float = SHOWS_WITHIN) -> None:
        """Waits until the page says `words`. Raises NotOnTheScreen when it doesn't."""
        await self._does("see", words, within)

    async def copied(self) -> str:
        """What was last copied on it."""
        return (await _run("xcrun", "simctl", "pbpaste", self._udid)).decode()

    async def pictured(self, file: Path) -> None:
        """Pictures the whole screen at full size as `file`, once it stands still, or as it is where something never does."""
        file.parent.mkdir(parents=True, exist_ok=True)
        await self._does("picture", str(file.absolute()), STILL_WITHIN)  # noqa: ASYNC240  # it only reads where we are

    async def _does(self, does: str, what: str, within: float = SHOWS_WITHIN) -> None:
        self._finger.asks.put_nowait({"does": does, "what": what, "within": within})
        if screen := await asyncio.wait_for(self._finger.said.get(), within + STARTS_WITHIN):
            says = dict.fromkeys(re.findall(r"label: '(.*?)'(?:,|$)", screen, re.MULTILINE))
            raise NotOnTheScreen("\n  ".join([f'Can\'t {does} "{what}". The screen has:', *says]))


class _Finger:
    """One finger: what it is asked to do, None once there is no more, and what it said of each."""

    def __init__(self) -> None:
        self.asks: asyncio.Queue[dict[str, str | float] | None] = asyncio.Queue()
        self.said: asyncio.Queue[str] = asyncio.Queue()

    @asynccontextmanager
    async def at(self, path: str, within: float) -> AsyncIterator[None]:
        """Lets it ask at `path` until this ends. Raises TimeoutError when it hasn't `within` seconds."""
        async with serving(Starlette(routes=[Route(path, self._next, methods=["POST"])]), listens(PORT)):
            try:
                await asyncio.wait_for(self.said.get(), within)
                yield
            finally:
                self.asks.put_nowait(None)

    async def _next(self, request: Request) -> Response:
        """The finger says how its last went, and is told what to do next."""
        self.said.put_nowait((await request.body()).decode())
        ask = await self.asks.get()
        if ask is None:
            self.asks.put_nowait(None)
            return Response(status_code=503)
        return JSONResponse(ask)


@asynccontextmanager
async def _finger_on(udid: str) -> AsyncIterator[_Finger]:
    """A finger on the iPhone `udid`, from when it is ready until this ends: the one an earlier run left there, if it is
    this checkout's, or else a new one."""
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


@asynccontextmanager
async def the_iphone() -> AsyncIterator[IPhone]:
    """The iPhone, started if it is off, once whoever has it is done with it."""
    with TURN.open("a") as turn:  # noqa: ASYNC230  # opened in no time, and nothing else runs yet
        if not _taken(turn.fileno()):
            print("Waiting for the iPhone, which another run is using.", file=sys.stderr, flush=True)
            while not _taken(turn.fileno()):  # noqa: ASYNC110  # another program lets go of it
                await asyncio.sleep(0.5)
        devices = json.loads(await _run("xcrun", "simctl", "list", "devices", "available", "-j"))["devices"]
        udid = next((one["udid"] for some in devices.values() for one in some if one["name"] == NAME), None)
        if udid is None:
            raise SystemExit(MISSING)
        await _run("xcrun", "simctl", "bootstatus", udid, "-b")
        # A simulator takes the Mac's keyboard for one plugged into the phone, and would then hide its own.
        keyboard = ("com.apple.keyboard.preferences", "AutomaticMinimizationEnabled", "-bool", "NO")
        await _run("xcrun", "simctl", "spawn", udid, "defaults", "write", *keyboard)
        # So two pictures of one thing are the same picture.
        await _run("xcrun", "simctl", "status_bar", udid, "override", "--time", "9:41")
        async with _finger_on(udid) as finger:
            yield IPhone(udid, finger)


def _taken(turn: int) -> bool:
    try:
        fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


async def _run(*command: str) -> bytes:
    """What `command` prints. Raises RuntimeError, with all it said, when it fails."""
    running = await asyncio.create_subprocess_exec(*command, stdin=DEVNULL, stdout=PIPE, stderr=PIPE)
    printed, complained = await running.communicate()
    if running.returncode:
        raise RuntimeError(f"{' '.join(command)} failed: {complained.decode()[-2000:]}")
    return printed
