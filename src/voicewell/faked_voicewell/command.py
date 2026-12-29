import argparse
import asyncio
import sys
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from voicewell.faked_voicewell.browser import ENGINES, DoesNotFillTheScreen, browser_phone
from voicewell.faked_voicewell.held_phone import HeldPhone, NoPhone, NotOnTheScreen
from voicewell.faked_voicewell.iphone import simulated_iphone
from voicewell.faked_voicewell.moments import MOMENTS, Scrolled, pictured
from voicewell.faked_voicewell.sessions import SESSIONS, played
from voicewell.shared.settings import read_command
from voicewell.shared.tasks import WentWrong

_EVERY = "all"
_IPHONE = "iphone"


def main() -> None:
    moments = ", ".join(f'"{name}"' for name in (*MOMENTS, *SESSIONS))
    parser = argparse.ArgumentParser(
        prog="scripts/picture",
        description="Opens the faked Voicewell in one of its moments on a phone, and pictures it.",
    )
    parser.add_argument(
        "moment",
        choices=[*MOMENTS, *SESSIONS, _EVERY],
        metavar="moment",
        help=f'one of {moments}, or "{_EVERY}" of them',
    )
    parser.add_argument("taps", nargs="*", help="the names of what to tap there first, in turn, such as Menu")
    parser.add_argument(
        "--on",
        choices=[*ENGINES, _IPHONE],
        default="webkit",
        help="Safari's browser engine (webkit) unless named: Android's (chromium), or the simulated iPhone on a Mac",
    )
    for place in ("far-from", "near", "beside"):
        parser.add_argument(
            f"--{place}",
            action="append",
            default=[],
            metavar="WORDS",
            help=f"scroll the Bubble with these words until it is {place} the Menu's tab, and picture that",
        )
    words = read_command(parser, parser.parse_args(), _Words)
    if words.moment not in MOMENTS and (words.taps or words.scrolled):
        parser.error("only one moment can be tapped and scrolled: name only the session")
    try:
        sys.exit(asyncio.run(_pictures(words)))
    except NoPhone as told:
        print(told, file=sys.stderr)
        sys.exit(2)


@dataclass(frozen=True)
class _Words:
    moment: str
    taps: tuple[str, ...]
    on: Literal["chromium", "webkit", "iphone"]
    far_from: tuple[str, ...]
    near: tuple[str, ...]
    beside: tuple[str, ...]

    @property
    def scrolled(self) -> Sequence[Scrolled]:
        return [
            *(Scrolled("far-from", words) for words in self.far_from),
            *(Scrolled("near", words) for words in self.near),
            *(Scrolled("beside", words) for words in self.beside),
        ]


async def _pictures(words: _Words) -> int:
    failed = 0
    async with _phone(words) as phone:
        for moment in (*MOMENTS, *SESSIONS) if words.moment == _EVERY else (words.moment,):
            took = await _tried(phone, moment, words)
            if isinstance(took, _NotTaken) and words.on == _IPHONE:
                print(f"{moment}: a tap may have been lost on a slow Mac, so once more.", file=sys.stderr, flush=True)
                took = await _tried(phone, moment, words)
            if isinstance(took, _NotTaken):
                print(f"{moment}: {took.why}", file=sys.stderr, flush=True)
                failed = 1
            else:
                print(*took, sep="\n", flush=True)
    return failed


@dataclass(frozen=True)
class _NotTaken(WentWrong):
    why: str


async def _tried(phone: HeldPhone, moment: str, words: _Words) -> Sequence[Path | str] | _NotTaken:
    try:
        return await _taken(phone, moment, words)
    except (NotOnTheScreen, DoesNotFillTheScreen) as wrong:
        return _NotTaken(str(wrong))


@asynccontextmanager
async def _phone(words: _Words) -> AsyncGenerator[HeldPhone, None]:
    if words.on == "iphone":
        async with simulated_iphone() as iphone:
            yield iphone
    else:
        async with browser_phone(words.on) as browser:
            yield browser


async def _taken(phone: HeldPhone, moment: str, words: _Words) -> Sequence[Path | str]:
    if moment in SESSIONS:
        session = await played(moment, phone)
        still_rented = f"{session.gpus_kept} of the {session.gpus_rented} GPUs rented are still rented."
        return [*session.pictures, still_rented]
    pictures = await pictured(moment, phone, taps=words.taps, scrolled=words.scrolled)
    return [file for one in pictures for file in (one.picture, one.measurements)]
