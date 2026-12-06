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
    PLAYED_SCENARIOS,
    SCENARIOS,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
    QuickLook,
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
from voicewell.bubbles.translator.adapter import HaikuTranslator, OpusTranslator
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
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
scripts/bench                      a Quick look: the first 3 Test clips of each Scenario played, by this checkout's
                                   code, about 6 minutes
scripts/bench --translate          the Typical table's 3 Test clips, every Phone reading Korean, translated live by
                                   Claude Haiku at its real speed, about 7 minutes; needs the internet and the
                                   Anthropic key
scripts/bench remake-hearings      rents a GPU to remake the hearings a Quick look lacks, and returns at once; the GPU
                                   deletes itself when done, or an hour after it boots; once none lacks, it says how
                                   busy each build keeps its Card and whether the Card keeps up
--candidate NAME                   given to either command above, plays or remakes a candidate build's hearings
                                   instead of today's; remake-hearings takes several, heard on one GPU in the order
                                   listed here, whatever order they are given in. The candidates: {candidates}
scripts/bench remake               remakes the Test clip set from the Source meetings and prints its fingerprint
"""


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then takes
    a Quick look, playing the first 3 Test clips of every Scenario played (not Resting) of the set the code names by the code of this
    checkout, on whatever branch, main too, one Test clip at a time, and scores it, printing the summary, which says
    where it is kept, or exits 1 saying why it stopped, as `start_a_bench_run` says. Runs from every checkout on this
    Mac take turns to play, in the Mac's Bench folder, whoever starts them, the owner by hand too.

    Each Test clip is played
    from its Recorded hearing on the Home shelf, in seconds and free; a run never rents a GPU, so it reads no renting
    settings, and stops, naming `scripts/bench remake-hearings`, when a clip has no hearing.

    Given `--translate`, it plays the Typical table's 3 Test clips alone, every Stand-in Phone reading Korean, translated live by Claude Haiku with the Anthropic key
    it reads then, stopping with it named when it is missing, each translation taking its real time, so the run plays
    at about real speed (spec #470). Without it, a run asks Haiku nothing and needs no internet.

    Run as `scripts/bench --help`, it prints the Bench's commands, and nothing else; given anything else it doesn't
    know, it prints the same and exits 1.
    """
    log_to_output(_ON_THE_MAC)
    arguments = sys.argv[1:]
    if "--help" in arguments:
        print(_help(), end="")
        return
    translate = "--translate" in arguments
    named = _candidates([argument for argument in arguments if argument != "--translate"])
    if named is None or len(named) > 1 or arguments.count("--translate") > 1:
        sys.exit(_help())
    (candidate,) = named or [TODAY]
    home, bench_folder = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    clock = SystemClock()
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    reading = _translating(clock) if translate else AS_HEARD
    # Translation is judged on plain talk alone, so its run stays short (ADR 144).
    chosen = QuickLook((TYPICAL_TABLE,) if translate else PLAYED_SCENARIOS)
    to_play = ToPlay(SCENARIOS, TEST_CLIP_SET, chosen, reading, candidate)
    match start_a_bench_run(mac, to_play, _this_checkout()):
        case Stopped(reason):
            sys.exit(reason)
        case Report(_, summary):
            print(summary)
            print(
                "Agents: if this run played your pull request's final code, show this summary on the pull "
                "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
                "it. Any later edit needs another run."
            )


def remake_hearings_main() -> None:
    """The command that remakes missing Recorded hearings, run as scripts/bench remake-hearings and never by a Bench
    run: reads its settings, stopping with each missing one named, then starts remaking, by this checkout's code, the
    Recorded hearings missing of the Test clips a Quick look plays, as `remake_hearings` says, on one GPU rented from
    RunPod that deletes itself when done, or an hour after it boots, printing what was missing and what it rented,
    and returns without waiting on it; or exits 1 saying why it stopped. A rented GPU hears with the GPU listener.
    Given `--candidate NAME`, once or more, it remakes those candidate builds' hearings instead of today's, in
    CANDIDATES's order, on one GPU (spec #531); given anything else, it prints the Bench's commands and exits 1."""
    log_to_output(_ON_THE_MAC)
    candidates = _candidates(sys.argv[1:])
    if candidates is None:
        sys.exit(_help())
    home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    clock = SystemClock()
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    # Only the GPU sees these: the Home shelf's settings, by the names it reads them from, and the Hugging
    # Face key as HF_TOKEN, the name the models' downloads read it from (ADR 130).
    gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
    gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key), gpu_secrets)
    to_remake = ToRemake(SCENARIOS, TEST_CLIP_SET, gpus, QuickLook(PLAYED_SCENARIOS), candidates or [TODAY])
    match remake_hearings(mac, to_remake, _this_checkout()):
        case Stopped(reason):
            sys.exit(reason)
        case started:
            print(started.said, end="")


def _translating(clock: SystemClock) -> Translating:
    """A translated run's reading: Claude Haiku, and Claude Opus for its reference translations, with the Anthropic key
    it reads now, stopping with it named when it is missing, timed on `clock`."""
    key = read_settings(os.environ, TranslatingSettings).anthropic_api_key
    return Translating(HaikuTranslator(key), clock, TODAYS_BUBBLE_DIALS, OpusTranslator(key))


def _this_checkout() -> Checkout:
    """The checkout this command runs in, whose code a Bench command plays, hearing with the GPU listener."""
    return Checkout(THIS_CHECKOUT, lambda candidate: GpuModels.builds_of(candidate.speech_model, candidate.separating))


def _candidates(arguments: list[str]) -> list[Candidate] | None:
    """The candidate builds `arguments` name, each as `--candidate NAME`, in the order named; None when they hold
    anything else."""
    names = arguments[1::2]
    if arguments[0::2] != ["--candidate"] * len(names) or len(arguments) % 2 or not set(names) <= set(CANDIDATES):
        return None
    return [CANDIDATES[name] for name in names]


def _help() -> str:
    """What `scripts/bench --help` prints."""
    return HELP.format(candidates=", ".join(CANDIDATES))


def hear_on_this_gpu_main() -> None:
    """A remake's work on a GPU the Bench rented, run there by on_a_rented_gpu.sh from the folder holding the code
    the Bench sent: reads its settings and loads the GPU listener's models, then hears each Test clip the Bench asked
    for in VOICEWELL_REMAKE_ORDER with the GPU listener, a new one for each clip's session, keeping each clip's Recorded hearing on the Home
    shelf as soon as it is heard, each candidate build the order names hearing with its own speech model. Exits 1, saying why, when the GPU has no working GPU (ADR 130), and with the
    failure's traceback if anything else fails. Its App log, such as the cores hearing is offered, goes to its output
    with the rest."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    # One speech model's models at a time, loaded as the first candidate build with that model asks for them, the last
    # let go of first, so even the 7B's fit beside nothing else.
    loaded: dict[str, GpuModels] = {}

    def listener_for(_clip: object, candidate: Candidate) -> GpuListener:
        if candidate.speech_model not in loaded:
            loaded.clear()
            loaded[candidate.speech_model] = GpuModels(candidate.speech_model)
        # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
        return GpuListener(loaded[candidate.speech_model], off_the_loop=False, separating=candidate.separating)

    hear_on_this_gpu(os.environ[REMAKE_ORDER], Path.cwd(), SCENARIOS, home.shelf(), listener_for)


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
