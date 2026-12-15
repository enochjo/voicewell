"""scripts/shelf, on the Mac: the one way people and agents look at and forget the Groups' Remembered voices on the
Home shelf, through the session's own Group voices, with the Session key scripts/shelf read from the Keychain."""

import argparse
import asyncio
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass

from voicewell.group_voices import GroupVoices, RememberedVoice, groups
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import VOICES_FOLDER, TigrisHomeShelf
from voicewell.settings import read_settings
from voicewell.startups import log_to_output


@dataclass(frozen=True)
class ShelfSettings:
    """The Home shelf's bucket, and the Session key, which reaches only the Groups' Remembered voices."""

    tigris_home_bucket: str
    tigris_session_key_id: str
    tigris_session_secret: str


def main() -> None:
    """Prints what scripts/shelf's subcommand, in its words, prints. Forgets only what it listed and the person then
    confirmed; stops, saying why, when a setting is missing or the voices can't be read or forgotten."""
    log_to_output()
    parser = argparse.ArgumentParser(
        prog="scripts/shelf", description="The Groups' Remembered voices on the Home shelf."
    )
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="every Group with a Remembered voice")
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
        settings.tigris_home_bucket, VOICES_FOLDER, settings.tigris_session_key_id, settings.tigris_session_secret
    )
    match words.subcommand:
        case "list":
            print("\n".join(groups(shelf)) or "No Group has a Remembered voice.")
        case "voices":
            print(
                "\n".join(sorted(voice.name for voice in _read(shelf, words.group)[1]))
                or f"{words.group} has no Remembered voice."
            )
        case "forget":
            _forget(shelf, words.group, lambda voice: voice.name == words.name)
        case "forget-group":
            _forget(shelf, words.group, lambda voice: True)
        case unknown:
            # argparse has already refused any other.
            raise AssertionError(unknown)


def _read(shelf: HomeShelf, group: str) -> tuple[GroupVoices, tuple[RememberedVoice, ...]]:
    voices = GroupVoices.on_the_home_shelf(shelf, group)
    # A forget refused as changed meanwhile is found by reading again.
    read = voices.read(lambda _id, _voice: None)
    if read is None:
        sys.exit(f"The voices of {group} couldn't be read, so nothing was changed.")
    return voices, read


def _forget(shelf: HomeShelf, group: str, chosen: Callable[[RememberedVoice], bool]) -> None:
    voices, read = _read(shelf, group)
    going = [voice for voice in read if chosen(voice)]
    if not going:
        sys.exit(f"{group} has no such Remembered voice, so nothing was forgotten.")
    print(f"These Remembered voices of {group} will be forgotten for good:")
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
    # A failed save is only logged, and a voice changed elsewhere since read is left as it is, so read what stayed.
    left = {voice.id for voice in _read(shelf, group)[1]}
    kept = [voice.name for voice in going if voice.id in left]
    if kept:
        sys.exit(f"Not forgotten, as it failed or was changed meanwhile: {', '.join(kept)}. Try again.")
    print(f"Forgotten: {', '.join(voice.name for voice in going)}.")
