"""The Test clip set (ADRs 22, 67): composed only when someone deliberately remakes it, kept on the Home shelf under its
fingerprint, and played by every machine from its own identical copy."""

import dataclasses
import hashlib
import io
import json
import os
import shutil
import zlib
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.test_clip_set.composing import compose
from voicewell.bench.stopped import Stopped
from voicewell.phone_link.stand_in_phone import SimulatedPhone
from voicewell.bench.replaying.test_clip_set.definitions import (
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
    "Recipe",
    "SourcePerson",
    "Span",
    "TestClip",
    "TestClipSet",
    "Turn",
    "Word",
    "open_test_clip_set",
    "remake_test_clip_set",
]

# Where sets sit in the Bench's folder on the Home shelf, each in a folder named by its fingerprint.
SETS = "test-clip-sets/"
DESCRIPTION = "set.json"
FORMAT = "test clip set 2"
# How many of a set's files a machine fetches from the Home shelf at once: an unmeasured starting value (ADR 61).
FETCHES_AT_ONCE = 16


class _Recording:
    """What one Phone of a Test clip records from the moment it taps to record, kept in the file `file`, at PHONE_RATE
    on its own clock, as 16-bit samples, its Missing audio as silence; as its mic, it hears that, sample for sample.
    The file is read whole when first heard, and kept from then on."""

    def __init__(self, file: Path) -> None:
        self._file = file
        self._samples: np.ndarray | None = None

    def samples(self) -> np.ndarray:
        """Everything it records."""
        if self._samples is None:
            self._samples = np.asarray(soundfile.read(self._file, dtype="int16")[0])
        return self._samples

    def seconds(self) -> float:
        """How long it lasts, in seconds, without reading it."""
        return float(soundfile.info(self._file).duration)

    def __getstate__(self) -> dict[str, object]:
        # A clip handed to a clip player carries its file's name, never audio read already (#105's memory).
        return {"_file": self._file, "_samples": None}

    def __call__(self, first: int, moments: np.ndarray) -> np.ndarray:
        """As a Simulated Phone's mic: its samples from the `first`, one for each of `moments`; fewer, or none, past
        its end."""
        return self.samples()[first : first + len(moments)]


@dataclass(frozen=True)
class TestClip:
    """One Test clip of one Scenario, with its Answer key in seconds of the first Phone's audio (ADR 22).

    Each of its Phones, by name, in order, is a Simulated Phone that hears what it recorded when the clip was made,
    with the clock and tap it was made up with, and answers timing checks as its Scenario's recipe says, alike in
    every run of the clip (ADR 65)."""

    name: str
    scenario: str
    phones: Mapping[str, SimulatedPhone]
    answer_key: tuple[AnswerLine, ...]
    # A fingerprint of everything its Phones send but when: the same exactly when the audio is.
    audio: str

    def seconds(self) -> float:
        """How long the clip lasts, in seconds, as long as its first Phone records, which records all of it."""
        return self.phone_seconds()[0]

    def phone_seconds(self) -> tuple[float, ...]:
        """How long each of its Phones records, in seconds, in order."""
        return tuple(_recorded(phone).seconds() for phone in self.phones.values())

    def heard_best(self, tapped: Sequence[str]) -> Callable[[str, float], int | None]:
        """Which of its Phones heard each person best, in hindsight: given a person of its Answer key and a moment of
        clip time, the Phone sending then where they rose furthest above that Phone's own noise, numbered from 1 in
        the order of the Phones' names in `tapped`; None when no Phone sending then heard them talk alone and heard
        the table quiet. How far a
        person rises on a Phone is its audio's mean power over all the time they talked alone while it sent, against
        its mean power over all the time it sent while nobody at the table talked, by the Answer key; so neither a
        Phone's own hiss nor its mic's sensitivity makes it seem to hear anyone better (ADR 65).

        Judged from the Phones' own audio and the Answer key alone, not by any rule the Transcript chooses by, so a
        wrong choice by that rule shows. Every person sits still all through a clip, so their best Phone changes only
        as Phones tap in or miss audio."""
        spans = [(line.start_s, line.end_s) for line in self.answer_key]
        # The first Phone is on the clip's own clock and sends all of it (ADR 22).
        nobody_talks = _apart_from(0.0, self.seconds(), spans)
        alone = {line.speaker: np.zeros(0) for line in self.answer_key}
        for line in self.answer_key:
            others = [(other.start_s, other.end_s) for other in self.answer_key if other.speaker != line.speaker]
            alone[line.speaker] = np.concatenate([alone[line.speaker], _apart_from(line.start_s, line.end_s, others)])
        rises: dict[str, dict[int, float]] = {person: {} for person in alone}
        # Each Phone, by its number, and how many samples it records.
        recorded: dict[int, tuple[SimulatedPhone, int]] = {}
        for name, phone in self.phones.items():
            number = tapped.index(name) + 1
            power = _recorded(phone).samples().astype(np.float64) ** 2
            recorded[number] = (phone, len(power))
            quiet = _samples_sent(phone, len(power), nobody_talks)
            # A Phone that tapped in late enough to never hear the table quiet can't be judged.
            if not len(quiet):
                continue
            noise = float(power[quiet].mean())
            for person, moments in alone.items():
                heard = _samples_sent(phone, len(power), moments)
                if len(heard):
                    rises[person][number] = float(power[heard].mean()) / noise

        def best(person: str, t: float) -> int | None:
            sending_then = {
                number: rise
                for number, rise in rises[person].items()
                if len(_samples_sent(*recorded[number], np.array([t])))
            }
            return max(sending_then, key=lambda number: sending_then[number], default=None)

        return best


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
) -> "TestClipSet | Stopped":
    """The set kept under `fingerprint`, opened for the code whose recipes are `scenarios`, its copy on this machine
    in `local_copies`: its description is read from that copy, or from `shelf` when this machine has no whole copy,
    and checked against the recipes, here alone. Stopped, with nothing fetched but the set's description, when the set
    was made from other recipes than `scenarios` (ADR 22). A Bench command opens the set once, at its start."""
    description_file = local_copies / fingerprint / DESCRIPTION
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
    return TestClipSet(tuple(scenarios), fingerprint, kept_bytes, shelf, local_copies)


class TestClipSet:
    """An opened Test clip set, as `open_test_clip_set` opens it: the set kept under `fingerprint`, made from the
    recipes `scenarios`, which gives its Test clips from this machine's own copy, fetching their files into it from the
    Home shelf first, each file once (ADR 67)."""

    def __init__(
        self, scenarios: tuple[Recipe, ...], fingerprint: str, description: bytes, shelf: HomeShelf, local_copies: Path
    ) -> None:
        self._scenarios = scenarios
        self.fingerprint = fingerprint
        self._description = description
        self._test_clips: list[dict[str, Any]] = json.loads(description)["test_clips"]
        self._shelf = shelf
        self._copy = local_copies / fingerprint

    def test_clips(self) -> tuple[TestClip, ...]:
        """Every Test clip of the set, in its order, this machine's copy made whole first when it isn't."""
        if not self._whole():
            _fetch(self._test_clips, self.fingerprint, self._shelf, self._copy)
            # The description goes last, so a copy holding it is whole (ADR 67).
            (self._copy / DESCRIPTION).write_bytes(self._description)
        return tuple(self._test_clip(clip) for clip in self._test_clips)

    def test_clips_named(self, names: Collection[str]) -> tuple[TestClip, ...]:
        """The Test clips of the set named in `names`, in its order; when this machine has no whole copy, only their
        files are fetched first, as a rented GPU fetches its share (spec #58, story 58)."""
        clips = [clip for clip in self._test_clips if clip["name"] in names]
        if not self._whole():
            _fetch(clips, self.fingerprint, self._shelf, self._copy)
        return tuple(self._test_clip(clip) for clip in clips)

    def _whole(self) -> bool:
        """Whether this machine's copy of the set is whole, as it is once it holds the description."""
        return (self._copy / DESCRIPTION).exists()

    def _test_clip(self, clip: dict[str, Any]) -> TestClip:
        """The Test clip the set's description gives as `clip`, its Phones' files in this machine's copy."""
        (recipe,) = (recipe for recipe in self._scenarios if recipe.scenario == clip["scenario"])
        return TestClip(
            clip["name"],
            clip["scenario"],
            {
                phone["name"]: SimulatedPhone(
                    _Recording(self._copy / phone["file"]),
                    PHONE_RATE,
                    taps_at_own_clock=phone["taps_at_s"],
                    clock_offset=phone["offset_s"],
                    drift_ppm=phone["drift_ppm"],
                    missing=tuple(map(tuple, phone["missing"])),
                    round_trips=recipe.timing_check_round_trip_seconds,
                    seed=zlib.crc32(f"{clip['name']} {phone['name']}".encode()),
                )
                for phone in clip["phones"]
            },
            tuple(
                AnswerLine(
                    line["speaker"], line["start_s"], line["end_s"], tuple(Word(**word) for word in line["words"])
                )
                for line in clip["answer_key"]
            ),
            _audio_fingerprint(clip),
        )


def _fetch(clips: list[dict[str, Any]], fingerprint: str, shelf: HomeShelf, copy: Path) -> None:
    """Fetches each Phone's file of `clips`, of the set kept under `fingerprint`, into this machine's `copy` that it
    doesn't hold yet, each counting only once it is whole, so runs fetching at once, or a crash, leave no half
    file in it. Several files are fetched at once, since one at a time left a rented GPU idle for most of its first 20
    minutes (spec #58, #81)."""

    def fetch(phone: dict[str, Any]) -> None:
        file = copy / phone["file"]
        if file.exists():
            # Already fetched, as when a GPU hears both main's and a branch's clips (spec #58, story 60).
            return
        content = shelf.get(f"{SETS}{fingerprint}/{phone['file']}")
        assert hashlib.sha256(content).hexdigest() == phone["sha256"], f"{phone['file']} came back changed"
        file.parent.mkdir(parents=True, exist_ok=True)
        fetching = file.with_name(f"{file.name}.fetching-{os.getpid()}")
        fetching.write_bytes(content)
        fetching.rename(file)

    with ThreadPoolExecutor(FETCHES_AT_ONCE) as fetching_at_once:
        list(fetching_at_once.map(fetch, [phone for clip in clips for phone in clip["phones"]]))


def _audio_fingerprint(clip: dict[str, Any]) -> str:
    """A fingerprint of every Phone's audio file, rate and Missing audio in `clip`'s description."""
    sent = [[phone["sha256"], phone["rate"], phone["missing"]] for phone in clip["phones"]]
    return hashlib.sha256(json.dumps(sent).encode()).hexdigest()


def _recorded(phone: SimulatedPhone) -> _Recording:
    """What `phone`, a Phone of a Test clip, recorded, which is what its mic hears."""
    assert isinstance(phone.hears, _Recording), "a Test clip's Phone hears only what it recorded"
    return phone.hears


def _samples_sent(phone: SimulatedPhone, recorded: int, moments: np.ndarray) -> np.ndarray:
    """The samples of `phone`'s audio, of the `recorded` it records, heard at each of `moments`, in clip time, that it
    sent."""
    samples = phone.heard_at(moments)
    heard = samples[samples < recorded]
    sent: np.ndarray = heard[phone.sends(heard)]
    return sent


def _apart_from(start_s: float, end_s: float, others: Sequence[Span]) -> np.ndarray:
    """Every moment from `start_s` to `end_s`, one a sample apart at PHONE_RATE, that lies in none of `others`."""
    moments = np.arange(start_s, end_s, 1 / PHONE_RATE)
    for other_start, other_end in others:
        moments = moments[(moments < other_start) | (moments >= other_end)]
    return moments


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
