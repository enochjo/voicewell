"""The Benchmark, from the outside: a run, as scripts/bench diarization or translation <from>→<to> plays it, on a tiny Test
set each test makes for itself, with the Home shelf, the clock and the translator faked, and each Clip's Stored model
outputs heard by the Listener's fake from a script the test writes. Only what would cost money or mislead the comparison
the owner reads is tested; the Benchmark's figures themselves are judged, never tested."""

import asyncio
import hashlib
import io
import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

# The Benchmark's interface offers its commands with their outside systems handed in (see `voicewell.benchmark`), so
# these tests enter where scripts/bench does.
from voicewell.benchmark import (
    BenchmarkMaterial,
    Command,
    Conditions,
    MakingStoredModelOutputs,
    Play,
    PlayedOn,
    TranslationBenchmark,
    TranslationDirection,
    Mac,
    StoredModelOutputsOnShelf,
    play,
    command_asked,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_clips,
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


def committed(checkout: Path, code: str) -> str:
    """Commits code.py saying `code` in `checkout`, and returns the commit."""
    (checkout / "code.py").write_text(f"{code}\n")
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
class TheMac:
    """The Mac each run of a test plays on, as scripts/bench would, its Benchmark folder `benchmark_folder` and its Home
    shelf `shelf` holding English's Test set, `fingerprint`; with what the next run's Haiku and MetricX do."""

    shelf: FakeHomeShelf
    fingerprint: str
    benchmark_folder: Path
    # Whether Haiku translates into Hangul, so its Korean no longer matches the English; and the Quality estimator
    # standing in for MetricX.
    in_hangul: bool = False
    quality_estimator: FakeQualityEstimator = field(default_factory=FakeQualityEstimator)
    # The Mac's one clock, which every run reads.
    clock: SteppedClock = field(default_factory=SteppedClock)
    # Each run's translator, standing in for Haiku, guessing each "…" and translating, in the order played.
    translators: list[FakeTranslator] = field(default_factory=list)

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
        haiku = FakeTranslator(self.clock, 0.0, in_hangul=self.in_hangul)
        self.translators.append(haiku)
        return TranslationBenchmark(direction, haiku, haiku.sent, self.quality_estimator)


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

    @property
    def end(self) -> float:
        return self.at + len(LINE_WORDS) * WORD_SECONDS


def lines(speakers: Sequence[tuple[str, str]]) -> list[Line]:
    """A line for each of `speakers`, a Speaker and the name heard, one every 4 seconds from the start."""
    return [Line(speaker, heard_as, number * 4.0) for number, (speaker, heard_as) in enumerate(speakers)]


def a_two_phone_set(
    shelf: FakeHomeShelf,
    clips: Mapping[str, Sequence[Line]],
    gpu: Path,
) -> str:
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
                " ".join(LINE_WORDS),
                heard_by={"phone-1": 0.1, "phone-2": 0.1},
            )
            for line in clips[clip.name]
        ]
        StoredModelOutputsOnShelf(shelf, BUILDS).hear(clip, FakeListener(script, BUILDS), A5000)
    return fingerprint


# scripts/bench's translation part, as these tests ask for it.
ENGLISH_TO_KOREAN = ("translation", "eng_Latn→kor_Hang")


def a_run_and_its_mac(tmp_path: Path, asked: Sequence[str], clips: Mapping[str, Sequence[Line]]) -> tuple[Path, TheMac]:
    """The run folder of the 2×2, as scripts/bench `asked` plays it, of a Test set of `clips` with their Stored model
    outputs, on a Mac that has kept no run; and that Mac."""
    shelf = FakeHomeShelf(SteppedClock())
    fingerprint = a_two_phone_set(shelf, clips, tmp_path / "a GPU")
    mac = TheMac(shelf, fingerprint, tmp_path / "benchmark")
    return run_again(tmp_path, asked, mac), mac


def run_again(tmp_path: Path, asked: Sequence[str], mac: TheMac) -> Path:
    """The run folder of the 2×2, as scripts/bench `asked` plays it again on `mac`, from the working copy unchanged."""
    playing = mac.asked(asked)
    assert isinstance(playing, Play)
    working_copy = the_working_copy(tmp_path)
    return play(
        Mac(mac.shelf, mac.benchmark_folder, mac.clock),
        Conditions(mac.material, BUILDS, working_copy),
        playing.part,
        PlayedOn(git(working_copy, "rev-parse", "HEAD"), False),
    )


# A Speaker talking alone, heard as one Voice.
ALONE = lines([("ann", "ann")] * 4)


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


class TestComparingWithTheLastKeptRun:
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
