"""The Bench's commands, run by hand and never in the checks: a Bench run, remaking the Test clip set, and remaking the
Tuning clip set and its Recorded hearings, and tuning values on the Tuning clip set, on the Mac; and a remake's work on a GPU the Bench rents. A side of a Bench run, which it runs in each side's checkout, is
`voicewell.bench.side_command`."""

import logging
import os
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from voicewell.bench import (
    FIRST_OF_EACH_SCENARIO,
    OWNERS_LIMITS,
    SCENARIOS,
    TEST_CLIP_SET,
    TUNING_CLIP_SET,
    TUNING_SCENARIOS,
    EveryClip,
    GpuRenting,
    Mac,
    Report,
    Stopped,
    ToPlay,
    TuningClips,
    TuningValues,
    hear_on_this_gpu,
    keep_test_clip_set,
    keep_tuning_clip_set,
    open_test_clip_set,
    remake_tuning_hearings,
    start_a_bench_run,
    tune,
)
from voicewell.bench.replaying.sides.in_checkout import card_named
from voicewell.startups import log_to_output
from voicewell.bench.scenarios import recipes_of
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.bench.test_clip_set_remaking import compose, count_people, read_source_meetings
from voicewell.bench.test_clip_set_remaking.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.surroundings.adapter import OnThisMac
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuListener, GpuModels
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings

# A Bench command on the Mac logs warnings only, so a replayed session's entry for every Shared trip doesn't bury them;
# one on a rented GPU logs INFO, so its output keeps the cores hearing is offered and where each trip's time went.
_ON_THE_MAC = logging.WARNING


@dataclass(frozen=True)
class RentingSettings:
    """What a Bench run that may remake Recorded hearings on a rented GPU needs besides, each read from the variable
    of its name in capitals, such as RUNPOD_API_KEY. A Quick look never rents, so never reads them."""

    # The RunPod account's API key, with All access, which rents the GPU, runs the work on it and ends it (ADR 130).
    runpod_api_key: str
    # The owner's read-only Hugging Face key, given only to the GPU's model downloads (ADR 130).
    huggingface_token: str


# What `scripts/bench --help` prints: the Bench's commands. When to run which is in CLAUDE.md.
HELP = """\
scripts/bench                      a full Bench run: every Test clip, the branch beside main
scripts/bench --quick-look         a Quick look: the first Test clip of each Scenario, the branch beside main
scripts/bench --quick-look --with-main   a Quick look that plays main's latest commit beside the branch too
scripts/bench --card "NVIDIA L4"   a full run on Recorded hearings made on that kind of Card alone
scripts/bench --with-main          a full run that plays main's latest commit beside the branch too
scripts/bench remake               remakes the Test clip set from the Source meetings and prints its fingerprint
scripts/bench remake-tuning-set    remakes the Tuning clip set from its Source meetings and prints its fingerprint
scripts/bench remake-tuning-hearings   remakes, on rented GPUs, the Tuning clip set's Recorded hearings it lacks
scripts/bench tune <dial>=<value>[,<value>...]...   replays the Tuning clip set on this Mac at each combination of
                                   the values given, renting nothing, and reports each one's Measures and limits;
                                   the dials: word-weight, word-bonus, kept-guesses (16 at most), beam,
                                   clearly-further, close-call, joining-line
"""


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then plays
    every Scenario of the set the code names and scores it, printing the summary, which says where it is kept, or
    exits 1 saying why it stopped. On a branch, it compares the branch clip by clip with main's newest result, or,
    when there is none to use, plays main too, from a clean checkout of main's latest commit on GitHub with main's own
    Recorded hearings, as `start_a_bench_run` says. Each side plays through `bench-side` in its own checkout. Full
    runs from every checkout on this Mac take turns to play, in the Mac's Bench folder, as `start_a_bench_run` says,
    whoever starts them, the owner by hand too.

    Each Test clip is played from its Recorded hearing on the Home shelf, in seconds and free. Clips whose hearings
    are stale, on either side, are then remade on up to 4 GPUs rented from RunPod, each side's running its own code,
    which are ended however the remake ends; the summary says what it cost, by each GPU's price and the time the
    Bench measured, as RunPod bills hours late. A remake whose quote passes the owner's limits rents nothing and
    stops, saying which limit and by how much. Run as
    `scripts/bench --card "NVIDIA L4"`, it plays only hearings made on that kind of Card, RunPod's own name for it, on
    each side, and remakes on that kind alone, so a remake can be made on two kinds of Card and both scored (spec #58,
    story 64). Run as `scripts/bench --with-main` on a branch, it plays main's latest commit beside the branch even
    when main's newest result could be reused, and, naming no Card, keeps main's side as main's newest result. A full run
    or a Quick look on main is refused, as `start_a_bench_run` says. Each run keeps the hearing versions main and every branch open on GitHub
    use, and deletes those unused for 30 days. A rented GPU hears with the GPU listener.

    Run as `scripts/bench --quick-look` on a branch, it takes a Quick look against main's newest result instead, a run
    of the first Test clip of each Scenario, as `start_a_bench_run` says, printing its summary, and, with --with-main,
    plays main's latest commit beside it the same way; it never rents a GPU, so it reads no renting settings, and is refused with --card. Run as
    `scripts/bench --help`, it prints the Bench's commands, and nothing else; given anything else it doesn't
    know, it prints the same and exits 1.
    """
    log_to_output(_ON_THE_MAC)
    arguments = sys.argv[1:]
    if "--help" in arguments:
        print(HELP, end="")
        return
    looking, with_main = "--quick-look" in arguments, "--with-main" in arguments
    for given in ("--quick-look", "--with-main"):
        if given in arguments:
            arguments.remove(given)
    card_kind, rest = card_named(arguments)
    if looking and card_kind is not None:
        sys.exit(
            "A Quick look plays without --card: it is the same few clips every time, for a hint while trying ideas. "
            "Run scripts/bench --quick-look alone, or a full run with --card."
        )
    on_this_mac = OnThisMac()
    if rest:
        sys.exit(HELP)
    clock = SystemClock()
    if looking:
        home, bench_folder = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
        renting = None
    else:
        home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    if renting is None:
        to_play = ToPlay(SCENARIOS, TEST_CLIP_SET, FIRST_OF_EACH_SCENARIO, with_main)
    else:
        # Only the GPU's command sees these: the Home shelf's settings, by the names it reads them from, and the
        # Hugging Face key as HF_TOKEN, the name the models' downloads read it from (ADR 130).
        gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
        gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key, clock), gpu_secrets, OWNERS_LIMITS)
        to_play = ToPlay(SCENARIOS, TEST_CLIP_SET, EveryClip(gpus, card_kind), with_main)
    match start_a_bench_run(mac, to_play, on_this_mac):
        case Stopped(reason):
            sys.exit(reason)
        case Report(_, summary):
            # The summary says where it is kept; a Quick look's, inside its hint lines, is never offered as a result.
            print(summary)
            if not looking and card_kind is None:
                # A pull request shows a full run on its final code, never one naming a Card, which keeps nothing (ADR 142).
                print(
                    "Agents: if this run played your pull request's final code, show this summary on the pull "
                    "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
                    "it. Any later edit needs another run."
                )


def hear_on_this_gpu_main() -> None:
    """A remake's work on a GPU the Bench rented, run there by on_a_rented_gpu.sh from the folder holding what the
    Bench sent: reads its settings and loads the GPU listener's models, then hears each Test clip the Bench asked
    for with the GPU listener, a new one for each clip's session, keeping each clip's Recorded hearing on the Home
    shelf as soon as it is heard. Exits 1, saying why, when the GPU has no working GPU (ADR 130), and with the
    failure's traceback if anything else fails. Its App log, such as the cores hearing is offered, goes to its output
    with the rest."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    models = GpuModels()
    # This GPU runs one side's code, which hears only that side's Test clips.
    # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
    hear_on_this_gpu(Path.cwd(), recipes_of, home.shelf(), lambda _side, _clip: GpuListener(models, off_the_loop=False))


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


def remake_tuning_set_main() -> None:
    """The command that remakes the Tuning clip set, run as scripts/bench remake-tuning-set and never by a Bench run:
    composes TUNING_SCENARIOS' clips from their Source meetings on this Mac, fetching from AMI any it lacks first, as
    the Test clip set is remade, refusing when any of their people is seated in a clip of the Test clip set the code
    names; keeps the set on the Home shelf and a copy on this Mac, and prints the fingerprint to record as
    TUNING_CLIP_SET. Exits 1 saying why when it refuses or the Test clip set can't be opened."""
    log_to_output(_ON_THE_MAC)
    home, mac = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf, local_copies = home.shelf(), mac.local_copies()
    test_clip_set = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, local_copies)
    if isinstance(test_clip_set, Stopped):
        sys.exit(test_clip_set.reason)
    meetings = {meeting for recipe in TUNING_SCENARIOS for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(mac.folder / "ami", meetings, AmiDownloadSite(SystemClock()))
    people, women = count_people(sources)
    clips = sum(recipe.clips for recipe in TUNING_SCENARIOS)
    print(f"Composing {clips} Tuning clips from {people} people, {women} women...")
    kept = keep_tuning_clip_set(TUNING_SCENARIOS, sources, test_clip_set, shelf, local_copies)
    if isinstance(kept, Stopped):
        sys.exit(kept.reason)
    print("Kept on the Home shelf and on this Mac.")
    print(f'Record it in src/voicewell/bench/scenarios.py as TUNING_CLIP_SET = "{kept}"')


def remake_tuning_hearings_main() -> None:
    """The command that remakes the Tuning clip set's Recorded hearings, run as scripts/bench remake-tuning-hearings
    on a branch: plays each Tuning clip of the set TUNING_CLIP_SET names by this checkout's code, never scoring it as
    the Test clips are or comparing it with main, and remakes on up to 4 GPUs rented from RunPod, within the owner's
    limits, those with no Recorded hearing that replays, as `remake_tuning_hearings` says; prints what it did and what
    it cost, or exits 1 saying why it stopped. Run again, it rents nothing."""
    log_to_output(_ON_THE_MAC)
    home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    clock = SystemClock()
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), clock)
    gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
    gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key, clock), gpu_secrets, OWNERS_LIMITS)
    said = remake_tuning_hearings(mac, TuningClips(TUNING_SCENARIOS, TUNING_CLIP_SET, gpus), OnThisMac())
    if isinstance(said, Stopped):
        sys.exit(said.reason)
    print(said)


def tune_main() -> None:
    """The tuning command, run as scripts/bench tune <dial>=<value>[,<value>...]... on a branch: replays the Tuning
    clip set TUNING_CLIP_SET names on this Mac by this checkout's code at each combination of the values given, every
    other dial at today's value, or at today's values alone when none are given, renting nothing, as `tune` says, and
    prints the report of each one's Measures and limits; or exits 1 saying why it stopped."""
    log_to_output(_ON_THE_MAC)
    home, bench_folder = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    mac = Mac(home.shelf(), bench_folder.folder, bench_folder.local_copies(), SystemClock())
    said = tune(mac, TuningValues(TUNING_SCENARIOS, TUNING_CLIP_SET, sys.argv[1:]), OnThisMac())
    if isinstance(said, Stopped):
        sys.exit(said.reason)
    print(said, end="")
