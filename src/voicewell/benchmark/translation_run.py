"""A run of a Translation plan: the plan in, checked and picked, and each of its Language pairs played by the code
before the change and then after it, all inside one turn of the Mac, and kept as a run folder sharing the plan's name,
holding a folder for each Language pair with its two sides and their comparison. Before is played once for a commit and
what a Language pair asks, and kept."""

import hashlib
import json
import shutil
import tempfile
from functools import partial
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.plan import BenchmarkPlan, Picked, picked_written, read_pairs
from voicewell.benchmark.planned_benchmark import PlannedBenchmark
from voicewell.benchmark.run_folder import Sides, kept_only_if_whole, played_and_compared
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.translation.comparison import compared, said


@dataclass(frozen=True)
class _PairRun:
    """One Language pair of a run as it is played: its plan, `pair`; the plan of it alone both sides play, `alone`; and
    `kept_as`, what its before side is kept for reuse as."""

    pair: BenchmarkPlan
    alone: Path
    kept_as: str


def translation_benchmark(plan_file: Path, mac: Mac, translation: PlannedBenchmark, checkouts: Checkouts) -> Path:
    """Plays each Language pair of the Translation plan `plan_file` before and after the change; returns its run
    folder. Raises Stopped, keeping nothing, in a sentence for each thing stopping it."""
    # Each Language pair's own time runs from here to its comparison, but for waiting its turn, playing before fresh,
    # and playing the Language pairs before it.
    started = mac.clock.now()
    pairs = read_pairs(plan_file)
    commit = checkouts.before()
    chosen = _picked(pairs, translation, mac)
    # Made ready before the turn, so the Benchmark's own time to play counts only playing.
    expected = [translation.prepared(pair, picked, mac) for pair, picked in zip(pairs, chosen, strict=True)]
    pairs = picked_written(pairs, chosen, translation.picked_from, [each.said for each in expected])
    for warning in dict.fromkeys(each.warning for each in expected if each.warning is not None):
        print(warning, flush=True)
    readied = mac.clock.now() - started
    plan = pairs[0]
    with mac.turn(plan.name), tempfile.TemporaryDirectory() as scratch:
        playing = [_alone(pair, Path(scratch), commit) for pair in pairs]
        folder = mac.new_folder(mac.runs, plan.name)
        with kept_only_if_whole(folder):
            for each in playing:
                sides = Sides(
                    commit,
                    mac.benchmark_folder,
                    each.kept_as,
                    _plays(checkouts, lambda: checkouts.before_code(mac.benchmark_folder, commit), each.alone),
                    _plays(checkouts, lambda: checkouts.working_copy, each.alone),
                )
                played_and_compared(
                    folder / each.pair.languages.folder,
                    folder.name,
                    sides,
                    readied,
                    mac.clock,
                    compared,
                    partial(said, each.pair),
                )
            shutil.copyfile(plan.file, folder / "plan.md")
    return folder


def _picked(pairs: Sequence[BenchmarkPlan], translation: PlannedBenchmark, mac: Mac) -> list[tuple[Picked, ...]]:
    """Each Language pair's utterances, picked by `translation`. Raises Stopped, in one sentence for each thing missing, if any
    can't be picked, so a plan is played whole or not at all."""
    chosen = []
    missing: list[str] = []
    for pair in pairs:
        try:
            chosen.append(translation.picked(pair, mac))
        except Stopped as stopped:
            if str(stopped) not in missing:
                missing.append(str(stopped))
    if missing:
        raise Stopped(" ".join(missing))
    return chosen


def _alone(pair: BenchmarkPlan, scratch: Path, commit: str) -> _PairRun:
    """`pair` ready to play: a plan of it alone in `scratch`, named as the plan is, for both sides."""
    alone = scratch / pair.languages.folder / pair.file.name
    alone.parent.mkdir(parents=True)
    alone.write_text(pair.alone())
    return _PairRun(pair, alone, _key(pair, commit))


def _plays(checkouts: Checkouts, code: Callable[[], Path], plan: Path) -> Callable[[Path], None]:
    """Plays the plan `plan` as a side into the folder it is handed, by the checkout `code` gives, asked as it plays."""
    return lambda side: checkouts.plays(code(), ["play", str(plan), str(side)])


def _key(pair: BenchmarkPlan, commit: str) -> str:
    """What a kept before side must match to be reused: the code it ran and everything its Language pair asked."""
    asked: dict[str, Any] = {
        "commit": commit,
        "benchmark": pair.benchmark,
        "languages": str(pair.languages),
        "labels": pair.labels,
        "picked": [[each.name, each.utterances] for each in pair.picked or ()],
    }
    return hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()
