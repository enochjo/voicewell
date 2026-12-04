"""The Bench's commands, run by hand and never in the checks: a Bench run, remaking missing Recorded hearings and
remaking the Test clip set, on the Mac; and a remake's work on a GPU the Bench rents."""

import logging
import os
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from voicewell.bench import (
    TODAYS_BUBBLE_DIALS,
    AS_HEARD,
    Checkout,
    QUICK_LOOK,
    SCENARIOS,
    TEST_CLIP_SET,
    FullRun,
    GpuRenting,
    Mac,
    Report,
    Stopped,
    ToPlay,
    ToRemake,
    Translating,
    hear_on_this_gpu,
    keep_test_clip_set,
    remake_hearings,
    start_a_bench_run,
)
from voicewell.startups import log_to_output
from voicewell.bench.replaying.remaking import REMAKE_ORDER
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.bench.test_clip_set_remaking import compose, count_people, read_source_meetings
from voicewell.bench.test_clip_set_remaking.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.checkout import THIS_CHECKOUT
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings

# A Bench command on the Mac logs warnings only, so a replayed session's entry for every Shared trip doesn't bury them;
# one on a rented GPU logs INFO, so its output keeps the cores hearing is offered and where each trip's time went.
_ON_THE_MAC = logging.WARNING


@dataclass(frozen=True)
class RentingSettings:
    """What remaking Recorded hearings on a rented GPU needs besides, each read from the variable of its name in
    capitals, such as RUNPOD_API_KEY. A Bench run never rents, so never reads them."""

    # The RunPod account's API key, with All access, which rents the GPU (ADR 130). It stays on the Mac: the GPU deletes
    # itself with the key RunPod gives it for itself alone.
    runpod_api_key: str
    # The owner's read-only Hugging Face key, given only to the GPU's model downloads (ADR 130).
    huggingface_token: str


@dataclass(frozen=True)
class TranslatingSettings:
    """What a translated Bench run needs besides, read from the variable of its name in capitals, ANTHROPIC_API_KEY.
    A run read as heard never reads it."""

    # The owner's Anthropic API key, from the Keychain's anthropic-api-key, which pays for every translation by Claude
    # Haiku (spec #470); scripts/set-up-accounts keeps it there.
    anthropic_api_key: str


# What `scripts/bench --help` prints: the Bench's commands. When to run which is in CLAUDE.md.
HELP = """\
scripts/bench                      a Quick look: the first 3 Test clips of each Scenario, played by this checkout's code
scripts/bench --full               a full run: the first 10 Test clips of each Scenario, played by this checkout's code
scripts/bench --translate          a Quick look, every Phone reading Korean, translated live by Claude Haiku at its
                                   real speed, about 45 minutes; needs the internet and the Anthropic key
scripts/bench --full --translate   a full run, translated so, about 2 1/2 hours
scripts/bench remake-hearings      rents a GPU to remake the hearings a full run lacks, and returns at once; the GPU
                                   deletes itself when done, or an hour after it boots
scripts/bench remake               remakes the Test clip set from the Source meetings and prints its fingerprint
"""


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then takes
    a Quick look, playing the first 3 Test clips of every Scenario of the set the code names by the code of this
    checkout, on whatever branch, main too, one Test clip at a time, and scores it, printing the summary, which says
    where it is kept, or exits 1 saying why it stopped, as `start_a_bench_run` says. Runs from every checkout on this
    Mac take turns to play, in the Mac's Bench folder, whoever starts them, the owner by hand too.

    Run as `scripts/bench --full`, it plays the first 10 Test clips of each Scenario instead. Each Test clip is played
    from its Recorded hearing on the Home shelf, in seconds and free; a run never rents a GPU, so it reads no renting
    settings, and stops, naming `scripts/bench remake-hearings`, when a clip has no hearing.

    Given `--translate` too, every Stand-in Phone reads Korean, translated live by Claude Haiku with the Anthropic key
    it reads then, stopping with it named when it is missing, each translation taking its real time, so the run plays
    at about real speed (spec #470). Without it, a run asks Haiku nothing and needs no internet.

    Run as `scripts/bench --help`, it prints the Bench's commands, and nothing else; given anything else it doesn't
    know, it prints the same and exits 1.
    """
    log_to_output(_ON_THE_MAC)
    arguments = sys.argv[1:]
    if "--help" in arguments:
        print(HELP, end="")
        return
    full, translate = "--full" in arguments, "--translate" in arguments
    if sorted(arguments) not in ([], ["--full"], ["--translate"], ["--full", "--translate"]):
        sys.exit(HELP)
    home, bench_folder = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    clock = SystemClock()
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    reading = _translating(clock) if translate else AS_HEARD
    to_play = ToPlay(SCENARIOS, TEST_CLIP_SET, FullRun() if full else QUICK_LOOK, reading)
    match start_a_bench_run(mac, to_play, _this_checkout()):
        case Stopped(reason):
            sys.exit(reason)
        case Report(_, summary):
            print(summary)
            if full:
                print(
                    "Agents: if this run played your pull request's final code, show this summary on the pull "
                    "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
                    "it. Any later edit needs another run."
                )


def remake_hearings_main() -> None:
    """The command that remakes missing Recorded hearings, run as scripts/bench remake-hearings and never by a Bench
    run: reads its settings, stopping with each missing one named, then starts remaking, by this checkout's code, the
    Recorded hearings missing of the Test clips a full run plays, as `remake_hearings` says, on one GPU rented from
    RunPod that deletes itself when done, or an hour after it boots, printing what was missing and what it rented,
    and returns without waiting on it; or exits 1 saying why it stopped. A rented GPU hears with the GPU listener."""
    log_to_output(_ON_THE_MAC)
    home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    clock = SystemClock()
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    # Only the GPU sees these: the Home shelf's settings, by the names it reads them from, and the Hugging
    # Face key as HF_TOKEN, the name the models' downloads read it from (ADR 130).
    gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
    gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key), gpu_secrets)
    match remake_hearings(mac, ToRemake(SCENARIOS, TEST_CLIP_SET, gpus), _this_checkout()):
        case Stopped(reason):
            sys.exit(reason)
        case started:
            print(started.said, end="")


def _translating(clock: SystemClock) -> Translating:
    """A translated run's reading: Claude Haiku, with the Anthropic key it reads now, stopping with it named when it is
    missing, timed on `clock`."""
    settings = read_settings(os.environ, TranslatingSettings)
    return Translating(HaikuTranslator(settings.anthropic_api_key), clock, TODAYS_BUBBLE_DIALS)


def _this_checkout() -> Checkout:
    """The checkout this command runs in, whose code a Bench command plays, hearing with the GPU listener."""
    return Checkout(THIS_CHECKOUT, GpuListener.builds)


def hear_on_this_gpu_main() -> None:
    """A remake's work on a GPU the Bench rented, run there by on_a_rented_gpu.sh from the folder holding the code
    the Bench sent: reads its settings and loads the GPU listener's models, then hears each Test clip the Bench asked
    for in VOICEWELL_REMAKE_ORDER with the GPU listener, a new one for each clip's session, keeping each clip's Recorded hearing on the Home
    shelf as soon as it is heard. Exits 1, saying why, when the GPU has no working GPU (ADR 130), and with the
    failure's traceback if anything else fails. Its App log, such as the cores hearing is offered, goes to its output
    with the rest."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    models = GpuModels()
    # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
    hear_on_this_gpu(
        os.environ[REMAKE_ORDER],
        Path.cwd(),
        SCENARIOS,
        home.shelf(),
        lambda _clip: GpuListener(models, off_the_loop=False),
    )


def remake_main() -> None:
    """The command that remakes the Test clip set, run as scripts/bench remake and never by a Bench run:
    composes every Scenario's Test clips from the Source meetings on this Mac, fetching from AMI any it lacks first,
    keeps the set on the Home shelf and a copy on this Mac, and prints the fingerprint to record as TEST_CLIP_SET."""
    log_to_output(_ON_THE_MAC)
    home, mac = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf, local_copies = home.shelf(), mac.local_copies()
    meetings = {meeting for recipe in SCENARIOS for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(mac.folder / "ami", meetings, AmiDownloadSite(SystemClock()))
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in SCENARIOS)} Test clips from {people} people, {women} women...")
    fingerprint = keep_test_clip_set(SCENARIOS, partial(compose, sources=sources), shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    print(f'Record it in src/voicewell/bench/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')
