"""scripts/bench side: one side of a run, played by the code of the checkout it runs in, before or after a change.
The run asks it, inside the Mac's turn, so it never takes the turn itself. `side diarization <folder> [<from→to>]` plays
the Diarization and Translation benchmarks on the 2×2, translating in every run's direction or the one named. It keeps
its results, and any file its benchmark keeps beside it, in the folder."""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from voicewell.benchmark.two_by_two import TwoByTwo
from voicewell.benchmark.two_by_two.translating import TranslationDirection
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.played_side import PlayedSide
from voicewell.benchmark.run_folder import RESULTS
from voicewell.benchmark.stopped import Stopped


def side(asked: Sequence[str], mac: Mac, two_by_two: TwoByTwo) -> None:
    """Does what `asked` says, as scripts/bench side is given it, by `two_by_two`. Raises Stopped, in one short line,
    when it can't."""
    # The clock starts once the side starts, inside the run's turn, so waiting for it isn't counted.
    started = mac.clock.now()
    match asked:
        case [two_by_two.name, folder, *named] if len(named) <= 1:
            if named:
                source, target = named[0].split("→")
                two_by_two = replace(two_by_two, direction=TranslationDirection(source, target))
            played = two_by_two.played(mac, Path(folder).parent.name, started)
            kept = {
                "benchmark": two_by_two.name,
                "languages": two_by_two.direction.source,
                "direction": str(two_by_two.direction),
            }
        case _:
            raise Stopped(f"scripts/bench side can't {' '.join(asked)}.")
    _kept(Path(folder), kept | {"started_at": started.isoformat()}, played, (mac.clock.now() - started).total_seconds())


def _kept(folder: Path, kept: dict[str, str], played: PlayedSide, took: float) -> None:
    """Keeps `played` in `folder`: its results, `kept` and how long it `took` first, and each file beside."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / RESULTS).write_text(json.dumps({**kept, "took_seconds": took, **played.results}, indent=1) + "\n")
    for name, text in played.beside.items():
        (folder / name).write_text(text)
