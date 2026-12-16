"""The Viewer: a whole run of either benchmark, both its sides at once, as its run folder keeps them, with its
Errors, shown in the Viewer, a Diarization run in step with a Phone's Recording. It plays nothing. The page, in page/, is built
apart from the Phone page, so it never ships with the Front desk."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.plan import Languages, languages_of, read_pairs, spoken_said
from voicewell.benchmark.run_folder import AFTER, BEFORE, Before, comparison_of, results_of
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer.first_view import NotPlayed, Played, first_view, said
from voicewell.benchmark.viewer.errors import errors_found
from voicewell.benchmark.viewer.whole_run import whole_run
from voicewell.benchmark.viewer_file import (
    LAYOUT,
    VIEWER_FILE,
    ErrorFound,
    SentToViewer,
    ViewerClause,
    ViewerDiarizationRun,
    ViewerDiarizationSide,
    ViewerLanguage,
    ViewerLanguagePair,
    ViewerReading,
    ViewerStretch,
    ViewerTranslationRun,
    ViewerTranslationSide,
    ViewerFile,
    WholeRunMark,
    read_viewer_file,
    written,
)

# The plan a Translation run keeps.
_PLAN = "plan.md"
# The Viewer, built by scripts/bench view before it serves it.
_PAGE = Path(__file__).parent / "page" / "dist"


def viewer_page(asked: Sequence[str], runs: Path, material: BenchmarkMaterial) -> Starlette:
    """The Viewer of the run `asked` names, a run folder or a run's name in `runs`, its Errors' limits read from
    `material`, and each Phone's Recording to stream. Raises Stopped, in one short line, for a run it can't show."""
    match asked:
        case [named]:
            pass
        case _:
            raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
    run = Path(named) if Path(named).is_dir() else runs / named
    if not run.is_dir():
        raise Stopped(f"No run {named} in the Benchmark folder's runs, nor such a folder.")
    folders, name, not_played = _sides_folders(run, material)
    shown = _viewed(folders, name, material, not_played)
    recordings = {
        (clip.name, phone.name): phone.recording_file
        for side in ((shown.before, shown.after) if isinstance(shown, ViewerDiarizationRun) else ())
        for clip in side.clips
        for phone in clip.phones
    }

    async def viewed(_request: Request) -> Response:
        return Response(written(shown), media_type="application/json")

    async def recording(request: Request) -> Response:
        file = recordings.get((request.path_params["clip"], request.path_params["phone"]))
        return PlainTextResponse("No such Recording", 404) if file is None else FileResponse(file)

    return Starlette(
        routes=[
            Route("/viewed", viewed),
            Route("/recordings/{clip}/{phone}", recording),
            Mount("/", StaticFiles(directory=_PAGE, html=True, check_dir=False)),
        ]
    )


def first_view_said(run: Path, material: BenchmarkMaterial) -> str:
    """What the run folder `run` shows first, as the end-of-run message prints it, its limits read from `material`."""
    folders, name, not_played = _sides_folders(run, material)
    return said(_viewed(folders, name, material, not_played).first_view)


def _sides_folders(run: Path, material: BenchmarkMaterial) -> tuple[list[Path], str, tuple[NotPlayed, ...]]:
    """Each folder of sides the Viewer shows of `run`, a run or one Language pair's folder, in its plan's order; its
    run's name; and each Language pair its plan named that it kept none of, with why, as `material` says."""
    if (run / AFTER).is_dir():
        # A Language pair's folder sits in its run's, beside the plan; a Diarization run keeps its sides itself.
        return [run], run.parent.name if (run.parent / _PLAN).is_file() else run.name, ()
    folders = {folder.name: folder for folder in sorted(run.iterdir()) if (folder / AFTER).is_dir()}
    if not folders:
        raise Stopped(f"{run.name} kept no sides, so there is nothing to view.")
    try:
        plan = read_pairs(run / _PLAN)
    except Stopped as unreadable:
        raise Stopped(f"{run.name}'s plan can't be read, so its run can't be shown: {unreadable}") from (unreadable)
    planned = [pair.languages.folder for pair in plan]
    in_order = sorted(folders, key=lambda folder: planned.index(folder) if folder in planned else len(planned))
    not_played = tuple(
        NotPlayed(pair.languages, material.lacking(pair.languages))
        for pair in plan
        if pair.languages.folder not in folders
    )
    return [folders[folder] for folder in in_order], run.name, not_played


@dataclass(frozen=True)
class _Sides:
    """One folder of a run's sides as the Viewer shows it: its languages, its sides' Viewer files, its Errors, how each
    of its figures moved, the run its before side was first played in, and its Quality estimate limit."""

    languages: Languages
    before: ViewerFile
    after: ViewerFile
    errors: tuple[ErrorFound, ...]
    whole_run: tuple[WholeRunMark, ...]
    kept_from: str | None
    quality_estimate_limit: float | None


def _viewed(
    folders: Sequence[Path], name: str, material: BenchmarkMaterial, not_played: Sequence[NotPlayed]
) -> SentToViewer:
    """What the Viewer shows of the run `name` of the sides in `folders`, joined, its Language pairs `not_played`
    noted, raising Stopped, in one line, for one it can't show."""
    shown = [_sides(folder, material) for folder in folders]
    spoken = tuple(dict.fromkeys(each.languages.spoken for each in shown))
    read_in = [each.languages.reading for each in shown if each.languages.reading is not None]
    run_languages = tuple(ViewerLanguage(code, spoken_said(code)) for code in dict.fromkeys([*spoken, *read_in]))
    errors = tuple(error for each in shown for error in each.errors)
    marks = tuple(mark for each in shown for mark in each.whole_run)
    kept_from = shown[0].kept_from
    diarization = isinstance(shown[0].after, ViewerDiarizationSide)
    first = first_view(
        [
            Played(
                each.languages,
                each.whole_run,
                each.errors,
                _first_place(each.after),
                each.quality_estimate_limit is not None,
                _conditions(each.after),
            )
            for each in shown
        ],
        not_played,
    )
    if diarization:
        before = _clips_joined([each.before for each in shown])
        after = _clips_joined([each.after for each in shown])
        return ViewerDiarizationRun(
            name, kept_from, run_languages, spoken, marks, errors, first, "diarization", before, after
        )
    return ViewerTranslationRun(
        name,
        kept_from,
        run_languages,
        spoken,
        marks,
        errors,
        first,
        "translation",
        _joined([each.before for each in shown]),
        _joined([each.after for each in shown]),
        tuple(
            ViewerLanguagePair(each.languages.spoken, each.languages.reading, each.quality_estimate_limit)
            for each in shown
            if each.languages.reading is not None
        ),
    )


def _sides(run: Path, material: BenchmarkMaterial) -> _Sides:
    """What the Viewer shows of the sides in `run`, raising Stopped, in one line, for sides it can't show."""
    before, after = results_of(run, BEFORE), results_of(run, AFTER)
    pair = languages_of(after["languages"], after["benchmark"])
    played_before: ViewerFile
    played_after: ViewerFile
    if after["benchmark"] == "diarization":
        played_before = _side(run, BEFORE, ViewerDiarizationSide)
        played_after = _side(run, AFTER, ViewerDiarizationSide)
        limit = None
    else:
        played_before = _side(run, BEFORE, ViewerTranslationSide)
        played_after = _side(run, AFTER, ViewerTranslationSide)
        limit = material.quality_estimate_limit(pair)
    compared = _comparison(run)
    return _Sides(
        pair,
        played_before,
        played_after,
        errors_found(played_before, played_after, pair, limit),
        whole_run(pair, before, after, compared),
        Before.of(run).kept_from,
        limit,
    )


def _conditions(side: ViewerFile) -> dict[str, str]:
    """The Condition each Clip of a Diarization `side` played in, by its picker value; none on Translation."""
    return {clip.name: clip.condition for clip in side.clips} if isinstance(side, ViewerDiarizationSide) else {}


def _first_place(side: ViewerFile) -> str:
    """The first Clip or stretch `side` played, by its picker value."""
    if isinstance(side, ViewerDiarizationSide):
        return side.clips[0].name
    return side.stretches[0].place


def _clips_joined(sides: Sequence[ViewerFile]) -> ViewerDiarizationSide:
    """The Diarization `sides` of a run as one side: every Clip each played, in order."""
    diarization = [side for side in sides if isinstance(side, ViewerDiarizationSide)]
    first = diarization[0]
    return ViewerDiarizationSide(first.plan, first.started, tuple(clip for side in diarization for clip in side.clips))


def _joined(sides: Sequence[ViewerFile]) -> ViewerTranslationSide:
    """The Translation `sides` of a run's Language pairs as one: each stretch once, in the order first played, a Clause said
    alike, in one language at one moment, one Clause read by each reader, with every reader's Phone."""
    translation = [side for side in sides if isinstance(side, ViewerTranslationSide)]
    first = translation[0]
    if len(translation) == 1:
        return first
    stretches: dict[str, list[ViewerStretch]] = {}
    for side in translation:
        for stretch in side.stretches:
            stretches.setdefault(stretch.place, []).append(stretch)
    return ViewerTranslationSide(
        first.plan, first.started, tuple(_stretch_joined(alike) for alike in stretches.values())
    )


def _stretch_joined(alike: Sequence[ViewerStretch]) -> ViewerStretch:
    """One stretch of several Language pairs as one, each Clause said alike once, its readings in the pairs' order."""
    clauses: dict[tuple[str, str, float], list[ViewerReading]] = {}
    for stretch in alike:
        for clause in stretch.clauses:
            clauses.setdefault((clause.spoken, clause.said, clause.said_s), []).extend(clause.readings)
    first = alike[0]
    return ViewerStretch(
        first.place,
        first.meeting,
        first.from_s,
        first.to_s,
        first.utterances,
        tuple(
            sorted(
                (ViewerClause(spoken, said, said_s, tuple(read)) for (spoken, said, said_s), read in clauses.items()),
                key=lambda clause: clause.said_s,
            )
        ),
        tuple(reader for stretch in alike for reader in stretch.readers),
    )


def _side[Side: (ViewerDiarizationSide, ViewerTranslationSide)](run: Path, side: str, kind: type[Side]) -> Side:
    """The Viewer file `side` of `run`; raises Stopped, in one line, when it isn't in this Viewer's layout."""
    try:
        return read_viewer_file((run / side / VIEWER_FILE).read_text(), kind)
    except (FileNotFoundError, ValueError) as unreadable:
        raise Stopped(
            f"The {side} side of {run.name} has no Viewer file in layout {LAYOUT}, the only one this Viewer reads; "
            "play it again to view it."
        ) from unreadable


def _comparison(run: Path) -> dict[str, Any]:
    """`run`'s comparison, raising Stopped, in one line, for a run stopped before it compared its sides."""
    try:
        return comparison_of(run)
    except FileNotFoundError as stopped:
        raise Stopped(f"{run.name} stopped before comparing its sides, so there is nothing to view.") from stopped
