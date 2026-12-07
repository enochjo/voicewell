"""The command scripts/bench, and the whole Bench run with its outside services handed in, which tests call."""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.bench.checkout import Checkout
from voicewell.bench.command_line import ON_THE_MAC, parser
from voicewell.bench.from_settings import mac_from_settings
from voicewell.bench.mac import Mac
from voicewell.bench.hearings import AS_HEARD, AsHeard, QuickLookHearings, Translating, check
from voicewell.bench.settings import TranslatingSettings
from voicewell.bench.stopped import Stopped
from voicewell.bench.clip_set import SCENARIOS, TEST_CLIP_SET, QuickLook, TestClip, open_test_clip_set
from voicewell.bench.scoring.measures import Found
from voicewell.bench.scoring.played_here import played_here
from voicewell.bench.scoring.translation_closeness import (
    TranslatingWithReferences,
    TranslationCloseness,
    translation_closeness,
)
from voicewell.bench.report import Report, ReportToKeep
from voicewell.bubbles.translator.adapter import HaikuTranslator, OpusTranslator
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.played_table import TODAYS_BUBBLE_DIALS
from voicewell.settings import read_settings
from voicewell.startups import log_to_output


@dataclass(frozen=True)
class ToPlay:
    """A Quick look, from `candidate`'s Recorded hearings (spec #531)."""

    quick_look: QuickLook
    reading: AsHeard | TranslatingWithReferences
    candidate: Candidate = TODAY


def bench_run(mac: Mac, to_play: ToPlay, checkout: Checkout) -> Report:
    """A Bench run in `checkout`, playing only its code, in this process, its Report kept in the Bench folder.

    Never rents a GPU (spec #433). Stops, keeping nothing, when a translated run's first
    small translation fails, when a chosen clip has no Recorded hearing, or at the first clip whose every kept hearing
    refuses to replay, naming `remake_hearings`. Runs on the Mac take turns (ADR 144)."""
    shelf = mac.shelf
    ran_at = mac.clock.now()
    check(to_play.reading if isinstance(to_play.reading, AsHeard) else to_play.reading.translating)
    checked_out = checkout.checked_out()
    opened = to_play.quick_look.test_clip_set
    by_scenario = to_play.quick_look.test_clips
    candidate = to_play.candidate
    reading: AsHeard | TranslationCloseness = AS_HEARD
    if isinstance(to_play.reading, TranslatingWithReferences):
        answer_keys = {clip.name: clip.answer_key for clip in _every(by_scenario)}
        # The true words are translated live at the candidate's Beat, as its system plays (#554).
        with hearing_times(candidate.times_heard):
            reading = translation_closeness(to_play.reading, answer_keys, opened)
    report = ReportToKeep(
        mac.run_folder(ran_at, checked_out.branch),
        ran_at,
        checked_out,
        opened.fingerprint,
        candidate,
    )
    played = played_here(
        QuickLookHearings(to_play.quick_look, candidate, checkout.builds(candidate), shelf),
        turn=mac.turn(checked_out.branch, report.when),
        reading=reading,
    )
    names = {scenario: [clip.name for clip in clips] for scenario, clips in by_scenario.items()}
    translated = isinstance(reading, TranslationCloseness)
    found = Found.of(names, played.played_with, played.clips, translated)
    return report.finished(found, mac.clock.now(), shelf.size_in_bytes())


def _every(by_scenario: Mapping[str, Sequence[TestClip]]) -> list[TestClip]:
    return [clip for clips in by_scenario.values() for clip in clips]


def main() -> None:
    """scripts/bench: a Quick look, or with `--translate` the translated run, printing its summary or exiting 1 saying
    why it stopped. Without `--translate` it asks Haiku nothing and needs no internet."""
    log_to_output(ON_THE_MAC)
    arguments = parser(candidate=True)
    arguments.add_argument("--translate", action="store_true", help=argparse.SUPPRESS)
    given = arguments.parse_args()
    mac, checkout = mac_from_settings(os.environ)
    reading: AsHeard | TranslatingWithReferences = AS_HEARD
    if given.translate:
        key = read_settings(os.environ, TranslatingSettings).anthropic_api_key
        translating = Translating(HaikuTranslator(key), mac.clock, TODAYS_BUBBLE_DIALS)
        reading = TranslatingWithReferences(translating, OpusTranslator(key))
    try:
        opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, mac.shelf, mac.local_copies)
        to_play = ToPlay(QuickLook(opened, given.translate), reading, CANDIDATES[given.candidate])
        report = bench_run(mac, to_play, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(report.summary)
    print(
        "Agents: if this run played your pull request's final code, show this summary on the pull "
        "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
        "it. Any later edit needs another run."
    )
