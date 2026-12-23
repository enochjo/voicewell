"""scripts/credits, on the Front desk's machine: puts the Front desk's modules together beside the running Front desk,
on its database, and runs Credits' command through its Accounts and their Credits."""

import os
import sys

from voicewell.front_desk.credits.command import credits_command
from voicewell.shared.settings import read_settings
from voicewell.startups.front_desk import FrontDeskSettings, put_together


def main() -> None:
    """Prints what scripts/credits' subcommand, in the command's words, prints, with the Front desk's settings."""
    desk = put_together(read_settings(os.environ, FrontDeskSettings))
    print(credits_command(sys.argv[1:], desk.accounts, desk.credits), end="")
