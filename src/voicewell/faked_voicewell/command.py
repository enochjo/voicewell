import argparse
import asyncio
import sys
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from typing import get_args

from voicewell.faked_voicewell.browser import ENGINES, DoesNotFillTheScreen, browser_phone
from voicewell.faked_voicewell.held_phone import FromTheTab, HeldPhone, NoPhone, NotOnTheScreen
from voicewell.faked_voicewell.iphone import simulated_iphone
from voicewell.faked_voicewell.moments import MOMENTS, Scrolled, pictured
from voicewell.faked_voicewell.sessions import SESSIONS, played

_EVERY = "all"
_IPHONE = "iphone"


class _PictureAsked(argparse.Namespace):
    moment: str
    taps: Sequence[str]
    on: str
    scrolled: Sequence[Scrolled]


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
    for place in get_args(FromTheTab.__value__):
        parser.add_argument(
            f"--{place}",
            action="append",
            dest="scrolled",
            default=[],
            metavar="WORDS",
            type=partial(_placed, place),
            help=f"scroll the Bubble with these words until it is {place} the Menu's tab, and picture that",
        )
    words = parser.parse_args(namespace=_PictureAsked())
    if words.moment not in MOMENTS and (words.taps or words.scrolled):
        parser.error("only one moment can be tapped and scrolled: name only the session")
    try:
        sys.exit(asyncio.run(_pictures(words)))
    except NoPhone as told:
        print(told, file=sys.stderr)
        sys.exit(2)


def _placed(place: FromTheTab, words: str) -> Scrolled:
    return Scrolled(place, words)


async def _pictures(words: _PictureAsked) -> int:
    failed = 0
    async with _phone(words.on) as phone:
        for moment in (*MOMENTS, *SESSIONS) if words.moment == _EVERY else (words.moment,):
            wrong = await _goes_wrong(phone, moment, words)
            if wrong is not None and words.on == _IPHONE:
                print(f"{moment}: a tap may have been lost on a slow Mac, so once more.", file=sys.stderr, flush=True)
                wrong = await _goes_wrong(phone, moment, words)
            if wrong is not None:
                print(f"{moment}: {wrong}", file=sys.stderr, flush=True)
                failed = 1
    return failed


async def _goes_wrong(phone: HeldPhone, moment: str, words: _PictureAsked) -> Exception | None:
    try:
        print(*await _taken(phone, moment, words), sep="\n", flush=True)
    except (NotOnTheScreen, DoesNotFillTheScreen) as wrong:
        return wrong
    return None


@asynccontextmanager
async def _phone(on: str) -> AsyncGenerator[HeldPhone, None]:
    if on == _IPHONE:
        async with simulated_iphone() as iphone:
            yield iphone
    else:
        engine = next(engine for engine in ENGINES if engine == on)
        async with browser_phone(engine, dots_per_px=3) as browser:
            yield browser


async def _taken(phone: HeldPhone, moment: str, words: _PictureAsked) -> Sequence[Path | str]:
    if moment in SESSIONS:
        session = await played(moment, phone)
        still_rented = f"{session.gpus_kept} of the {session.gpus_rented} GPUs rented are still rented."
        return [*session.pictures, still_rented]
    pictures = await pictured(moment, phone, taps=words.taps, scrolled=words.scrolled)
    return [file for one in pictures for file in (one.picture, one.measurements)]
