"""scripts/bench side: one side of a run, played by the code of the checkout it runs in, before or after a change.
The run asks it, inside the Mac's turn, so it never takes the turn itself. It plays the 2×2 as one part of the
Benchmark, and keeps its results, and any file its benchmark keeps beside it, in the side's folder."""

import json
from pathlib import Path

from voicewell.benchmark.two_by_two import TwoByTwo
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.played_side import PlayedSide
from voicewell.benchmark.run_folder import RESULTS


def side(folder: Path, mac: Mac, two_by_two: TwoByTwo) -> None:
    """Plays `two_by_two` as one side of the run whose folder holds `folder`, keeping it in `folder`. Raises Stopped,
    in one short line, when it can't."""
    # The clock starts once the side starts, inside the run's turn, so waiting for it isn't counted.
    started = mac.clock.now()
    played = two_by_two.played(mac, folder.parent.name, started)
    kept = two_by_two.kept | {"started_at": started.isoformat()}
    _kept(folder, kept, played, (mac.clock.now() - started).total_seconds())


def _kept(folder: Path, kept: dict[str, str], played: PlayedSide, took: float) -> None:
    """Keeps `played` in `folder`: its results, `kept` and how long it `took` first, and each file beside."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / RESULTS).write_text(json.dumps({**kept, "took_seconds": took, **played.results}, indent=1) + "\n")
    for name, text in played.beside.items():
        (folder / name).write_text(text)
