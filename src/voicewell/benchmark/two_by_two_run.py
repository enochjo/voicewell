"""A run of the 2×2, the Diarization and Translation benchmarks played together: played by the code before the change
and then after it, inside one turn of the Mac, and kept as a run folder holding both sides and their comparison. Before
is played once for a commit and kept, but for a Translation direction asked for once, whose before is played fresh and
never kept."""

from pathlib import Path

from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.two_by_two import TwoByTwo
from voicewell.benchmark.two_by_two.comparison import compared, said
from voicewell.benchmark.two_by_two.translating import ENGLISH_TO_KOREAN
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
    name = f"{started:%Y-%m-%d-%H%M}-diarization"
    # The side command names a direction only when it isn't every run's, so before code that knows only that one still
    # plays it.
    fixed = two_by_two.direction == ENGLISH_TO_KOREAN
    asked = [] if fixed else [str(two_by_two.direction)]
    with mac.turn(name):
        folder = mac.new_folder(mac.runs, name)
        with kept_only_if_whole(folder):
            sides = Sides(
                commit,
                mac.benchmark_folder,
                f"diarization-{commit}" if fixed else None,
                lambda side: checkouts.plays(
                    checkouts.before_code(mac.benchmark_folder, commit), [two_by_two.name, str(side), *asked]
                ),
                lambda side: checkouts.plays(checkouts.working_copy, [two_by_two.name, str(side), *asked]),
            )
            played_and_compared(folder, folder.name, sides, readied, mac.clock, compared, said)
    return folder
