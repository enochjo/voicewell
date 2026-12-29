import asyncio
import hashlib
import os
import re
import sys
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import AsyncExitStack, ExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from voicewell.shared.locks import HeldByAnother, tried, waiting
from voicewell.shared.serving import listens, serving
from voicewell.shared.settings import as_environment, read_settings
from voicewell.shared.tasks import OutOfTime
from voicewell.shared.wire import read_answer

__all__ = ["SHOWS_WITHIN_SECONDS", "FromTheTab", "IPhone", "NoIPhone", "on_the_iphone"]

_NAME = "Voicewell slim"
_START = Path(__file__).with_name("start.sh")
_TURN = Path("/tmp/voicewell-iphone")
_STARTING = Path("/tmp/voicewell-iphone-starting")
_FINGER = Path("/tmp/voicewell-finger")
_PORT = 47123
_DOES_NOT_COMPILE = 3
_TAKES_BYTES = 3_500_000_000
_NO_PRESSURE = 1
_LOOKS_AGAIN_AFTER_SECONDS = 1
_ANSWERS_WITHIN_SECONDS = 1
_STARTS_WITHIN_SECONDS = 120
SHOWS_WITHIN_SECONDS = 20
_STILL_WITHIN_SECONDS = 1.5

type FromTheTab = Literal["far-from", "near", "beside"]


class _NotOnTheScreen(Exception):
    pass


class NoIPhone(Exception):
    pass


class _CommandFailed(RuntimeError):
    def __init__(self, said: str, status: int | None) -> None:
        super().__init__(said)
        self.status = status


class _FingerDoesNotCompile(Exception):
    pass


@dataclass(frozen=True)
class _Settings:
    voicewell_iphones: int


@dataclass(frozen=True)
class _Simulated:
    name: str
    udid: str
    booted: bool
    turn: Path
    finger: Path
    port: int


@dataclass(frozen=True)
class _Taken:
    one: _Simulated
    until: ExitStack


class IPhone:
    def __init__(self, finger: "_Finger") -> None:
        self._finger = finger

    async def opens(self, address: str) -> None:
        await self._does("open", what=address)

    async def taps(self, name: str) -> None:
        await self._does("tap", what=name)

    async def types(self, words: str) -> None:
        await self._does("type", what=words)

    async def swipes(self, way: Literal["up", "down"]) -> None:
        await self._does("swipe", what=way)

    async def scrolls(self, words: str, to: FromTheTab) -> None:
        await self._does(to, what=words)

    async def reloads(self) -> None:
        await self._does("reload", what="ReloadButton")

    async def sees(self, words: str) -> None:
        await self.sees_within(SHOWS_WITHIN_SECONDS, words)

    async def sees_within(self, seconds: float, words: str) -> None:
        await self._does_within(seconds, "see", what=words)

    async def pictured(self, file: Path) -> None:
        await self._does_within(_STILL_WITHIN_SECONDS, "picture", what=await asyncio.to_thread(_room_for, file))

    async def _does(self, does: str, *, what: str) -> None:
        await self._does_within(SHOWS_WITHIN_SECONDS, does, what=what)

    async def _does_within(self, seconds: float, does: str, *, what: str) -> None:
        self._finger.asks.put_nowait({"does": does, "what": what, "within": seconds})
        if screen := await asyncio.wait_for(self._finger.said.get(), seconds + _STARTS_WITHIN_SECONDS):
            says = dict.fromkeys(re.findall(r"label: '(.*?)'(?:,|$)", screen, re.MULTILINE))
            raise _NotOnTheScreen("\n  ".join([f'Can\'t {does} "{what}". The screen has:', *says]))


class _Finger:
    def __init__(self) -> None:
        self.asks: asyncio.Queue[dict[str, str | float] | None] = asyncio.Queue()
        self.said: asyncio.Queue[str] = asyncio.Queue()

    @asynccontextmanager
    async def at(self, port: int, path: str, within: float) -> AsyncGenerator[None, None]:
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
async def _finger_on(one: _Simulated) -> AsyncGenerator[_Finger, None]:
    made_of = hashlib.sha256(b"".join(file.read_bytes() for file in (_START, _START.with_name("finger.swift"))))
    asks_at = f"/{made_of.hexdigest()}"
    async with AsyncExitStack() as stack:
        finger = await _answering(stack, one.port, asks_at, within_seconds=_ANSWERS_WITHIN_SECONDS)
        if isinstance(finger, OutOfTime):
            await _started(one, asks_at)
            finger = await _answering(stack, one.port, asks_at, within_seconds=_STARTS_WITHIN_SECONDS)
        if isinstance(finger, OutOfTime):
            print((one.finger / "log").read_text()[-3000:], file=sys.stderr)
            raise TimeoutError("the Finger never answered")
        yield finger


async def _answering(stack: AsyncExitStack, port: int, asks_at: str, *, within_seconds: float) -> _Finger | OutOfTime:
    finger = _Finger()
    try:
        await stack.enter_async_context(finger.at(port, asks_at, within_seconds))
    except TimeoutError:
        return OutOfTime()
    return finger


async def _started(one: _Simulated, asks_at: str) -> None:
    try:
        await _run(str(_START), str(one.finger), f"http://127.0.0.1:{one.port}{asks_at}", one.udid)
    except _CommandFailed as failed:
        if failed.status == _DOES_NOT_COMPILE:
            raise _FingerDoesNotCompile(str(failed)) from failed
        raise


def on_the_iphone[Done](does: Callable[[IPhone], Awaitable[Done]]) -> Done:
    async def done() -> Done:
        async with AsyncExitStack() as stack:
            try:
                iphone = await stack.enter_async_context(_the_iphone(await stack.enter_async_context(_a_free_one())))
            except (RuntimeError, TimeoutError, SystemExit) as failed:
                raise NoIPhone(f"The simulated iPhone couldn't be started. {failed}") from failed
            return await does(iphone)

    return asyncio.run(done())


@asynccontextmanager
async def _a_free_one() -> AsyncGenerator[_Simulated, None]:
    at_once = read_settings({**as_environment(_Settings(1)), **os.environ}, _Settings).voicewell_iphones
    if at_once < 1:
        raise NoIPhone("VOICEWELL_IPHONES is how many simulated iPhones may be used at once, so it is at least 1.")
    with waiting(asyncio.get_running_loop().time) as waits_for:
        taken = await _taken(at_once, waits_for)
    with taken.until:
        yield taken.one


async def _taken(at_once: int, waits_for: Callable[[str], None]) -> _Taken:
    while True:
        slimmed = await _slimmed(at_once)
        another_runs = any(one.booted for one in slimmed)
        what = "an iPhone, as other runs are using them all"
        for one in slimmed:
            with ExitStack() as turn:
                if isinstance(turn.enter_context(tried(one.turn)), HeldByAnother):
                    another_runs = True
                    continue
                if one.booted or await _starts(one, beside_another=another_runs):
                    return _Taken(one, until=turn.pop_all())
                what = f'an iPhone in use, or for the memory to start "{one.name}" beside it'
        waits_for(what)
        await asyncio.sleep(_LOOKS_AGAIN_AFTER_SECONDS)


async def _starts(one: _Simulated, *, beside_another: bool) -> bool:
    with tried(_STARTING) as held:
        if isinstance(held, HeldByAnother) or (beside_another and not await _has_memory_for_another()):
            return False
        await _run("xcrun", "simctl", "bootstatus", one.udid, "-b")
        return True


async def _slimmed(at_once: int) -> list[_Simulated]:
    devices = await _made()
    slimmed = []
    for number in range(1, at_once + 1):
        name, suffix = (_NAME, "") if number == 1 else (f"{_NAME} {number}", f"-{number}")
        if isinstance(devices, _NoSimulator) or name not in devices:
            raise NoIPhone(
                f'There is no simulated iPhone named "{name}" here. On a Mac with Xcode, make it with:\n'
                f'  simslim create "iPhone 15 Pro" --name "{name}"\n'
                "  simslim on <the udid that prints> --no-boot\n"
                "Anywhere else, leave its pictures to the owner, as docs/agents/pull-requests.md says."
            )
        udid, booted = devices[name].udid, devices[name].state == "Booted"
        turn, finger = (path.with_name(path.name + suffix) for path in (_TURN, _FINGER))
        slimmed.append(_Simulated(name, udid, booted, turn, finger, _PORT + number - 1))
    return slimmed


@dataclass(frozen=True)
class _Device:
    name: str
    udid: str
    state: str


@dataclass(frozen=True)
class _Devices:
    devices: Mapping[str, tuple[_Device, ...]]


@dataclass(frozen=True)
class _NoSimulator:
    pass


async def _made() -> Mapping[str, _Device] | _NoSimulator:
    try:
        listed = await _run("xcrun", "simctl", "list", "devices", "available", "-j")
    except FileNotFoundError:
        return _NoSimulator()
    except _CommandFailed as failed:
        if 'unable to find utility "simctl"' not in str(failed):
            raise
        return _NoSimulator()
    return {one.name: one for some in read_answer(listed.decode(), _Devices).devices.values() for one in some}


async def _has_memory_for_another() -> bool:
    asked = ("kern.memorystatus_vm_pressure_level", "kern.memorystatus_level", "hw.memsize")
    pressure, free_percent, size = map(int, (await _run("sysctl", "-n", *asked)).split())
    return pressure == _NO_PRESSURE and size * free_percent // 100 >= _TAKES_BYTES


@asynccontextmanager
async def _the_iphone(one: _Simulated) -> AsyncGenerator[IPhone, None]:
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
    if running.returncode is not None and running.returncode != 0:
        said = f"{' '.join(command)} failed: {(printed + complained).decode()[-2000:]}"
        raise _CommandFailed(said, running.returncode)
    return printed
