import argparse
import sys
from functools import partial
from typing import get_args

from voicewell.faked_voicewell.iphone import FromTheTab, IPhone, NoIPhone, on_the_iphone
from voicewell.faked_voicewell.moments import MOMENTS, Scrolled, pictured
from voicewell.faked_voicewell.sessions import PICTURES as SESSION_PICTURES
from voicewell.faked_voicewell.sessions import SESSIONS, played


def main() -> None:
    moments = ", ".join(f'"{name}"' for name in (*MOMENTS, *SESSIONS))
    parser = argparse.ArgumentParser(
        prog="scripts/picture",
        description="Opens the faked Voicewell in one of its moments on the simulated iPhone, and pictures it.",
    )
    parser.add_argument("moment", choices=[*MOMENTS, *SESSIONS], metavar="moment", help=f"one of {moments}")
    parser.add_argument("taps", nargs="*", help="the names of what to tap there first, in turn, such as Menu")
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
    words = parser.parse_args()
    try:
        _pictures(parser, words)
    except NoIPhone as told:
        print(told, file=sys.stderr)
        sys.exit(2)


def _pictures(parser: argparse.ArgumentParser, words: argparse.Namespace) -> None:
    if words.moment in MOMENTS:
        pictures = on_the_iphone(
            lambda iphone: pictured(words.moment, iphone, taps=words.taps, scrolled=words.scrolled)
        )
        print(*(f"{one.picture}\n{one.measurements}" for one in pictures), sep="\n")
    elif words.taps or words.scrolled:
        parser.error("a whole session taps and scrolls for itself: name only the session")
    else:
        print(on_the_iphone(lambda iphone: _play(iphone, words.moment)))


def _placed(place: FromTheTab, words: str) -> Scrolled:
    return Scrolled(place, words)


async def _play(iphone: IPhone, whole: str) -> str:
    session = await played(whole, iphone)
    other = session.other_phone
    return "\n".join(
        [
            *(str(SESSION_PICTURES / f"{name}.png") for name in session.screens),
            f"The other Phone read {', '.join(other.captions)}, and {'saw' if other.screen.ended else 'never saw'} it end.",
            f"{session.gpus_kept} of the {session.gpus_rented} GPUs rented are still rented.",
        ]
    )
