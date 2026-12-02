"""The Bench's commands, run by hand and never in the checks: a Bench run, remaking the Test clip set and the Install
trial, on the Mac; and a remake's work on a GPU the Bench rents. A side of a Bench run, which it runs in each side's
checkout, is `voicewell.bench.side_command`."""

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench import (
    OWNERS_LIMITS,
    SCENARIOS,
    TEST_CLIP_SET,
    GpuRenting,
    Mac,
    Report,
    Stopped,
    ToPlay,
    hear_on_this_gpu,
    remake_test_clip_set,
    start_a_bench_run,
    start_a_quick_look,
    try_install,
)
from voicewell.bench.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.app_log import log_to_output
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.bench.source_meetings import count_people, read_source_meetings
from voicewell.bench.surroundings.adapter import OnThisMac
from voicewell.card import card_named
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings


@dataclass(frozen=True)
class RentingSettings:
    """What a Bench run that may remake Recorded hearings on a rented GPU, and the Install trial, need besides, each
    read from the variable of its name in capitals, such as RUNPOD_API_KEY. A Quick look never rents, so never reads
    them."""

    # The RunPod account's API key, with All access, which rents the GPU, runs the work on it and ends it (ADR 35).
    runpod_api_key: str
    # The owner's read-only Hugging Face key, given only to the GPU's model downloads (ADR 35).
    huggingface_token: str


# What `scripts/bench --help` prints: the rule for which run to use, kept with the tool so it changes with it (ADR 72).
HELP = """\
scripts/bench                      a full Bench run: every Test clip, the branch beside main
scripts/bench --quick-look         a Quick look: the first Test clip of each Scenario, the branch beside main
scripts/bench --card "NVIDIA L4"   a full run on Recorded hearings made on that kind of Card alone

Which run to use:
- While trying ideas that could move a score, take a Quick look after each try. It is a hint, in about a minute,
  and never rents a GPU.
- Once, after the last change and before opening the pull request, run a full Bench run. Its summary goes on the pull
  request, under a ## Bench heading, exactly as printed, with your judgment of the trade beneath it.
- Never use a full run as the trial-and-error loop: it takes about 7 minutes and most of the shared Mac's memory.
- Never offer a Quick look as a result, on a pull request or anywhere else.

How to run them:
- Start a full run as a background command and wait to be notified when it ends; the summary prints at the end and is
  kept in the folder it names.
- A Quick look fits the foreground.
- A full run may rent GPUs on RunPod to remake stale Recorded hearings. It does so without asking, within the
  owner's Rental limit and Day limit (ADR 45), so start it without asking the owner first. The GPUs run on RunPod,
  not this Mac.
- Don't edit code while your own full run plays: the run still shows its scores, but can't keep them for later runs.
- Runs on this Mac take turns, first come first served. A run that has to wait says whose run it waits for, then
  starts by itself; a Quick look never waits behind a full run.

The Bench's two other commands, run only when a ticket or the owner asks, and given nothing more:
scripts/bench remake               remakes the Test clip set from the Source meetings and prints its fingerprint
scripts/bench install-trial        the Install trial: rents one GPU and installs the models on it, for a few cents
"""


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then plays
    every Scenario of the set the code names and scores it, printing the summary and where the results file is, or
    exits 1 saying why it stopped. On a branch, it plays main too, from a clean checkout of main's latest commit on
    GitHub with main's own Recorded hearings, and compares the two clip by clip; or shows Main's kept scores, or says
    nothing the Bench plays changed (ADR 72). Each side plays through `bench-side` in its own checkout, so its label
    holds only the code that plays it. Full runs from every checkout on this Mac take turns to play, in the Mac's Bench
    folder, as `start_a_bench_run` says, whoever starts them, the owner by hand too.

    Each Test clip is played from its Recorded hearing on the Home shelf, in seconds and free. Clips whose hearings
    are stale, on either side, are remade first on up to 4 GPUs rented from RunPod, each side's running its own code,
    which are ended however the remake ends; the summary says what it cost, by each GPU's price and the time the Bench measured, as RunPod bills hours late. A remake whose quote doesn't fit the owner's limits
    waits for a typed yes at the keyboard, and goes without one when no one is there. Run as
    `scripts/bench --card "NVIDIA L4"`, it plays only hearings made on that kind of Card, RunPod's own name for it, on
    each side, and remakes on that kind alone, so a remake can be made on two kinds of Card and both scored (spec #58,
    story 64). Each run keeps the hearing versions main and every branch open on GitHub use, and deletes those unused
    for 30 days. A rented GPU hears with the GPU listener.

    Run as `scripts/bench --quick-look` on a branch, it takes a Quick look against main's latest commit instead, as
    `start_a_quick_look` says, printing its summary alone; it never rents a GPU, so it reads no renting settings,
    and is refused with --card or on main. Run as
    `scripts/bench --help`, it prints which run to use when, and nothing else; given anything else it doesn't
    know, it prints the same and exits 1.
    """
    log_to_output()
    arguments = sys.argv[1:]
    if "--help" in arguments:
        print(HELP, end="")
        return
    looking = "--quick-look" in arguments
    if looking:
        arguments.remove("--quick-look")
    card_kind, rest = card_named(arguments)
    if looking and card_kind is not None:
        sys.exit(
            "A Quick look plays without --card: it is the same few clips every time, for a hint while trying ideas. "
            "Run scripts/bench --quick-look alone, or a full run with --card."
        )
    if rest:
        sys.exit(HELP)
    clock = SystemClock()
    on_this_mac = OnThisMac()
    if looking:
        home, bench_folder = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
        mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
        outcome = start_a_quick_look(mac, SCENARIOS, TEST_CLIP_SET, on_this_mac)
    else:
        home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
        mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
        # Only the GPU's command sees these: the Home shelf's settings, by the names it reads them from, and the
        # Hugging Face key as HF_TOKEN, the name the models' downloads read it from (ADR 35).
        gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
        gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key, clock), gpu_secrets, OWNERS_LIMITS)
        outcome = start_a_bench_run(mac, gpus, ToPlay(SCENARIOS, TEST_CLIP_SET, card_kind), on_this_mac)
    branch = on_this_mac.branch
    match outcome:
        case Stopped(reason):
            sys.exit(reason)
        case Report(_, summary) if looking:
            # A Quick look's summary says where it is kept, inside its hint lines, and is never offered as a result.
            print(summary)
        case Report(folder, summary):
            print(summary)
            print(f"The results file and this summary are in {folder}.")
            if branch != "main" and card_kind is None:
                # Every pull request shows a full Bench run on its final code, never one naming a Card (ADR 72).
                print(
                    "Agents: if this run played your pull request's final code, show this summary on the pull "
                    "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
                    "it. Any later edit needs another run."
                )


def hear_on_this_gpu_main() -> None:
    """A remake's work on a GPU the Bench rented, run there by on_a_rented_gpu.sh from the folder holding what the
    Bench sent: reads its settings and loads the GPU listener's models, then hears each Test clip the Bench asked
    for with the GPU listener, a new one for each clip's session, keeping each clip's Recorded hearing on the Home
    shelf as soon as it is heard. Exits 1, saying why, when the GPU has no working GPU (ADR 24), and with the
    failure's traceback if anything else fails. Its App log, such as the cores hearing is offered, goes to its output
    with the rest."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    models = GpuModels()
    # This GPU runs one side's code, which hears only that side's Test clips.
    hear_on_this_gpu(Path.cwd(), SCENARIOS, home.shelf(), lambda _side, _clip: GpuListener(models))


def remake_main() -> None:
    """The command that remakes the Test clip set, run as scripts/bench remake and never by a Bench run:
    composes every Scenario's Test clips from the Source meetings on this Mac, fetching from AMI any it lacks first,
    keeps the set on the Home shelf and a copy on this Mac, and prints the fingerprint to record as TEST_CLIP_SET."""
    log_to_output()
    home, mac = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf, local_copies = home.shelf(), mac.local_copies()
    meetings = {meeting for recipe in SCENARIOS for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(mac.folder / "ami", meetings, AmiDownloadSite(SystemClock()))
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in SCENARIOS)} Test clips from {people} people, {women} women...")
    fingerprint = remake_test_clip_set(SCENARIOS, sources, shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    print(f'Record it in src/voicewell/bench/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')


def install_trial_main() -> None:
    """The Install trial's command, run as scripts/bench install-trial and never by a Bench run: reads its settings,
    stopping with each missing one named, then runs the trial as `try_install` says, its one GPU a Bench rental held to
    the owner's limits, waiting for a typed yes at the keyboard when its quote passes them, its logs in the Mac's Bench
    folder's `install-trials`; exits 1 if it failed or rented nothing."""
    log_to_output()
    home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    clock = SystemClock()
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    # Only the trial's model downloads need a key: the Hugging Face key, as HF_TOKEN, the name they read (ADR 35).
    gpus = GpuRenting(
        RunPodAdapter(renting.runpod_api_key, clock), {"HF_TOKEN": renting.huggingface_token}, OWNERS_LIMITS
    )
    if not try_install(mac, gpus, OnThisMac.owner_types_yes):
        sys.exit(1)
