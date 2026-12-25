import asyncio
import fcntl
import hashlib
import json
import os
import re
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from voicewell.on_the_mac.web import listens, serving
from voicewell.shared.settings import read_settings

__all__ = ["SHOWS_WITHIN", "FromTheTab", "IPhone", "on_the_iphone"]

NAME = "Voicewell slim"
START = Path(__file__).with_name("start.sh")
TURN = Path("/tmp/voicewell-iphone")
STARTING = Path("/tmp/voicewell-iphone-starting")
FINGER = Path("/tmp/voicewell-finger")
PORT = 47123
TAKES_BYTES = 3_500_000_000
NO_PRESSURE = 1
LOOKS_AGAIN_AFTER = 1
ANSWERS_WITHIN = 1
STARTS_WITHIN = 120
SHOWS_WITHIN = 20
STILL_WITHIN = 1.5

type FromTheTab = Literal["far-from", "near", "beside"]


class NotOnTheScreen(Exception):
    pass


@dataclass(frozen=True)
class _Settings:
    voicewell_waits: str
    voicewell_iphones: int = 1


@dataclass(frozen=True)
class _Simulated:
    name: str
    udid: str
    booted: bool
    turn: Path
    finger: Path
    port: int


class IPhone:
    def __init__(self, finger: "_Finger") -> None:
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
    async def at(self, port: int, path: str, within: float) -> AsyncIterator[None]:
        async with serving(Starlette(routes=[Route(path, self._next, methods=["POST"])]), listens(port)):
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
async def _finger_on(one: _Simulated) -> AsyncIterator[_Finger]:
    made_of = hashlib.sha256(b"".join(file.read_bytes() for file in (START, START.with_name("finger.swift"))))
    asks_at = f"/{made_of.hexdigest()}"
    async with AsyncExitStack() as stack:
        finger = _Finger()
        try:
            await stack.enter_async_context(finger.at(one.port, asks_at, ANSWERS_WITHIN))
        except TimeoutError:
            await _run(str(START), str(one.finger), f"http://127.0.0.1:{one.port}{asks_at}", one.udid)
            finger = _Finger()
            try:
                await stack.enter_async_context(finger.at(one.port, asks_at, STARTS_WITHIN))
            except TimeoutError:
                print((one.finger / "log").read_text()[-3000:], file=sys.stderr)
                raise
        yield finger


def on_the_iphone[Done](does: Callable[[IPhone], Awaitable[Done]]) -> Done:
    async def done() -> Done:
        async with _a_free_one() as one, _the_iphone(one) as iphone:
            return await does(iphone)

    return asyncio.run(done())


@asynccontextmanager
async def _a_free_one() -> AsyncIterator[_Simulated]:
    settings = read_settings(os.environ, _Settings)
    if settings.voicewell_iphones < 1:
        raise SystemExit("VOICEWELL_IPHONES is how many simulated iPhones may be used at once, so it is at least 1.")
    now, said = asyncio.get_running_loop().time, ""
    waited_from = now()
    while True:
        slimmed = await _slimmed(settings.voicewell_iphones)
        another_runs = any(one.booted for one in slimmed)
        waits_for = "an iPhone, as other runs are using them all"
        for one in slimmed:
            with _tried(one.turn) as held:
                if not held:
                    another_runs = True
                    continue
                if one.booted or await _starts(one, beside_another=another_runs):
                    if said:
                        _log_wait(Path(settings.voicewell_waits), now() - waited_from)
                    yield one
                    return
                waits_for = f'an iPhone in use, or for the memory to start "{one.name}" beside it'
        if waits_for != said:
            print(f"Waiting for {waits_for}.", file=sys.stderr, flush=True)
            said = waits_for
        await asyncio.sleep(LOOKS_AGAIN_AFTER)


def _log_wait(waits: Path, waited: float) -> None:
    with waits.open("a") as log:
        log.write(f"{waited:.2f}\tthis run waited {waited:.0f} s for an iPhone\n")


@contextmanager
def _tried(lock: Path) -> Iterator[bool]:
    with lock.open("a") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            held = False
        else:
            held = True
        yield held


async def _starts(one: _Simulated, *, beside_another: bool) -> bool:
    with _tried(STARTING) as held:
        if not held or (beside_another and not await _has_memory_for_another()):
            return False
        await _run("xcrun", "simctl", "bootstatus", one.udid, "-b")
        return True


async def _slimmed(at_once: int) -> list[_Simulated]:
    listed = json.loads(await _run("xcrun", "simctl", "list", "devices", "available", "-j"))["devices"]
    devices = {one["name"]: one for some in listed.values() for one in some}
    slimmed = []
    for number in range(1, at_once + 1):
        name, suffix = (NAME, "") if number == 1 else (f"{NAME} {number}", f"-{number}")
        if name not in devices:
            raise SystemExit(
                f'There is no simulated iPhone named "{name}" on this Mac. Make it with:\n'
                f'  simslim create "iPhone 15 Pro" --name "{name}"\n'
                "  simslim on <the udid that prints> --no-boot"
            )
        udid, booted = devices[name]["udid"], devices[name]["state"] == "Booted"
        turn, finger = (path.with_name(path.name + suffix) for path in (TURN, FINGER))
        slimmed.append(_Simulated(name, udid, booted, turn, finger, PORT + number - 1))
    return slimmed


async def _has_memory_for_another() -> bool:
    asked = ("kern.memorystatus_vm_pressure_level", "kern.memorystatus_level", "hw.memsize")
    pressure, free_percent, size = map(int, (await _run("sysctl", "-n", *asked)).split())
    return pressure == NO_PRESSURE and size * free_percent // 100 >= TAKES_BYTES


@asynccontextmanager
async def _the_iphone(one: _Simulated) -> AsyncIterator[IPhone]:
    await _run("xcrun", "simctl", "bootstatus", one.udid, "-b")
    await _run("simslim", "verify", one.udid)
    keyboard = ("com.apple.keyboard.preferences", "AutomaticMinimizationEnabled", "-bool", "NO")
    await _run("xcrun", "simctl", "spawn", one.udid, "defaults", "write", *keyboard)
    await _run("xcrun", "simctl", "status_bar", one.udid, "override", "--time", "9:41")
    async with _finger_on(one) as finger:
        yield IPhone(finger)


def _room_for(picture: Path) -> str:
    picture.parent.mkdir(parents=True, exist_ok=True)
    return str(picture.absolute())


async def _run(*command: str) -> bytes:
    running = await asyncio.create_subprocess_exec(*command, stdin=DEVNULL, stdout=PIPE, stderr=PIPE)
    printed, complained = await running.communicate()
    if running.returncode:
        raise RuntimeError(f"{' '.join(command)} failed: {(printed + complained).decode()[-2000:]}")
    return printed
