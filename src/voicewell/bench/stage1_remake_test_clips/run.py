"""Stage 1's command, scripts/bench remake, and the whole stage with its outside services handed in; see CONTEXT.md."""

import os
from collections.abc import Sequence
from functools import partial
from pathlib import Path

from voicewell.bench._shared.command_line import ON_THE_MAC
from voicewell.bench._shared.settings import HomeShelfSettings, MacBenchFolder
from voicewell.bench._shared.test_clip_set import Recipe
from voicewell.bench._shared.test_clip_set.scenarios import SCENARIOS
from voicewell.bench._shared.test_clip_set.storage import keep_test_clip_set
from voicewell.bench.stage1_remake_test_clips.ami_mirror import AmiMirror
from voicewell.bench.stage1_remake_test_clips.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.stage1_remake_test_clips.composing import compose
from voicewell.bench.stage1_remake_test_clips.source_meetings import count_people, read_source_meetings
from voicewell.clock.adapter import SystemClock
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.settings import read_settings
from voicewell.startups import log_to_output


def main() -> None:
    """scripts/bench remake."""
    log_to_output(ON_THE_MAC)
    home, mac = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)
    ami = AmiDownloadSite(SystemClock())
    fingerprint = remake_test_clips(SCENARIOS, mac.folder / "ami", ami, shelf, mac.local_copies())
    print(f'Record it in src/voicewell/bench/_shared/test_clip_set/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')


def remake_test_clips(
    scenarios: Sequence[Recipe], ami_folder: Path, ami: AmiMirror, shelf: HomeShelf, local_copies: Path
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
