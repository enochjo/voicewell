import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.faked_voicewell.iphone import IPhone, NoIPhone, on_the_iphone
from voicewell.faked_voicewell.moments import MOMENTS, Scrolled, pictured
from voicewell.faked_voicewell.sessions import PICTURES as SESSION_PICTURES
from voicewell.faked_voicewell.sessions import SESSIONS, played
from voicewell.shared.settings import read_command


def main() -> None:
    moments = ", ".join(f'"{name}"' for name in (*MOMENTS, *SESSIONS))
    parser = argparse.ArgumentParser(
        prog="scripts/picture",
        description="Opens the faked Voicewell in one of its moments on the simulated iPhone, and pictures it.",
    )
    parser.add_argument("moment", choices=[*MOMENTS, *SESSIONS], metavar="moment", help=f"one of {moments}")
    parser.add_argument("taps", nargs="*", help="the names of what to tap there first, in turn, such as Menu")
    for place in ("far-from", "near", "beside"):
        parser.add_argument(
            f"--{place}",
            action="append",
            default=[],
            metavar="WORDS",
            help=f"scroll the Bubble with these words until it is {place} the Menu's tab, and picture that",
        )
    words = parser.parse_args()
    try:
        _pictures(parser, read_command(parser, words, _Words))
    except NoIPhone as told:
        print(told, file=sys.stderr)
        sys.exit(2)


@dataclass(frozen=True)
class _Words:
    moment: str
    taps: tuple[str, ...]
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


def _pictures(parser: argparse.ArgumentParser, words: _Words) -> None:
    if words.moment in MOMENTS:
        pictures = on_the_iphone(
            lambda iphone: pictured(words.moment, iphone, taps=words.taps, scrolled=words.scrolled)
        )
        print(*(f"{one.picture}\n{one.measurements}" for one in pictures), sep="\n")
    elif words.taps or words.scrolled:
        parser.error("a whole session taps and scrolls for itself: name only the session")
    else:
        print(on_the_iphone(lambda iphone: _play(iphone, words.moment)))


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
