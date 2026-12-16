"""A run of the Diarization benchmark, which takes no plan: played by the code before the change and then after it,
inside one turn of the Mac, and kept as a run folder holding both sides and their comparison. Before is played once
for a commit and kept."""

from pathlib import Path

from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.diarization import Diarization
from voicewell.benchmark.diarization.comparison import compared, said
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.run_folder import Sides, kept_only_if_whole, played_and_compared


def diarization_benchmark(mac: Mac, diarization: Diarization, checkouts: Checkouts) -> Path:
    """Plays the Diarization benchmark before and after the change, and returns its run folder. Raises Stopped, keeping
    nothing, in one sentence, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn and playing before fresh.
    started = mac.clock.now()
    commit = checkouts.before()
    expected = diarization.prepared(mac)
    print(expected.said, flush=True)
    if expected.warning is not None:
        print(expected.warning, flush=True)
    readied = mac.clock.now() - started
    name = f"{started:%Y-%m-%d-%H%M}-diarization"
    with mac.turn(name):
        folder = mac.new_folder(mac.runs, name)
        with kept_only_if_whole(folder):
            sides = Sides(
                commit,
                mac.benchmark_folder,
                f"diarization-{commit}",
                lambda side: checkouts.plays(
                    checkouts.before_code(mac.benchmark_folder, commit), [diarization.name, str(side)]
                ),
                lambda side: checkouts.plays(checkouts.working_copy, [diarization.name, str(side)]),
            )
            played_and_compared(folder, folder.name, sides, readied, mac.clock, compared, said)
    return folder
