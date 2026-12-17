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
import shutil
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
    Checkouts,
    Command,
    MakingStoredModelOutputs,
    Play,
    PlaySide,
    TranslationBenchmark,
    TranslationDirection,
    TwoByTwo,
    Mac,
    StoredModelOutputsOnShelf,
    Stopped,
    run_two_by_two,
    command_asked,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_clips,
    side,
    viewer_page,
)
from voicewell.benchmark.two_by_two.quality_estimator.fake import FakeQualityEstimator
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.stepped import SteppedClock
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.renting import Card, Renting
from voicewell.renting.runpod.fake import FakeRunPod

# The models' builds the Listener's fake is at, and a Card its Stored model outputs were made on.
BUILDS = ("speech model 1", "diarizer 1")
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24, "NVIDIA")


# A room as a Test set keeps it: eight people, each 1 m from the Phone.
A_ROOM = {
    "people": [{"speaker": f"listener-{number}", "nearest_phone_metres": 1.0} for number in range(8)],
    "reverberation_seconds": 0.4,
    "room_metres": [6.0, 5.0, 2.8],
    "other_tables": [],
}


def a_clip_set(shelf: FakeHomeShelf, clips: Sequence[str]) -> str:
    """The fingerprint of a Test set kept on `shelf` as the Benchmark's is, of `clips` by name, each made in the
    Condition its name starts with: a one-Phone Clip in a room where nobody talks, its Phone hearing 5 s
    of steady noise. The set's record names no Source languages, as English's Training set's names none."""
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


# The Benchmark's material, as code keeps it.
MATERIAL = "src/voicewell/benchmark/material"
# Every Source language these tests play, each of which committed code has clips of.
LANGUAGES_IN_TESTS = ("eng_Latn", "kor_Hang", "spa_Latn", "fra_Latn", "khm_Khmr")


# Voicewell's code in a checkout: its translation part, Bubbles, and its Transcript, outside the translation part.
BUBBLES = "src/voicewell/bubbles/__init__.py"
TRANSCRIPT = "src/voicewell/transcript/__init__.py"


def committed(checkout: Path, code: str, changed: str | None = None) -> str:
    """Commits code.py saying `code`, Voicewell's code saying `code` in the file `changed` and nothing new elsewhere, and
    models.txt naming BUILDS in `checkout`, with the Benchmark's material for every language these tests play, and
    returns the commit. Its sides play the test's own material whatever the code's holds."""
    (checkout / "code.py").write_text(f"{code}\n")
    for file in (BUBBLES, TRANSCRIPT):
        (checkout / file).parent.mkdir(parents=True, exist_ok=True)
        (checkout / file).write_text(f"# {code if file == changed else 'unchanged'}\n")
    (checkout / "models.txt").write_text("\n".join(BUILDS) + "\n")
    shutil.rmtree(checkout / MATERIAL, ignore_errors=True)
    for language in LANGUAGES_IN_TESTS:
        (checkout / MATERIAL / language).mkdir(parents=True)
        (checkout / MATERIAL / language / "clips.json").write_text(json.dumps({"test": "the test's"}))
    git(checkout, "add", "--all")
    git(checkout, "commit", "--quiet", "--message", code)
    return git(checkout, "rev-parse", "HEAD")


def a_working_copy(tmp_path: Path, changed: str | None = None) -> Path:
    """The working copy in the test's folder, made the first time it is asked for: on the branch "try-it", whose one
    commit, "after", split off main's "before", changing Voicewell's code only in the file `changed`, if any. Each
    commit's code.py says which code it is, and its models.txt the builds of the models it hears with."""
    folder = tmp_path / "working copy"
    if not folder.exists():
        folder.mkdir()
        git(folder, "init", "--quiet", "--initial-branch", "main")
        (folder / ".gitignore").write_text(".venv/\n")
        committed(folder, "before", changed)
        git(folder, "switch", "--quiet", "--create", "try-it")
        committed(folder, "after", changed)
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
class Sides:
    """Plays the Benchmark's side command as scripts/bench would in a checkout, but in this process, the checkout's code
    being only what this test committed: hearing with the models its models.txt names, on a Mac whose Benchmark folder
    is `benchmark_folder`."""

    shelf: FakeHomeShelf
    fingerprint: str
    benchmark_folder: Path
    # How long Haiku takes to answer, in seconds on the Mac's clock; whether the code after the change translates into
    # Hangul, so its Korean no longer matches the English; and the Quality estimator standing in for MetricX.
    haiku_seconds: float = 0.0
    after_in_hangul: bool = False
    quality_estimator: FakeQualityEstimator = field(default_factory=FakeQualityEstimator)
    # The Mac's one clock, which the run and both its sides read.
    clock: SteppedClock = field(default_factory=SteppedClock)
    # Each side's translator, standing in for Haiku, guessing each "…" and translating, in the order played.
    translators: list[FakeTranslator] = field(default_factory=list)
    # Whether before is played by code from before the 2×2 translated, keeping no translation figures.
    before_untranslated: bool = False
    # How many asks each side's Haiku holds its answers back for, as Haiku's own wait is real; and those
    # Haikus.
    haiku_held_for: int = 0
    slow_haikus: list[SlowHaiku] = field(default_factory=list)
    # What every Translation request and guess of each side's Haiku fails with, if anything.
    haiku_fails_with: Exception | None = None

    def __post_init__(self) -> None:
        # English's Clips are the set the test made.
        language_material(
            self.benchmark_folder.parent, "eng_Latn", "clips", {"test": self.fingerprint, "training": None}
        )

    @property
    def material(self) -> BenchmarkMaterial:
        """The Benchmark's material the code of both sides reads: the test's own."""
        return a_material(self.benchmark_folder.parent)

    def asked(self, asked: Sequence[str], checkout: Path | None = None) -> Command:
        """What scripts/bench `asked` names in `checkout`, or the working copy for the run itself, which plays no side:
        for translation, Haiku answering `haiku_seconds` late on the Mac's clock, in Hangul after the change if
        `after_in_hangul`."""
        return command_asked(asked, self.material, lambda direction: self.translation(direction, checkout))

    def translation(self, direction: TranslationDirection, checkout: Path | None) -> TranslationBenchmark:
        after = checkout is not None and (checkout / "code.py").read_text() == "after\n"
        haiku = FakeTranslator(self.clock, self.haiku_seconds, in_hangul=after and self.after_in_hangul)
        if checkout is not None:
            self.translators.append(haiku)
        translator: Any = haiku
        if self.haiku_fails_with is not None:
            translator = FailingHaiku(self.haiku_fails_with)
        elif self.haiku_held_for:
            translator = SlowHaiku(haiku, self.haiku_held_for)
            self.slow_haikus.append(translator)
        return TranslationBenchmark(direction, translator, haiku.sent, self.quality_estimator)

    def __call__(self, checkout: Path, asked: Sequence[str]) -> None:
        builds = tuple((checkout / "models.txt").read_text().split("\n")[:-1])
        playing = self.asked(asked, checkout)
        assert isinstance(playing, PlaySide)
        mac = Mac(self.shelf, self.benchmark_folder, self.clock)
        side(playing.folder, mac, TwoByTwo(self.material, builds, playing.part, checkout))
        if self.before_untranslated and (checkout / "code.py").read_text() == "before\n":
            kept = playing.folder / "results.json"
            results = json.loads(kept.read_text())
            for figures in (
                *results["conditions"],
                *(clip for each in results["conditions"] for clip in each["clips"]),
            ):
                del figures["Latency"], figures["Normalized erasure"], figures["Quality estimate"]
            del results["direction"], results["Translation requests"], results["Quality estimates"]
            kept.write_text(json.dumps(results))


def results_of(run: Path) -> dict[str, Any]:
    results: dict[str, Any] = json.loads((run / "after" / "results.json").read_text())
    return results


def gpus_making_stored_outputs(
    tmp_path: Path,
    shelf: FakeHomeShelf,
    test_set: str,
    training_set: str = "none made",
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
        test_set, training_set, BUILDS, Renting(runpod, clock), {"TIGRIS_HOME_SECRET": "secret"}, checkout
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

        said = hear_on_gpus(False, a_mac(shelf, tmp_path), gpus)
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
                            {"speaker": speaker, "nearest_phone_metres": 1.0}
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


def a_run(
    tmp_path: Path, asked: Sequence[str], clips: Mapping[str, Sequence[Line]], changed: str | None = None, **knobs: Any
) -> Path:
    """The run folder of the 2×2, as scripts/bench `asked` plays it, of a Test set of `clips` with their Stored model
    outputs, after changing Voicewell's code in the file `changed`, if any, its sides played as `knobs` say."""
    run, _ = a_run_and_its_sides(tmp_path, asked, clips, changed, **knobs)
    return run


def a_run_and_its_sides(
    tmp_path: Path,
    asked: Sequence[str],
    clips: Mapping[str, Sequence[Line]],
    changed: str | None = None,
    round_trips: tuple[float, float] = (0.0, 0.0),
    **knobs: Any,
) -> tuple[Path, Sides]:
    """As `a_run`, with the sides that played it, its Phones answering timing checks after `round_trips`."""
    shelf = FakeHomeShelf(SteppedClock())
    fingerprint = a_two_phone_set(shelf, clips, tmp_path / "a GPU", round_trips)
    sides = Sides(shelf, fingerprint, tmp_path / "benchmark")
    for name, value in knobs.items():
        setattr(sides, name, value)
    return run_again(tmp_path, asked, sides, changed), sides


def run_again(tmp_path: Path, asked: Sequence[str], sides: "Sides", changed: str | None = None) -> Path:
    """The run folder of the 2×2, as scripts/bench `asked` plays it again on the Mac of `sides`, after changing
    Voicewell's code in the file `changed`, if any, as the working copy was first made."""
    playing = sides.asked(asked)
    assert isinstance(playing, Play)
    working_copy = a_working_copy(tmp_path, changed)
    return run_two_by_two(
        Mac(sides.shelf, sides.benchmark_folder, sides.clock),
        TwoByTwo(sides.material, BUILDS, playing.part, working_copy),
        Checkouts(working_copy, sides),
    )


# Each Clause's Latency in these tiny Clips, in seconds. Their lines, unpunctuated, are one Clause a Bubble, shown only
# once the Bubble ends: Ann's last word alone ends at 14.98 s, its last Translation request goes at 18.1 s, and the
# answer reaches the reader 2 s later, at 20.1 s, less the fixed wait.
LATENCY = 3.116
# A Speaker talking alone, heard as one Voice, and two Speakers taking turns, each heard as their own.
ALONE = lines([("ann", "ann")] * 4)
TAKING_TURNS = lines([("ann", "ann"), ("bob", "bob")] * 2)
CONDITIONS = [
    "1 speaker heard by 1 phone",
    "1 speaker heard by 2 phones",
    "2 speakers heard by 1 phone",
    "2 speakers heard by 2 phones",
]


def conditions_of(run: Path, side: str) -> dict[str, dict[str, Any]]:
    """Each Condition a side of `run` played, by name, as its results keep it."""
    results = json.loads((run / side / "results.json").read_text())
    return {condition["condition"]: condition for condition in results["conditions"]}


# Ann's last two lines of eight heard as someone else's voice.
ANN_SPLIT = lines([("ann", "ann")] * 6 + [("ann", "ann-2")] * 2)


class TestTheDiarizationBenchmark:
    def test_a_diarization_run_plays_all_four_conditions_and_shows_only_its_metrics_translating_nothing(
        self, tmp_path: Path
    ) -> None:
        run, sides = a_run_and_its_sides(tmp_path, DIARIZATION, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        for played_by in ("before", "after"):
            played = conditions_of(run, played_by)
            assert list(played) == CONDITIONS
            assert [clip["name"] for clip in played["1 speaker heard by 1 phone"]["clips"]] == ["alone-1"]
            assert [clip["name"] for clip in played["2 speakers heard by 2 phones"]["clips"]] == ["turns-1"]
        # No translator nor Quality estimator was ever built or asked.
        assert (sides.translators, sides.quality_estimator.asked) == ([], [])
        assert "Translation requests" not in results_of(run)
        assert run.name.endswith("-diarization")
        assert json.loads((run / "comparison.json").read_text())["played"] == {"part": "diarization", "direction": None}
        said = (run / "comparison.md").read_text()
        assert said.startswith("**The Diarization benchmark** (2 Clips, each in its Conditions)\n")
        assert all(f"**{condition}**" in said for condition in CONDITIONS)
        assert "- Coverage: median 100%, minimum 100%\n" in said
        assert "- Speaker count error: 1 speaker, median 1 voice, farthest 1 voice\n" in said
        for translation in ("Latency", "Normalized erasure", "Quality estimate", "Korean", "Haiku"):
            assert translation not in said

    def test_a_speaker_split_over_two_voices_reads_the_share_in_the_bigger_as_coverage(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT})

        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            [clip] = conditions_of(run, "after")[condition]["clips"]
            # 18 s of her 24 s are in the Turns given her bigger voice.
            assert (clip["Coverage"], clip["speakers"], clip["voices"]) == (0.75, 1, 2)
        assert "  - alone-1: Coverage 75%; 1 speaker, 2 voices\n" in (run / "comparison.md").read_text()

    def test_two_speakers_held_by_one_voice_read_the_share_of_the_one_who_said_more_as_purity(
        self, tmp_path: Path
    ) -> None:
        # Bob's one line in four is heard in Ann's voice.
        run = a_run(tmp_path, DIARIZATION, {"turns-1": lines([("ann", "ann")] * 3 + [("bob", "ann")])})

        for condition in ("2 speakers heard by 1 phone", "2 speakers heard by 2 phones"):
            played = conditions_of(run, "after")[condition]
            [clip] = played["clips"]
            assert (clip["Purity"], clip["speakers"], clip["voices"]) == (0.75, 2, 1)
            assert played["Purity"] == {"median": 0.75, "minimum": 0.75}
        assert "  - turns-1: Coverage 100%; Purity 75%; 2 speakers, 1 voice\n" in (run / "comparison.md").read_text()

    def test_purity_is_absent_on_1_speaker_conditions(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        played = conditions_of(run, "after")
        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            assert "Purity" not in played[condition]
            assert all("Purity" not in clip for clip in played[condition]["clips"])
        said = (run / "comparison.md").read_text().split("**")
        alone = said[said.index("1 speaker heard by 1 phone") + 1] + said[said.index("1 speaker heard by 2 phones") + 1]
        assert "Purity" not in alone
        assert "Purity" in said[said.index("2 speakers heard by 1 phone") + 1]

    def test_a_1_phone_condition_plays_only_the_first_phone(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ALONE})

        viewed = json.loads((run / "after" / "viewer.json").read_text())
        heard_by = {clip["name"]: [phone["name"] for phone in clip["phones"]] for clip in viewed["clips"]}
        assert heard_by == {"alone-1, 1 phone": ["phone-1"], "alone-1, 2 phones": ["phone-1", "phone-2"]}

    def test_a_diarization_run_opens_in_the_viewer_with_a_square_for_each_condition_and_its_errors(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, DIARIZATION, {"alone-1": ANN_SPLIT})

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        assert [language["name"] for language in viewed["languages"]] == ["English"]
        first = viewed["first_view"]
        assert [square["name"] for square in first["squares"]] == CONDITIONS[:2]
        assert [square["place"] for square in first["squares"]] == ["alone-1, 1 phone", "alone-1, 2 phones"]
        assert {error["kind"] for error in viewed["errors"]} == {"Voice split"}
        assert {mark["name"].split(",")[0] for mark in viewed["whole_run"]} == {"Coverage", "Speaker count error"}


class TestTheTranslationBenchmark:
    def test_a_translation_run_plays_all_four_conditions_in_its_direction_and_shows_only_its_metrics(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        for played_by in ("before", "after"):
            played = conditions_of(run, played_by)
            assert list(played) == CONDITIONS
            assert json.loads((run / played_by / "results.json").read_text())["direction"] == "eng_Latn→kor_Hang"
            assert all(played[condition]["Latency"]["median_s"] == LATENCY for condition in CONDITIONS)
            assert all("Coverage" not in played[condition] for condition in CONDITIONS)
        assert run.name.endswith("-translation")
        played_as = json.loads((run / "comparison.json").read_text())["played"]
        assert played_as == {"part": "translation", "direction": "eng_Latn→kor_Hang"}
        said = (run / "comparison.md").read_text()
        assert said.startswith(
            "**The Translation benchmark** (2 Clips, each in its Conditions, translated English → Korean)\n"
        )
        assert all(f"**{condition}**" in said for condition in CONDITIONS)
        for diarization in ("Coverage", "Purity", "Speaker count error", "voices"):
            assert diarization not in said

    def test_a_translation_run_plays_only_the_direction_it_is_given_and_keeps_no_before(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, ("translation", "eng_Latn->zho_Hans"), {"alone-1": ALONE})

        for played_by in ("before", "after"):
            assert json.loads((run / played_by / "results.json").read_text())["direction"] == "eng_Latn→zho_Hans"
        assert "English → Chinese" in (run / "comparison.md").read_text()
        assert not (tmp_path / "benchmark" / "before-sides").exists()

    def test_each_condition_holds_the_translation_metrics_per_clip_and_as_median_and_worst_leaving_out_haikus_wait(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, haiku_seconds=5.0)

        for name, played in conditions_of(run, "after").items():
            [clip] = played["clips"]
            assert clip["Latency"] == {"median_s": LATENCY, "worst_s": LATENCY}, name
            assert played["Latency"] == {"median_s": LATENCY, "worst_s": LATENCY}, name
            # Nothing the reader was shown was taken back, and the fake's capitals keep every English word.
            assert clip["Normalized erasure"] == 0.0, name
            assert played["Normalized erasure"] == {"median": 0.0, "worst": 0.0}, name
            assert clip["Quality estimate"] == {"median": 0.0, "worst": 0.0}, name
            assert played["Quality estimate"] == {"median": 0.0, "worst": 0.0}, name
        said = (run / "comparison.md").read_text()
        assert "- Latency: median 3.12 s, worst 3.12 s\n" in said
        assert "- Normalized erasure: median 0, worst 0\n" in said
        assert "- Quality estimate: median 0, worst 0\n" in said
        assert (
            "  - alone-1: Latency 3.12 s, worst 3.12 s; Normalized erasure 0; Quality estimate 0, worst 0\n"
        ) in said

    def test_a_slow_haiku_is_asked_for_more_clips_at_once_than_there_are_players(self, tmp_path: Path) -> None:
        # Each side plays 4 Clips, each saying words of its own, in 2 Conditions on 3 players; a Clip waiting on Haiku
        # holds no other up.
        clips = {f"says-{word}": [Line("ann", "ann", 0.0, words=(word,) * 6)] for word in LINE_WORDS[:4]}
        run, sides = a_run_and_its_sides(tmp_path, ENGLISH_TO_KOREAN, clips, haiku_held_for=4)

        # Only before asks Haiku: after's code is the same, so its every ask is remembered.
        assert max(haiku.most_out for haiku in sides.slow_haikus) == 4
        # A Clip's 2 Conditions ask the same at once, sent to Haiku once, so each gets the same reply.
        before = sides.translators[0]
        assert len({repr(request) for request in before.requests}) == len(before.requests)
        # After, every answer remembered, reads just as before did, waiting on Haiku.
        assert "- Nothing moved.\n" in (run / "comparison.md").read_text()

    def test_a_translation_request_haiku_fails_stops_the_run_at_once_saying_why(self, tmp_path: Path) -> None:
        failure = Stopped("Haiku couldn't be reached.")

        with pytest.raises(Stopped) as stopped:
            a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, haiku_fails_with=failure)

        assert str(stopped.value) == "Haiku couldn't be reached."

    def test_an_unchanged_after_shows_nothing_moved_and_asks_haiku_and_metricx_nothing_new(
        self, tmp_path: Path
    ) -> None:
        run, sides = a_run_and_its_sides(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})

        before, after = sides.translators
        assert before.requests and not after.requests
        said = (run / "comparison.md").read_text()
        assert "- Nothing moved.\n" in said
        results = json.loads((run / "after" / "results.json").read_text())
        translations = results["Translation requests"]
        assert translations["fresh"] == 0 and translations["remembered"] >= len(before.requests)
        estimated = json.loads((run / "before" / "results.json").read_text())["Quality estimates"]["fresh"]
        assert estimated and len(sides.quality_estimator.asked) == estimated
        assert results["Quality estimates"] == {"fresh": 0, "remembered": estimated}

    def test_a_translation_taken_back_raises_normalized_erasure_over_the_final_length(self, tmp_path: Path) -> None:
        # Ann's second line is mumbled, so the reader is first shown its six words each as "…", then each guess instead.
        said = [*ALONE[:1], replace(ALONE[1], mumbled=True), *ALONE[2:]]
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": said})

        # 6 "…" taken back, over the final translation's 188 visible characters: "[kor_Hang]", 10; three lines of
        # "APPLE BANANA CHERRY DATES ELDER FIGS", 31 each; and the guessed line, each word "kor_Hang:" and itself, 85.
        for name, played in conditions_of(run, "after").items():
            [clip] = played["clips"]
            assert clip["Normalized erasure"] == round(6 / 188, 4) == 0.0319, name
            assert played["Normalized erasure"] == {"median": 0.0319, "worst": 0.0319}, name
        compared = (run / "comparison.md").read_text()
        assert "- Normalized erasure: median 0.03, worst 0.03\n" in compared
        assert "; Normalized erasure 0.03; " in compared

    def test_hangul_that_strays_from_its_english_raises_the_quality_estimate(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE}, after_in_hangul=True)

        # The fake estimator's rule: every English word missing from the Hangul is the worst, 25.
        for played_by, estimate in (("before", 0.0), ("after", 25.0)):
            for name, played in conditions_of(run, played_by).items():
                [clip] = played["clips"]
                assert clip["Quality estimate"] == {"median": estimate, "worst": estimate}, name
                assert played["Quality estimate"] == {"median": estimate, "worst": estimate}, name
        said = (run / "comparison.md").read_text()
        assert "- Quality estimate: median 0 → 25, worst 0 → 25\n" in said
        assert "Quality estimate 0 → 25, worst 0 → 25\n" in said

    def test_a_before_played_by_code_that_did_not_translate_shows_its_translation_metrics_as_none(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE}, before_untranslated=True)

        said = (run / "comparison.md").read_text()
        assert "- Latency: median none → 3.12 s, worst none → 3.12 s\n" in said
        assert "- Normalized erasure: median none → 0, worst none → 0\n" in said
        assert "; Normalized erasure none → 0; Quality estimate none → 0, worst none → 0\n" in said
        moved = json.loads((run / "comparison.json").read_text())["conditions"][0]["moved"]
        assert moved["Latency.median_s"] == {"before": None, "after": LATENCY}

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

    def test_a_clause_left_untranslated_shows_as_an_error_at_its_moment_in_its_clip(self, tmp_path: Path) -> None:
        # The fake translator's capitals copy every English word before the change, and are Hangul after it.
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"turns-1": TAKING_TURNS}, after_in_hangul=True)

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        untranslated = [error for error in viewed["errors"] if error["kind"] == "Left untranslated"]
        assert [error["place"] for error in untranslated] == ["turns-1, 1 phone"] * 4 + ["turns-1, 2 phones"] * 4
        assert all(error["status"] == "fixed" and error["target"] == "kor_Hang" for error in untranslated)
        first = untranslated[0]
        # From its first word said until its translation reached the reader, once Bob began.
        assert (first["said"], first["from_s"], first["to_s"]) == (" ".join(LINE_WORDS), 0.0, 8.1)
        assert "APPLE" in first["before"] and "APPLE" not in first["after"]
        assert "Quality estimate over limit" not in {error["kind"] for error in viewed["errors"]}

    def test_a_translation_runs_viewer_shows_who_spoke_when_errors_beside_translation_errors(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ANN_SPLIT}, after_in_hangul=True)

        viewed = TestClient(viewer_page(str(run), tmp_path / "runs")).get("/viewed").json()

        assert {"Voice split", "Left untranslated"} <= {error["kind"] for error in viewed["errors"]}
        assert {mark["name"].split(",")[0] for mark in viewed["whole_run"]} == {
            "Latency",
            "Normalized erasure",
            "Quality estimate",
        }


# How many Clip plays each side of a run played who-spoke-when for, and how many it took who-spoke-when's hand-off from
# the Mac's cache instead, as its results keep them.
HAND_OFFS = "Who-spoke-when's hand-offs"


def hand_offs(run: Path) -> dict[str, dict[str, int]]:
    """How each side of `run` came by who-spoke-when's hand-off to translation, by side."""
    return {side: json.loads((run / side / "results.json").read_text())[HAND_OFFS] for side in ("before", "after")}


def heard_again(sides: Sides, tmp_path: Path, clips: Mapping[str, Sequence[Line]]) -> None:
    """The Stored model outputs of the Home shelf of `sides` heard again, of the same audio, as `clips` say, and the
    Mac's copies of the old ones gone."""
    shelf = FakeHomeShelf(SteppedClock())
    a_two_phone_set(shelf, clips, tmp_path / "another GPU")
    for name in shelf.names("stored-model-outputs/"):
        sides.shelf.put(name, shelf.get(name).content)
    shutil.rmtree(sides.benchmark_folder / "stored-model-outputs")


def viewed_clips(run: Path, side: str) -> list[dict[str, Any]]:
    """Each Clip a side of `run` played, as the Viewer shows it, but for the invite and audio keys each session makes
    afresh, and where the Mac keeps its Recordings."""
    viewed = (run / side / "viewer.json").read_text()
    blanked = re.sub(r'"(invite|audio_path|recording_file)": "[^"]*"', r'"\1": ""', viewed)
    clips: list[dict[str, Any]] = json.loads(blanked)["clips"]
    return clips


class TestTheHandOffCache:
    def test_with_only_translation_code_changed_after_reuses_befores_hand_off_hearing_nothing(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, BUBBLES)

        # Each Clip in its 2 Conditions.
        assert hand_offs(run) == {"before": {"played": 4, "reused": 0}, "after": {"played": 0, "reused": 4}}
        before, after = (
            json.loads((run / side / "results.json").read_text())["Decoding"] for side in ("before", "after")
        )
        # Before's Listener heard each Clip, and its windows were decoded; after's was asked to hear nothing.
        assert before["fresh"] + before["remembered"] > 0
        assert after == {"fresh": 0, "remembered": 0}
        assert (
            "- After reused who-spoke-when's hand-off from the Mac's cache for 4 of its 4 Clip plays, hearing nothing for "
            "them, and before for 0 of its 4; the rest played who-spoke-when and cached it.\n"
        ) in (run / "comparison.md").read_text()

    def test_a_translation_side_from_the_cache_reads_as_one_played_whole(self, tmp_path: Path) -> None:
        # Bob's first line is mumbled, so the reader is shown guesses, which the Session app puts in its Saved line;
        # Ann's last two lines are heard as another voice.
        # Its Phones answer timing checks after round trips of their own, so the session's clock moves at those moments.
        said = [*TAKING_TURNS[:1], replace(TAKING_TURNS[1], mumbled=True), *TAKING_TURNS[2:]]
        clips = {"turns-1": said, "alone-1": ANN_SPLIT}
        run, _ = a_run_and_its_sides(tmp_path, ENGLISH_TO_KOREAN, clips, BUBBLES, round_trips=(0.05, 0.3))

        assert hand_offs(run)["after"] == {"played": 0, "reused": 4}
        assert conditions_of(run, "after") == conditions_of(run, "before")
        before, after = (viewed_clips(run, side) for side in ("before", "after"))
        # Each Clip as the Viewer shows it: its Trace, what each Phone was sent and when, its Errors and its Clauses.
        assert after == before
        assert any(clip["trace"] for clip in after)
        assert "- Nothing moved.\n" in (run / "comparison.md").read_text()

    def test_a_change_outside_translation_remakes_the_hand_off(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, TRANSCRIPT)

        assert hand_offs(run) == {"before": {"played": 4, "reused": 0}, "after": {"played": 4, "reused": 0}}

    def test_a_run_again_reuses_the_hand_off_but_new_stored_model_outputs_remake_it(self, tmp_path: Path) -> None:
        clips = {"alone-1": ALONE}
        _, sides = a_run_and_its_sides(tmp_path, ENGLISH_TO_KOREAN, clips, BUBBLES)

        again = run_again(tmp_path, ENGLISH_TO_KOREAN, sides)
        # Her last line heard as another voice.
        heard_again(sides, tmp_path, {"alone-1": lines([("ann", "ann")] * 3 + [("ann", "ann-2")])})
        remade = run_again(tmp_path, ENGLISH_TO_KOREAN, sides)

        assert hand_offs(again) == {"before": {"played": 0, "reused": 2}, "after": {"played": 0, "reused": 2}}
        assert hand_offs(remade) == {"before": {"played": 2, "reused": 0}, "after": {"played": 0, "reused": 2}}

    def test_a_diarization_run_leaves_the_hand_off_a_translation_run_of_the_same_code_reuses(
        self, tmp_path: Path
    ) -> None:
        diarization, sides = a_run_and_its_sides(tmp_path, DIARIZATION, {"alone-1": ALONE, "turns-1": TAKING_TURNS})
        translation = run_again(tmp_path, ENGLISH_TO_KOREAN, sides)

        # A diarization side plays who-spoke-when, as it is what it measures, even with a hand-off cached.
        assert hand_offs(diarization) == {"before": {"played": 4, "reused": 0}, "after": {"played": 4, "reused": 0}}
        assert hand_offs(translation) == {"before": {"played": 0, "reused": 4}, "after": {"played": 0, "reused": 4}}

    def test_a_translation_side_from_a_diarization_runs_hand_off_reads_as_one_played_whole(
        self, tmp_path: Path
    ) -> None:
        # As in a side from the cache read whole: a mumbled line, a speaker split over two voices, and round trips.
        said = [*TAKING_TURNS[:1], replace(TAKING_TURNS[1], mumbled=True), *TAKING_TURNS[2:]]
        clips = {"turns-1": said, "alone-1": ANN_SPLIT}
        _, sides = a_run_and_its_sides(tmp_path / "diarized first", DIARIZATION, clips, round_trips=(0.05, 0.3))
        from_the_cache = run_again(tmp_path / "diarized first", ENGLISH_TO_KOREAN, sides)
        whole = a_run(tmp_path / "played whole", ENGLISH_TO_KOREAN, clips, round_trips=(0.05, 0.3))

        assert hand_offs(from_the_cache)["after"] == {"played": 0, "reused": 4}
        assert hand_offs(whole)["before"] == {"played": 4, "reused": 0}
        # Its Metrics, and each Clip as the Viewer shows it: its Trace, what each Phone was sent, its Errors and Clauses.
        assert conditions_of(from_the_cache, "after") == conditions_of(whole, "before")
        assert viewed_clips(from_the_cache, "after") == viewed_clips(whole, "before")
        assert any(clip["trace"] and clip["clauses"] for clip in viewed_clips(whole, "before"))


def no_translation(direction: TranslationDirection) -> TranslationBenchmark:
    raise AssertionError(f"a command it can't play makes no Translation benchmark, yet {direction} was made")


class TestTheCommand:
    @pytest.mark.parametrize("asked", [[], ["eng_Latn"], ["eng_Latn→kor_Hang"], ["diarization", "eng_Latn"], ["bench"]])
    def test_nothing_an_unknown_word_or_too_much_lists_the_four_commands_and_plays_nothing(
        self, tmp_path: Path, asked: list[str]
    ) -> None:
        with pytest.raises(Stopped) as stopped:
            command_asked(asked, a_material(tmp_path), no_translation)

        listed = str(stopped.value)
        for command in (
            "scripts/bench diarization",
            "scripts/bench translation <from>→<to>",
            "scripts/bench view <run>",
            "scripts/bench make-stored-model-outputs <code> [training]",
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
