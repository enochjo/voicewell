"""A run of the 2×2, as one part of the Benchmark: played by the code before the change and then after it, inside one
turn of the Mac, and kept as a run folder holding both sides and their comparison. A Diarization benchmark's before is
played once for a commit and kept; a Translation benchmark's before is played fresh and never kept, so nothing is kept
for a direction (ADR 179)."""

from pathlib import Path

from voicewell.benchmark.asked import side_asked
from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.two_by_two import DiarizationBenchmark, TwoByTwo
from voicewell.benchmark.two_by_two.comparison import compared, said
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.run_folder import Sides, kept_only_if_whole, played_and_compared


def run_two_by_two(mac: Mac, two_by_two: TwoByTwo, checkouts: Checkouts) -> Path:
    """Plays the 2×2 before and after the change, and returns its run folder. Raises Stopped, keeping
    nothing, in one sentence, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn and playing before fresh.
    started = mac.clock.now()
    commit = checkouts.before()
    expected = two_by_two.prepared(mac)
    print(expected.said, flush=True)
    if expected.warning is not None:
        print(expected.warning, flush=True)
    readied = mac.clock.now() - started
    part = two_by_two.part
    name = f"{started:%Y-%m-%d-%H%M}-{part.name}"
    with mac.turn(name):
        folder = mac.new_folder(mac.runs, name)
        with kept_only_if_whole(folder):
            sides = Sides(
                commit,
                mac.benchmark_folder,
                f"{two_by_two.name}-{commit}" if isinstance(part, DiarizationBenchmark) else None,
                lambda side: checkouts.plays(
                    checkouts.before_code(mac.benchmark_folder, commit), side_asked(side, part)
                ),
                lambda side: checkouts.plays(checkouts.working_copy, side_asked(side, part)),
            )
            played_and_compared(folder, folder.name, sides, readied, mac.clock, compared, said)
    return folder
