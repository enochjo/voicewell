"""Watching: a whole run of either route, both its sides at once, as its run folder keeps them, with its Flags, shown
on the Watching page, a Hearing run in step with a Phone's Recording. It plays nothing. The page, in page/, is built
apart from the Phone page, so it never ships with the Front desk."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.bench.language_material import BenchMaterial
from voicewell.bench.plan import Languages, read_readings, spoken_said
from voicewell.bench.stopped import Stopped
from voicewell.bench.watching.first_view import NotPlayed, Played, first_view, said
from voicewell.bench.watching.flags import flagged
from voicewell.bench.watching.whole_run import whole_run
from voicewell.bench.watching_file import (
    WATCHING_FILE,
    Flag,
    Watched,
    WatchedClause,
    WatchedHearingRun,
    WatchedHearingSide,
    WatchedLanguage,
    WatchedPair,
    WatchedReading,
    WatchedStretch,
    WatchedTranslationRun,
    WatchedTranslationSide,
    WatchingFile,
    WholeRunMark,
    read_side,
    written,
)

# A reading's after side, and the plan a run keeps.
_AFTER = "after"
_PLAN = "plan.md"
# The Watching page, built by scripts/bench watch before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"


def watching_page(asked: Sequence[str], runs: Path, material: BenchMaterial) -> Starlette:
    """The Watching page of the run `asked` names, a run folder or a run's name in `runs`, its Flags' limits read from
    `material`, and each Phone's Recording to stream. Raises Stopped, in one short line, for a run it can't show."""
    match asked:
        case [named]:
            pass
        case _:
            raise Stopped("Give scripts/bench watch a run folder, or the name of a run.")
    run = Path(named) if Path(named).is_dir() else runs / named
    if not run.is_dir():
        raise Stopped(f"No run {named} in the Bench folder's runs, nor such a folder.")
    readings, name, not_played = _readings(run, material)
    shown = _watched(readings, name, material, not_played)
    recordings = {
        (clip.name, phone.name): phone.recording_file
        for side in ((shown.before, shown.after) if isinstance(shown, WatchedHearingRun) else ())
        for clip in side.clips
        for phone in clip.phones
    }

    async def watched(_request: Request) -> Response:
        return Response(written(shown), media_type="application/json")

    async def recording(request: Request) -> Response:
        file = recordings.get((request.path_params["clip"], request.path_params["phone"]))
        return PlainTextResponse("No such Recording", 404) if file is None else FileResponse(file)

    return Starlette(
        routes=[
            Route("/watched", watched),
            Route("/recordings/{clip}/{phone}", recording),
            Mount("/", StaticFiles(directory=_PAGE, html=True, check_dir=False)),
        ]
    )


def first_view_said(run: Path, material: BenchMaterial) -> str:
    """What the run folder `run` shows first, as the end-of-run message prints it, its limits read from `material`."""
    readings, name, not_played = _readings(run, material)
    return said(_watched(readings, name, material, not_played).first_view)


def _readings(run: Path, material: BenchMaterial) -> tuple[list[Path], str, tuple[NotPlayed, ...]]:
    """The folder of each reading Watching shows of `run`, a run or one reading's folder, in its plan's order; its
    run's name; and each reading its plan named that it kept none of, with why, as `material` says."""
    if (run / _AFTER).is_dir():
        # A reading's folder sits in its run's, beside the plan; a run from before keeps its plan beside its sides.
        return [run], run.parent.name if (run.parent / _PLAN).is_file() else run.name, ()
    readings = {folder.name: folder for folder in sorted(run.iterdir()) if (folder / _AFTER).is_dir()}
    if not readings:
        raise Stopped(f"{run.name} kept no reading, so there is nothing to watch.")
    try:
        plan = read_readings(run / _PLAN)
    except Stopped as unreadable:
        raise Stopped(
            f"{run.name}'s plan can't be read by today's code, so its run can't be shown: {unreadable}"
        ) from (unreadable)
    planned = [reading.languages.folder for reading in plan]
    in_order = sorted(readings, key=lambda folder: planned.index(folder) if folder in planned else len(planned))
    not_played = tuple(
        NotPlayed(reading.languages, material.lacking(reading.languages))
        for reading in plan
        if reading.languages.folder not in readings
    )
    return [readings[folder] for folder in in_order], run.name, not_played


@dataclass(frozen=True)
class _Reading:
    """One reading of a run as Watching shows it: its languages, its sides' Watching files, its Flags, how each of its
    figures moved, the run its before side was first played in, its Meaning-strayed limit, and whether it was a
    `first` reading, its before side empty as the code before couldn't play it."""

    languages: Languages
    before: WatchingFile
    after: WatchingFile
    flags: tuple[Flag, ...]
    whole_run: tuple[WholeRunMark, ...]
    kept_from: str | None
    meaning_strayed_past: float | None
    first: bool


def _watched(readings: Sequence[Path], name: str, material: BenchMaterial, not_played: Sequence[NotPlayed]) -> Watched:
    """What Watching shows of the run `name` of `readings`, their sides joined, its readings `not_played` noted, raising
    Stopped, in one line, for one it can't show. An old run plays what its route played then."""
    shown = [_reading(folder, material) for folder in readings]
    spoken = tuple(dict.fromkeys(reading.languages.spoken for reading in shown))
    read_in = [reading.languages.reading for reading in shown if reading.languages.reading is not None]
    run_languages = tuple(
        # A mixed table is named as the plan writes it, "English + Korean".
        WatchedLanguage(code, spoken_said(code))
        for code in dict.fromkeys([*spoken, *read_in])
    )
    flags = tuple(flag for reading in shown for flag in reading.flags)
    marks = tuple(mark for reading in shown for mark in reading.whole_run)
    kept_from = shown[0].kept_from
    hearing = isinstance(shown[0].after, WatchedHearingSide)
    first = first_view(
        [
            Played(
                reading.languages,
                reading.whole_run,
                reading.flags,
                _first_place(reading.after),
                reading.meaning_strayed_past is not None,
                reading.first,
            )
            for reading in shown
        ],
        not_played,
    )
    if hearing:
        before = _clips_joined([reading.before for reading in shown])
        after = _clips_joined([reading.after for reading in shown])
        return WatchedHearingRun(name, kept_from, run_languages, spoken, marks, flags, first, "hearing", before, after)
    return WatchedTranslationRun(
        name,
        kept_from,
        run_languages,
        spoken,
        marks,
        flags,
        first,
        "translation",
        _joined([reading.before for reading in shown]),
        _joined([reading.after for reading in shown]),
        tuple(
            WatchedPair(reading.languages.spoken, reading.languages.reading, reading.meaning_strayed_past)
            for reading in shown
            if reading.languages.reading is not None
        ),
    )


def _reading(run: Path, material: BenchMaterial) -> _Reading:
    """What Watching shows of the reading in `run`, raising Stopped, in one line, for one it can't show. A first
    reading's before side is empty."""
    # A first reading's comparison says so, but a run stopped before comparing keeps none, so its sides are read first.
    first = not (run / "before").is_dir()
    after = _results(run, "after")
    before = {} if first else _results(run, "before")
    pair = material.languages_of_run(after["route"], after.get("languages"))
    played_before: WatchingFile
    played_after: WatchingFile
    # Before first, as a run older than this page is refused for its before side.
    if after["route"] == "hearing":
        hearing_before = None if first else _side(run, "before", WatchedHearingSide, pair)
        hearing_after = _side(run, "after", WatchedHearingSide, pair)
        played_before, played_after = hearing_before or replace(hearing_after, clips=()), hearing_after
        limit = None
    else:
        translation_before = None if first else _side(run, "before", WatchedTranslationSide, pair)
        translation_after = _side(run, "after", WatchedTranslationSide, pair)
        played_before = translation_before or replace(translation_after, stretches=())
        played_after = translation_after
        limit = material.meaning_strayed_past(pair)
    compared = _comparison(run)
    return _Reading(
        pair,
        played_before,
        played_after,
        flagged(played_before, played_after, pair, limit),
        whole_run(pair, before, after, compared),
        compared["before"]["kept_from"],
        limit,
        first,
    )


def _first_place(side: WatchingFile) -> str:
    """The first Test clip or stretch `side` played, by its picker value."""
    if isinstance(side, WatchedHearingSide):
        return side.clips[0].name
    return side.stretches[0].place


def _clips_joined(sides: Sequence[WatchingFile]) -> WatchedHearingSide:
    """The Hearing `sides` of a run's readings as one side: every Test clip each played, in the readings' order."""
    hearing = [side for side in sides if isinstance(side, WatchedHearingSide)]
    first = hearing[0]
    return WatchedHearingSide(first.plan, first.started, tuple(clip for side in hearing for clip in side.clips))


def _joined(sides: Sequence[WatchingFile]) -> WatchedTranslationSide:
    """The Translation `sides` of a run's readings as one: each stretch once, in the order first played, a Clause said
    alike, in one language at one moment, one Clause read by each reader, with every reader's Phone."""
    translation = [side for side in sides if isinstance(side, WatchedTranslationSide)]
    first = translation[0]
    if len(translation) == 1:
        return first
    stretches: dict[str, list[WatchedStretch]] = {}
    for side in translation:
        for stretch in side.stretches:
            stretches.setdefault(stretch.place, []).append(stretch)
    return WatchedTranslationSide(
        first.plan, first.started, tuple(_stretch_joined(alike) for alike in stretches.values())
    )


def _stretch_joined(alike: Sequence[WatchedStretch]) -> WatchedStretch:
    """One stretch of several readings as one, each Clause said alike once, its readings in the readings' order."""
    clauses: dict[tuple[str, str, float], list[WatchedReading]] = {}
    for stretch in alike:
        for clause in stretch.clauses:
            clauses.setdefault((clause.spoken, clause.said, clause.said_s), []).extend(clause.readings)
    first = alike[0]
    return WatchedStretch(
        first.place,
        first.meeting,
        first.from_s,
        first.to_s,
        first.moments,
        tuple(
            sorted(
                (WatchedClause(spoken, said, said_s, tuple(read)) for (spoken, said, said_s), read in clauses.items()),
                key=lambda clause: clause.said_s,
            )
        ),
        tuple(reader for stretch in alike for reader in stretch.readers),
    )


def _side[Side: (WatchedHearingSide, WatchedTranslationSide)](
    run: Path, side: str, route: type[Side], pair: Languages
) -> Side:
    """The Watching file `side` of `run`, a reading of `pair`, kept, raising Stopped, in one line, when older code kept
    none or a layout older than the one before files named their languages."""
    try:
        return read_side((run / side / WATCHING_FILE).read_text(), route, pair.spoken, pair.reading)
    except (FileNotFoundError, ValueError) as older:
        raise Stopped(
            f"The {side} side of {run.name} was played by code older than this Watching page; read its plan again to "
            "watch it."
        ) from older


def _comparison(run: Path) -> dict[str, Any]:
    """`run`'s comparison, raising Stopped, in one line, for a run stopped before it compared its sides."""
    try:
        compared: dict[str, Any] = json.loads((run / "comparison.json").read_text())
    except FileNotFoundError as stopped:
        raise Stopped(f"{run.name} stopped before comparing its sides, so there is nothing to watch.") from stopped
    return compared


def _results(run: Path, side: str) -> dict[str, Any]:
    results: dict[str, Any] = json.loads((run / side / "results.json").read_text())
    return results
