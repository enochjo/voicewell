"""The Benchmark, from the outside: a run, as scripts/bench plays it, alone or in a Translation direction, on a tiny Test
set each test makes for itself, with the Home shelf, the clock and the translator faked, and each Clip's Stored model
outputs heard by the Listener's fake from a script the test writes. The Benchmark's figures themselves are judged,
never tested."""

import asyncio
import contextlib
import hashlib
import io
import json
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
    MakingStoredModelOutputs,
    TwoByTwo,
    Mac,
    StoredModelOutputsOnShelf,
    Stopped,
    run_two_by_two,
    directions_asked,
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


def committed(checkout: Path, code: str) -> str:
    """Commits code.py saying `code` and models.txt naming BUILDS in `checkout`, with the Benchmark's material for every
    language these tests play, and returns the commit. Its sides play the test's own material whatever the code's holds."""
    (checkout / "code.py").write_text(f"{code}\n")
    (checkout / "models.txt").write_text("\n".join(BUILDS) + "\n")
    shutil.rmtree(checkout / MATERIAL, ignore_errors=True)
    for language in LANGUAGES_IN_TESTS:
        (checkout / MATERIAL / language).mkdir(parents=True)
        (checkout / MATERIAL / language / "clips.json").write_text(json.dumps({"test": "the test's"}))
    git(checkout, "add", "--all")
    git(checkout, "commit", "--quiet", "--message", code)
    return git(checkout, "rev-parse", "HEAD")


def a_working_copy(tmp_path: Path) -> Path:
    """The working copy in the test's folder, made the first time it is asked for: on the branch "try-it", whose one
    commit, "after", split off main's "before". Each commit's code.py says which code it is, and its models.txt the
    builds of the models it hears with."""
    folder = tmp_path / "working copy"
    if not folder.exists():
        folder.mkdir()
        git(folder, "init", "--quiet", "--initial-branch", "main")
        (folder / ".gitignore").write_text(".venv/\n")
        committed(folder, "before")
        git(folder, "switch", "--quiet", "--create", "try-it")
        committed(folder, "after")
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
    is `benchmark_folder`. Notes each command played."""

    shelf: FakeHomeShelf
    fingerprint: str
    benchmark_folder: Path
    played: list[str] = field(default_factory=list)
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
    # What scripts/bench was given to name a Translation direction, if anything.
    asked: str | None = None

    def __post_init__(self) -> None:
        # English's Clips are the set the test made.
        language_material(
            self.benchmark_folder.parent, "eng_Latn", "clips", {"test": self.fingerprint, "training": None}
        )

    @property
    def material(self) -> BenchmarkMaterial:
        """The Benchmark's material the code of both sides reads: the test's own."""
        return a_material(self.benchmark_folder.parent)

    def two_by_two(self, fingerprint: str, builds: tuple[str, ...], checkout: Path | None = None) -> TwoByTwo:
        """The 2×2 as scripts/bench builds it in `checkout`, hearing with `builds`, Haiku answering
        `haiku_seconds` late on the Mac's clock, in Hangul after the change if `after_in_hangul`."""
        after = checkout is not None and (checkout / "code.py").read_text() == "after\n"
        haiku = FakeTranslator(self.clock, self.haiku_seconds, in_hangul=after and self.after_in_hangul)
        if checkout is not None:
            self.translators.append(haiku)
        if self.haiku_fails_with is not None:
            return TwoByTwo(
                self.material, builds, FailingHaiku(self.haiku_fails_with), haiku.sent, self.quality_estimator
            )
        if not self.haiku_held_for:
            return TwoByTwo(self.material, builds, haiku, haiku.sent, self.quality_estimator)
        slow = SlowHaiku(haiku, self.haiku_held_for)
        self.slow_haikus.append(slow)
        return TwoByTwo(self.material, builds, slow, haiku.sent, self.quality_estimator)

    def __call__(self, checkout: Path, asked: Sequence[str]) -> None:
        self.played.append(asked[0])
        builds = tuple((checkout / "models.txt").read_text().split("\n")[:-1])
        side(
            asked,
            Mac(self.shelf, self.benchmark_folder, self.clock),
            self.two_by_two(self.fingerprint, builds, checkout),
        )
        if self.before_untranslated and (checkout / "code.py").read_text() == "before\n":
            kept = Path(asked[-1]) / "results.json"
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

        said = hear_on_gpus([], a_mac(shelf, tmp_path), gpus)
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


def a_two_phone_set(shelf: FakeHomeShelf, clips: Mapping[str, Sequence[Line]], gpu: Path) -> str:
    """The fingerprint of a Test set kept on `shelf` as #958 keeps the Diarization benchmark's: each Clip by name, of
    its lines, heard by two Phones, phone-1 first, each hearing steady noise as loud as talk over the whole Clip, so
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
                    "round_trips": [0.0, 0.0],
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


def a_run(tmp_path: Path, clips: Mapping[str, Sequence[Line]], **knobs: Any) -> Path:
    """The run folder of the 2×2, as scripts/bench alone plays it, of a Test set of
    `clips` with their Stored model outputs, its sides played as `knobs` say."""
    run, _ = a_run_and_its_sides(tmp_path, clips, **knobs)
    return run


def a_run_and_its_sides(tmp_path: Path, clips: Mapping[str, Sequence[Line]], **knobs: Any) -> tuple[Path, Sides]:
    """As `a_run`, with the sides that played it."""
    shelf = FakeHomeShelf(SteppedClock())
    fingerprint = a_two_phone_set(shelf, clips, tmp_path / "a GPU")
    benchmark_folder = tmp_path / "benchmark"
    sides = Sides(shelf, fingerprint, benchmark_folder)
    for name, value in knobs.items():
        setattr(sides, name, value)
    two_by_two = sides.two_by_two(fingerprint, BUILDS)
    if sides.asked is not None:
        [direction] = directions_asked(sides.asked, sides.material)
        two_by_two = replace(two_by_two, direction=direction)
    run = run_two_by_two(
        Mac(shelf, benchmark_folder, sides.clock), two_by_two, Checkouts(a_working_copy(tmp_path), sides)
    )
    return run, sides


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


class TestARun:
    def test_a_run_plays_all_four_conditions_before_and_after(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        for played_by in ("before", "after"):
            played = conditions_of(run, played_by)
            assert list(played) == CONDITIONS
            assert [clip["name"] for clip in played["1 speaker heard by 1 phone"]["clips"]] == ["alone-1"]
            assert [clip["name"] for clip in played["2 speakers heard by 2 phones"]["clips"]] == ["turns-1"]
            assert json.loads((run / played_by / "results.json").read_text())["direction"] == "eng_Latn→kor_Hang"
            assert all(played[condition]["Latency"]["median_s"] == LATENCY for condition in CONDITIONS)
        said = (run / "comparison.md").read_text()
        assert all(f"**{condition}**" in said for condition in CONDITIONS)
        assert "English → Korean" in said

    def test_each_condition_holds_the_translation_metrics_per_clip_and_as_median_and_worst_leaving_out_haikus_wait(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, haiku_seconds=5.0)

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
            "  - alone-1: Coverage 100%; 1 speaker, 1 voice; Latency 3.12 s, worst 3.12 s; Normalized erasure 0; "
            "Quality estimate 0, worst 0\n"
        ) in said

    def test_a_slow_haiku_is_asked_for_more_clips_at_once_than_there_are_players(self, tmp_path: Path) -> None:
        # Each side plays 4 Clips, each saying words of its own, in 2 Conditions on 3 players; a Clip waiting on Haiku
        # holds no other up.
        clips = {f"says-{word}": [Line("ann", "ann", 0.0, words=(word,) * 6)] for word in LINE_WORDS[:4]}
        run, sides = a_run_and_its_sides(tmp_path, clips, haiku_held_for=4)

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
            a_run(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS}, haiku_fails_with=failure)

        assert str(stopped.value) == "Haiku couldn't be reached."

    def test_an_unchanged_after_shows_nothing_moved_and_asks_haiku_and_metricx_nothing_new(
        self, tmp_path: Path
    ) -> None:
        run, sides = a_run_and_its_sides(tmp_path, {"alone-1": ALONE})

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
        run = a_run(tmp_path, {"alone-1": said})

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
        run = a_run(tmp_path, {"alone-1": ALONE}, after_in_hangul=True)

        # The fake estimator's rule: every English word missing from the Hangul is the worst, 25.
        for played_by, estimate in (("before", 0.0), ("after", 25.0)):
            for name, played in conditions_of(run, played_by).items():
                [clip] = played["clips"]
                assert clip["Quality estimate"] == {"median": estimate, "worst": estimate}, name
                assert played["Quality estimate"] == {"median": estimate, "worst": estimate}, name
        said = (run / "comparison.md").read_text()
        assert "- Quality estimate: median 0 → 25, worst 0 → 25\n" in said
        assert "Quality estimate 0 → 25, worst 0 → 25\n" in said

    def test_a_speaker_split_over_two_voices_reads_the_share_in_the_bigger_as_coverage(self, tmp_path: Path) -> None:
        # Ann's last two lines of eight are heard as someone else's voice.
        run = a_run(tmp_path, {"alone-1": lines([("ann", "ann")] * 6 + [("ann", "ann-2")] * 2)})

        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            [clip] = conditions_of(run, "after")[condition]["clips"]
            # 18 s of her 24 s are in the Turns given her bigger voice.
            assert (clip["Coverage"], clip["speakers"], clip["voices"]) == (0.75, 1, 2)
        assert "  - alone-1: Coverage 75%; 1 speaker, 2 voices; Latency" in (run / "comparison.md").read_text()

    def test_two_speakers_held_by_one_voice_read_the_share_of_the_one_who_said_more_as_purity(
        self, tmp_path: Path
    ) -> None:
        # Bob's one line in four is heard in Ann's voice.
        run = a_run(tmp_path, {"turns-1": lines([("ann", "ann")] * 3 + [("bob", "ann")])})

        for condition in ("2 speakers heard by 1 phone", "2 speakers heard by 2 phones"):
            played = conditions_of(run, "after")[condition]
            [clip] = played["clips"]
            assert (clip["Purity"], clip["speakers"], clip["voices"]) == (0.75, 2, 1)
            assert played["Purity"] == {"median": 0.75, "minimum": 0.75}
        assert (
            "  - turns-1: Coverage 100%; Purity 75%; 2 speakers, 1 voice; Latency"
            in (run / "comparison.md").read_text()
        )

    def test_a_before_played_by_code_that_did_not_translate_shows_its_translation_metrics_as_none(
        self, tmp_path: Path
    ) -> None:
        run = a_run(tmp_path, {"alone-1": ALONE}, before_untranslated=True)

        said = (run / "comparison.md").read_text()
        assert "- Latency: median none → 3.12 s, worst none → 3.12 s\n" in said
        assert "- Normalized erasure: median none → 0, worst none → 0\n" in said
        assert "; Normalized erasure none → 0; Quality estimate none → 0, worst none → 0\n" in said
        moved = json.loads((run / "comparison.json").read_text())["conditions"][0]["moved"]
        assert moved["Latency.median_s"] == {"before": None, "after": LATENCY}

    def test_purity_is_absent_on_1_speaker_conditions(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        played = conditions_of(run, "after")
        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            assert "Purity" not in played[condition]
            assert all("Purity" not in clip for clip in played[condition]["clips"])
        said = (run / "comparison.md").read_text().split("**")
        alone = said[said.index("1 speaker heard by 1 phone") + 1] + said[said.index("1 speaker heard by 2 phones") + 1]
        assert "Purity" not in alone
        assert "Purity" in said[said.index("2 speakers heard by 1 phone") + 1]

    def test_a_1_phone_condition_plays_only_the_first_phone(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, {"alone-1": ALONE})

        viewed = json.loads((run / "after" / "viewer.json").read_text())
        heard_by = {clip["name"]: [phone["name"] for phone in clip["phones"]] for clip in viewed["clips"]}
        assert heard_by == {"alone-1, 1 phone": ["phone-1"], "alone-1, 2 phones": ["phone-1", "phone-2"]}

    def test_a_run_opens_in_the_viewer_with_a_square_for_each_condition_and_its_errors(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, {"alone-1": lines([("ann", "ann")] * 6 + [("ann", "ann-2")] * 2)})

        viewed = TestClient(viewer_page([str(run)], tmp_path / "runs")).get("/viewed").json()

        first = viewed["first_view"]
        assert [square["name"] for square in first["squares"]] == CONDITIONS[:2]
        assert [square["place"] for square in first["squares"]] == ["alone-1, 1 phone", "alone-1, 2 phones"]
        assert "Voice split" in {error["kind"] for error in viewed["errors"]}

    def test_a_run_opens_in_the_viewer_with_each_conditions_worst_estimated_clauses_first(self, tmp_path: Path) -> None:
        # Bob's first line is mumbled, so the reader is shown guesses the fake estimator scores worst, 25; each line,
        # its own Bubble, is a Clause of its own.
        said = [*TAKING_TURNS[:1], replace(TAKING_TURNS[1], mumbled=True), *TAKING_TURNS[2:]]
        run = a_run(tmp_path, {"turns-1": said})

        viewed = TestClient(viewer_page([str(run)], tmp_path / "runs")).get("/viewed").json()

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
        run = a_run(tmp_path, {"turns-1": TAKING_TURNS}, after_in_hangul=True)

        viewed = TestClient(viewer_page([str(run)], tmp_path / "runs")).get("/viewed").json()

        untranslated = [error for error in viewed["errors"] if error["kind"] == "Left untranslated"]
        assert [error["place"] for error in untranslated] == ["turns-1, 1 phone"] * 4 + ["turns-1, 2 phones"] * 4
        assert all(error["status"] == "fixed" and error["target"] == "kor_Hang" for error in untranslated)
        first = untranslated[0]
        # From its first word said until its translation reached the reader, once Bob began.
        assert (first["said"], first["from_s"], first["to_s"]) == (" ".join(LINE_WORDS), 0.0, 8.1)
        assert "APPLE" in first["before"] and "APPLE" not in first["after"]
        assert "Quality estimate over limit" not in {error["kind"] for error in viewed["errors"]}


class TestAnotherTranslationDirection:
    def test_a_language_alone_plays_english_into_it_and_keeps_no_before_for_the_direction(self, tmp_path: Path) -> None:
        run = a_run(tmp_path, {"alone-1": ALONE}, asked="zho_Hans")

        for played_by in ("before", "after"):
            assert json.loads((run / played_by / "results.json").read_text())["direction"] == "eng_Latn→zho_Hans"
        assert "English → Chinese" in (run / "comparison.md").read_text()
        assert not (tmp_path / "benchmark" / "before-sides").exists()

    @pytest.mark.parametrize(
        ("asked", "said"),
        [
            ("kor_Hang→zho_Hans", "Korean has no Clips to translate from yet"),
            ("xyz_Abcd", "scripts/bench doesn't know the language xyz_Abcd"),
            ("eng_Latn", "English → English"),
        ],
    )
    def test_a_direction_it_cant_play_stops_in_one_line(self, tmp_path: Path, asked: str, said: str) -> None:
        language_material(tmp_path, "eng_Latn", "clips", {"test": "a Test set"})

        with pytest.raises(Stopped) as stopped:
            directions_asked(asked, a_material(tmp_path))

        assert said in str(stopped.value) and "\n" not in str(stopped.value)
