"""The Test clip set (ADRs 22, 67): composed only when someone deliberately remakes it, kept on the Home shelf under its
fingerprint, and played by every machine from its own identical copy."""

import dataclasses
import hashlib
import io
import json
import os
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.test_clip_set.composing import compose
from voicewell.bench.test_clip_set.definitions import (
    PHONE_RATE,
    SOURCE_RATE,
    AnswerLine,
    Recipe,
    SourcePerson,
    Span,
    Turn,
    Word,
)

__all__ = [
    "PHONE_RATE",
    "SOURCE_RATE",
    "AnswerLine",
    "Ready",
    "Recipe",
    "SimulatedPhone",
    "SourcePerson",
    "Span",
    "Stopped",
    "TestClip",
    "Turn",
    "Word",
    "open_test_clip_set",
    "remake_test_clip_set",
]

# Where sets sit in the Bench's folder on the Home shelf, each in a folder named by its fingerprint.
SETS = "test-clip-sets/"
DESCRIPTION = "set.json"
FORMAT = "test clip set 2"


@dataclass(frozen=True)
class SimulatedPhone:
    """One simulated Phone of a Test clip, which sends its audio from the moment it taps to record (ADR 65)."""

    name: str
    # When it tapped to record, in seconds on its own made-up clock (ADR 22).
    taps_at_s: float
    # The stretches of its audio it never sends, as Missing audio, in seconds from its tap.
    missing: tuple[tuple[float, float], ...]
    _audio: Path

    def audio(self) -> np.ndarray:
        """Everything it sends, at PHONE_RATE on its own clock, as 16-bit samples, the Missing audio as silence."""
        samples, _ = soundfile.read(self._audio, dtype="int16")
        return np.asarray(samples)


@dataclass(frozen=True)
class TestClip:
    """One Test clip of one Scenario, with its Answer key in seconds of the first Phone's audio (ADR 22)."""

    name: str
    scenario: str
    phones: tuple[SimulatedPhone, ...]
    answer_key: tuple[AnswerLine, ...]


@dataclass(frozen=True)
class Ready:
    """The set the code names, matching its recipes, in this machine's own copy."""

    test_clips: tuple[TestClip, ...]


@dataclass(frozen=True)
class Stopped:
    """Nothing can be played, and `reason` says why and what to do, in plain English."""

    reason: str


def remake_test_clip_set(
    scenarios: Sequence[Recipe], sources: list[SourcePerson], shelf: HomeShelf, local_copies: Path
) -> str:
    """Composes every Test clip of `scenarios` from `sources`, keeps the set on `shelf` and a copy in `local_copies`,
    and returns its fingerprint, which the code then records. The same recipes and Source meetings make the same
    set on the same machine (ADR 22). A set already kept under that fingerprint is replaced by its identical self."""
    making = local_copies / f"making-{os.getpid()}"
    shutil.rmtree(making, ignore_errors=True)
    clips = []
    for recipe in scenarios:
        for name, seed in _clips_of(recipe):
            composed = compose(recipe, seed, sources)
            phones = []
            for number, phone in enumerate(composed.phones, start=1):
                file = f"{name}/phone-{number}.flac"
                flac = io.BytesIO()
                soundfile.write(flac, phone.audio, PHONE_RATE, format="FLAC", subtype="PCM_16")
                (making / name).mkdir(parents=True, exist_ok=True)
                (making / file).write_bytes(flac.getvalue())
                phones.append(
                    {
                        "name": f"phone-{number}",
                        "file": file,
                        "sha256": hashlib.sha256(flac.getvalue()).hexdigest(),
                        "rate": PHONE_RATE,
                        "taps_at_s": phone.taps_at_s,
                        "joins_at_s": phone.joins_at_s,
                        "offset_s": phone.offset_s,
                        "drift_ppm": phone.drift_ppm,
                        "missing": phone.missing,
                    }
                )
            clips.append(
                {
                    "name": name,
                    "scenario": recipe.scenario,
                    "recipe": _as_json(recipe),
                    "seed": seed,
                    "phones": phones,
                    "answer_key": [_as_json(line) for line in composed.answer_key],
                    "layout": composed.layout,
                }
            )
    description = json.dumps({"format": FORMAT, "test_clips": clips}, indent=1, sort_keys=True).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    for clip in clips:
        for phone in clip["phones"]:
            shelf.put(f"{SETS}{fingerprint}/{phone['file']}", (making / phone["file"]).read_bytes())
    # The description goes last, so a set whose description is kept is whole.
    shelf.put(f"{SETS}{fingerprint}/{DESCRIPTION}", description)
    (making / DESCRIPTION).write_bytes(description)
    shutil.rmtree(local_copies / fingerprint, ignore_errors=True)
    making.rename(local_copies / fingerprint)
    return fingerprint


def open_test_clip_set(
    scenarios: Sequence[Recipe], fingerprint: str, shelf: HomeShelf, local_copies: Path
) -> Ready | Stopped:
    """The set kept under `fingerprint`, from this machine's copy in `local_copies`, fetched from `shelf` first if
    this machine has none. Stopped, with nothing fetched but the set's description, when the set was made from other
    recipes than `scenarios` (ADR 22)."""
    copy = local_copies / fingerprint
    description_file = copy / DESCRIPTION
    kept_bytes = (
        description_file.read_bytes() if description_file.exists() else shelf.get(f"{SETS}{fingerprint}/{DESCRIPTION}")
    )
    description = json.loads(kept_bytes)
    wanted = {
        (name, recipe.scenario, json.dumps(_as_json(recipe), sort_keys=True), seed)
        for recipe in scenarios
        for name, seed in _clips_of(recipe)
    }
    kept = {
        (clip["name"], clip["scenario"], json.dumps(clip["recipe"], sort_keys=True), clip["seed"])
        for clip in description["test_clips"]
    }
    if differing := sorted({clip[1] for clip in wanted ^ kept}):
        return Stopped(
            f"The Test clip set {fingerprint[:8]} was made from other recipes than the code's for "
            f"{', '.join(differing)}, so nothing was played. Either remake the set with scripts/remake-test-clip-set "
            "and record its fingerprint as TEST_CLIP_SET, or put the recipes back."
        )
    if not description_file.exists():
        _fetch(description, kept_bytes, fingerprint, shelf, local_copies)
    return Ready(
        tuple(
            TestClip(
                clip["name"],
                clip["scenario"],
                tuple(
                    SimulatedPhone(
                        phone["name"], phone["taps_at_s"], tuple(map(tuple, phone["missing"])), copy / phone["file"]
                    )
                    for phone in clip["phones"]
                ),
                tuple(
                    AnswerLine(
                        line["speaker"],
                        line["start_s"],
                        line["end_s"],
                        tuple(Word(**word) for word in line["words"]),
                    )
                    for line in clip["answer_key"]
                ),
            )
            for clip in description["test_clips"]
        )
    )


def _fetch(
    description: dict[str, Any], kept_bytes: bytes, fingerprint: str, shelf: HomeShelf, local_copies: Path
) -> None:
    """Fetches the whole set into this machine's copy, which counts only once every file is in (ADR 67)."""
    fetching = local_copies / f"fetching-{os.getpid()}"
    shutil.rmtree(fetching, ignore_errors=True)
    for clip in description["test_clips"]:
        for phone in clip["phones"]:
            content = shelf.get(f"{SETS}{fingerprint}/{phone['file']}")
            assert hashlib.sha256(content).hexdigest() == phone["sha256"], f"{phone['file']} came back changed"
            (fetching / clip["name"]).mkdir(parents=True, exist_ok=True)
            (fetching / phone["file"]).write_bytes(content)
    (fetching / DESCRIPTION).write_bytes(kept_bytes)
    fetching.rename(local_copies / fingerprint)


def _clips_of(recipe: Recipe) -> list[tuple[str, int]]:
    """Each Test clip's name and seed, which with its recipe define it alone (ADR 22)."""
    slug = recipe.scenario.lower().replace(" ", "-")
    return [
        (f"{slug}-{number}", int(np.random.SeedSequence([recipe.seed, number]).generate_state(1)[0]))
        for number in range(1, recipe.clips + 1)
    ]


def _as_json(value: Recipe | AnswerLine) -> Any:
    """`value` as JSON reads it back, tuples as lists."""
    return json.loads(json.dumps(dataclasses.asdict(value)))
