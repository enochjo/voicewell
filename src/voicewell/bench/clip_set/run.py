"""The command scripts/bench remake, and the whole remake with its outside services handed in, AMI's download site
among them."""

import asyncio
import os
import shutil
import urllib.error
from urllib.request import urlopen  # noqa: TID251 - Outside systems are ports, handed in: a Bench command may build an adapter, and this one plugs in AMI's download site
from collections.abc import Sequence
from functools import partial
from pathlib import Path

from voicewell.bench.command_line import ON_THE_MAC, parser, with_fitting
from voicewell.bench.from_settings import mac_from_settings
from voicewell.bench.clip_set.definitions import Recipe
from voicewell.bench.clip_set.scenarios import FITTING_SCENARIOS, SCENARIOS
from voicewell.bench.clip_set.storage import keep_test_clip_set
from voicewell.bench.clip_set.composing import compose
from voicewell.bench.clip_set.source_meetings import count_people, read_source_meetings
from voicewell.clock import Clock
from voicewell.home_shelf import HomeShelf
from voicewell.startups import log_to_output

AMI_MIRROR = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
# AMI's site answered 503 while busy, twice while fetching the Source meetings for #71; how long to wait and how often
# to try are guessed, not measured.
BUSY_WAIT_SECONDS = 30.0
TRIES = 5
BUSY = 503


class AmiDownloadSite:
    """AMI's download site, where remaking a Test clip set fetches Source meetings it lacks. Nothing tested fetches, so
    it has no fake."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def fetch(self, meeting: str, file_name: str, to: Path) -> None:
        """Puts `meeting`'s audio file `file_name`, such as "IS1001b.Headset-0.wav", at `to`, which holds either the
        whole file or nothing, even when fetching fails partway."""
        partial_file = to.with_name(f"{to.name}.part")
        for tried in range(1, TRIES + 1):
            try:
                with urlopen(f"{AMI_MIRROR}/{meeting}/audio/{file_name}") as response:
                    with partial_file.open("wb") as out:
                        shutil.copyfileobj(response, out)
                break
            except urllib.error.HTTPError as refused:
                if refused.code != BUSY or tried == TRIES:
                    raise
                asyncio.run(self._clock.sleep(BUSY_WAIT_SECONDS))
        partial_file.rename(to)


def main() -> None:
    """scripts/bench remake: remakes the Test clip set and prints its fingerprint, to be recorded as TEST_CLIP_SET; with
    --fitting, the Fitting clip set, to be recorded as FITTING_CLIP_SET."""
    fitting = with_fitting(parser()).parse_args().fitting
    log_to_output(ON_THE_MAC)
    mac, _ = mac_from_settings(os.environ)
    ami_site = AmiDownloadSite(mac.clock)
    scenarios, name = (FITTING_SCENARIOS, "FITTING_CLIP_SET") if fitting else (SCENARIOS, "TEST_CLIP_SET")
    fingerprint = remake_test_clips(scenarios, mac.ami_folder, ami_site, mac.shelf, mac.local_copies)
    print(f'Record it in src/voicewell/bench/clip_set/scenarios.py as {name} = "{fingerprint}"')


def remake_test_clips(
    scenarios: Sequence[Recipe], ami_folder: Path, ami_site: AmiDownloadSite, shelf: HomeShelf, local_copies: Path
) -> str:
    """Composes every Scenario's Test clips afresh from the Source meetings, fetching from `ami_site` any `ami_folder`
    lacks, keeps the new set on `shelf` and in `local_copies`, and returns its fingerprint."""
    meetings = {meeting for recipe in scenarios for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(ami_folder, meetings, ami_site.fetch)
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in scenarios)} Test clips from {people} people, {women} women...")
    fingerprint = keep_test_clip_set(scenarios, partial(compose, sources=sources), shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    return fingerprint
