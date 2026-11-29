"""The Bench's commands, run by hand and never in the checks: a Bench run and remaking the Test clip set, on the Mac;
main's side of a Bench run on a branch, run in a clean checkout of main; and a remake's work on a GPU the Bench
rents."""

import dataclasses
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench import (
    OWNERS_LIMITS,
    SCENARIOS,
    TEST_CLIP_SET,
    Remaking,
    Scoreboard,
    Stopped,
    hear_on_this_gpu,
    play_the_scenarios,
    remake_test_clip_set,
)
from voicewell.bench.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.home_shelf.adapter import TigrisHomeShelf
from voicewell.bench.remaking import CHECKOUT, ORDER, code_of
from voicewell.bench import sides
from voicewell.bench.scoreboard import Machine, compare_with_main
from voicewell.bench.sides import Played, PlayedHere
from voicewell.bench.source_meetings import count_people, read_source_meetings
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuListener, load_gpu_models
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import SettingsError, read_settings


@dataclass(frozen=True)
class BenchSettings:
    """The Bench's settings, each read from the variable of its name in capitals, such as MAC_BENCH_FOLDER."""

    # The Home shelf's bucket on Tigris, and the key that reads and writes it.
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    # The Mac's folder kept out of git, shared by every checkout, holding the Source meetings in `ami/`, this Mac's
    # copies of Test clip sets in `test-clip-sets/`, and each Bench run's results file and summary in `runs/`.
    mac_bench_folder: str


@dataclass(frozen=True)
class RentingSettings:
    """What a Bench run needs besides, to remake Recorded hearings on a rented GPU, each read from the variable of its
    name in capitals, such as RUNPOD_API_KEY."""

    # The RunPod account's API key, with All access, which rents the GPU, runs the remake on it and ends it (ADR 35).
    runpod_api_key: str
    # The owner's read-only Hugging Face key, given only to the GPU's model downloads (ADR 35).
    huggingface_token: str


@dataclass(frozen=True)
class GpuSettings:
    """A remake's settings on the GPU, each read from the variable of its name in capitals, as the Bench run that
    rented it sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then plays
    every Scenario of the set the code names and scores it, printing the summary and where the results file is, or
    exits 1 saying why it stopped. On a branch, it plays main too, from a clean checkout of main's latest commit on
    GitHub with main's own Recorded hearings, and compares the two clip by clip.

    Each Test clip is played from its Recorded hearing on the Home shelf, in seconds and free. Clips whose hearings
    are stale, on either side, are remade first on up to 4 GPUs rented from RunPod, each side's running its own code,
    which are ended however the remake ends; the summary says what it cost, by each GPU's price and the time the Bench measured, as RunPod bills hours late. A remake whose quote doesn't fit the owner's limits
    waits for a typed yes at the keyboard, and goes without one when no one is there. Run as
    `scripts/bench --card "NVIDIA L4"`, it plays only hearings made on that kind of Card, RunPod's own name for it, on
    each side, and remakes on that kind alone, so a remake can be made on two kinds of Card and both scored (spec #58,
    story 64). Each run keeps the hearing versions main and every branch open on GitHub use, and deletes those unused
    for 30 days. A rented GPU hears with the GPU listener.
    """
    card_kind, rest = _card_kind(sys.argv[1:])
    if rest:
        sys.exit('Run as scripts/bench, or scripts/bench --card "NVIDIA L4" to hear on that kind of Card alone.')
    shelf, local_copies, mac_bench_folder = _put_together()
    try:
        settings = read_settings(BenchSettings, os.environ)
        renting = read_settings(RentingSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    clock = SystemClock()
    gpu = GpuSettings(settings.tigris_home_bucket, settings.tigris_home_key_id, settings.tigris_home_secret)
    # Only the GPU's command sees these, each by the name read_settings reads it from there; HF_TOKEN is the name the
    # models' downloads read their key from (ADR 35).
    gpu_secrets = {field.name.upper(): getattr(gpu, field.name) for field in dataclasses.fields(gpu)}
    gpu_secrets["HF_TOKEN"] = renting.huggingface_token
    branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    # The branches open on GitHub, main among them, so their hearing versions are kept (spec #58).
    heads = subprocess.run(
        ["git", "ls-remote", "--heads", "origin"], capture_output=True, text=True, check=True
    ).stdout.split()
    open_branches = {head.removeprefix("refs/heads/") for head in heads if head.startswith("refs/heads/")}
    machine = Machine(shelf, local_copies, mac_bench_folder / "runs", clock)
    # The Mac only finds hearings by what the GPU listener hears with, and never listens itself (ADR 24).
    here = PlayedHere(branch, _commit(), SCENARIOS, shelf, local_copies, GpuListener.builds, code_of(CHECKOUT))
    remaking = Remaking(
        RunPodAdapter(renting.runpod_api_key, clock), shelf, clock, gpu_secrets, OWNERS_LIMITS, _the_owner_types_yes
    )
    mains = None
    if branch == "main":
        outcome = play_the_scenarios(machine, SCENARIOS, TEST_CLIP_SET, card_kind, here, open_branches, remaking)
    else:
        with tempfile.TemporaryDirectory() as checkouts:
            mains = _MainsCommit(Path(checkouts) / "main")
            try:
                outcome = compare_with_main(
                    machine, SCENARIOS, TEST_CLIP_SET, card_kind, here, mains, open_branches, remaking
                )
            finally:
                mains.remove()
    match outcome:
        case Stopped(reason):
            sys.exit(reason)
        case Scoreboard(folder, summary):
            print(summary)
            print(f"The results file and this summary are in {folder}.")
            if mains is not None:
                print(
                    "Agents: post this summary on the pull request, with your recommendation, only when the call is "
                    "the owner's: a trade between Scenarios or between right words and speed, or whether a score is "
                    "good enough (spec #58, story 86). Otherwise act on the results file yourself."
                )


class _MainsCommit:
    """Main's side of a Bench run on a branch: main's latest commit on GitHub, checked out clean into `folder` and
    played there by its own code, through `side_main`, with the Bench's settings this command was given."""

    name = "main"

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        subprocess.run(["git", "fetch", "--quiet", "origin", "main"], check=True)
        subprocess.run(["git", "worktree", "add", "--quiet", "--detach", str(folder), "origin/main"], check=True)

    def code(self) -> Mapping[str, bytes]:
        return code_of(self._folder)

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        played = self._folder / "played.json"
        ran = subprocess.run(
            [
                "uv",
                "run",
                "--locked",
                "--quiet",
                "bench-side",
                *([] if card_kind is None else ["--card", card_kind]),
                fingerprint,
                str(played),
                *(name if first_on is None else f"{name}={first_on}" for name, first_on in test_clips.items()),
            ],
            cwd=self._folder,
            capture_output=True,
            text=True,
        )
        if ran.returncode != 0:
            return Stopped(f"main's own Bench stopped: {(ran.stdout + ran.stderr)[-4000:]}")
        return sides.read(played.read_text())

    def remove(self) -> None:
        """Removes main's checkout, which is kept out of every branch."""
        subprocess.run(["git", "worktree", "remove", "--force", str(self._folder)], check=True)


def side_main() -> None:
    """One side of a Bench run, as `bench-side [--card <kind>] <fingerprint> <file> <Test clip>[=<kind>]...`: plays
    each Test clip named, of the set kept under the fingerprint, from this checkout's Recorded hearings, made on the
    kind of Card named after `--card` when one is, trying first those made on the kind named after the clip's name
    when one is, and scores it, writing each clip's measures, or why it has no hearing that replays, by its
    name, to the file as JSON. A Bench run on a branch runs it in a clean checkout of main. Exits 1 saying why when the set can't be played."""
    shelf, local_copies, _ = _put_together()
    card_kind, (fingerprint, played, *test_clips) = _card_kind(sys.argv[1:])
    # The Bench run that asked sends this checkout's code to any GPU itself, so this side is given none.
    first_on = {name: card or None for name, _, card in (clip.partition("=") for clip in test_clips)}
    outcome = PlayedHere("main", _commit(), SCENARIOS, shelf, local_copies, GpuListener.builds, {}).play(
        fingerprint, first_on, card_kind
    )
    if isinstance(outcome, Stopped):
        sys.exit(outcome.reason)
    Path(played).write_text(sides.written(outcome))


def _the_owner_types_yes(question: str) -> bool:
    """Puts `question` to whoever is at this Mac's keyboard and answers whether they typed yes; no when no one is, as
    when an agent runs the Bench."""
    print(question)
    if not sys.stdin.isatty():
        print("No one is at the keyboard to type yes.")
        return False
    return input("Type yes to go ahead: ").strip().lower() == "yes"


def _commit() -> str:
    """The commit this checkout's code is, as git names it."""
    return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()


def _card_kind(arguments: list[str]) -> tuple[str | None, list[str]]:
    """The kind of Card a command's `arguments` name, as `--card <kind>` first, or None when they name none, and the
    arguments after it."""
    if arguments[:1] == ["--card"] and len(arguments) > 1:
        return arguments[1], arguments[2:]
    return None, arguments


def hear_on_this_gpu_main() -> None:
    """A remake's work on a GPU the Bench rented, run there by on_a_rented_gpu.sh from the folder holding what the
    Bench sent: reads its settings and loads the GPU listener's models, then hears each Test clip the Bench asked
    for with the GPU listener, a new one for each clip's session, keeping each clip's Recorded hearing on the Home
    shelf as soon as it is heard. Exits 1, saying why, when the GPU has no working GPU (ADR 24), and with the
    failure's traceback if anything else fails."""
    try:
        settings = read_settings(GpuSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    models = load_gpu_models()
    shelf = TigrisHomeShelf(settings.tigris_home_bucket, settings.tigris_home_key_id, settings.tigris_home_secret)
    order = Path(ORDER)
    local_copies = Path("test-clip-sets")
    local_copies.mkdir(exist_ok=True)
    hear_on_this_gpu({ORDER: order.read_bytes()}, SCENARIOS, shelf, local_copies, lambda clip: GpuListener(models))


def remake_main() -> None:
    """The command that remakes the Test clip set, run as scripts/remake-test-clip-set and never by a Bench run:
    composes every Scenario's Test clips from the Source meetings on this Mac, fetching from AMI any it lacks first,
    keeps the set on the Home shelf and a copy on this Mac, and prints the fingerprint to record as TEST_CLIP_SET."""
    shelf, local_copies, mac_bench_folder = _put_together()
    meetings = {meeting for recipe in SCENARIOS for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(mac_bench_folder / "ami", meetings, AmiDownloadSite(SystemClock()))
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in SCENARIOS)} Test clips from {people} people, {women} women...")
    fingerprint = remake_test_clip_set(SCENARIOS, sources, shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    print(f'Record it in src/voicewell/bench/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')


def _put_together() -> tuple[HomeShelf, Path, Path]:
    """Reads every setting, stopping with each missing one named; then the Home shelf, the folder of this Mac's
    copies of Test clip sets, and the Mac's Bench folder."""
    try:
        settings = read_settings(BenchSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    shelf = TigrisHomeShelf(settings.tigris_home_bucket, settings.tigris_home_key_id, settings.tigris_home_secret)
    mac_bench_folder = Path(settings.mac_bench_folder)
    local_copies = mac_bench_folder / "test-clip-sets"
    local_copies.mkdir(parents=True, exist_ok=True)
    return shelf, local_copies, mac_bench_folder
