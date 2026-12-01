"""The Test clip set (ADRs 22, 67): composed only when someone deliberately remakes it, kept on the Home shelf under its
fingerprint, and played by every machine from its own identical copy."""

import dataclasses
import hashlib
import io
import json
import math
import os
import shutil
from collections.abc import Callable, Collection, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.test_clip_set.composing import compose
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
    "open_test_clips",
    "remake_test_clip_set",
]

# Where sets sit in the Bench's folder on the Home shelf, each in a folder named by its fingerprint.
SETS = "test-clip-sets/"
DESCRIPTION = "set.json"
FORMAT = "test clip set 2"
# How many of a set's files a machine fetches from the Home shelf at once: an unmeasured starting value (ADR 61).
FETCHES_AT_ONCE = 16


@dataclass(frozen=True)
class SimulatedPhone:
    """One simulated Phone of a Test clip, which sends its audio from the moment it taps to record (ADR 65)."""

    name: str
    # Its own made-up clock's offset, in seconds, and drift, in parts per million, against the clip's (ADR 22).
    offset_s: float
    drift_ppm: float
    # When it tapped to record, in seconds of clip time, and as its own clock read it.
    joins_at_s: float
    taps_at_s: float
    # The stretches of its audio it never sends, as Missing audio, in seconds from its tap.
    missing: tuple[tuple[float, float], ...]
    _audio: Path

    def audio(self) -> np.ndarray:
        """Everything it sends, at PHONE_RATE on its own clock, as 16-bit samples, the Missing audio as silence."""
        samples, _ = soundfile.read(self._audio, dtype="int16")
        return np.asarray(samples)

    def seconds(self) -> float:
        """How long its audio lasts, in seconds, without reading it."""
        return float(soundfile.info(self._audio).duration)

    def clock[T: (float, np.ndarray)](self, t: T) -> T:
        """What its own clock reads at clip time `t`, in seconds, or at each of several."""
        return self.offset_s + t * (1 + self.drift_ppm / 1e6)

    def samples_heard_by(self, t: float) -> int:
        """How many samples of its audio it has heard by clip time `t`, counting from its tap; more than it sent
        once the clip is over."""
        return max(0, math.floor((self.clock(t) - self.taps_at_s) * PHONE_RATE))


@dataclass(frozen=True)
class TestClip:
    """One Test clip of one Scenario, with its Answer key in seconds of the first Phone's audio (ADR 22)."""

    name: str
    scenario: str
    phones: tuple[SimulatedPhone, ...]
    answer_key: tuple[AnswerLine, ...]
    # A fingerprint of everything its Phones send but when: the same exactly when the audio is.
    audio: str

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
        nobody_talks = _apart_from(0.0, self.phones[0].seconds(), spans)
        alone = {line.speaker: np.zeros(0) for line in self.answer_key}
        for line in self.answer_key:
            others = [(other.start_s, other.end_s) for other in self.answer_key if other.speaker != line.speaker]
            alone[line.speaker] = np.concatenate([alone[line.speaker], _apart_from(line.start_s, line.end_s, others)])
        rises: dict[str, dict[int, float]] = {person: {} for person in alone}
        # Each Phone, by its number, and which of its samples it sent, Missing audio not.
        sent: dict[int, tuple[SimulatedPhone, np.ndarray]] = {}
        for phone in self.phones:
            number = tapped.index(phone.name) + 1
            power = phone.audio().astype(np.float64) ** 2
            sending = np.ones(len(power), dtype=bool)
            for start, end in phone.missing:
                sending[round(start * PHONE_RATE) : round(end * PHONE_RATE)] = False
            sent[number] = (phone, sending)
            quiet = _samples_sent(phone, sending, nobody_talks)
            # A Phone that tapped in late enough to never hear the table quiet can't be judged.
            if not len(quiet):
                continue
            noise = float(power[quiet].mean())
            for person, moments in alone.items():
                heard = _samples_sent(phone, sending, moments)
                if len(heard):
                    rises[person][number] = float(power[heard].mean()) / noise

        def best(person: str, t: float) -> int | None:
            sending_then = {
                number: rise
                for number, rise in rises[person].items()
                if len(_samples_sent(*sent[number], np.array([t])))
            }
            return max(sending_then, key=lambda number: sending_then[number], default=None)

        return best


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
    return _open(scenarios, fingerprint, shelf, local_copies, None)


def open_test_clips(
    scenarios: Sequence[Recipe], fingerprint: str, test_clips: Collection[str], shelf: HomeShelf, local_copies: Path
) -> Ready | Stopped:
    """As `open_test_clip_set`, but just the Test clips named in `test_clips`, fetching only theirs when this machine
    has no whole copy, as a rented GPU does with its share (spec #58, story 58)."""
    return _open(scenarios, fingerprint, shelf, local_copies, test_clips)


def _open(
    scenarios: Sequence[Recipe],
    fingerprint: str,
    shelf: HomeShelf,
    local_copies: Path,
    only: Collection[str] | None,
) -> Ready | Stopped:
    """`open_test_clip_set`'s work, for every Test clip when `only` is None, else for those it names."""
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
    clips = [clip for clip in description["test_clips"] if only is None or clip["name"] in only]
    if not description_file.exists():
        _fetch(clips, fingerprint, shelf, local_copies)
        if only is None:
            # The description goes last, so a copy holding it is whole (ADR 67).
            description_file.write_bytes(kept_bytes)
    return Ready(
        tuple(
            TestClip(
                clip["name"],
                clip["scenario"],
                tuple(
                    SimulatedPhone(
                        phone["name"],
                        phone["offset_s"],
                        phone["drift_ppm"],
                        phone["joins_at_s"],
                        phone["taps_at_s"],
                        tuple(map(tuple, phone["missing"])),
                        copy / phone["file"],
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
                _audio_fingerprint(clip),
            )
            for clip in clips
        )
    )


def _fetch(clips: list[dict[str, Any]], fingerprint: str, shelf: HomeShelf, local_copies: Path) -> None:
    """Fetches each Phone's file of `clips` into this machine's copy that it doesn't hold yet, each counting only once
    it is whole, so runs fetching at once, or a crash, leave no half file in it. Several files are fetched at once,
    since one at a time left a rented GPU idle for most of its first 20 minutes (spec #58, #81)."""

    def fetch(phone: dict[str, Any]) -> None:
        file = local_copies / fingerprint / phone["file"]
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


def _samples_sent(phone: SimulatedPhone, sending: np.ndarray, moments: np.ndarray) -> np.ndarray:
    """The samples of `phone`'s audio heard at each of `moments`, in clip time, that it sent, as `sending` marks them."""
    samples = np.floor((phone.clock(moments) - phone.taps_at_s) * PHONE_RATE).astype(int)
    heard: np.ndarray = samples[(samples >= 0) & (samples < len(sending))]
    sent: np.ndarray = heard[sending[heard]]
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
