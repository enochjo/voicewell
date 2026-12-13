"""The command scripts/bench, and the whole Bench run with its outside services handed in, which tests call."""

import argparse
import os
import sys

from voicewell.bench.checkout import Checkout
from voicewell.bench.command_line import ON_THE_MAC, parser_with_candidate
from voicewell.bench.from_settings import candidate_named, checked_out, claude_from_settings, mac_from_settings
from voicewell.bench.mac import Mac
from voicewell.bench.hearings import AsHeard, Guessing, Translating
from voicewell.bench.stopped import Stopped
from voicewell.bench.clip_set import SCENARIOS, TEST_CLIP_SET, QuickLook, open_test_clip_set
from voicewell.bench.scoring.measures import Found
from voicewell.bench.scoring.played_here import ToPlay, played_here
from voicewell.bench.scoring.translation_closeness import TranslatingWithReferences
from voicewell.bench.report import Report, ReportToKeep, watched_clip
from voicewell.claude_code import ClaudeCode
from voicewell.claude_code.adapter import CommandStarter
from voicewell.played_table import TODAYS_BUBBLE_DIALS
from voicewell.startups import log_to_output


def bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report:
    """A Bench run of `checkout`'s code alone, on the Mac, never renting a GPU; runs take turns and keep a Report.
    Stops, keeping nothing, when a translated run can't reach its yardsticks' maker or translate, or a clip can't replay."""
    ran_at = mac.clock.now()
    by_scenario = to_play.test_clips
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    checked_out_now = checked_out(checkout)
    report = ReportToKeep(
        mac.bench_folder,
        ran_at,
        checked_out_now,
        to_play.quick_look.test_clip_set.fingerprint,
        to_play.candidate,
    )
    played = played_here(mac.shelf, to_play, mac.turn(checked_out_now.branch, report.when))
    found = Found.of(names, played.played_with, played.clips, to_play.read, played.judge_dollars)
    shown = [
        watched_clip(clip, played.tables[clip.name], played.clips[clip.name])
        for clips in by_scenario.values()
        for clip in clips
    ]
    return report.finished(found, mac.clock.now(), mac.shelf.size_in_bytes(), shown)


def main() -> None:
    """scripts/bench: a Quick look, or with `--translate` the translated run, printing its summary or exiting 1 saying
    why it stopped. Without `--translate` it translates nothing, but guesses each "…", as the app does."""
    log_to_output(ON_THE_MAC)
    arguments = parser_with_candidate()
    arguments.add_argument("--translate", action="store_true", help=argparse.SUPPRESS)
    given = arguments.parse_args()
    mac, checkout = mac_from_settings(os.environ)
    claude_code = ClaudeCode(CommandStarter(), os.environ)
    haiku, opus, judge = claude_from_settings(os.environ, claude_code)
    reading: AsHeard | TranslatingWithReferences = AsHeard(Guessing(haiku, mac.clock))
    if given.translate:
        translating = Translating(haiku, mac.clock, TODAYS_BUBBLE_DIALS)
        reading = TranslatingWithReferences(translating, opus, judge, claude_code)
    try:
        opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, mac.shelf, mac.local_copies)
        candidate, builds = candidate_named(given.candidate)
        to_play = ToPlay(QuickLook(opened), reading, candidate, builds)
        report = bench_run(mac, to_play, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(report.summary)
    print(
        "Agents: if this run played your pull request's final code, show this summary on the pull "
        "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
        "it. Any later edit needs another run."
    )
