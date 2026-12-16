"""A Bench reading: a plan in, checked and picked, each of its readings, one for each Language pair or table it names,
played by the code before the change and then after it, all inside one turn of the Mac, and kept as a run folder
sharing the plan's name, holding a folder for each reading with its two sides and their comparison. Before is played
once for a commit and what a reading asks, and kept; a first reading, which the code before can't play, plays after."""

import contextlib
import hashlib
import json
import shutil
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.bench.checkouts import Checkouts
from voicewell.bench.comparison import FIRST_READING, compared, said
from voicewell.bench.language_material import MATERIAL, NAMING_NO_LANGUAGES, BenchMaterial
from voicewell.bench.mac import Mac
from voicewell.bench.plan import BenchPlan, Languages, Picked, clip_said_in, picked_written, read_readings
from voicewell.bench.route import Route, route_of
from voicewell.bench.stopped import Stopped

_BEFORE = "before"
_AFTER = "after"
_RESULTS = "results.json"
# Where a before side is kept for reuse, each in a folder named by what it must match, holding the side and its run.
_KEPT_BEFORE_SIDES = "before-sides"
_KEPT_FROM = "run"


@dataclass(frozen=True)
class _Reading:
    """One reading as it is played: its plan, `reading`; the plans of it alone each side plays, `after` by the working
    copy and `before` by the code before the change; `kept_before`, where its before side is kept for reuse; and
    whether it is a `first` reading, which the code before can't play, so after plays alone."""

    reading: BenchPlan
    after: Path
    before: Path
    kept_before: Path
    first: bool

    @property
    def needs_before_code(self) -> bool:
        """Whether its before side must be played by the code before the change, being neither kept nor absent."""
        return not self.first and not self.kept_before.exists()


def bench(plan_file: Path, mac: Mac, routes: Sequence[Route], checkouts: Checkouts) -> Path:
    """Reads the plan in `plan_file`, picks and plays each of its readings before and after the change, and returns its
    run folder. Raises Stopped, keeping nothing, in one sentence for each thing stopping it."""
    # Each reading's own time runs from here to its comparison, but for waiting its turn, playing before fresh, and
    # playing the readings before it.
    started = mac.clock.now()
    readings = read_readings(plan_file)
    commit = checkouts.before()
    route = route_of(readings[0], routes)
    # Code older than plans naming their languages refuses a plan naming them.
    names_languages = checkouts.holds(commit, NAMING_NO_LANGUAGES)
    chosen = _picked(readings, route, mac)
    first = _first_readings(readings, chosen, route, checkouts, commit, names_languages, mac)
    for languages in first:
        print(f"{languages.said}: {FIRST_READING}", flush=True)
    # Made ready before the turn, so the Bench's own time to play counts only playing.
    expected = [route.prepared(reading, picked, mac) for reading, picked in zip(readings, chosen, strict=True)]
    readings = picked_written(readings, chosen, route.picked_from, [each.said for each in expected])
    for warning in dict.fromkeys(each.warning for each in expected if each.warning is not None):
        print(warning, flush=True)
    readied = mac.clock.now() - started
    plan = readings[0]
    with mac.turn(plan.name), tempfile.TemporaryDirectory() as scratch:
        playing = [
            _alone(reading, Path(scratch), names_languages, mac, commit, reading.languages in first)
            for reading in readings
        ]
        before_code = None
        if any(each.needs_before_code for each in playing):
            before_code = checkouts.before_code(mac.bench_folder, commit)
        if route.replays_recordings:
            for each in playing:
                befores = {_BEFORE: before_code} if before_code is not None and each.needs_before_code else {}
                _stop_if_unheard(each, checkouts, befores)
        folder = mac.new_folder(mac.runs, plan.name)
        with _kept_only_if_whole(folder):
            for each in playing:
                began = mac.clock.now()
                kept = folder / each.reading.languages.folder
                kept_from, before_took = _played(each, route, mac, checkouts, before_code, kept)
                took = (readied + (mac.clock.now() - began)).total_seconds() - (before_took or 0.0)
                _compared(each.reading, route, commit, kept_from, before_took, took, kept)
            shutil.copyfile(plan.file, folder / "plan.md")
    return folder


def _picked(readings: Sequence[BenchPlan], route: Route, mac: Mac) -> list[tuple[Picked, ...]]:
    """Each reading's Moments, picked by `route`. Raises Stopped, in one sentence for each thing missing, if any
    reading can't be picked, so a plan is played whole or not at all."""
    chosen = []
    missing: list[str] = []
    for reading in readings:
        try:
            chosen.append(route.picked(reading, mac))
        except Stopped as stopped:
            if str(stopped) not in missing:
                missing.append(str(stopped))
    if missing:
        raise Stopped(" ".join(missing))
    return chosen


def _first_readings(
    readings: Sequence[BenchPlan],
    chosen: Sequence[tuple[Picked, ...]],
    route: Route,
    checkouts: Checkouts,
    commit: str,
    names_languages: bool,
    mac: Mac,
) -> list[Languages]:
    """The languages of each of `readings` the code at `commit` can't play, so a first reading: code older than plans
    naming their languages plays only what its route's runs played then; later code, what its material holds of `chosen`."""
    if not names_languages:
        then = route.material.played_before_named(route.name)
        return [reading.languages for reading in readings if reading.languages != then]
    with tempfile.TemporaryDirectory() as scratch:
        material = BenchMaterial(checkouts.folder_at(commit, MATERIAL, Path(scratch)))
        return [
            reading.languages
            for reading, picked in zip(readings, chosen, strict=True)
            if material.lacking(reading.languages) is not None or route.lacked_by(material, reading, picked, mac)
        ]


def _alone(reading: BenchPlan, scratch: Path, names_languages: bool, mac: Mac, commit: str, first: bool) -> _Reading:
    """`reading` ready to play: a plan of it alone kept in `scratch` for each side, named as the plan is, before's
    leaving out its languages unless its code `names_languages`; a `first` reading's before never played."""
    after = scratch / reading.languages.folder / reading.file.name
    after.parent.mkdir(parents=True)
    after.write_text(reading.alone())
    before = after
    if not names_languages:
        before = scratch / reading.languages.folder / _BEFORE / reading.file.name
        before.parent.mkdir()
        before.write_text(reading.alone_naming_no_languages())
    return _Reading(reading, after, before, mac.bench_folder / _KEPT_BEFORE_SIDES / _key(reading, commit), first)


def _played(
    playing: _Reading, route: Route, mac: Mac, checkouts: Checkouts, before_code: Path | None, folder: Path
) -> tuple[str | None, float | None]:
    """Plays `playing` into `folder`, before (kept, or played by `before_code`, or not at all on a first reading) then
    after; returns the run before was kept from, or how long playing it fresh took, the other None."""
    reading, kept_before = playing.reading, playing.kept_before
    kept_from: str | None = None
    before_took: float | None = None
    if playing.needs_before_code:
        assert before_code is not None, "before's code is checked out whenever a reading has no kept before"
        # Before's own time is said apart, as only after's counts toward the minute.
        before_began = mac.clock.now()
        for side in _befores(reading, route):
            checkouts.plays(before_code, ["play", str(playing.before), str(folder / side)])
        before_took = (mac.clock.now() - before_began).total_seconds()
    elif not playing.first:
        shutil.copytree(kept_before / _BEFORE, folder / _BEFORE)
        kept_from = (kept_before / _KEPT_FROM).read_text()
    checkouts.plays(checkouts.working_copy, ["play", str(playing.after), str(folder / _AFTER)])
    if before_took is not None:
        _keep_before(folder, kept_before)
    return kept_from, before_took


def _befores(reading: BenchPlan, route: Route) -> list[str]:
    """The folders of the before sides of `reading`, one for each time its route plays it."""
    return [_BEFORE, *(f"{_BEFORE}-{number}" for number in range(2, route.repeats(reading) + 1))]


def _compared(
    reading: BenchPlan,
    route: Route,
    commit: str,
    kept_from: str | None,
    before_took: float | None,
    took: float,
    folder: Path,
) -> None:
    """Keeps in `folder` the comparison of `reading`'s sides played there, for agents and for the owner: of after alone
    on a first reading."""
    befores = [side for side in _befores(reading, route) if (folder / side).is_dir()]
    results = {side: json.loads((folder / side / _RESULTS).read_text()) for side in (*befores, _AFTER)}
    after = results.pop(_AFTER)
    comparison = compared(results, after, commit, kept_from, before_took)
    (folder / "comparison.json").write_text(json.dumps(comparison, indent=1) + "\n")
    (folder / "comparison.md").write_text(said(reading, results.get(_BEFORE, {}), after, comparison, took))


def _keep_before(folder: Path, kept: Path) -> None:
    """Keeps the before side of the reading in `folder` as `kept`, for a later reading asking the same of it, noting
    the run it was played in."""
    # Made whole under another name first, so a reading stopped part-way never leaves half a side to be reused.
    keeping = kept.with_name(f"{kept.name}.keeping")
    shutil.rmtree(keeping, ignore_errors=True)
    shutil.copytree(folder / _BEFORE, keeping / _BEFORE)
    (keeping / _KEPT_FROM).write_text(folder.parent.name)
    keeping.rename(kept)


def _stop_if_unheard(playing: _Reading, checkouts: Checkouts, befores: dict[str, Path]) -> None:
    """Raises Stopped, in one sentence naming the remaking command, if a picked Test clip of `playing` would need
    hearing again on either side: after, or before where it is played by `befores`."""
    sides = {side: (checkout, playing.before) for side, checkout in befores.items()}
    sides[_AFTER] = (checkouts.working_copy, playing.after)
    lacking: dict[str, list[str]] = {}
    with tempfile.TemporaryDirectory() as scratch:
        for side, (checkout, plan) in sides.items():
            answer = Path(scratch) / f"{side}.json"
            checkouts.plays(checkout, ["unheard", str(plan), str(answer)])
            if unheard := json.loads(answer.read_text()):
                lacking[side] = unheard
    if not lacking:
        return
    unheard = {clip for unheard in lacking.values() for clip in unheard}
    clips = len(unheard)
    them = "them" if clips > 1 else "it"
    # A mixed table's clips are each heard as their own language's, so remade by its own command.
    played = playing.reading.languages
    remakes = " and ".join(
        f"scripts/bench remake {code}" for code in sorted({clip_said_in(clip, played) for clip in unheard})
    )
    raise Stopped(
        f"{clips} picked Test clip{'s have' if clips > 1 else ' has'} no Recorded hearing heard with the "
        f"{' or '.join(lacking)} code's models, so nothing played: hear {them} first with {remakes}."
    )


def _key(reading: BenchPlan, commit: str) -> str:
    """What a kept before side must match to be reused: the code it ran and everything its reading asked of it."""
    asked: dict[str, Any] = {
        "commit": commit,
        "route": reading.route,
        "languages": str(reading.languages),
        "labels": reading.labels,
        "measures": [[measure.name, measure.limit] for measure in reading.measures],
        "dials": reading.dials,
        "picked": [[each.name, each.turns] for each in reading.picked or ()],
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
