"""The command scripts/bench, and the whole Bench run with its outside services handed in, which tests call."""

import argparse
import os
import sys

from voicewell.bench.checkout import Checkout
from voicewell.bench.command_line import ON_THE_MAC, parser
from voicewell.bench.from_settings import claude_from_settings, mac_from_settings
from voicewell.bench.mac import Mac
from voicewell.bench.hearings import AS_HEARD, AsHeard, Translating
from voicewell.bench.stopped import Stopped
from voicewell.bench.clip_set import SCENARIOS, TEST_CLIP_SET, QuickLook, open_test_clip_set
from voicewell.bench.scoring.measures import Found
from voicewell.bench.scoring.played_here import ToPlay, played_here, playing_here
from voicewell.bench.scoring.translation_closeness import TranslatingWithReferences, TranslationCloseness
from voicewell.bench.report import Report, ReportToKeep, saved_screens
from voicewell.hearing.candidates import CANDIDATES
from voicewell.played_table import TODAYS_BUBBLE_DIALS
from voicewell.startups import log_to_output


def bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report:
    """A Bench run in `checkout`, playing only its code, in this process, its Report kept in the Bench folder.

    Never rents a GPU (spec #433). Stops, keeping nothing, when a translated run's first
    small translation fails, when a chosen clip has no Recorded hearing, or at the first clip whose every kept hearing
    refuses to replay, naming `remake_hearings`. Runs on the Mac take turns (ADR 144)."""
    ran_at = mac.clock.now()
    by_scenario = to_play.quick_look.test_clips
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    playing = playing_here(mac, to_play, checkout, [name for each in names.values() for name in each])
    checked_out = checkout.checked_out()
    report = ReportToKeep(
        mac.run_folder(ran_at, checked_out.branch),
        ran_at,
        checked_out,
        to_play.quick_look.test_clip_set.fingerprint,
        to_play.candidate,
    )
    played = played_here(playing, mac.turn(checked_out.branch, report.when))
    translated = isinstance(playing.reading, TranslationCloseness)
    found = Found.of(names, played.played_with, played.clips, translated)
    shown = [
        saved_screens(clip, played.received[clip.name], played.clips[clip.name], played.intestines[clip.name])
        for clips in by_scenario.values()
        for clip in clips
    ]
    return report.finished(found, mac.clock.now(), mac.shelf.size_in_bytes(), shown)


def main() -> None:
    """scripts/bench: a Quick look, or with `--translate` the translated run, printing its summary or exiting 1 saying
    why it stopped. Without `--translate` it asks Haiku nothing and needs no internet."""
    log_to_output(ON_THE_MAC)
    arguments = parser(candidate=True)
    arguments.add_argument("--translate", action="store_true", help=argparse.SUPPRESS)
    arguments.add_argument("--no-intestines", action="store_true", help=argparse.SUPPRESS)
    given = arguments.parse_args()
    mac, checkout = mac_from_settings(os.environ)
    reading: AsHeard | TranslatingWithReferences = AS_HEARD
    if given.translate:
        haiku, opus = claude_from_settings(os.environ)
        reading = TranslatingWithReferences(Translating(haiku, mac.clock, TODAYS_BUBBLE_DIALS), opus)
    try:
        opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, mac.shelf, mac.local_copies)
        to_play = ToPlay(
            QuickLook(opened, given.translate), reading, not given.no_intestines, CANDIDATES[given.candidate]
        )
        report = bench_run(mac, to_play, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(report.summary)
    print(
        "Agents: if this run played your pull request's final code, show this summary on the pull "
        "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
        "it. Any later edit needs another run."
    )
