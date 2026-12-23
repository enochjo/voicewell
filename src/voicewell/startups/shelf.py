"""scripts/shelf, on the Mac: the one way people and agents look at and forget the Groups' Enrolled voices on the
Home shelf, through the session's own Group voices, with the Home shelf's key scripts/shelf read from the Keychain."""

import argparse
import asyncio
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass

from voicewell.session.group_voices import EnrolledVoice, GroupVoices
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.home_shelf.adapter import VOICES_FOLDER, TigrisHomeShelf
from voicewell.shared.settings import read_settings
from voicewell.shared.voice_files import groups, on_the_home_shelf
from voicewell.startups import log_to_output


@dataclass(frozen=True)
class ShelfSettings:
    """The Home shelf's bucket, and the key to all of it."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


def main() -> None:
    """Prints what scripts/shelf's subcommand, in its words, prints. Forgets only what it listed and the person then
    confirmed; stops, saying why, when a setting is missing or the voices can't be read or forgotten."""
    log_to_output()
    parser = argparse.ArgumentParser(prog="scripts/shelf", description="The Groups' Enrolled voices on the Home shelf.")
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="every Group with a Enrolled voice")
    voices = subcommands.add_parser("voices", help="a Group's Voice names")
    voices.add_argument("group", help="the Group's permanent id, as list shows it")
    forget = subcommands.add_parser("forget", help="forget one voice of a Group, after asking")
    forget.add_argument("group", help="the Group's permanent id, as list shows it")
    forget.add_argument("name", help="the voice's Voice name, as voices shows it")
    forget_group = subcommands.add_parser("forget-group", help="forget every voice of a Group, after asking")
    forget_group.add_argument("group", help="the Group's permanent id, as list shows it")
    words = parser.parse_args()
    settings = read_settings(os.environ, ShelfSettings)
    shelf = TigrisHomeShelf(
        settings.tigris_home_bucket, VOICES_FOLDER, settings.tigris_home_key_id, settings.tigris_home_secret
    )
    match words.subcommand:
        case "list":
            print("\n".join(groups(shelf)) or "No Group has a Enrolled voice.")
        case "voices":
            print(
                "\n".join(sorted(voice.name for voice in _read(shelf, words.group)[1]))
                or f"{words.group} has no Enrolled voice."
            )
        case "forget":
            _forget(shelf, words.group, lambda voice: voice.name == words.name)
        case "forget-group":
            _forget(shelf, words.group, lambda voice: True)
        case unknown:
            # argparse has already refused any other.
            raise AssertionError(unknown)


def _read(shelf: HomeShelf, group: str) -> tuple[GroupVoices, tuple[EnrolledVoice, ...]]:
    voices = GroupVoices.kept_in(on_the_home_shelf(shelf, group), SystemClock())
    # A forget refused as changed meanwhile is found by reading again.
    read = voices.read(lambda _id, _voice: None)
    if read is None:
        sys.exit(f"The voices of {group} couldn't be read, so nothing was changed.")
    return voices, read


def _forget(shelf: HomeShelf, group: str, chosen: Callable[[EnrolledVoice], bool]) -> None:
    voices, read = _read(shelf, group)
    going = [voice for voice in read if chosen(voice)]
    if not going:
        sys.exit(f"{group} has no such Enrolled voice, so nothing was forgotten.")
    print(f"These Enrolled voices of {group} will be forgotten for good:")
    for voice in going:
        print(f"  {voice.name}")
    try:
        answer = input("Type yes to forget them: ")
    except EOFError:
        answer = ""
    if answer.strip() != "yes":
        sys.exit("Nothing was forgotten.")

    async def forgotten() -> None:
        for voice in going:
            voices.forget(voice.id)
        await voices.saved()

    asyncio.run(forgotten())
    # A voice changed elsewhere since read is left as it is, so read what stayed.
    left = {voice.id for voice in _read(shelf, group)[1]}
    kept = [voice.name for voice in going if voice.id in left]
    if kept:
        sys.exit(f"Not forgotten, as it was changed meanwhile: {', '.join(kept)}. Try again.")
    print(f"Forgotten: {', '.join(voice.name for voice in going)}.")
