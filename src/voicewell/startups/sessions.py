"""scripts/sessions, on the Front desk's machine: puts Renting together beside the running Front desk, on its database,
and runs Renting's sessions command through it."""

import asyncio
import os
import sys

from voicewell.front_desk.renting.command import sessions_command
from voicewell.shared.settings import read_settings
from voicewell.startups.front_desk import FrontDeskSettings, put_together


def main() -> None:
    """Prints what scripts/sessions' subcommand, in the command's words, prints, with the Front desk's settings."""
    desk = put_together(read_settings(os.environ, FrontDeskSettings))
    print(asyncio.run(sessions_command(sys.argv[1:], desk.renting)), end="")
