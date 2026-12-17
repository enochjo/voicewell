"""A run of the 2×2, as one part of the Benchmark: played once, by the working copy, inside one turn of the Mac, and kept
as a run folder holding what it played and its comparison with the earlier run, the last kept whole run of the same
part, in the same Translation direction for the Translation benchmark (ADR 180). Old code is never played."""

from pathlib import Path

from voicewell.benchmark.two_by_two import TranslationBenchmark, TwoByTwo
from voicewell.benchmark.two_by_two.comparison import compared, said
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.run_folder import PlayedOn, compared_with, earlier_run, kept, kept_only_if_whole


def run_two_by_two(mac: Mac, two_by_two: TwoByTwo, played_on: PlayedOn) -> Path:
    """Plays the 2×2 by its working copy as it is, `played_on` a commit with any unsaved changes, compares it with the
    earlier run, and returns its run folder. Raises Stopped, keeping nothing, in one sentence, when it can't play."""
    # The run's own time runs from here to its comparison, but for waiting its turn.
    started = mac.clock.now()
    expected = two_by_two.prepared(mac)
    print(expected.said, flush=True)
    if expected.warning is not None:
        print(expected.warning, flush=True)
    readied = mac.clock.now() - started
    name = f"{started:%Y-%m-%d-%H%M}-{two_by_two.part.name}"
    with mac.turn(name):
        # Found inside the turn, so a run kept by another checkout meanwhile is the earlier run.
        part = two_by_two.part
        direction = str(part.direction) if isinstance(part, TranslationBenchmark) else None
        earlier = earlier_run(mac.runs, part.name, direction)
        folder = mac.new_folder(mac.runs, name)
        with kept_only_if_whole(folder):
            # The clock starts once playing starts, inside the turn, so waiting for it isn't counted.
            began = mac.clock.now()
            played = two_by_two.played(mac, folder.name, began)
            took = (mac.clock.now() - began).total_seconds()
            results = two_by_two.kept | {"started_at": began.isoformat(), "took_seconds": took}
            kept(folder, played, results, played_on)
            compared_with(folder, earlier, readied.total_seconds() + took, compared, said)
    return folder
