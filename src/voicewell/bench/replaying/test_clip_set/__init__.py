"""The Test clip set (ADRs 140, 120): composed only when someone deliberately remakes it, by code outside Replaying, kept
on the Home shelf under its fingerprint, and played by every machine from its own identical copy."""

import copy
import dataclasses
import hashlib
import io
import json
import os
import shutil
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.run_record import Stopped
from voicewell.hearing import Listener
from voicewell.played_table import PlayedTable, SimulatedPhone, play_table
from voicewell.transcript import TODAYS_DIALS, Dials
from voicewell.bench.replaying.test_clip_set.definitions import (
    PHONE_RATE,
    AnswerLine,
    ComposedClip,
    ComposedPhone,
    Recipe,
    Span,
    Word,
)

__all__ = [
    "PHONE_RATE",
    "AnswerLine",
    "BestHearing",
    "ComposedClip",
    "ComposedPhone",
    "Recipe",
    "Span",
    "TestClip",
    "TestClipSet",
    "Word",
    "keep_test_clip_set",
    "open_test_clip_set",
]

# Where sets sit in the Bench's folder on the Home shelf, each in a folder named by its fingerprint.
SETS = "test-clip-sets/"
DESCRIPTION = "set.json"
FORMAT = "test clip set 3"
# How many of a set's files a machine fetches from the Home shelf at once: an unmeasured starting value (ADR 101).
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
class _ClipPhone:
    """One Phone of a Test clip: the Simulated Phone that plays it, and what it recorded, which its mic hears."""

    simulated: SimulatedPhone
    recording: _Recording

    def samples_sent_at(self, moments: np.ndarray) -> np.ndarray:
        """The samples it recorded that it heard at each of `moments`, in clip time, and sent."""
        sent = self.simulated.samples_sent_at(moments)
        return sent[sent < len(self.recording.samples())]


class BestHearing:
    """Which of a Test clip's Phones heard each person best, in hindsight (ADR 120), as `TestClip.best_hearing` judges
    it."""

    def __init__(self, phones: Mapping[str, _ClipPhone], rises: Mapping[str, Mapping[str, float]]) -> None:
        self._phones = phones
        self._rises = rises

    def phone(self, person: str, t: float) -> str | None:
        """The name of the Phone sending at `t`, in clip time, where `person` of the Answer key rose furthest above
        that Phone's own noise; None when no Phone sending then heard them talk alone and heard the table quiet."""
        sending_then = {
            phone: rise
            for phone, rise in self._rises[person].items()
            if len(self._phones[phone].samples_sent_at(np.array([t])))
        }
        return max(sending_then, key=lambda phone: sending_then[phone], default=None)


@dataclass(frozen=True)
class TestClip:
    """One Test clip of one Scenario, with its Answer key in seconds of the first Phone's audio (ADR 140).

    Each of its Phones, by name, in order, is played by the Simulated Phone it was composed as, kept unchanged: it
    hears what it recorded when the clip was made, with the clock, tap, round trips and seed it was made up with, so
    it is alike in every run of the clip (ADR 120)."""

    name: str
    scenario: str
    phones: Mapping[str, _ClipPhone]
    answer_key: tuple[AnswerLine, ...]
    # A fingerprint of everything its Phones send but when: the same exactly when the audio is.
    audio: str
    # The dials its session's Transcript is made by, as its set plays them.
    dials: Dials

    async def play(self, listener: Listener) -> PlayedTable:
        """The clip played through a session that hears through `listener`, its Transcript made by its `dials`, as
        `play_table` plays its Phones, from the clip's start to its end; the session's clock runs on the clip's own
        time, as the first Phone hears it."""
        phones = {name: phone.simulated for name, phone in self.phones.items()}
        return await play_table(listener, phones, self.seconds(), dials=self.dials)

    def seconds(self) -> float:
        """How long the clip lasts, in seconds, as long as its first Phone records, which records all of it."""
        return self.phone_seconds()[0]

    def phone_seconds(self) -> tuple[float, ...]:
        """How long each of its Phones records, in seconds, in order."""
        return tuple(phone.recording.seconds() for phone in self.phones.values())

    def best_hearing(self) -> BestHearing:
        """Which of its Phones heard each person best, in hindsight, at each moment: of the Phones sending then, the one
        where they rose furthest above that Phone's own noise. How far a person rises on a Phone is its audio's mean
        power over all the time they talked alone while it sent, against its mean power over all the time it sent
        while nobody at the table talked, by the Answer key; so neither a Phone's own hiss nor its mic's sensitivity
        makes it seem to hear anyone better (ADR 120). A Phone that never heard the table quiet is never the one.

        Judged from the Phones' own audio and the Answer key alone, not by any rule the Transcript chooses by, so a
        wrong choice by that rule shows. Every person sits still all through a clip, so their best Phone changes only
        as Phones tap in or miss audio."""
        spans = [(line.start_s, line.end_s) for line in self.answer_key]
        # The first Phone is on the clip's own clock and sends all of it (ADR 140).
        nobody_talks = _apart_from(0.0, self.seconds(), spans)
        alone = {line.speaker: np.zeros(0) for line in self.answer_key}
        for line in self.answer_key:
            others = [(other.start_s, other.end_s) for other in self.answer_key if other.speaker != line.speaker]
            alone[line.speaker] = np.concatenate([alone[line.speaker], _apart_from(line.start_s, line.end_s, others)])
        rises: dict[str, dict[str, float]] = {person: {} for person in alone}
        for name, phone in self.phones.items():
            power = phone.recording.samples().astype(np.float64) ** 2
            quiet = phone.samples_sent_at(nobody_talks)
            # A Phone that tapped in late enough to never hear the table quiet can't be judged.
            if not len(quiet):
                continue
            noise = float(power[quiet].mean())
            for person, moments in alone.items():
                heard = phone.samples_sent_at(moments)
                if len(heard):
                    rises[person][name] = float(power[heard].mean()) / noise
        return BestHearing(self.phones, rises)


@dataclass(frozen=True)
class _KeptPhone:
    """One Phone of a Test clip as the set's description keeps it: its name, its audio's file in the set and that
    file's SHA-256, and the Simulated Phone it is played as, as composing made it up: its tap on its own clock, its
    clock's offset and drift, its Missing audio, its timing checks' round trips and its seed (ADR 120)."""

    name: str
    file: str
    sha256: str
    taps_at_own_clock: float
    clock_offset: float
    drift_ppm: float
    missing: tuple[Span, ...]
    round_trips: Span
    seed: int

    def plays_as(self, recording: "_Recording") -> SimulatedPhone:
        """The Simulated Phone it is played as, hearing `recording`, exactly as kept."""
        return SimulatedPhone(
            recording,
            PHONE_RATE,
            taps_at_own_clock=self.taps_at_own_clock,
            clock_offset=self.clock_offset,
            drift_ppm=self.drift_ppm,
            missing=self.missing,
            round_trips=self.round_trips,
            seed=self.seed,
        )


@dataclass(frozen=True)
class _KeptClip:
    """One Test clip as the set's description keeps it: its name, its Scenario, the recipe it was made from, as JSON,
    its seed, its Phones, its Answer key and where everything was in its room."""

    name: str
    scenario: str
    recipe: Any
    seed: int
    phones: tuple[_KeptPhone, ...]
    answer_key: tuple[AnswerLine, ...]
    layout: dict[str, Any]

    def audio(self) -> str:
        """A fingerprint of every Phone's audio file and Missing audio."""
        sent = [[phone.sha256, phone.missing] for phone in self.phones]
        return hashlib.sha256(json.dumps(sent).encode()).hexdigest()


def _written(clips: Sequence[_KeptClip]) -> bytes:
    """The set's description of `clips`, as kept on the Home shelf, whose SHA-256 is the set's fingerprint."""
    test_clips = [dataclasses.asdict(clip) for clip in clips]
    return json.dumps({"format": FORMAT, "test_clips": test_clips}, indent=1, sort_keys=True).encode()


def _read(description: bytes) -> tuple[_KeptClip, ...]:
    """The Test clips of the set's `description`, as `_written` writes it."""
    return tuple(
        _KeptClip(
            clip["name"],
            clip["scenario"],
            clip["recipe"],
            clip["seed"],
            tuple(
                _KeptPhone(
                    **{
                        **phone,
                        "missing": tuple((start, end) for start, end in phone["missing"]),
                        "round_trips": tuple(phone["round_trips"]),
                    }
                )
                for phone in clip["phones"]
            ),
            tuple(
                AnswerLine(
                    line["speaker"], line["start_s"], line["end_s"], tuple(Word(**word) for word in line["words"])
                )
                for line in clip["answer_key"]
            ),
            clip["layout"],
        )
        for clip in json.loads(description)["test_clips"]
    )


def keep_test_clip_set(
    scenarios: Sequence[Recipe], compose: Callable[[Recipe, int], ComposedClip], shelf: HomeShelf, local_copies: Path
) -> str:
    """Keeps the set of every Test clip of `scenarios`, each as `compose` composes it from its recipe and seed, on
    `shelf` and a copy in `local_copies`, and returns its fingerprint, which the code then records. The same clips
    composed make the same set (ADR 140). A set already kept under that fingerprint is replaced by its identical
    self."""
    making = local_copies / f"making-{os.getpid()}"
    shutil.rmtree(making, ignore_errors=True)
    clips = []
    for recipe in scenarios:
        for name, seed in _clips_of(recipe):
            clip = compose(recipe, seed)
            phones = []
            for number, phone in enumerate(clip.phones, start=1):
                file = f"{name}/phone-{number}.flac"
                flac = io.BytesIO()
                soundfile.write(flac, phone.audio, PHONE_RATE, format="FLAC", subtype="PCM_16")
                (making / name).mkdir(parents=True, exist_ok=True)
                (making / file).write_bytes(flac.getvalue())
                simulated = phone.plays_as
                phones.append(
                    _KeptPhone(
                        f"phone-{number}",
                        file,
                        hashlib.sha256(flac.getvalue()).hexdigest(),
                        simulated.taps_at_own_clock,
                        simulated.clock_offset,
                        simulated.drift_ppm,
                        simulated.missing,
                        simulated.round_trips,
                        simulated.seed,
                    )
                )
            clips.append(
                _KeptClip(
                    name,
                    recipe.scenario,
                    _as_json(recipe),
                    seed,
                    tuple(phones),
                    tuple(clip.answer_key),
                    clip.layout,
                )
            )
    description = _written(clips)
    fingerprint = hashlib.sha256(description).hexdigest()
    for kept in clips:
        for kept_phone in kept.phones:
            shelf.put(f"{SETS}{fingerprint}/{kept_phone.file}", (making / kept_phone.file).read_bytes())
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
    was made from other recipes than `scenarios` (ADR 140). A Bench command opens the set once, at its start."""
    description_file = local_copies / fingerprint / DESCRIPTION
    kept_bytes = (
        description_file.read_bytes() if description_file.exists() else shelf.get(f"{SETS}{fingerprint}/{DESCRIPTION}")
    )
    wanted = {
        (name, recipe.scenario, json.dumps(_as_json(recipe), sort_keys=True), seed)
        for recipe in scenarios
        for name, seed in _clips_of(recipe)
    }
    kept = {
        (clip.name, clip.scenario, json.dumps(clip.recipe, sort_keys=True), clip.seed) for clip in _read(kept_bytes)
    }
    if differing := sorted({clip[1] for clip in wanted ^ kept}):
        return Stopped(
            f"The Test clip set {fingerprint[:8]} was made from other recipes than the code's for "
            f"{', '.join(differing)}, so nothing was played. Either remake the set with scripts/bench remake "
            "and record its fingerprint as TEST_CLIP_SET, or put the recipes back."
        )
    return TestClipSet(tuple(scenarios), fingerprint, kept_bytes, shelf, local_copies)


class TestClipSet:
    """An opened Test clip set, as `open_test_clip_set` opens it: the set kept under `fingerprint`, made from the
    recipes `scenarios`, which gives its Test clips from this machine's own copy, fetching their files into it from the
    Home shelf first, each file once (ADR 120). It offers them by Scenario, each Scenario's in the set's order, each
    played with its Transcript made by the set's `dials`: today's, TODAYS_DIALS, unless it is `played_at` others, as
    only tuning plays it."""

    def __init__(
        self, scenarios: tuple[Recipe, ...], fingerprint: str, description: bytes, shelf: HomeShelf, local_copies: Path
    ) -> None:
        self.fingerprint = fingerprint
        self._description = description
        kept = {clip.name: clip for clip in _read(description)}
        # The set was checked against the recipes when opened, so it holds each recipe's clips, by their names.
        self._scenarios = tuple((recipe, tuple(kept[name] for name, _ in _clips_of(recipe))) for recipe in scenarios)
        self._shelf = shelf
        self._copy = local_copies / fingerprint
        self.dials = TODAYS_DIALS

    def played_at(self, dials: Dials) -> "TestClipSet":
        """The same set, its Test clips played with their Transcript made by `dials`; no Recorded hearing depends on
        them (ADR 141)."""
        played = copy.copy(self)
        played.dials = dials
        return played

    def by_scenario(self) -> dict[str, tuple[TestClip, ...]]:
        """Every Test clip of the set, by its Scenario's name, in order, this machine's copy made whole first when it
        isn't."""
        if not self._whole():
            _fetch([clip for _, clips in self._scenarios for clip in clips], self.fingerprint, self._shelf, self._copy)
            # The description goes last, so a copy holding it is whole (ADR 120).
            (self._copy / DESCRIPTION).write_bytes(self._description)
        return {recipe.scenario: tuple(self._test_clip(clip) for clip in clips) for recipe, clips in self._scenarios}

    def people(self) -> frozenset[str]:
        """Everyone seated at the table of any of the set's Test clips, whether or not they talk in it, as composing
        names them and lays them out; nothing is fetched."""
        return frozenset(
            seated["person"] for _, clips in self._scenarios for clip in clips for seated in clip.layout["people"]
        )

    def test_clips(self) -> tuple[TestClip, ...]:
        """Every Test clip of the set, in its order, as `by_scenario` gives them."""
        return tuple(clip for clips in self.by_scenario().values() for clip in clips)

    def firsts(self) -> dict[str, tuple[TestClip, ...]]:
        """The first Test clip of each Scenario, alone, by its Scenario's name, in order, as `by_scenario` gives every
        clip; when this machine has no whole copy, only their files are fetched first."""
        if not self._whole():
            _fetch([clips[0] for _, clips in self._scenarios], self.fingerprint, self._shelf, self._copy)
        return {recipe.scenario: (self._test_clip(clips[0]),) for recipe, clips in self._scenarios}

    def test_clips_named(self, names: Collection[str]) -> tuple[TestClip, ...]:
        """The Test clips of the set named in `names`, in its order; when this machine has no whole copy, only their
        files are fetched first, as a rented GPU fetches its share (spec #58, story 58)."""
        named = [clip for _, clips in self._scenarios for clip in clips if clip.name in names]
        if not self._whole():
            _fetch(named, self.fingerprint, self._shelf, self._copy)
        return tuple(self._test_clip(clip) for clip in named)

    def _whole(self) -> bool:
        """Whether this machine's copy of the set is whole, as it is once it holds the description."""
        return (self._copy / DESCRIPTION).exists()

    def _test_clip(self, clip: _KeptClip) -> TestClip:
        """The Test clip the set's description gives as `clip`, its Phones' files in this machine's copy."""
        phones = {}
        for phone in clip.phones:
            recording = _Recording(self._copy / phone.file)
            phones[phone.name] = _ClipPhone(phone.plays_as(recording), recording)
        return TestClip(clip.name, clip.scenario, phones, clip.answer_key, clip.audio(), self.dials)


def _fetch(clips: Sequence[_KeptClip], fingerprint: str, shelf: HomeShelf, copy: Path) -> None:
    """Fetches each Phone's file of `clips`, of the set kept under `fingerprint`, into this machine's `copy` that it
    doesn't hold yet, each counting only once it is whole, so runs fetching at once, or a crash, leave no half
    file in it. Several files are fetched at once, since one at a time left a rented GPU idle for most of its first 20
    minutes (spec #58, #81)."""

    def fetch(phone: _KeptPhone) -> None:
        file = copy / phone.file
        if file.exists():
            # Already fetched, as when a GPU hears both main's and a branch's clips (spec #58, story 60).
            return
        content = shelf.get(f"{SETS}{fingerprint}/{phone.file}")
        assert hashlib.sha256(content).hexdigest() == phone.sha256, f"{phone.file} came back changed"
        file.parent.mkdir(parents=True, exist_ok=True)
        fetching = file.with_name(f"{file.name}.fetching-{os.getpid()}")
        fetching.write_bytes(content)
        fetching.rename(file)

    with ThreadPoolExecutor(FETCHES_AT_ONCE) as fetching_at_once:
        list(fetching_at_once.map(fetch, [phone for clip in clips for phone in clip.phones]))


def _apart_from(start_s: float, end_s: float, others: Sequence[Span]) -> np.ndarray:
    """Every moment from `start_s` to `end_s`, one a sample apart at PHONE_RATE, that lies in none of `others`."""
    moments = np.arange(start_s, end_s, 1 / PHONE_RATE)
    for other_start, other_end in others:
        moments = moments[(moments < other_start) | (moments >= other_end)]
    return moments


def _clips_of(recipe: Recipe) -> list[tuple[str, int]]:
    """Each Test clip's name and seed, which with its recipe define it alone (ADR 140)."""
    slug = recipe.scenario.lower().replace(" ", "-")
    return [
        (f"{slug}-{number}", int(np.random.SeedSequence([recipe.seed, number]).generate_state(1)[0]))
        for number in range(1, recipe.clips + 1)
    ]


def _as_json(value: Recipe) -> Any:
    """`value` as JSON reads it back, tuples as lists."""
    return json.loads(json.dumps(dataclasses.asdict(value)))
