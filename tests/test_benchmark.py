"""The Benchmark, from the outside: a run, as scripts/bench diarization or translation <from>→<to> plays it, on a tiny Test
set each test makes for itself, with the Home shelf, the clock and the translator faked, and each Clip's Stored model
outputs heard by the Listener's fake from a script the test writes. The Benchmark's figures themselves are judged,
never tested."""

import asyncio
import contextlib
import hashlib
import io
import json
import re
import runpy
import shutil
import sqlite3
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile
from starlette.testclient import TestClient

# The Benchmark's interface offers its commands with their outside systems handed in (see `voicewell.benchmark`), so
# these tests enter where scripts/bench does.
from voicewell.benchmark import (
    BenchmarkMaterial,
    Command,
    Conditions,
    FitScorers,
    MakingStoredModelOutputs,
    Play,
    PlayedOn,
    TranslationBenchmark,
    TranslationDirection,
    Mac,
    StoredModelOutputsOnShelf,
    Stopped,
    play,
    command_asked,
    fit_scorers,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_clips,
    viewer_page,
)
from voicewell.benchmark.translation.quality_estimator.fake import FakeQualityEstimator
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.stepped import SteppedClock
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.renting import Card, Renting
from voicewell.renting.runpod.fake import FakeRunPod

# The models' builds the Listener's fake is at, and a Card its Stored model outputs were made on.
BUILDS = ("speech model 1", "diarizer 1")
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24, "NVIDIA")


# A room as a Test set keeps it: eight people, each speaking English.
A_ROOM = {
    "people": [{"speaker": f"listener-{number}", "language": "eng_Latn"} for number in range(8)],
    "reverberation_seconds": 0.4,
    "room_metres": [6.0, 5.0, 2.8],
    "other_tables": [],
}


def a_clip_set(shelf: FakeHomeShelf, clips: Sequence[str]) -> str:
    """The fingerprint of a Test set kept on `shelf` as the Benchmark's is, of `clips` by name, each made in the
    Condition its name starts with: a one-Phone Clip in a room where nobody talks, its Phone hearing 5 s
    of steady noise, said in English."""
    kept: list[tuple[str, dict[str, Any], bytes]] = []
    for name in clips:
        noise = np.random.default_rng(len(kept)).normal(0, 0.2, 5 * 48_000).clip(-1, 1)
        flac = io.BytesIO()
        soundfile.write(flac, (noise * 32767).astype(np.int16), 48_000, format="FLAC", subtype="PCM_16")
        phone = {
            "name": "phone-1",
            "file": f"{name}/phone-1.flac",
            "sha256": hashlib.sha256(flac.getvalue()).hexdigest(),
            "taps_at_own_clock": 0.0,
            "clock_offset": 0.0,
            "drift_ppm": 0.0,
            "missing": [],
            "round_trips": [0.0, 0.0],
            "seed": len(kept),
        }
        kept.append((name, phone, flac.getvalue()))
    description = json.dumps(
        {
            "format": "Test set 5",
            "spoken_languages": ["eng_Latn"],
            "clips": [
                {
                    "name": name,
                    "condition": name.rsplit("-", 1)[0],
                    "phones": [phone],
                    "reference": [],
                    "layout": A_ROOM,
                }
                for name, phone, _ in kept
            ],
        }
    ).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    for name, _, flac_bytes in kept:
        shelf.put(f"test-sets/{fingerprint}/{name}/phone-1.flac", flac_bytes)
    shelf.put(f"test-sets/{fingerprint}/set.json", description)
    return fingerprint


def a_material(tmp_path: Path) -> BenchmarkMaterial:
    """The Benchmark's material in the test's folder, made by hand: each Source language's Test set where a test made
    it."""
    return BenchmarkMaterial(tmp_path / "material")


def language_material(tmp_path: Path, code: str, kind: str, kept: dict[str, Any]) -> None:
    """Keeps `kept` as the Source language `code`'s material of `kind`, such as "clips", in the test's folder."""
    file = tmp_path / "material" / code / f"{kind}.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(kept))


def git(checkout: Path, *arguments: str) -> str:
    """What git prints, run in `checkout` with `arguments`, as a person committing there would run it."""
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(
        ["git", *identity, *arguments], cwd=checkout, capture_output=True, text=True, check=True
    ).stdout.strip()


# Voicewell's code in a checkout: its translation part, Bubbles, and its Transcript, outside the translation part.
BUBBLES = "src/voicewell/bubbles/__init__.py"
TRANSCRIPT = "src/voicewell/transcript/__init__.py"


def committed(checkout: Path, code: str, changed: str | None = None) -> str:
    """Commits code.py saying `code`, and Voicewell's code saying `code` in the file `changed`, if any, in `checkout`,
    and returns the commit."""
    (checkout / "code.py").write_text(f"{code}\n")
    if changed is not None:
        (checkout / changed).write_text(f"# {code}\n")
    git(checkout, "add", "--all")
    git(checkout, "commit", "--quiet", "--message", code)
    return git(checkout, "rev-parse", "HEAD")


def the_working_copy(tmp_path: Path) -> Path:
    """The working copy in the test's folder, made the first time it is asked for, on main: Voicewell's code, unchanged,
    in its one first commit."""
    folder = tmp_path / "working copy"
    if not folder.exists():
        folder.mkdir()
        git(folder, "init", "--quiet", "--initial-branch", "main")
        for file in (BUBBLES, TRANSCRIPT):
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / file).write_text("# unchanged\n")
        committed(folder, "first")
    return folder


@dataclass
class SlowHaiku:
    """`haiku` holding back every answer, as Haiku's real wait does, until `together` asks are out at once, or for
    `seconds` of real time if never; noting the most asks out at once."""

    haiku: FakeTranslator
    together: int
    seconds: float = 2.0
    out: int = 0
    most_out: int = 0
    all_out: asyncio.Event = field(default_factory=asyncio.Event)

    async def translate(self, request: Any) -> Any:
        return await self._answered(self.haiku.translate(request))

    async def guess(self, request: Any) -> Any:
        return await self._answered(self.haiku.guess(request))

    async def translate_guess(self, request: Any) -> Any:
        return await self._answered(self.haiku.translate_guess(request))

    async def _answered(self, answer: Any) -> Any:
        self.out += 1
        self.most_out = max(self.most_out, self.out)
        if self.out >= self.together:
            self.all_out.set()
        try:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.all_out.wait(), self.seconds)
            return await answer
        finally:
            self.out -= 1


@dataclass
class FailingHaiku:
    """Haiku failing every Translation request and guess with `failure`."""

    failure: Exception

    async def translate(self, _request: Any) -> Any:
        raise self.failure

    async def guess(self, _request: Any) -> Any:
        raise self.failure

    async def translate_guess(self, _request: Any) -> Any:
        raise self.failure


@dataclass
class TheMac:
    """The Mac each run of a test plays on, as scripts/bench would, its Benchmark folder `benchmark_folder` and its Home
    shelf `shelf` holding English's Test set, `fingerprint`; with what the next run's Haiku and MetricX do."""

    shelf: FakeHomeShelf
    fingerprint: str
    benchmark_folder: Path
    # How long Haiku takes to answer, in seconds on the Mac's clock; whether it translates into Hangul, so its Korean no
    # longer matches the English; and the Quality estimator standing in for MetricX.
    haiku_seconds: float = 0.0
    in_hangul: bool = False
    quality_estimator: FakeQualityEstimator = field(default_factory=FakeQualityEstimator)
    # The Mac's one clock, which every run reads.
    clock: SteppedClock = field(default_factory=SteppedClock)
    # Each run's translator, standing in for Haiku, guessing each "…" and translating, in the order played.
    translators: list[FakeTranslator] = field(default_factory=list)
    # How many asks each run's Haiku holds its answers back for, as Haiku's own wait is real; and those Haikus.
    haiku_held_for: int = 0
    slow_haikus: list[SlowHaiku] = field(default_factory=list)
    # What every Translation request and guess of each run's Haiku fails with, if anything.
    haiku_fails_with: Exception | None = None

    def __post_init__(self) -> None:
        # English's Clips are the set the test made.
        language_material(self.benchmark_folder.parent, "eng_Latn", "clips", {"test": self.fingerprint})

    @property
    def material(self) -> BenchmarkMaterial:
        """The Benchmark's material every run reads: the test's own."""
        return a_material(self.benchmark_folder.parent)

    def asked(self, asked: Sequence[str]) -> Command:
        """What scripts/bench `asked` names, Haiku as this Mac's knobs now say."""
        return command_asked(asked, self.material, self.translation)

    def translation(self, direction: TranslationDirection) -> TranslationBenchmark:
        haiku = FakeTranslator(self.clock, self.haiku_seconds, in_hangul=self.in_hangul)
        self.translators.append(haiku)
        translator: Any = haiku
        if self.haiku_fails_with is not None:
            translator = FailingHaiku(self.haiku_fails_with)
        elif self.haiku_held_for:
            translator = SlowHaiku(haiku, self.haiku_held_for)
            self.slow_haikus.append(translator)
        return TranslationBenchmark(direction, translator, haiku.sent, self.quality_estimator)


def results_of(run: Path) -> dict[str, Any]:
    results: dict[str, Any] = json.loads((run / "results.json").read_text())
    return results


def comparison_of(run: Path) -> dict[str, Any]:
    comparison: dict[str, Any] = json.loads((run / "comparison.json").read_text())
    return comparison


def said_of(run: Path) -> str:
    return (run / "comparison.md").read_text()


def gpus_making_stored_outputs(
    tmp_path: Path,
    shelf: FakeHomeShelf,
    test_set: str,
    each_clip: timedelta = timedelta(0),
) -> tuple[FakeRunPod, MakingStoredModelOutputs]:
    """RunPod's fake, with A5000s free, each GPU booting to hear its order with the Listener's fake, which hears
    nothing, each clip taking `each_clip`; and the make-stored-model-outputs command's way to rent them, sending a tiny checkout's
    code."""
    clock = SteppedClock()
    runpod = FakeRunPod([A5000], clock)

    def listener(_clip: Any) -> FakeListener:
        asyncio.run(clock.step(each_clip.total_seconds()))
        return FakeListener([], BUILDS)

    runpod.boots_as(lambda environment: heard_on_the_gpu(environment, tmp_path / "a GPU", shelf, listener, clock))
    checkout = tmp_path / "checkout"
    (checkout / "src").mkdir(parents=True)
    for name in ("pyproject.toml", "uv.lock", "src/code.py"):
        (checkout / name).write_text("# code\n")
    gpus = MakingStoredModelOutputs(
        test_set, BUILDS, Renting(runpod, clock), {"TIGRIS_HOME_SECRET": "secret"}, checkout
    )
    return runpod, gpus


def a_mac(shelf: FakeHomeShelf, tmp_path: Path) -> Mac:
    return Mac(shelf, tmp_path / "benchmark", SteppedClock())


def usable(shelf: FakeHomeShelf, fingerprint: str, tmp_path: Path) -> list[str]:
    """The Clips of the set `fingerprint` with Stored model outputs that replay for today's models, in set order."""
    clips = kept_clips(fingerprint, shelf, tmp_path / "benchmark" / "test-sets")
    replaying = StoredModelOutputsOnShelf(shelf, BUILDS).usable_of(
        clips, tmp_path / "benchmark" / "stored-model-outputs"
    )
    return [clip.name for clip in clips if clip.name in replaying]


def numbered(condition: str, numbers: range) -> list[str]:
    return [f"{condition}-{number}" for number in numbers]


class TestMakingStoredModelOutputs:
    def test_a_gpu_whose_clips_take_too_long_stops_hearing_in_time_to_end_itself_before_its_2_hour_stop(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_clip_set(shelf, numbered("tiny", range(1, 21)))
        # 10 minutes a clip, far slower than planned: by the 2-hour stop, less 5 minutes to end, 11 clips are heard.
        runpod, gpus = gpus_making_stored_outputs(tmp_path, shelf, made, each_clip=timedelta(minutes=10))

        said = hear_on_gpus(a_mac(shelf, tmp_path), gpus)
        runpod.boot()

        assert said.startswith("Rented 1 GPU to hear 20 clips:")
        assert usable(shelf, made, tmp_path) == numbered("tiny", range(1, 12))
        assert (list(runpod.ended), runpod.running) == (["gpu-1"], {})


# Each line of a tiny Clip is six words, half a second each, and its Clip ends in quiet, so its last words are heard.
LINE_WORDS = ("apple", "banana", "cherry", "dates", "elder", "figs")
QUIET_AT_THE_END_SECONDS = 5.0


@dataclass(frozen=True)
class Line:
    """A line of a tiny Clip: the Speaker who says it, by the Reference; the name the Listener's fake hears it said
    under, which sounds like nobody else's, so is a Voice of its own; and when it starts, in seconds."""

    speaker: str
    heard_as: str
    at: float
    mumbled: bool = False
    words: tuple[str, ...] = LINE_WORDS

    @property
    def end(self) -> float:
        return self.at + len(self.words) * WORD_SECONDS


def lines(speakers: Sequence[tuple[str, str]], every: float = 4.0) -> list[Line]:
    """A line for each of `speakers`, a Speaker and the name heard, one every `every` seconds from the start."""
    return [Line(speaker, heard_as, number * every) for number, (speaker, heard_as) in enumerate(speakers)]


def a_two_phone_set(
    shelf: FakeHomeShelf,
    clips: Mapping[str, Sequence[Line]],
    gpu: Path,
    round_trips: tuple[float, float] = (0.0, 0.0),
) -> str:
    """The fingerprint of a Test set kept on `shelf` as #958 keeps the Diarization benchmark's: each Clip by name, of
    its lines, heard by two Phones, phone-1 first, each answering timing checks after a round trip drawn from
    `round_trips`, each hearing steady noise as loud as talk over the whole Clip, so
    the Listener's fake hears its script; its Condition named by its Speakers, heard by 2 phones; and each Clip's
    Stored model outputs, heard on a GPU working in `gpu`."""
    kept: list[tuple[str, list[dict[str, Any]], dict[str, bytes], Sequence[Line]]] = []
    for name, said in clips.items():
        seconds = max(line.end for line in said) + QUIET_AT_THE_END_SECONDS
        files: dict[str, bytes] = {}
        phones = []
        for number in (1, 2):
            noise = np.random.default_rng(10 * len(kept) + number).normal(0, 0.2, round(seconds * 48_000)).clip(-1, 1)
            flac = io.BytesIO()
            soundfile.write(flac, (noise * 32767).astype(np.int16), 48_000, format="FLAC", subtype="PCM_16")
            files[f"{name}/phone-{number}.flac"] = flac.getvalue()
            phones.append(
                {
                    "name": f"phone-{number}",
                    "file": f"{name}/phone-{number}.flac",
                    "sha256": hashlib.sha256(flac.getvalue()).hexdigest(),
                    "taps_at_own_clock": 0.0,
                    "clock_offset": 0.0,
                    "drift_ppm": 0.0,
                    "missing": [],
                    "round_trips": list(round_trips),
                    "seed": number,
                }
            )
        kept.append((name, phones, files, said))
    description = json.dumps(
        {
            "format": "Test set 5",
            "spoken_languages": ["eng_Latn"],
            "clips": [
                {
                    "name": name,
                    "condition": f"{len({line.speaker for line in said})} speakers heard by 2 phones",
                    "phones": phones,
                    "reference": [
                        {
                            "speaker": line.speaker,
                            "start_s": line.at,
                            "end_s": line.end,
                            "words": [
                                {
                                    "text": word,
                                    "start_s": line.at + place * WORD_SECONDS,
                                    "end_s": line.at + (place + 1) * WORD_SECONDS,
                                }
                                for place, word in enumerate(LINE_WORDS)
                            ],
                        }
                        for line in said
                    ],
                    "layout": {
                        **A_ROOM,
                        "people": [
                            {"speaker": speaker, "language": "eng_Latn"}
                            for speaker in dict.fromkeys(line.speaker for line in said)
                        ],
                    },
                }
                for name, phones, _, said in kept
            ],
        }
    ).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    for _, _, files, _ in kept:
        for file, flac_bytes in files.items():
            shelf.put(f"test-sets/{fingerprint}/{file}", flac_bytes)
    shelf.put(f"test-sets/{fingerprint}/set.json", description)
    for clip in kept_clips(fingerprint, shelf, gpu):
        script = [
            Said(
                line.heard_as,
                line.at,
                " ".join(line.words),
                heard_by={"phone-1": 0.1, "phone-2": 0.1},
                mumbled=line.mumbled,
            )
            for line in clips[clip.name]
        ]
        StoredModelOutputsOnShelf(shelf, BUILDS).hear(clip, FakeListener(script, BUILDS), A5000)
    return fingerprint


# scripts/bench's two parts, as these tests ask for them.
DIARIZATION = ("diarization",)
ENGLISH_TO_KOREAN = ("translation", "eng_Latn→kor_Hang")


def a_run(tmp_path: Path, asked: Sequence[str], clips: Mapping[str, Sequence[Line]], **knobs: Any) -> Path:
    """The run folder of the 2×2, as scripts/bench `asked` plays it, of a Test set of `clips` with their Stored model
    outputs, on a Mac that has kept no run, its Haiku and MetricX as `knobs` say."""
    run, _ = a_run_and_its_mac(tmp_path, asked, clips, **knobs)
    return run


def a_run_and_its_mac(
    tmp_path: Path,
    asked: Sequence[str],
    clips: Mapping[str, Sequence[Line]],
    round_trips: tuple[float, float] = (0.0, 0.0),
    **knobs: Any,
) -> tuple[Path, TheMac]:
    """As `a_run`, with the Mac that played it, its Phones answering timing checks after `round_trips`."""
    shelf = FakeHomeShelf(SteppedClock())
    fingerprint = a_two_phone_set(shelf, clips, tmp_path / "a GPU", round_trips)
    mac = TheMac(shelf, fingerprint, tmp_path / "benchmark")
    for name, value in knobs.items():
        setattr(mac, name, value)
    return run_again(tmp_path, asked, mac), mac


def run_again(
    tmp_path: Path,
    asked: Sequence[str],
    mac: TheMac,
    changed: str | None = None,
    unsaved_changes: bool = False,
) -> Path:
    """The run folder of the 2×2, as scripts/bench `asked` plays it again on `mac`, after first committing a change to
    Voicewell's code in the file `changed`, if any, from a working copy with `unsaved_changes` or none."""
    playing = mac.asked(asked)
    assert isinstance(playing, Play)
    working_copy = the_working_copy(tmp_path)
    if changed is not None:
        committed(working_copy, f"changed {changed} after {git(working_copy, 'rev-parse', 'HEAD')[:7]}", changed)
    return play(
        Mac(mac.shelf, mac.benchmark_folder, mac.clock),
        Conditions(mac.material, BUILDS, working_copy),
        playing.part,
        PlayedOn(git(working_copy, "rev-parse", "HEAD"), unsaved_changes),
    )


# Each Clause's Latency in these tiny Clips, in seconds. Their lines, unpunctuated, are one Clause a Bubble, shown only
# once the Bubble ends: Ann's last word alone ends at 14.98 s, its last Translation request goes at 18.1 s, and the
# answer reaches the reader 2 s later, at 20.1 s, less the fixed wait.
LATENCY = 3.116
# A Speaker talking alone, heard as one Voice, and two Speakers taking turns, each heard as their own.
ALONE = lines([("ann", "ann")] * 4)
PUNCTUATED = [replace(line, words=(*LINE_WORDS[:-1], f"{LINE_WORDS[-1]}.")) for line in ALONE]
TAKING_TURNS = lines([("ann", "ann"), ("bob", "bob")] * 2)
CONDITIONS = [
    "1 speaker heard by 1 phone",
    "1 speaker heard by 2 phones",
    "2 speakers heard by 1 phone",
    "2 speakers heard by 2 phones",
]


def conditions_of(run: Path) -> dict[str, dict[str, Any]]:
    """Each Condition `run` played, by name, as its results keep it."""
    return {condition["condition"]: condition for condition in results_of(run)["conditions"]}


# Two Speakers taking three turns: the least a Clip can give a fit of both one person and two.
ANN_AND_BOB = lines([("ann", "ann"), ("bob", "bob"), ("ann", "ann")])
# Two Clips of two Speakers, beside a test's own Clips, so each Clip's fit, learned from the others, learns from both
# one person and two.
TWO_SPEAKERS_BESIDE = {"turns-8": ANN_AND_BOB, "turns-9": ANN_AND_BOB}
# Ann's last two lines of eight heard as someone else's voice.
ANN_SPLIT = lines([("ann", "ann")] * 6 + [("ann", "ann-2")] * 2)


# What a diarization run's results keep of the fit each Clip play was played with.
CROSS_VALIDATION = "Cross-validation"
# How many Clips' training examples it made, and reused from the Mac.
TRAINING_EXAMPLES = "Training examples"


# What a run that found no last run of its part says first.
NO_LAST_RUN = "No last run of this part was kept, so this run is compared with nothing.\n"


class TestComparingWithTheLastKeptRun:
    def test_a_first_run_plays_the_working_copy_once_and_keeps_its_metrics_with_nothing_to_compare(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT, **TWO_SPEAKERS_BESIDE})

        assert sorted(path.name for path in run.iterdir()) == [
            "comparison.json",
            "comparison.md",
            "results.json",
            "viewer.json",
        ]
        assert list(conditions_of(run)) == CONDITIONS
        assert results_of(run)["commit"] == git(the_working_copy(tmp_path), "rev-parse", "HEAD")
        comparison = comparison_of(run)
        assert comparison["last_run"] is None
        assert (comparison["conditions"], comparison["clips"]) == ([], [])
        said = said_of(run)
        assert said.startswith(NO_LAST_RUN)
        assert "  - alone-1: Coverage 75%; 1 speaker, 2 voices\n" in said
        assert "moved" not in said and "→" not in said

    def test_a_second_run_on_the_same_code_compares_with_the_first_and_names_it(self, tmp_path: Path) -> None:
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        # Haiku now writes Hangul, which strays from the English, so the Quality estimate rises.
        mac.in_hangul = True
        second = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        commit = git(the_working_copy(tmp_path), "rev-parse", "HEAD")
        last_run = comparison_of(second)["last_run"]
        assert last_run == {
            "run": first.name,
            "started_at": results_of(first)["started_at"],
            "commit": commit,
            "unsaved_changes": False,
        }
        said = said_of(second)
        assert said.startswith(
            f"Compared with run {first.name}, the last kept of this part, played 2026-01-01 00:00 on commit "
            f"{commit[:7]}.\n"
        )
        # The fake estimator's rule: every English word missing from the Hangul is the worst, 25.
        assert "- Quality estimate: median 0 → 25, worst 0 → 25\n" in said
        assert (
            "  - alone-1: Latency 3.12 s, worst 3.12 s; Normalized erasure 0; Quality estimate 0 → 25, worst 0 → 25\n"
            in said
        )
        assert "- 4 Condition or Clips moved.\n" in said
        moved = comparison_of(second)["conditions"][0]["moved"]
        assert moved["Quality estimate.median"] == {"last_run": 0.0, "this_run": 25.0}

    def test_a_run_played_with_unsaved_changes_is_named_so_by_the_next_run(self, tmp_path: Path) -> None:
        first, mac = a_run_and_its_mac(tmp_path, DIARIZATION, {"alone-1": ALONE, **TWO_SPEAKERS_BESIDE})
        unsaved = run_again(tmp_path, DIARIZATION, mac, unsaved_changes=True)
        after_it = run_again(tmp_path, DIARIZATION, mac)

        commit = git(the_working_copy(tmp_path), "rev-parse", "HEAD")
        assert said_of(unsaved).startswith(f"Compared with run {first.name}, the last kept of this part, played ")
        assert f"on commit {commit[:7]}.\n" in said_of(unsaved)
        assert said_of(after_it).startswith(
            f"Compared with run {unsaved.name}, the last kept of this part, played 2026-01-01 00:00 on commit "
            f"{commit[:7]} with unsaved changes.\n"
        )

    def test_a_run_compares_only_with_a_run_of_its_own_part_and_translation_direction(self, tmp_path: Path) -> None:
        korean, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, **TWO_SPEAKERS_BESIDE})
        chinese = run_again(tmp_path, ("translation", "eng_Latn→zho_Hans"), mac)
        diarization = run_again(tmp_path, DIARIZATION, mac)
        korean_again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)
        diarization_again = run_again(tmp_path, DIARIZATION, mac)

        assert comparison_of(chinese)["last_run"] is None
        assert comparison_of(diarization)["last_run"] is None
        assert comparison_of(korean_again)["last_run"]["run"] == korean.name
        assert comparison_of(diarization_again)["last_run"]["run"] == diarization.name

    def test_the_last_run_is_the_one_that_started_last_even_once_an_older_runs_files_are_rewritten(
        self, tmp_path: Path
    ) -> None:
        first, mac = a_run_and_its_mac(tmp_path, DIARIZATION, {"alone-1": ALONE, **TWO_SPEAKERS_BESIDE})
        second = run_again(tmp_path, DIARIZATION, mac)
        # The first run's files written again after the second's, as copying its folder back in place would.
        for file in first.iterdir():
            file.write_bytes(file.read_bytes())
        third = run_again(tmp_path, DIARIZATION, mac)

        assert comparison_of(third)["last_run"]["run"] == second.name

    def test_a_run_that_stopped_part_way_is_never_the_last_run(self, tmp_path: Path) -> None:
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        # Heard again with a line mumbled, so Haiku is asked to guess it, and fails.
        heard_again(mac, tmp_path, {"alone-1": [*ALONE[:1], replace(ALONE[1], mumbled=True), *ALONE[2:]]})
        mac.haiku_fails_with = Stopped("Haiku couldn't be reached.")
        with pytest.raises(Stopped):
            run_again(tmp_path, ENGLISH_TO_KOREAN, mac)
        mac.haiku_fails_with = None
        again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        assert comparison_of(again)["last_run"]["run"] == first.name
        assert sorted(path.name for path in (tmp_path / "benchmark" / "runs").iterdir()) == sorted(
            [first.name, again.name]
        )

    def test_a_first_run_opens_in_the_viewer_with_its_own_metrics_and_errors_marked_against_nothing(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT, **TWO_SPEAKERS_BESIDE})

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        assert viewed["compared_with"] == NO_LAST_RUN.strip()
        assert viewed["last_run"] is None
        assert viewed["errors"] and {error["status"] for error in viewed["errors"]} == {"found"}
        assert {mark["last_run"] for mark in viewed["whole_run"]} == {None}
        assert "75%" in {mark["this_run"] for mark in viewed["whole_run"]}
        assert viewed["first_view"]["verdict"] == "No last run to compare with"

    def test_a_run_opens_in_the_viewer_beside_the_last_run_naming_it_and_marking_its_errors_fixed(
        self, tmp_path: Path
    ) -> None:
        # The fake translator's capitals copy every English word, so each Clause is left untranslated, until it writes
        # Hangul.
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"turns-1": TAKING_TURNS})
        mac.in_hangul = True
        second = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        viewed = TestClient(viewer_page(str(second), tmp_path / "runs")).get("/viewed").json()

        assert viewed["compared_with"] == said_of(second).splitlines()[0]
        assert first.name in viewed["compared_with"]
        untranslated = [error for error in viewed["errors"] if error["kind"] == "Left untranslated"]
        assert [error["place"] for error in untranslated] == ["turns-1, 1 phone"] * 4 + ["turns-1, 2 phones"] * 4
        assert all(error["status"] == "fixed" and error["target"] == "kor_Hang" for error in untranslated)
        earliest = untranslated[0]
        # From its first word said until its translation reached the reader, once Bob began.
        assert (earliest["said"], earliest["from_s"], earliest["to_s"]) == (" ".join(LINE_WORDS), 0.0, 8.1)
        assert "APPLE" in earliest["last_run"] and "APPLE" not in earliest["this_run"]
        assert {mark["moved"] for mark in viewed["whole_run"] if mark["name"].startswith("Quality estimate")} == {
            "worse"
        }

    def test_a_run_whose_last_runs_folder_was_deleted_opens_as_compared_with_nothing(self, tmp_path: Path) -> None:
        first, mac = a_run_and_its_mac(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT, **TWO_SPEAKERS_BESIDE})
        second = run_again(tmp_path, DIARIZATION, mac)
        shutil.rmtree(first)

        viewed = TestClient(viewer_page(str(second), tmp_path / "runs")).get("/viewed").json()

        assert viewed["compared_with"] == (
            f"Run {first.name}, which this run was compared with, is no longer kept, so it is compared with nothing."
        )
        assert viewed["last_run"] is None
        assert {error["status"] for error in viewed["errors"]} == {"found"}
        assert {mark["last_run"] for mark in viewed["whole_run"]} == {None}


class TestTheDiarizationBenchmark:
    def test_a_diarization_run_plays_all_four_conditions_and_shows_only_its_metrics_translating_nothing(
        self, tmp_path: Path
    ) -> None:
        run, mac = a_run_and_its_mac(
            tmp_path, DIARIZATION, {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": ANN_AND_BOB}
        )

        played = conditions_of(run)
        assert list(played) == CONDITIONS
        assert [clip["name"] for clip in played["1 speaker heard by 1 phone"]["clips"]] == ["alone-1"]
        assert [clip["name"] for clip in played["2 speakers heard by 2 phones"]["clips"]] == ["turns-1", "turns-2"]
        # No translator nor Quality estimator was ever built or asked.
        assert (mac.translators, mac.quality_estimator.asked) == ([], [])
        assert "Translation requests" not in results_of(run)
        assert run.name.endswith("-diarization")
        assert comparison_of(run)["played"] == {"part": "diarization", "direction": None}
        said = said_of(run)
        assert "\n**The Diarization benchmark** (3 Clips, each in its Conditions)\n" in said
        assert all(f"**{condition}**" in said for condition in CONDITIONS)
        assert "- Coverage: median 100%, minimum 100%\n" in said
        assert "- Speaker count error: 1 speaker, median 1 voice, farthest 1 voice\n" in said
        for translation in ("Latency", "Normalized erasure", "Quality estimate", "Korean", "Haiku"):
            assert translation not in said

    def test_a_speaker_split_over_two_voices_reads_the_share_in_the_bigger_as_coverage(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT, **TWO_SPEAKERS_BESIDE})

        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            [clip] = conditions_of(run)[condition]["clips"]
            # 18 s of her 24 s are in the Turns given her bigger voice.
            assert (clip["Coverage"], clip["speakers"], clip["voices"]) == (0.75, 1, 2)
        assert "  - alone-1: Coverage 75%; 1 speaker, 2 voices\n" in said_of(run)

    def test_two_speakers_held_by_one_voice_read_the_share_of_the_one_who_said_more_as_purity(
        self, tmp_path: Path
    ) -> None:
        # Bob's one line in four is heard in Ann's voice.
        clips = {"turns-1": lines([("ann", "ann")] * 3 + [("bob", "ann")]), **TWO_SPEAKERS_BESIDE}
        run = a_run(tmp_path, DIARIZATION, clips)

        for condition in ("2 speakers heard by 1 phone", "2 speakers heard by 2 phones"):
            played = conditions_of(run)[condition]
            [clip] = [clip for clip in played["clips"] if clip["name"] == "turns-1"]
            assert (clip["Purity"], clip["speakers"], clip["voices"]) == (0.75, 2, 1)
            assert played["Purity"]["minimum"] == 0.75
        assert "  - turns-1: Coverage 100%; Purity 75%; 2 speakers, 1 voice\n" in said_of(run)

    def test_purity_is_absent_on_1_speaker_conditions(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": ANN_AND_BOB})

        played = conditions_of(run)
        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            assert "Purity" not in played[condition]
            assert all("Purity" not in clip for clip in played[condition]["clips"])
        said = said_of(run).split("**")
        alone = said[said.index("1 speaker heard by 1 phone") + 1] + said[said.index("1 speaker heard by 2 phones") + 1]
        assert "Purity" not in alone
        assert "Purity" in said[said.index("2 speakers heard by 1 phone") + 1]

    def test_a_1_phone_condition_plays_only_the_first_phone(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ALONE, **TWO_SPEAKERS_BESIDE})

        viewed = json.loads((run / "viewer.json").read_text())
        heard_by = {clip["name"]: [phone["name"] for phone in clip["phones"]] for clip in viewed["clips"]}
        assert {
            "alone-1, 1 phone": ["phone-1"],
            "alone-1, 2 phones": ["phone-1", "phone-2"],
        }.items() <= heard_by.items()

    def test_a_diarization_run_opens_in_the_viewer_with_a_square_for_each_condition_and_its_errors(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT, **TWO_SPEAKERS_BESIDE})

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        assert [language["name"] for language in viewed["languages"]] == ["English"]
        first = viewed["first_view"]
        assert [square["name"] for square in first["squares"]] == CONDITIONS
        assert [square["place"] for square in first["squares"]][:2] == ["alone-1, 1 phone", "alone-1, 2 phones"]
        assert {error["kind"] for error in viewed["errors"]} == {"Voice split"}
        assert {mark["name"].split(",")[0] for mark in viewed["whole_run"]} == {
            "Coverage",
            "Purity",
            "Speaker count error",
        }

    def test_each_clip_is_played_with_a_fit_learned_from_every_other_clip_and_never_from_itself(
        self, tmp_path: Path
    ) -> None:
        clips = {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": TAKING_TURNS}
        run = a_run(tmp_path, DIARIZATION, clips)

        learned_from = {play: fit["learned from"] for play, fit in results_of(run)[CROSS_VALIDATION].items()}
        assert learned_from == {
            "alone-1, 1 phone": ["turns-1", "turns-2"],
            "alone-1, 2 phones": ["turns-1", "turns-2"],
            "turns-1, 1 phone": ["alone-1", "turns-2"],
            "turns-1, 2 phones": ["alone-1", "turns-2"],
            "turns-2, 1 phone": ["alone-1", "turns-1"],
            "turns-2, 2 phones": ["alone-1", "turns-1"],
        }

    def test_each_clip_is_grouped_by_the_fit_learned_from_the_others_not_by_the_shipped_numbers(
        self, tmp_path: Path
    ) -> None:
        # The other Clips teach that people who sound alike are often different people.
        crowd = lines([(speaker, "ann") for speaker in ("ann", "bob", "cat", "dan", "eve", "fay")])
        run = a_run(
            tmp_path, DIARIZATION, {"alone-1": ALONE, "crowd-1": crowd, "crowd-2": crowd, **TWO_SPEAKERS_BESIDE}
        )

        # By the shipped numbers she is one voice; by that fit her lines split over two, 18 s of her 24 s in the bigger.
        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            [clip] = conditions_of(run)[condition]["clips"]
            assert (clip["Coverage"], clip["speakers"], clip["voices"]) == (0.75, 1, 2)

    def test_a_clips_1_phone_and_2_phone_conditions_are_played_with_the_same_fit(self, tmp_path: Path) -> None:
        clips = {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": ANN_AND_BOB}
        run = a_run(tmp_path, DIARIZATION, clips)

        fits = results_of(run)[CROSS_VALIDATION]
        for clip in clips:
            assert fits[f"{clip}, 1 phone"] == fits[f"{clip}, 2 phones"]
        # Each Clip's fit learned from other Clips than the next's, so is a fit of its own.
        assert len({json.dumps(fit, sort_keys=True) for fit in fits.values()}) == len(clips)

    def test_a_test_set_of_1_clip_stops_the_run_in_one_line_keeping_nothing(self, tmp_path: Path) -> None:
        with pytest.raises(Stopped) as stopped:
            a_run(tmp_path, DIARIZATION, {"alone-1": ALONE})

        said = str(stopped.value)
        assert "holds 1 Clip" in said and "Cross-validation needs at least 2" in said
        assert "\n" not in said
        assert not list((tmp_path / "benchmark" / "runs").glob("*"))

    def test_a_second_run_reuses_the_training_examples_and_new_stored_model_outputs_remake_them(
        self, tmp_path: Path
    ) -> None:
        clips = {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": ANN_AND_BOB}
        first, mac = a_run_and_its_mac(tmp_path, DIARIZATION, clips)
        again = run_again(tmp_path, DIARIZATION, mac)
        # Her last line heard as another voice.
        heard_again(mac, tmp_path, {**clips, "alone-1": lines([("ann", "ann")] * 3 + [("ann", "ann-2")])})
        remade = run_again(tmp_path, DIARIZATION, mac)

        assert results_of(first)[TRAINING_EXAMPLES] == {"made": 3, "reused": 0}
        assert results_of(again)[TRAINING_EXAMPLES] == {"made": 0, "reused": 3}
        assert results_of(remade)[TRAINING_EXAMPLES] == {"made": 3, "reused": 0}
        assert (
            "- Every figure is by Cross-validation: each Clip played with the Voice decisions fitted on the other 2 "
            "Clips. Training examples: 0 made by replaying their Stored model outputs, 3 reused from the Mac.\n"
        ) in said_of(again)


class TestTheTranslationBenchmark:
    def test_a_translation_run_plays_all_four_conditions_in_its_direction_and_shows_only_its_metrics(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        played = conditions_of(run)
        assert list(played) == CONDITIONS
        assert results_of(run)["direction"] == "eng_Latn→kor_Hang"
        assert all(played[condition]["Latency"]["median"] == LATENCY for condition in CONDITIONS)
        assert all("Coverage" not in played[condition] for condition in CONDITIONS)
        assert comparison_of(run)["played"] == {"part": "translation", "direction": "eng_Latn→kor_Hang"}
        said = said_of(run)
        assert (
            "\n**The Translation benchmark** (2 Clips, each in its Conditions, translated English → Korean)\n"
        ) in said
        assert all(f"**{condition}**" in said for condition in CONDITIONS)
        for diarization in ("Coverage", "Purity", "Speaker count error", "voices"):
            assert diarization not in said

    def test_a_translation_runs_folder_names_its_direction(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, ("translation", "eng_Latn->zho_Hans"), {"alone-1": ALONE})

        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{4}-translation-eng_Latn-zho_Hans", run.name)

    def test_a_translation_run_keeps_no_diarization_label_and_the_viewer_names_its_part_and_direction(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})

        for kept in ("results.json", "comparison.json", "viewer.json"):
            assert '"diarization"' not in (run / kept).read_text(), kept
        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()
        assert (viewed["benchmark"], viewed["direction"]) == ("translation", "eng_Latn→kor_Hang")

    def test_a_translation_run_plays_only_the_direction_it_is_given(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, ("translation", "eng_Latn->zho_Hans"), {"alone-1": ALONE})

        assert results_of(run)["direction"] == "eng_Latn→zho_Hans"
        assert "English → Chinese" in said_of(run)

    def test_each_condition_holds_the_translation_metrics_per_clip_and_as_median_and_worst_leaving_out_haikus_wait(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, haiku_seconds=5.0)

        for name, played in conditions_of(run).items():
            [clip] = played["clips"]
            assert clip["Latency"] == {"median": LATENCY, "worst": LATENCY}, name
            assert played["Latency"] == {"median": LATENCY, "worst": LATENCY}, name
            # Nothing the reader was shown was taken back, and the fake's capitals keep every English word.
            assert clip["Normalized erasure"] == 0.0, name
            assert played["Normalized erasure"] == {"median": 0.0, "worst": 0.0}, name
            assert clip["Quality estimate"] == {"median": 0.0, "worst": 0.0}, name
            assert played["Quality estimate"] == {"median": 0.0, "worst": 0.0}, name
        said = said_of(run)
        assert "- Latency: median 3.12 s, worst 3.12 s\n" in said
        assert "- Normalized erasure: median 0, worst 0\n" in said
        assert "- Quality estimate: median 0, worst 0\n" in said
        assert (
            "  - alone-1: Latency 3.12 s, worst 3.12 s; Normalized erasure 0; Quality estimate 0, worst 0\n"
        ) in said

    def test_a_slow_haiku_is_asked_for_more_clips_at_once_than_there_are_players(self, tmp_path: Path) -> None:
        # The run plays 4 Clips, each saying words of its own, in 2 Conditions on 3 players; a Clip waiting on Haiku
        # holds no other up.
        clips = {f"says-{word}": [Line("ann", "ann", 0.0, words=(word,) * 6)] for word in LINE_WORDS[:4]}
        _, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, clips, haiku_held_for=4)

        [slow] = mac.slow_haikus
        assert slow.most_out == 4
        # A Clip's 2 Conditions ask the same at once, sent to Haiku once, so each gets the same reply.
        [haiku] = mac.translators
        assert len({repr(request) for request in haiku.requests}) == len(haiku.requests)

    def test_a_translation_request_haiku_fails_stops_the_run_at_once_saying_why_keeping_nothing(
        self, tmp_path: Path
    ) -> None:
        failure = Stopped("Haiku couldn't be reached.")

        with pytest.raises(Stopped) as stopped:
            a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, haiku_fails_with=failure)

        assert str(stopped.value) == "Haiku couldn't be reached."
        assert list((tmp_path / "benchmark" / "runs").iterdir()) == []

    def test_a_run_again_on_unchanged_code_shows_nothing_moved_and_asks_haiku_and_metricx_nothing_new(
        self, tmp_path: Path
    ) -> None:
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        before, after = mac.translators
        assert before.requests and not after.requests
        said = said_of(again)
        assert "- Nothing moved.\n" in said
        assert "fresh" not in said
        results = results_of(again)
        translations = results["Translation requests"]
        assert translations["fresh"] == 0 and translations["remembered"] >= len(before.requests)
        estimated = results_of(first)["Quality estimates"]["fresh"]
        assert estimated and len(mac.quality_estimator.asked) == estimated
        assert results["Quality estimates"] == {"fresh": 0, "remembered": estimated}

    def test_a_translation_run_remembers_its_quality_estimates_in_a_file_named_for_them(self, tmp_path: Path) -> None:
        run, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})

        estimated = results_of(run)["Quality estimates"]["fresh"]
        kept = mac.benchmark_folder / "remembered-quality-estimates.sqlite"
        with contextlib.closing(sqlite3.connect(kept)) as remembered:
            [(count,)] = remembered.execute("SELECT count(*) FROM quality_estimates").fetchall()
        assert estimated and count == estimated
        assert not (mac.benchmark_folder / "remembered-scores.sqlite").exists()

    def test_a_translation_taken_back_raises_normalized_erasure_over_the_final_length(self, tmp_path: Path) -> None:
        # Ann's second line is mumbled, so the reader is first shown its six words each as "…", then each guess instead.
        said = [*ALONE[:1], replace(ALONE[1], mumbled=True), *ALONE[2:]]
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": said})

        # 6 "…" taken back, over the final translation's 188 visible characters: "[kor_Hang]", 10; three lines of
        # "APPLE BANANA CHERRY DATES ELDER FIGS", 31 each; and the guessed line, each word "kor_Hang:" and itself, 85.
        for name, played in conditions_of(run).items():
            [clip] = played["clips"]
            assert clip["Normalized erasure"] == round(6 / 188, 4) == 0.0319, name
            assert played["Normalized erasure"] == {"median": 0.0319, "worst": 0.0319}, name
        compared = said_of(run)
        assert "- Normalized erasure: median 0.03, worst 0.03\n" in compared
        assert "; Normalized erasure 0.03; " in compared

    def test_hangul_that_strays_from_its_english_raises_the_quality_estimate(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE}, in_hangul=True)

        # The fake estimator's rule: every English word missing from the Hangul is the worst, 25.
        for name, played in conditions_of(run).items():
            [clip] = played["clips"]
            assert clip["Quality estimate"] == {"median": 25.0, "worst": 25.0}, name
            assert played["Quality estimate"] == {"median": 25.0, "worst": 25.0}, name
        assert "- Quality estimate: median 25, worst 25\n" in said_of(run)

    def test_a_translation_run_opens_in_the_viewer_with_each_conditions_worst_estimated_clauses_first(
        self, tmp_path: Path
    ) -> None:
        # Bob's first line is mumbled, so the reader is shown guesses the fake estimator scores worst, 25; each line,
        # its own Bubble, is a Clause of its own.
        said = [*TAKING_TURNS[:1], replace(TAKING_TURNS[1], mumbled=True), *TAKING_TURNS[2:]]
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"turns-1": said})

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        assert [language["name"] for language in viewed["languages"]] == ["English", "Korean"]
        assert [worst["condition"] for worst in viewed["worst_estimated"]] == CONDITIONS[2:]
        for worst, place in zip(viewed["worst_estimated"], ("turns-1, 1 phone", "turns-1, 2 phones"), strict=True):
            assert [clause["estimate"] for clause in worst["clauses"]] == [25.0, 0.0, 0.0, 0.0], place
            [mumbled, *_] = worst["clauses"]
            assert (mumbled["place"], mumbled["said"]) == (place, " ".join(LINE_WORDS))
            # It opens when its translation reached the reader, once the line was said.
            assert mumbled["at"] > said[1].end

    def test_a_translation_runs_viewer_shows_who_spoke_when_errors_beside_translation_errors(
        self, tmp_path: Path
    ) -> None:
        # The fake translator's capitals copy every English word, so each Clause is left untranslated.
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ANN_SPLIT})

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        assert {"Voice split", "Left untranslated"} <= {error["kind"] for error in viewed["errors"]}
        assert {mark["name"].split(",")[0] for mark in viewed["whole_run"]} == {
            "Latency",
            "Normalized erasure",
            "Quality estimate",
        }

    @pytest.mark.parametrize(
        ("then", "now", "headline"),
        [
            # Each line ending in a full stop is translated as it ends, unlike a line left open until its Bubble ends.
            (PUNCTUATED, ALONE, "Latency, median"),
            # Ann's second line mumbled: the reader is first shown "…", then each guess instead.
            (ALONE, [*ALONE[:1], replace(ALONE[1], mumbled=True), *ALONE[2:]], "Normalized erasure, median"),
            # The fake translator's capitals keep every English word, estimated best, 0, until it writes Hangul,
            # estimated worst, 25.
            (ALONE, "in Hangul", "Quality estimate, median"),
        ],
    )
    def test_a_translation_run_whose_latency_erasure_or_quality_estimate_alone_got_worse_says_so_in_its_verdict(
        self, tmp_path: Path, then: list[Line], now: list[Line] | str, headline: str
    ) -> None:
        _, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": then})
        if isinstance(now, str):
            mac.in_hangul = True
        else:
            heard_again(mac, tmp_path, {"alone-1": now})
        worse = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        first = TestClient(viewer_page(str(worse), tmp_path / "runs")).get("/viewed").json()["first_view"]

        assert first["verdict"] == "Worse in 2 of 2 Conditions"
        assert [(square["name"], square["moved"]) for square in first["squares"]] == [
            (condition, "worse") for condition in CONDITIONS[:2]
        ]
        for card in first["cards"]:
            assert [(mark["name"], mark["moved"]) for mark in card["marks"]] == [(headline, "worse")], card["name"]

    def test_a_translation_run_whose_quality_estimate_improved_says_so_in_its_squares(self, tmp_path: Path) -> None:
        # Hangul first, estimated worst, 25; then the fake translator's capitals, keeping every English word, 0.
        _, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE}, in_hangul=True)
        mac.in_hangul = False
        better = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        first = TestClient(viewer_page(str(better), tmp_path / "runs")).get("/viewed").json()["first_view"]

        assert first["verdict"] == "Nothing got worse"
        assert [(square["name"], square["moved"]) for square in first["squares"]] == [
            (condition, "better") for condition in CONDITIONS[:2]
        ]
        assert [card["moved"] for card in first["cards"]] == ["better", "better"]
        assert first["steady"] == []


# How many Clip plays a run played who-spoke-when for, and how many it took who-spoke-when's hand-off from the Mac's
# cache for instead, as its results keep them.
HAND_OFFS = "Who-spoke-when's hand-offs"


def hand_offs(run: Path) -> dict[str, int]:
    """How `run` came by who-spoke-when's hand-off to translation."""
    counts: dict[str, int] = results_of(run)[HAND_OFFS]
    return counts


def heard_again(mac: TheMac, tmp_path: Path, clips: Mapping[str, Sequence[Line]]) -> None:
    """The Stored model outputs of the Home shelf of `mac` heard again, of the same audio, as `clips` say, and the
    Mac's copies of the old ones gone."""
    shelf = FakeHomeShelf(SteppedClock())
    a_two_phone_set(shelf, clips, tmp_path / "another GPU")
    for name in shelf.names("stored-model-outputs/"):
        mac.shelf.put(name, shelf.get(name).content)
    shutil.rmtree(mac.benchmark_folder / "stored-model-outputs")


def viewed_clips(run: Path) -> list[dict[str, Any]]:
    """Each Clip `run` played, as the Viewer shows it, but for the invite and audio keys each session makes afresh, and
    where the Mac keeps its Recordings."""
    viewed = (run / "viewer.json").read_text()
    blanked = re.sub(r'"(invite|audio_path|recording_file)": "[^"]*"', r'"\1": ""', viewed)
    clips: list[dict[str, Any]] = json.loads(blanked)["clips"]
    return clips


class TestTheHandOffCache:
    def test_with_only_translation_code_changed_a_run_reuses_the_last_runs_hand_off_hearing_nothing(
        self, tmp_path: Path
    ) -> None:
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS})
        again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac, BUBBLES)

        # Each Clip in its 2 Conditions.
        assert hand_offs(first) == {"played": 4, "reused": 0}
        assert hand_offs(again) == {"played": 0, "reused": 4}
        # The first run's Listener heard each Clip, and its windows were decoded; the second's was asked to hear nothing.
        decoded = results_of(first)["Decoding"]
        assert decoded["fresh"] + decoded["remembered"] > 0
        assert results_of(again)["Decoding"] == {"fresh": 0, "remembered": 0}
        assert (
            "- Who-spoke-when's hand-off was reused from the Mac's cache for 4 of the run's 4 Clip plays, hearing "
            "nothing for them; the rest played who-spoke-when and cached it.\n"
        ) in said_of(again)

    def test_a_translation_run_from_the_cache_reads_as_one_played_whole(self, tmp_path: Path) -> None:
        # Bob's first line is mumbled, so the reader is shown guesses, which the Session app puts in its Saved line;
        # Ann's last two lines are heard as another voice.
        # Its Phones answer timing checks after round trips of their own, so the session's clock moves at those moments.
        said = [*TAKING_TURNS[:1], replace(TAKING_TURNS[1], mumbled=True), *TAKING_TURNS[2:]]
        clips = {"turns-1": said, "alone-1": ANN_SPLIT}
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, clips, round_trips=(0.05, 0.3))
        again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac, BUBBLES)

        assert hand_offs(again) == {"played": 0, "reused": 4}
        assert conditions_of(again) == conditions_of(first)
        # Each Clip as the Viewer shows it: its Trace, what each Phone was sent and when, its Errors and its Clauses.
        assert viewed_clips(again) == viewed_clips(first)
        assert any(clip["trace"] for clip in viewed_clips(again))
        assert "- Nothing moved.\n" in said_of(again)

    def test_a_change_outside_translation_remakes_the_hand_off(self, tmp_path: Path) -> None:
        _, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS})
        again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac, TRANSCRIPT)

        assert hand_offs(again) == {"played": 4, "reused": 0}

    def test_new_stored_model_outputs_remake_the_hand_off(self, tmp_path: Path) -> None:
        _, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        # Her last line heard as another voice.
        heard_again(mac, tmp_path, {"alone-1": lines([("ann", "ann")] * 3 + [("ann", "ann-2")])})
        remade = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)
        again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        assert hand_offs(remade) == {"played": 2, "reused": 0}
        assert hand_offs(again) == {"played": 0, "reused": 2}

    def test_a_translation_run_never_reuses_a_hand_off_a_diarization_run_played_with_its_own_fits(
        self, tmp_path: Path
    ) -> None:
        clips = {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": ANN_AND_BOB}
        diarization, mac = a_run_and_its_mac(tmp_path, DIARIZATION, clips)
        again = run_again(tmp_path, DIARIZATION, mac)
        translation = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)
        translation_again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        # A diarization run plays who-spoke-when, as it is what it measures, even with a hand-off cached.
        assert hand_offs(diarization) == hand_offs(again) == {"played": 6, "reused": 0}
        # Its Clips were played with Cross-validation's fits, not the shipped numbers a translation run plays with.
        assert hand_offs(translation) == {"played": 6, "reused": 0}
        assert hand_offs(translation_again) == {"played": 0, "reused": 6}


# The learned numbers the app ships, in this checkout, which a fit rewrites.
SHIPPED_NUMBERS = Path(__file__).parents[1] / "src" / "voicewell" / "transcript" / "learned_numbers.py"
FIT_SCORERS = "fit-scorers"


def a_mac_to_fit_on(tmp_path: Path, clips: Mapping[str, Sequence[Line]]) -> tuple[TheMac, Path]:
    """The Mac of a Test set of `clips` with their Stored model outputs, and a copy of the shipped learned numbers for
    a fit to write into."""
    shelf = FakeHomeShelf(SteppedClock())
    mac = TheMac(shelf, a_two_phone_set(shelf, clips, tmp_path / "a GPU"), tmp_path / "benchmark")
    written_to = tmp_path / "learned_numbers.py"
    shutil.copy(SHIPPED_NUMBERS, written_to)
    return mac, written_to


def fitted_on(tmp_path: Path, mac: TheMac, written_to: Path) -> str:
    """What scripts/fit-scorers says, fitting on `mac` and writing the learned numbers into `written_to`."""
    asked = mac.asked([FIT_SCORERS, str(written_to)])
    assert isinstance(asked, FitScorers)
    return fit_scorers(
        Mac(mac.shelf, mac.benchmark_folder, mac.clock),
        mac.material,
        BUILDS,
        the_working_copy(tmp_path),
        asked.written_to,
    )


class TestFittingTheScorers:
    def test_a_fit_learns_from_every_clip_of_the_test_set_and_writes_the_speaker_scorers_numbers_where_told(
        self, tmp_path: Path
    ) -> None:
        mac, written_to = a_mac_to_fit_on(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS, "turns-2": ANN_SPLIT})

        said = fitted_on(tmp_path, mac, written_to)

        assert "English's Test set's 3 Clips" in said
        assert "Training examples: 3 made by replaying their Stored model outputs, 0 reused from the Mac." in said
        assert str(written_to) in said
        shipped, written = runpy.run_path(str(SHIPPED_NUMBERS)), runpy.run_path(str(written_to))
        assert written["SPEAKER_SCORER"] != shipped["SPEAKER_SCORER"]
        assert written["VOICE_DECISIONS"].speaker_scorer == written["SPEAKER_SCORER"]
        # The word scorer's numbers and the Clustering threshold aren't fitted.
        assert written["WORD_SCORER"] == shipped["WORD_SCORER"]
        assert written["CLUSTERING_THRESHOLD"] == shipped["CLUSTERING_THRESHOLD"] == 0.5

    def test_a_fit_stops_naming_each_clip_with_no_stored_model_outputs_and_writes_nothing(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        mac = TheMac(shelf, a_clip_set(shelf, ["alone-1", "alone-2"]), tmp_path / "benchmark")
        written_to = tmp_path / "learned_numbers.py"
        shutil.copy(SHIPPED_NUMBERS, written_to)

        with pytest.raises(Stopped) as stopped:
            fitted_on(tmp_path, mac, written_to)

        said = str(stopped.value)
        assert "alone-1 and alone-2 have no Stored model outputs" in said
        assert "scripts/bench make-stored-model-outputs eng_Latn" in said
        assert "\n" not in said
        assert written_to.read_text() == SHIPPED_NUMBERS.read_text()


def no_translation(direction: TranslationDirection) -> TranslationBenchmark:
    raise AssertionError(f"a command it can't play makes no Translation benchmark, yet {direction} was made")


class TestTheCommand:
    @pytest.mark.parametrize("asked", [[], ["eng_Latn"], ["eng_Latn→kor_Hang"], ["diarization", "eng_Latn"], ["bench"]])
    def test_nothing_an_unknown_word_or_too_much_lists_the_five_commands_and_plays_nothing(
        self, tmp_path: Path, asked: list[str]
    ) -> None:
        with pytest.raises(Stopped) as stopped:
            command_asked(asked, a_material(tmp_path), no_translation)

        listed = str(stopped.value)
        for command in (
            "scripts/bench diarization",
            "scripts/bench translation <from>→<to>",
            "scripts/bench view <run>",
            "scripts/bench make-stored-model-outputs <code>",
            "scripts/bench fit-scorers <file>",
        ):
            assert command in listed

    @pytest.mark.parametrize(
        ("asked", "said"),
        [
            ([], "Give scripts/bench translation a Translation direction, such as eng_Latn→kor_Hang"),
            (["kor_Hang→zho_Hans"], "Korean has no Clips to translate from yet"),
            (["xyz_Abcd→kor_Hang"], "scripts/bench doesn't know the language xyz_Abcd"),
            (["eng_Latn→eng_Latn"], "English → English"),
        ],
    )
    def test_a_translation_direction_it_cant_play_stops_in_one_line(
        self, tmp_path: Path, asked: list[str], said: str
    ) -> None:
        language_material(tmp_path, "eng_Latn", "clips", {"test": "a Test set"})

        with pytest.raises(Stopped) as stopped:
            command_asked(["translation", *asked], a_material(tmp_path), no_translation)

        assert said in str(stopped.value) and "\n" not in str(stopped.value)
