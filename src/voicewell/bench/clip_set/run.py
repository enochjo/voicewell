"""The command scripts/bench remake, and the whole remake with its outside services handed in."""

import os
from collections.abc import Sequence
from functools import partial
from pathlib import Path

from voicewell.bench.command_line import ON_THE_MAC
from voicewell.bench.from_settings import mac_from_settings
from voicewell.bench.clip_set.definitions import Recipe
from voicewell.bench.clip_set.scenarios import SCENARIOS
from voicewell.bench.clip_set.storage import keep_test_clip_set
from voicewell.bench.clip_set.ami_mirror import AmiDownloadSite
from voicewell.bench.clip_set.composing import compose
from voicewell.bench.clip_set.source_meetings import count_people, read_source_meetings
from voicewell.home_shelf import HomeShelf
from voicewell.startups import log_to_output


def main() -> None:
    """scripts/bench remake."""
    log_to_output(ON_THE_MAC)
    mac, _ = mac_from_settings(os.environ)
    ami = AmiDownloadSite(mac.clock)
    fingerprint = remake_test_clips(SCENARIOS, mac.ami, ami, mac.shelf, mac.local_copies)
    print(f'Record it in src/voicewell/bench/clip_set/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')


def remake_test_clips(
    scenarios: Sequence[Recipe], ami_folder: Path, ami: AmiDownloadSite, shelf: HomeShelf, local_copies: Path
) -> str:
    """Composes every Scenario's Test clips afresh from the Source meetings, fetching from `ami` any `ami_folder`
    lacks, keeps the new set on `shelf` and in `local_copies`, and returns its fingerprint."""
    meetings = {meeting for recipe in scenarios for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(ami_folder, meetings, ami)
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in scenarios)} Test clips from {people} people, {women} women...")
    fingerprint = keep_test_clip_set(scenarios, partial(compose, sources=sources), shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    return fingerprint
