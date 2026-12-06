"""The Bench's commands, run by hand and never in the checks."""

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

# Warnings only, so a replayed session's entry for every Shared trip doesn't bury them.
_ON_THE_MAC = logging.WARNING


@dataclass(frozen=True)
class RentingSettings:
    """A Bench run never rents, so never reads these."""

    # Stays on the Mac: the GPU deletes itself with the key RunPod gives it for itself alone (ADR 130).
    runpod_api_key: str
    # Given only to the GPU's model downloads (ADR 130).
    huggingface_token: str


@dataclass(frozen=True)
class TranslatingSettings:
    """A run read as heard never reads this."""

    anthropic_api_key: str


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
    """scripts/bench: a Quick look, or with `--translate` the translated run, printing its summary or exiting 1 saying
    why it stopped. Without `--translate` it asks Haiku nothing and needs no internet."""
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
    """scripts/bench remake-hearings: returns once the GPU is rented, without waiting on it."""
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
    key = read_settings(os.environ, TranslatingSettings).anthropic_api_key
    return Translating(HaikuTranslator(key), clock, TODAYS_BUBBLE_DIALS, OpusTranslator(key))


def _this_checkout() -> Checkout:
    return Checkout(THIS_CHECKOUT, lambda candidate: GpuModels.builds_of(candidate.speech_model))


def _candidates(arguments: list[str]) -> list[Candidate] | None:
    """None when `arguments` hold anything but `--candidate NAME` pairs."""
    names = arguments[1::2]
    if arguments[0::2] != ["--candidate"] * len(names) or len(arguments) % 2 or not set(names) <= set(CANDIDATES):
        return None
    return [CANDIDATES[name] for name in names]


def _help() -> str:
    """What `scripts/bench --help` prints."""
    return HELP.format(candidates=", ".join(CANDIDATES))


def hear_on_this_gpu_main() -> None:
    """A remake's work on a GPU the Bench rented, run by on_a_rented_gpu.sh. Exits 1, saying why, when the GPU has no
    working GPU (ADR 130), and with the traceback if anything else fails."""
    log_to_output(logging.INFO)
    home = read_settings(os.environ, HomeShelfSettings)
    # One speech model's models at a time, so even the 7B's fit.
    loaded: dict[str, GpuModels] = {}

    def listener_for(_clip: object, candidate: Candidate) -> GpuListener:
        if candidate.speech_model not in loaded:
            loaded.clear()
            loaded[candidate.speech_model] = GpuModels(candidate.speech_model)
        # Each trip holds the played table's event loop, so the GPU hears each clip step for step as the Mac replays it.
        return GpuListener(loaded[candidate.speech_model], off_the_loop=False)

    hear_on_this_gpu(os.environ[REMAKE_ORDER], Path.cwd(), SCENARIOS, home.shelf(), listener_for)


def remake_main() -> None:
    """scripts/bench remake."""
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
