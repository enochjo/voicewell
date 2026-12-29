import asyncio
import re
import tempfile
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from voicewell.faked_voicewell.held_phone import (
    BELOW_THE_TAB,
    SHOWS_WITHIN_SECONDS,
    FromTheTab,
    NoPhone,
    NotOnTheScreen,
)
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.wire import read_by_name

__all__ = ["IPhone", "simulated_iphone"]

_MODEL = "iPhone 15 Pro"
_LOG = "log"
_START = Path(__file__).with_name("start.sh")
_STARTS_WITHIN_SECONDS = 300
_ANSWERS_WITHIN_SECONDS = 300
_STILL_WITHIN_SECONDS = 1.5


class IPhone:
    kind = "iphone"

    def __init__(self, finger: "_Finger", log: Path) -> None:
        self._finger = finger
        self._log = log

    async def opens(self, address: str) -> None:
        await self._does("open", what=address)

    async def taps(self, name: str) -> None:
        await self._does("tap", what=name)

    async def types(self, words: str) -> None:
        await self._does("type", what=words)

    async def swipes_down(self) -> None:
        await self._does("swipe-down", what="")

    async def scrolls(self, words: str, to: FromTheTab) -> None:
        await self._asks(SHOWS_WITHIN_SECONDS, "scroll", what=words, also={"belowTheTab": BELOW_THE_TAB[to]})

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
        await self._asks(seconds, does, what=what, also={})

    async def _asks(self, seconds: float, does: str, *, what: str, also: Mapping[str, float]) -> None:
        self._finger.asks.put_nowait({"does": does, "what": what, "within": seconds, **also})
        went = await _went(self._finger, seconds + _ANSWERS_WITHIN_SECONDS, self._log)
        match went.how:
            case "did":
                pass
            case "started":
                raise NotOnTheScreen(f'Can\'t {does} "{what}". The Finger stalled and has started again.')
            case "not-there":
                says = dict.fromkeys(re.findall(r"label: '(.*?)'(?:,|$)", went.screen, re.MULTILINE))
                raise NotOnTheScreen("\n  ".join([f'Can\'t {does} "{what}". The screen has:', *says]))


@dataclass(frozen=True)
class _Went:
    how: Literal["started", "did", "not-there"]
    screen: str


class _Finger:
    def __init__(self) -> None:
        self.asks: asyncio.Queue[dict[str, str | float] | None] = asyncio.Queue()
        self.went: asyncio.Queue[_Went] = asyncio.Queue()

    async def answers(self, request: Request) -> Response:
        self.went.put_nowait(read_by_name({**request.path_params, "screen": (await request.body()).decode()}, _Went))
        ask = await self.asks.get()
        if ask is None:
            self.asks.put_nowait(None)
            return Response(status_code=503)
        return JSONResponse(ask)


@asynccontextmanager
async def simulated_iphone() -> AsyncGenerator[IPhone, None]:
    udid = await _made()
    finger, listening = _Finger(), listens(0)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        async with serving(Starlette(routes=[Route("/{how}", finger.answers, methods=["POST"])]), listening):
            try:
                await _started(finger, udid, asks_at=f"http://127.0.0.1:{port_of(listening)}/", folder=Path(folder))
                yield IPhone(finger, Path(folder) / _LOG)
            finally:
                finger.asks.put_nowait(None)
                await _run("xcrun", "simctl", "delete", udid)


def _room_for(picture: Path) -> str:
    picture.parent.mkdir(parents=True, exist_ok=True)
    return str(picture.absolute())


async def _made() -> str:
    try:
        return (await _run("xcrun", "simctl", "create", "Voicewell", _MODEL)).strip()
    except FileNotFoundError as missing:
        raise NoPhone(
            "The simulated iPhone needs a Mac. Ask GitHub for one: "
            "https://github.com/enochjo/voicewell/actions/workflows/iphone.yml"
        ) from missing


async def _started(finger: _Finger, udid: str, *, asks_at: str, folder: Path) -> None:
    await _run("xcrun", "simctl", "bootstatus", udid, "-b")
    keyboard = ("com.apple.keyboard.preferences", "AutomaticMinimizationEnabled", "-bool", "NO")
    await _run("xcrun", "simctl", "spawn", udid, "defaults", "write", *keyboard)
    await _run("xcrun", "simctl", "status_bar", udid, "override", "--time", "9:41")
    await _run(str(_START), str(folder), asks_at, udid)
    await _went(finger, _STARTS_WITHIN_SECONDS, folder / _LOG)


async def _went(finger: _Finger, within_seconds: float, log: Path) -> _Went:
    try:
        return await asyncio.wait_for(finger.went.get(), within_seconds)
    except TimeoutError as never:
        said = await asyncio.to_thread(log.read_text)
        raise NoPhone(f"The Finger on the simulated iPhone doesn't answer. It said:\n{said[-6000:]}") from never


async def _run(*command: str) -> str:
    running = await asyncio.create_subprocess_exec(*command, stdin=DEVNULL, stdout=PIPE, stderr=PIPE)
    printed, complained = await running.communicate()
    if running.returncode is not None and running.returncode != 0:
        raise NoPhone(f"{' '.join(command)} failed: {(printed + complained).decode()[-2000:]}")
    return printed.decode()
