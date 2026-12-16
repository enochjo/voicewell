"""scripts/bench side: one side of a run, played by the code of the checkout it runs in, before or after a change.
The run asks it, inside the Mac's turn, so it never takes the turn itself. `side diarization <folder>` plays the
Diarization benchmark, which takes no plan; `side play <plan> <folder>` plays a Translation plan's Picked section. Each
keeps its results, and any file its benchmark keeps beside it, in the folder."""

import json
from collections.abc import Sequence
from pathlib import Path

from voicewell.benchmark.diarization import SPOKEN, Diarization
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.plan import BenchmarkPlan, Picked, read_plan
from voicewell.benchmark.planned_benchmark import PlannedBenchmark, PlayedSide
from voicewell.benchmark.run_folder import RESULTS
from voicewell.benchmark.stopped import Stopped


def side(asked: Sequence[str], mac: Mac, benchmarks: tuple[Diarization, PlannedBenchmark]) -> None:
    """Does what `asked` says, as scripts/bench side is given it, by the Diarization benchmark or the Translation
    benchmark of `benchmarks`. Raises Stopped, in one short line, when it can't."""
    diarization, translation = benchmarks
    # The clock starts once the side starts, inside the run's turn, so waiting for it isn't counted.
    started = mac.clock.now()
    match asked:
        case [diarization.name, folder]:
            played = diarization.played(mac, Path(folder).parent.name, started)
            kept = {"benchmark": diarization.name, "languages": SPOKEN}
        case ["play", plan_file, folder]:
            plan = read_plan(Path(plan_file))
            played = translation.played(plan, _picked(plan), mac, started)
            kept = {"plan": plan.name, "benchmark": plan.benchmark, "languages": str(plan.languages)}
        case _:
            raise Stopped(f"scripts/bench side can't {' '.join(asked)}.")
    _kept(Path(folder), kept | {"started_at": started.isoformat()}, played, (mac.clock.now() - started).total_seconds())


def _kept(folder: Path, kept: dict[str, str], played: PlayedSide, took: float) -> None:
    """Keeps `played` in `folder`: its results, `kept` and how long it `took` first, and each file beside."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / RESULTS).write_text(json.dumps({**kept, "took_seconds": took, **played.results}, indent=1) + "\n")
    for name, text in played.beside.items():
        (folder / name).write_text(text)


def _picked(plan: BenchmarkPlan) -> tuple[Picked, ...]:
    if plan.picked is None:
        raise Stopped("The plan has no Picked section for a side to play.")
    return plan.picked
