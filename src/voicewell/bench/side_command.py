"""One side of a Bench run, played by the code of the checkout it runs in, as `bench-side`. It loads Replaying and only
what reading Recorded hearings needs besides, the Bench's settings with the Home shelf's adapter, and the GPU
listener's builds."""

import logging
import os
import subprocess
import sys

from voicewell.startups import log_to_output
from voicewell.bench.replaying import SideHere, bench_side
from voicewell.bench.scenarios import recipes_of
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.hearing.listener.adapter import GpuListener
from voicewell.settings import read_settings


def main() -> None:
    """One side of a Bench run, as Replaying's `bench_side` answers it, its side the code of this checkout, of the
    commit git names, from the Recorded hearings on the Home shelf the Bench's settings name, made by the GPU listener,
    opening the Test clip set against its Scenarios, or the Tuning clip set against its own recipes, into the Mac's Bench folder. A Bench run runs it in its own
    checkout for its branch's side, and in a clean checkout of main for main's. Exits 1 saying which settings are
    missing, or as `bench_side` does."""
    # Warnings only, so a replayed session's entry for every Shared trip doesn't bury them.
    log_to_output(logging.WARNING)
    home, mac = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    side = SideHere("this checkout", _commit(), home.shelf(), GpuListener.builds)
    bench_side(side, recipes_of, mac.local_copies(), sys.argv[1:])


def _commit() -> str:
    """The commit this checkout's code is, as git names it."""
    return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
