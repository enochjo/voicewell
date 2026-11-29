"""The Bench's commands, run by hand and never in the checks: a Bench run and remaking the Test clip set, on the Mac;
and a remake's work on a GPU the Bench rents. A side of a Bench run, which it runs in each side's checkout, is
`voicewell.bench.side_command`."""

import contextlib
import dataclasses
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Collection, Iterator, Mapping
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
    quick_look,
    remake_test_clip_set,
)
from voicewell.bench.ami_mirror.adapter import AmiDownloadSite
from voicewell.bench.home_shelf.adapter import TigrisHomeShelf
from voicewell.bench.remaking import CHECKOUT, ORDER, code_of
from voicewell.bench import replaying
from voicewell.bench.replaying import ClipResult, Played, Unheard, Unscored
from voicewell.bench.scoreboard import Machine, compare_with_main
from voicewell.bench.settings import BenchSettings, card_kind_in, shelf_and_folders
from voicewell.bench.source_meetings import count_people, read_source_meetings
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuListener, load_gpu_models
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import SettingsError, read_settings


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
"""


def main() -> None:
    """The Bench's command, run as scripts/bench: reads its settings, stopping with each missing one named, then plays
    every Scenario of the set the code names and scores it, printing the summary and where the results file is, or
    exits 1 saying why it stopped. On a branch, it plays main too, from a clean checkout of main's latest commit on
    GitHub with main's own Recorded hearings, and compares the two clip by clip; or shows Main's kept scores, or says
    nothing the Bench plays changed (ADR 72). Each side plays through `bench-side` in its own checkout, so its label
    holds only the code that plays it. Full runs from every checkout on this Mac take turns to play, in the Mac's Bench
    folder, as `play_the_scenarios` says, whoever starts them, the owner by hand too.

    Each Test clip is played from its Recorded hearing on the Home shelf, in seconds and free. Clips whose hearings
    are stale, on either side, are remade first on up to 4 GPUs rented from RunPod, each side's running its own code,
    which are ended however the remake ends; the summary says what it cost, by each GPU's price and the time the Bench measured, as RunPod bills hours late. A remake whose quote doesn't fit the owner's limits
    waits for a typed yes at the keyboard, and goes without one when no one is there. Run as
    `scripts/bench --card "NVIDIA L4"`, it plays only hearings made on that kind of Card, RunPod's own name for it, on
    each side, and remakes on that kind alone, so a remake can be made on two kinds of Card and both scored (spec #58,
    story 64). Each run keeps the hearing versions main and every branch open on GitHub use, and deletes those unused
    for 30 days. A rented GPU hears with the GPU listener.

    Run as `scripts/bench --quick-look` on a branch, it takes a Quick look against main's latest commit instead, as
    `quick_look` says, printing its summary alone; it never rents a GPU, and is refused with --card or on main. Run as
    `scripts/bench --help`, it prints which run to use when, and nothing else; given anything else it doesn't
    know, it prints the same and exits 1.
    """
    arguments = sys.argv[1:]
    if "--help" in arguments:
        print(HELP, end="")
        return
    looking = "--quick-look" in arguments
    if looking:
        arguments.remove("--quick-look")
    card_kind, rest = card_kind_in(arguments)
    if looking and card_kind is not None:
        sys.exit(
            "A Quick look plays without --card: it is the same few clips every time, for a hint while trying ideas. "
            "Run scripts/bench --quick-look alone, or a full run with --card."
        )
    if rest:
        sys.exit(HELP)
    shelf, local_copies, mac_bench_folder = shelf_and_folders()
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
    if branch == "main" and looking:
        sys.exit("A Quick look compares a branch's change with main: run it on a branch.")
    # The branches open on GitHub, main among them, so their hearing versions are kept (spec #58).
    heads = subprocess.run(
        ["git", "ls-remote", "--heads", "origin"], capture_output=True, text=True, check=True
    ).stdout.split()
    open_branches = {head.removeprefix("refs/heads/") for head in heads if head.startswith("refs/heads/")}
    machine = Machine(shelf, local_copies, mac_bench_folder / "runs", clock, mac_bench_folder / "turns")
    here = _OwnCheckout(branch, CHECKOUT)
    remaking = Remaking(
        RunPodAdapter(renting.runpod_api_key, clock), shelf, clock, gpu_secrets, OWNERS_LIMITS, _the_owner_types_yes
    )
    if branch == "main":
        outcome = play_the_scenarios(machine, SCENARIOS, TEST_CLIP_SET, card_kind, here, open_branches, remaking)
    else:
        with _mains_latest_commit() as mains_checkout:
            mains = _PlayedInCheckout("main", mains_checkout)
            outcome = (
                quick_look(machine, SCENARIOS, TEST_CLIP_SET, here, mains)
                if looking
                else compare_with_main(
                    machine, SCENARIOS, TEST_CLIP_SET, card_kind, here, mains, open_branches, remaking
                )
            )
    match outcome:
        case Stopped(reason):
            sys.exit(reason)
        case Scoreboard(_, summary) if looking:
            # A Quick look's summary says where it is kept, inside its hint lines, and is never offered as a result.
            print(summary)
        case Scoreboard(folder, summary):
            print(summary)
            print(f"The results file and this summary are in {folder}.")
            if branch != "main" and card_kind is None:
                # Every pull request shows a full Bench run on its final code, never one naming a Card (ADR 72).
                print(
                    "Agents: if this run played your pull request's final code, show this summary on the pull "
                    "request under a ## Bench heading, exactly as printed, with your judgment of the trade beneath "
                    "it. Any later edit needs another run."
                )


@contextlib.contextmanager
def _mains_latest_commit() -> Iterator[Path]:
    """A clean checkout of main's latest commit on GitHub, kept out of every branch and removed once used."""
    with tempfile.TemporaryDirectory() as checkouts:
        folder = Path(checkouts) / "main"
        subprocess.run(["git", "fetch", "--quiet", "origin", "main"], check=True)
        subprocess.run(["git", "worktree", "add", "--quiet", "--detach", str(folder), "origin/main"], check=True)
        try:
            yield folder
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(folder)], check=True)


class _PlayedInCheckout:
    """The side of a Bench run named `name`, played by the code of the checkout in `folder`, through its own
    `bench-side`, with the Bench's settings this command was given; its code read whole as it is made, at the start of
    the run."""

    def __init__(self, name: str, folder: Path) -> None:
        self.name = name
        self._folder = folder
        self._code = code_of(folder)
        # Main's Bench from before Replaying only plays (spec #125); delete this path once spec #125 is on main.
        self._before_replaying = not (folder / "src/voicewell/bench/replaying").is_dir()
        self._played: Played | None = None

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def code_now(self) -> Mapping[str, bytes]:
        return code_of(self._folder)

    def stale(
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        if self._before_replaying:
            played = self._played_before_replaying(fingerprint, test_clips, card_kind)
            if isinstance(played, Stopped):
                return played
            return {name: outcome for name, outcome in played.clips.items() if isinstance(outcome, Unheard)}
        return self._answer(["--stale"], replaying.read_stale, fingerprint, dict.fromkeys(test_clips), card_kind)

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        if self._before_replaying:
            return self._played_before_replaying(fingerprint, test_clips, card_kind)
        return self._answer([], replaying.read_played, fingerprint, test_clips, card_kind)

    def _played_before_replaying(
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> Played | Stopped:
        """Each Test clip named in `test_clips` played by main's own Bench from before Replaying, which plays every
        clip it is asked for: those it played before, from a hearing that replayed, are not played again."""
        kept = self._played.clips if self._played is not None else {}
        again = [name for name in test_clips if not isinstance(kept.get(name), ClipResult | Unscored)]
        if again:
            played = self._answer([], replaying.read_played, fingerprint, dict.fromkeys(again), card_kind)
            if isinstance(played, Stopped):
                return played
            self._played = Played(played.played_with, {**kept, **played.clips}, played.loaded)
        # Replaying first asks which hearings are stale, of every clip, so something has been played by now.
        assert self._played is not None
        return Played(
            self._played.played_with, {name: self._played.clips[name] for name in test_clips}, self._played.loaded
        )

    def _answer[T](
        self,
        asking: list[str],
        read: Callable[[str], T],
        fingerprint: str,
        test_clips: Mapping[str, str | None],
        card_kind: str | None,
    ) -> T | Stopped:
        """The checkout's own Bench's answer for its side, as `bench-side` writes it and `read` reads it, asked with
        `asking` before the rest."""
        with tempfile.TemporaryDirectory() as answering:
            answer = Path(answering) / "answer.json"
            ran = subprocess.run(
                [
                    "uv",
                    "run",
                    "--locked",
                    "--quiet",
                    "bench-side",
                    *([] if card_kind is None else ["--card", card_kind]),
                    *asking,
                    fingerprint,
                    str(answer),
                    *(name if first_on is None else f"{name}={first_on}" for name, first_on in test_clips.items()),
                ],
                cwd=self._folder,
                capture_output=True,
                text=True,
            )
            if ran.returncode != 0:
                return Stopped(f"{self.name}'s own Bench stopped: {(ran.stdout + ran.stderr)[-4000:]}")
            return read(answer.read_text())


class _OwnCheckout(_PlayedInCheckout):
    """A Bench run's own side, played as `_PlayedInCheckout` plays one, by the code of the checkout it runs in."""

    # The Mac only finds hearings by what the GPU listener hears with, and never listens itself (ADR 24).
    builds = GpuListener.builds


def _the_owner_types_yes(question: str) -> bool:
    """Puts `question` to whoever is at this Mac's keyboard and answers whether they typed yes; no when no one is, as
    when an agent runs the Bench."""
    print(question)
    if not sys.stdin.isatty():
        print("No one is at the keyboard to type yes.")
        return False
    return input("Type yes to go ahead: ").strip().lower() == "yes"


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
    shelf, local_copies, mac_bench_folder = shelf_and_folders()
    meetings = {meeting for recipe in SCENARIOS for meeting in recipe.source_meetings}
    print(f"Reading {len(meetings)} Source meetings, fetching from AMI any this Mac lacks...")
    sources = read_source_meetings(mac_bench_folder / "ami", meetings, AmiDownloadSite(SystemClock()))
    people, women = count_people(sources)
    print(f"Composing {sum(recipe.clips for recipe in SCENARIOS)} Test clips from {people} people, {women} women...")
    fingerprint = remake_test_clip_set(SCENARIOS, sources, shelf, local_copies)
    print("Kept on the Home shelf and on this Mac.")
    print(f'Record it in src/voicewell/bench/scenarios.py as TEST_CLIP_SET = "{fingerprint}"')
