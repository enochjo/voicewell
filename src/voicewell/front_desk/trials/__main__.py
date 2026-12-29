import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from random import Random

from voicewell.front_desk.trials import played
from voicewell.shared.settings import read_command


@dataclass(frozen=True)
class _Words:
    evenings: int
    first: int
    evening: int | None
    at_once: int


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m voicewell.front_desk.trials", description="The random trials.")
    parser.add_argument("evenings", nargs="?", default=100, help="how many evenings to play")
    parser.add_argument("--first", default=Random().randrange(1_000_000), help="the first one's number")
    parser.add_argument("--evening", help="play the one evening of this number, and tell all that happened")
    parser.add_argument("--at-once", default=2, help="how many to play at once")
    words = read_command(parser, parser.parse_args(), _Words)
    if words.evening is not None:
        evening = played(words.evening)
        print("\n".join(evening.story))
        print(f"Evening {words.evening} rented {evening.gpus_rented} GPUs and had {len(evening.faults)} faults.")
        sys.exit(1 if evening.faults else 0)
    print(f"Playing evenings {words.first} to {words.first + words.evenings - 1}.")
    gpus = faulty = 0
    with ProcessPoolExecutor(words.at_once) as players:
        for evening in players.map(played, range(words.first, words.first + words.evenings)):
            gpus += evening.gpus_rented
            faulty += bool(evening.faults)
            for fault in evening.faults:
                print(f"Evening {evening.number}: {fault}", flush=True)
    print(f"{words.evenings} evenings, {gpus} GPUs rented, {faulty} evenings with a fault.")
    sys.exit(1 if faulty else 0)


if __name__ == "__main__":
    main()
