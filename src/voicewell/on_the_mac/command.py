import argparse
import json
import re
from collections.abc import Sequence
from pathlib import Path

from voicewell.on_the_mac.iphone import IPhone, on_the_iphone
from voicewell.on_the_mac.moments import ANN, MOMENTS
from voicewell.on_the_mac.served import served
from voicewell.on_the_mac.sessions import PICTURES as SESSION_PICTURES
from voicewell.on_the_mac.sessions import SESSIONS, played

PICTURES = Path("phone_page/pictures")


def main() -> None:
    moments = ", ".join(f'"{name}"' for name in (*MOMENTS, *SESSIONS))
    parser = argparse.ArgumentParser(
        prog="scripts/picture",
        description="Opens the faked Voicewell in one of its moments on the simulated iPhone, and pictures it.",
    )
    parser.add_argument("moment", choices=[*MOMENTS, *SESSIONS], metavar="moment", help=f"one of {moments}")
    parser.add_argument("taps", nargs="*", help="the names of what to tap there first, in turn, such as Menu")
    words = parser.parse_args()
    if words.moment in MOMENTS:
        print(on_the_iphone(lambda iphone: _picture(iphone, words.moment, words.taps)))
    elif words.taps:
        parser.error("a whole session taps for itself: name only the session")
    else:
        print(on_the_iphone(lambda iphone: _play(iphone, words.moment)))


async def _picture(iphone: IPhone, moment: str, taps: Sequence[str]) -> str:
    file = PICTURES / ("-".join(re.findall(r"\w+", " ".join([moment, *taps]).lower())) + ".png")
    async with served(0) as voicewell, MOMENTS[moment](voicewell, iphone):
        for name in taps:
            await iphone.taps(name)
        await iphone.pictured(file)
        shown = await voicewell.shown_on(ANN)
        measured = file.with_suffix(".json")
        measured.write_text(json.dumps(shown.things, indent=1, ensure_ascii=False) + "\n")
    return f"{file}\n{measured}"


async def _play(iphone: IPhone, whole: str) -> str:
    session = await played(whole, iphone)
    other = session.other_phone
    return "\n".join(
        [
            *(str(SESSION_PICTURES / f"{name}.png") for name in session.screens),
            f"The other Phone read {', '.join(other.bubbles)}, and {'saw' if other.ended else 'never saw'} it end.",
            f"{session.gpus_kept} of the {session.gpus_rented} GPUs rented are still rented.",
        ]
    )
