"""The one module that knows the screens file's layout: what each Phone received during each Test clip of a Bench run,
kept in its Report for Watching, which shows the newest run's of each language (ADR 159)."""

import dataclasses
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.bench.clip_set import TestClip
from voicewell.bench.mac import when_said
from voicewell.bench.report import results_file
from voicewell.bench.scoring import (
    ERASURE,
    FINAL_SLOWEST,
    FINAL_TYPICAL,
    FIRST_SHOWN_SLOWEST,
    FIRST_SHOWN_TYPICAL,
    HEADLINE,
    TRANSLATION_CLOSENESS,
    ClipResult,
    Measure,
)
from voicewell.hearing.candidates import TODAY
from voicewell.phone_link import as_sent
from voicewell.played_table import Moment, Received

# A run's screens file, in its Report's folder beside its results file.
SCREENS = "screens.json"
# The Measures the Watching page shows at its top (spec #615), Translation closeness too when a run translated.
SHOWN: tuple[Measure, ...] = (HEADLINE, FIRST_SHOWN_TYPICAL, FIRST_SHOWN_SLOWEST, FINAL_TYPICAL, FINAL_SLOWEST, ERASURE)


def saved_screens(
    clip: TestClip,
    received: Mapping[str, tuple[Received, ...]],
    result: ClipResult,
    intestines: tuple[Moment, ...] | None,
) -> dict[str, Any]:
    """`clip` as Watching shows it: each of its Phones, Phone 1 first, with its Recording's file, where the session's
    moments fall in that Recording, and every message it received, as sent, with when it arrived, in seconds on the
    session's clock; its Answer key, on Phone 1's clock; its Measures, each said as the summary says it; and its
    Intestines, each moment on the session's clock, or None when the run didn't keep them."""
    shown = (*SHOWN, TRANSLATION_CLOSENESS) if TRANSLATION_CLOSENESS in result.measures else SHOWN
    return {
        "scenario": clip.scenario,
        "name": clip.name,
        "phones": [
            {
                "name": name,
                "recording_file": str(phone.file),
                "received": [{"at": each.at, "message": as_sent(each.message)} for each in received[name]],
                "recording_at_session_start": phone.recording_clock.at_session_start,
                "recording_seconds_per_session_second": phone.recording_clock.seconds_per_session_second,
            }
            for name, phone in clip.phones.items()
        ],
        "answer_key": [dataclasses.asdict(line) for line in clip.answer_key],
        "measures": [
            measure.said(result[measure]) + ("" if measure.limit is None else f"; {measure.held_said(result[measure])}")
            for measure in shown
        ],
        "intestines": None if intestines is None else [dataclasses.asdict(moment) for moment in intestines],
    }


def write(folder: Path, screens: Sequence[dict[str, Any]]) -> None:
    (folder / SCREENS).write_text(json.dumps(screens))


@dataclass(frozen=True)
class SavedRun:
    """A Bench run's screens: when it started, as a person reads a time, its branch, and each Test clip it played, in
    order, as `saved_screens` gives it."""

    started: str
    branch: str
    clips: list[dict[str, Any]]


def newest_saved_run(runs: Path, translated: bool) -> SavedRun | None:
    """The newest run in `runs` of today's build that kept its screens, translated or not, or None if there is none.
    Runs are named by when they started, so the newest sorts last."""
    for folder in sorted((kept.parent for kept in runs.glob(f"*/{SCREENS}")), reverse=True):
        run = results_file.read(folder)
        if run.translated == translated and run.candidate == TODAY.name:
            return SavedRun(when_said(run.started_at), run.branch, json.loads((folder / SCREENS).read_text()))
    return None


def recording_file(run: SavedRun, clip: str, phone: str) -> str | None:
    """The file of the Recording of Phone `phone` in Test clip `clip` of `run`, or None if it has no such Phone."""
    files = {(each["name"], kept["name"]): kept["recording_file"] for each in run.clips for kept in each["phones"]}
    return files.get((clip, phone))
