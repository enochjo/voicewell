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


def parser(*, candidate: bool = False) -> argparse.ArgumentParser:
    """With `candidate`, it reads `--candidate NAME`, a candidate build's name, today's unless given."""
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
    if candidate:
        arguments.add_argument(
            "--candidate", choices=CANDIDATES, default=TODAY.name, metavar="NAME", help=argparse.SUPPRESS
        )
    return arguments
