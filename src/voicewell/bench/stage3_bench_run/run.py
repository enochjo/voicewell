"""Stage 3's command, scripts/bench, and the whole Bench run with its outside services handed in, which tests call; see
CONTEXT.md."""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.bench._shared.checkout import THIS_CHECKOUT, Checkout
from voicewell.bench._shared.command_line import ON_THE_MAC, parser
from voicewell.bench._shared.mac import Mac, TurnToPlay, folder_named
from voicewell.bench._shared.replay import (
    AS_HEARD,
    AsHeard,
    Here,
    Translating,
    TranslatingWithReferences,
    check,
    with_references,
)
from voicewell.bench._shared.settings import HomeShelfSettings, MacBenchFolder, TranslatingSettings
from voicewell.bench._shared.stopped import Stopped
from voicewell.bench._shared.test_clip_set import Recipe
from voicewell.bench._shared.test_clip_set.scenarios import (
    PLAYED_SCENARIOS,
    SCENARIOS,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
    quick_look,
)
from voicewell.bench._shared.test_clip_set.storage import TestClip, open_test_clip_set
from voicewell.bench.stage3_bench_run.measures import Found
from voicewell.bench.stage3_bench_run.played_here import played_here
from voicewell.bench.stage4_report.report import Report, ReportToKeep
from voicewell.bubbles.translator.adapter import HaikuTranslator, OpusTranslator
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.played_table import TODAYS_BUBBLE_DIALS
from voicewell.settings import read_settings
from voicewell.startups import log_to_output


@dataclass(frozen=True)
class ToPlay:
    """`scenarios` are every Scenario of the set `made`; a Quick look of `played`, from `candidate`'s Recorded
    hearings (spec #531)."""

    scenarios: Sequence[Recipe]
    made: str
    played: Sequence[Recipe]
    reading: AsHeard | Translating
    candidate: Candidate = TODAY


def bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report:
    """A Bench run in `checkout`, playing only its code, in this process, its Report kept in the Bench folder.

    Never rents a GPU (spec #433). Stops, keeping nothing, when the set can't be opened, when a translated run's first
    small translation fails, when a chosen clip has no Recorded hearing, or at the first clip whose every kept hearing
    refuses to replay, naming `remake_hearings`. Runs on the Mac take turns (ADR 144)."""
    shelf = mac.shelf
    ran_at = mac.clock.now()
    check(to_play.reading)
    checked_out = checkout.checked_out()
    opened = open_test_clip_set(to_play.scenarios, to_play.made, shelf, mac.local_copies)
    by_scenario = quick_look(opened, to_play.played)
    candidate = to_play.candidate
    reading: AsHeard | TranslatingWithReferences = AS_HEARD
    if isinstance(to_play.reading, Translating):
        answer_keys = {clip.name: clip.answer_key for clip in _every(by_scenario)}
        # The true words are translated live at the candidate's Beat, as its system plays (#554).
        with hearing_times(candidate.times_heard):
            reading = with_references(to_play.reading, answer_keys, shelf, opened.folder)
    report = ReportToKeep(
        folder_named(mac.bench_folder / "runs", ran_at, checked_out.branch),
        ran_at,
        checked_out,
        opened.fingerprint,
        candidate,
    )
    played = played_here(
        _every(by_scenario),
        Here(checkout.builds(candidate), shelf, candidate),
        turn=TurnToPlay(mac.bench_folder / "turn.lock", checked_out.branch, report.when),
        reading=reading,
    )
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    translated = isinstance(reading, TranslatingWithReferences)
    found = Found.of(names, played.played_with, played.clips, translated)
    return report.finished(found, mac.clock.now(), shelf.size_in_bytes())


def _every(by_scenario: Mapping[str, Sequence[TestClip]]) -> list[TestClip]:
    return [clip for clips in by_scenario.values() for clip in clips]


def main() -> None:
    """scripts/bench: a Quick look, or with `--translate` the translated run, printing its summary or exiting 1 saying
    why it stopped. Without `--translate` it asks Haiku nothing and needs no internet."""
    log_to_output(ON_THE_MAC)
    arguments = parser()
    arguments.add_argument("--translate", action="store_true", help=argparse.SUPPRESS)
    arguments.add_argument(
        "--candidate", choices=CANDIDATES, default=TODAY.name, metavar="NAME", help=argparse.SUPPRESS
    )
    given = arguments.parse_args()
    home, bench_folder = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    clock = SystemClock()
    mac = Mac(
        TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret),
        bench_folder.folder,
        bench_folder.local_copies(),
        clock,
    )
    reading: AsHeard | Translating = AS_HEARD
    if given.translate:
        key = read_settings(os.environ, TranslatingSettings).anthropic_api_key
        reading = Translating(HaikuTranslator(key), clock, TODAYS_BUBBLE_DIALS, OpusTranslator(key))
    # Translation is judged on plain talk alone, so its run stays short (ADR 144).
    played = (TYPICAL_TABLE,) if given.translate else PLAYED_SCENARIOS
    to_play = ToPlay(SCENARIOS, TEST_CLIP_SET, played, reading, CANDIDATES[given.candidate])
    checkout = Checkout(THIS_CHECKOUT, lambda candidate: GpuModels.builds_of(candidate.speech_model))
    try:
        report = bench_run(mac, to_play, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(report.summary)
    print(
        "Agents: if this run played your pull request's final code, show this summary on the pull "
        "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
        "it. Any later edit needs another run."
    )
