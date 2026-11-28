"""The Bench's two commands, run on the Mac and never in the checks: a Bench run, and remaking the Test clip set."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench import SCENARIOS, TEST_CLIP_SET, Ready, Stopped, open_test_clip_set, remake_test_clip_set
from voicewell.bench.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.home_shelf.adapter import TigrisHomeShelf
from voicewell.bench.source_meetings import count_people, read_source_meetings
from voicewell.clock.adapter import SystemClock
from voicewell.settings import SettingsError, read_settings


@dataclass(frozen=True)
class BenchSettings:
    """The Bench's settings, each read from the variable of its name in capitals, such as MAC_BENCH_FOLDER."""

    # The Home shelf's bucket on Tigris, and the key that reads and writes it.
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    # The Mac's folder kept out of git, shared by every checkout, holding the Source meetings in `ami/` and this
    # Mac's copies of Test clip sets in `test-clip-sets/`.
    mac_bench_folder: str


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then
    opens the set the code names and says what it is ready to play, or exits 1 saying why it stopped."""
    shelf, local_copies, _ = _put_together()
    match open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, local_copies):
        case Stopped(reason):
            sys.exit(reason)
        case Ready(test_clips):
            print(f"The Test clip set {TEST_CLIP_SET[:8]} is ready on this Mac:")
            for recipe in SCENARIOS:
                clips = [clip for clip in test_clips if clip.scenario == recipe.scenario]
                phones = sum(len(clip.phones) for clip in clips)
                print(f"  {recipe.scenario}: {len(clips)} Test clips, heard by {phones} simulated Phones in all.")


def remake_main() -> None:
    """The command that remakes the Test clip set, run as scripts/remake-test-clip-set and never by a Bench run:
    composes every Scenario's Test clips from the Source meetings on this Mac, fetching from AMI any it lacks first,
    keeps the set on the Home shelf and a copy on this Mac, and prints the fingerprint to record as TEST_CLIP_SET."""
    shelf, local_copies, mac_bench_folder = _put_together()
    meetings = {meeting for recipe in SCENARIOS for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(mac_bench_folder / "ami", meetings, AmiDownloadSite(SystemClock()))
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in SCENARIOS)} Test clips from {people} people, {women} women...")
    fingerprint = remake_test_clip_set(SCENARIOS, sources, shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    print(f'Record it in src/voicewell/bench/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')


def _put_together() -> tuple[HomeShelf, Path, Path]:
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
