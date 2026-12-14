"""A Bench reading: a plan in, checked and picked, played by the code before the change and then after it, both inside
one turn of the Mac, and kept as a run folder sharing the plan's name, with their comparison. Before is played once
for a commit and what the plan asks, and kept, so later readings of it play only after."""

import contextlib
import hashlib
import json
import shutil
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from voicewell.bench.checkouts import Checkouts
from voicewell.bench.comparison import compared, said
from voicewell.bench.mac import Mac
from voicewell.bench.plan import BenchPlan, read_plan
from voicewell.bench.route import Route, route_of
from voicewell.bench.stopped import Stopped

_BEFORE = "before"
_AFTER = "after"
_RESULTS = "results.json"
# Where a before side is kept for reuse, each in a folder named by what it must match, holding the side and its run.
_KEPT_BEFORE_SIDES = "before-sides"
_KEPT_FROM = "run"


def bench(plan_file: Path, mac: Mac, routes: Sequence[Route], checkouts: Checkouts) -> Path:
    """Reads the plan in `plan_file`, writes its Picked section, plays it by its route before and after the change,
    and returns its run folder. Raises Stopped, in one line, keeping nothing, when it can't be measured or played."""
    # The reading's own time runs from here to its comparison, but for waiting its turn and playing before fresh.
    started = mac.clock.now()
    plan = read_plan(plan_file)
    commit = checkouts.before()
    route = route_of(plan, routes)
    chosen = route.picked(plan, mac)
    # Made ready before the turn, so the Bench's own time to play counts only playing.
    expected = route.prepared(plan, chosen, mac)
    plan = plan.write_picked(chosen, route.picked_from, expected.said)
    if expected.warning is not None:
        print(expected.warning, flush=True)
    kept_before = mac.bench_folder / _KEPT_BEFORE_SIDES / _key(plan, commit)
    befores = [_BEFORE, *(f"{_BEFORE}-{number}" for number in range(2, route.repeats(plan) + 1))]
    readied = mac.clock.now() - started
    with mac.turn(plan.name):
        turn_began = mac.clock.now()
        reuse = kept_before.exists()
        sides = {} if reuse else dict.fromkeys(befores, checkouts.before_code(mac.bench_folder, commit))
        if route.replays_recordings:
            _stop_if_unheard(plan, checkouts, sides | {_AFTER: checkouts.working_copy})
        folder = mac.new_folder(mac.runs, plan.name)
        with _kept_only_if_whole(folder):
            kept_from = None
            if reuse:
                kept_from = (kept_before / _KEPT_FROM).read_text()
                shutil.copytree(kept_before / _BEFORE, folder / _BEFORE)
            # Before's own time, readying its code included, is said apart, as only after's counts toward the minute.
            before_began = mac.clock.now()
            for side, checkout in sides.items():
                checkouts.plays(checkout, ["play", str(plan.file), str(folder / side)])
            before_took = None if reuse else (mac.clock.now() - before_began).total_seconds()
            checkouts.plays(checkouts.working_copy, ["play", str(plan.file), str(folder / _AFTER)])
            if not reuse:
                _keep_before(folder, kept_before)
            shutil.copyfile(plan.file, folder / "plan.md")
            results = {side: json.loads((folder / side / _RESULTS).read_text()) for side in (*befores, _AFTER)}
            after = results.pop(_AFTER)
            comparison = compared(results, after, commit, kept_from, before_took)
            (folder / "comparison.json").write_text(json.dumps(comparison, indent=1) + "\n")
            took = (readied + (mac.clock.now() - turn_began)).total_seconds() - (before_took or 0.0)
            (folder / "comparison.md").write_text(said(plan, results[_BEFORE], after, comparison, took))
    return folder


def _keep_before(folder: Path, kept: Path) -> None:
    """Keeps the before side of the run in `folder` as `kept`, for a later reading asking the same of it."""
    # Made whole under another name first, so a reading stopped part-way never leaves half a side to be reused.
    keeping = kept.with_name(f"{kept.name}.keeping")
    shutil.rmtree(keeping, ignore_errors=True)
    shutil.copytree(folder / _BEFORE, keeping / _BEFORE)
    (keeping / _KEPT_FROM).write_text(folder.name)
    keeping.rename(kept)


def _stop_if_unheard(plan: BenchPlan, checkouts: Checkouts, sides: dict[str, Path]) -> None:
    """Raises Stopped, in one sentence naming the remaking command, if a picked Test clip would need hearing again on
    either side."""
    lacking: dict[str, list[str]] = {}
    with tempfile.TemporaryDirectory() as scratch:
        for side, checkout in sides.items():
            answer = Path(scratch) / f"{side}.json"
            checkouts.plays(checkout, ["unheard", str(plan.file), str(answer)])
            if unheard := json.loads(answer.read_text()):
                lacking[side] = unheard
    if not lacking:
        return
    clips = len({clip for unheard in lacking.values() for clip in unheard})
    them = "them" if clips > 1 else "it"
    raise Stopped(
        f"{clips} picked Test clip{'s have' if clips > 1 else ' has'} no Recorded hearing heard with the "
        f"{' or '.join(lacking)} code's models, so nothing played: hear {them} first with scripts/bench remake."
    )


def _key(plan: BenchPlan, commit: str) -> str:
    """What a kept before side must match to be reused: the code it ran and everything the plan asked of it."""
    asked: dict[str, Any] = {
        "commit": commit,
        "route": plan.route,
        "labels": plan.labels,
        "measures": [[measure.name, measure.limit] for measure in plan.measures],
        "dials": plan.dials,
        "picked": [[each.name, each.turns] for each in plan.picked or ()],
    }
    return hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()


@contextlib.contextmanager
def _kept_only_if_whole(folder: Path) -> Iterator[None]:
    """Removes `folder` if the block raises, so a reading that stopped keeps nothing."""
    try:
        yield
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
