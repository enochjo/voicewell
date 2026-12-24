"""scripts/picture: opens the faked Voicewell in one of its moments on the simulated iPhone, and pictures it."""

import argparse
import asyncio
import json
import re
from collections.abc import Sequence
from pathlib import Path

from voicewell.on_the_mac.iphone import the_iphone
from voicewell.on_the_mac.moments import ANN, MOMENTS
from voicewell.on_the_mac.served import served

PICTURES = Path("phone_page/pictures")


def main() -> None:
    """Pictures the moment named, and says where the picture and what was measured on it are."""
    moments = ", ".join(f'"{name}"' for name in MOMENTS)
    parser = argparse.ArgumentParser(prog="scripts/picture", description=__doc__)
    parser.add_argument("moment", choices=MOMENTS, metavar="moment", help=f"one of {moments}")
    parser.add_argument("taps", nargs="*", help="the names of what to tap there first, in turn, such as Menu")
    words = parser.parse_args()
    asyncio.run(_picture(words.moment, words.taps))


async def _picture(moment: str, taps: Sequence[str]) -> None:
    file = PICTURES / ("-".join(re.findall(r"\w+", " ".join([moment, *taps]).lower())) + ".png")
    async with served(0) as voicewell, the_iphone() as iphone, MOMENTS[moment](voicewell, iphone):
        for name in taps:
            await iphone.taps(name)
        await iphone.pictured(file)
        shown = await voicewell.shown_on(ANN)
        measured = file.with_suffix(".json")
        measured.write_text(json.dumps(shown.things, indent=1, ensure_ascii=False) + "\n")
    print(f"{file}\n{measured}")
