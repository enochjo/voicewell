"""What every Bench command on the Mac shares: its settings, the Home shelf and folders they name, and the kind of Card
a command's arguments name."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.home_shelf.adapter import TigrisHomeShelf
from voicewell.settings import SettingsError, read_settings


@dataclass(frozen=True)
class BenchSettings:
    """The Bench's settings, each read from the variable of its name in capitals, such as MAC_BENCH_FOLDER."""

    # The Home shelf's bucket on Tigris, and the key that reads and writes it.
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    # The Mac's folder kept out of git, shared by every checkout, holding the Source meetings in `ami/`, this Mac's
    # copies of Test clip sets in `test-clip-sets/`, and each Bench run's results file and summary in `runs/`.
    mac_bench_folder: str


def shelf_and_folders() -> tuple[HomeShelf, Path, Path]:
    """Reads every setting, stopping with each missing one named; then the Home shelf, the folder of this Mac's
    copies of Test clip sets, and the Mac's Bench folder."""
    try:
        settings = read_settings(BenchSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    shelf = TigrisHomeShelf(settings.tigris_home_bucket, settings.tigris_home_key_id, settings.tigris_home_secret)
    mac_bench_folder = Path(settings.mac_bench_folder)
    local_copies = mac_bench_folder / "test-clip-sets"
    local_copies.mkdir(parents=True, exist_ok=True)
    return shelf, local_copies, mac_bench_folder


def card_kind_in(arguments: list[str]) -> tuple[str | None, list[str]]:
    """The kind of Card a command's `arguments` name, as `--card <kind>` first, or None when they name none, and the
    arguments after it."""
    if arguments[:1] == ["--card"] and len(arguments) > 1:
        return arguments[1], arguments[2:]
    return None, arguments
