"""What every Bench command shares on the command line: its help, which is the map's routing table, and how much it logs
on the Mac."""

import argparse
import logging
from pathlib import Path

from voicewell.hearing.candidates import CANDIDATES, TODAY

# Warnings only, so a replayed session's entry for every Shared trip doesn't bury them.
ON_THE_MAC = logging.WARNING

# The Bench's map, whose routing table is the help, so the commands are listed in one place.
MAP = Path(__file__).parent / "CONTEXT.md"
ROUTING = "You want, run, go to"


def parser() -> argparse.ArgumentParser:
    """The help, and nothing else to read."""
    sections = dict(section.partition("\n")[::2] for section in MAP.read_text().split("\n## ")[1:])
    if ROUTING not in sections:
        raise LookupError(f"{MAP} has no '## {ROUTING}' section to print as the help")
    routing = sections[ROUTING].strip()
    arguments = argparse.ArgumentParser(
        prog="scripts/bench",
        allow_abbrev=False,
        description=f"{routing}\n\nThe candidates: {', '.join(CANDIDATES)}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    return arguments


def parser_with_candidate() -> argparse.ArgumentParser:
    """The help, and `--candidate NAME`, a candidate build's name, today's unless given."""
    arguments = parser()
    arguments.add_argument(
        "--candidate", choices=CANDIDATES, default=TODAY.name, metavar="NAME", help=argparse.SUPPRESS
    )
    return arguments


def with_fitting(arguments: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """`arguments` with `--fitting`: aim at the Fitting clip set (map #674) instead of the Test clip set."""
    arguments.add_argument("--fitting", action="store_true", help=argparse.SUPPRESS)
    return arguments
