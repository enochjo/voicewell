"""One side of a Bench run, played by the code of the checkout it runs in, as `bench-side`. It loads Replaying and only
what reading Recorded hearings needs besides, the Bench's settings with the Home shelf's adapter, and the GPU
listener's builds, so a side's label holds no other code, Renting least of all (ADR 72)."""

import subprocess
import sys
from pathlib import Path

from voicewell.bench import replaying
from voicewell.bench.replaying import SideHere, Stopped
from voicewell.bench.scenarios import SCENARIOS
from voicewell.bench.settings import card_kind_in, shelf_and_folders
from voicewell.hearing.listener.adapter import GpuListener


def main() -> None:
    """One side of a Bench run, Replaying's ask for one side, as
    `bench-side [--card <kind>] [--stale] <fingerprint> <file> <Test clip>[=<kind>]...`: of the set kept under the
    fingerprint, with `--stale`, finds which Test clips named have no Recorded hearing kept as this checkout's code
    would hear them, made on the kind of Card named after `--card` when one is, playing nothing; without it, plays
    each clip named from this checkout's Recorded hearings, made on that kind of Card, trying first those made on the
    kind named after the clip's name when one is, and scores it, noting every file of its code loaded to play them.
    Writes its answer to the file, as Replaying's `written` writes it. A Bench run runs it in its own checkout for its
    branch's side, and in a clean checkout of main for main's. Exits 1 saying why when the set can't be opened."""
    shelf, local_copies, _ = shelf_and_folders()
    card_kind, arguments = card_kind_in(sys.argv[1:])
    only_stale = arguments[:1] == ["--stale"]
    fingerprint, answer_file, *test_clips = arguments[1:] if only_stale else arguments
    first_on = {name: card or None for name, _, card in (clip.partition("=") for clip in test_clips)}
    side = SideHere("this checkout", _commit(), SCENARIOS, shelf, local_copies, GpuListener.builds)
    answer = side.stale(fingerprint, first_on, card_kind) if only_stale else side.play(fingerprint, first_on, card_kind)
    if isinstance(answer, Stopped):
        sys.exit(answer.reason)
    Path(answer_file).write_text(replaying.written(answer))


def _commit() -> str:
    """The commit this checkout's code is, as git names it."""
    return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
