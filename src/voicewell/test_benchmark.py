"""The Benchmark, from the outside: a run, as scripts/bench diarization or translation <from>→<to> plays it, on a tiny Test
set each test makes for itself, with the Home shelf, the clock and the translator faked, and each Clip's Stored model
outputs heard by the Listener's fake from a script the test writes. Only what would cost money is tested; the
Benchmark's figures are judged, never tested."""

import asyncio
import hashlib
import io
import json
import re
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
    SHIPPED_CONFIG,
    BenchmarkMaterial,
    Command,
    Conditions,
    Config,
    Mac,
    MakingStoredModelOutputs,
    Play,
    PlayedOn,
    StoredModelOutputsOnShelf,
    TranslationBenchmark,
    TranslationDirection,
    command_asked,
    hear,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_clips,
    play,
)
from voicewell.benchmark.parts.translation.quality_estimator.fake import FakeQualityEstimator
from voicewell.front_desk.renting import Card, CardPicker
from voicewell.front_desk.renting.runpod.fake import FakeRunPod
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.home_shelf.fake import FakeHomeShelf

# What a run of these tests reserves of the Mac's memory budget, in MB, for torch and the word lists' language model:
# its most resident memory, 653 MB under /usr/bin/time -l, less a bare pytest run's 42 MB.
MEMORY_MB = 610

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
    """The fingerprint of a Test set kept on `shelf` as the Benchmark's is, of `clips` by name, each in the Condition
    its name starts with: one Phone hearing 5 s of steady noise in a room where nobody talks, in English."""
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
BUBBLES = "src/voicewell/session/bubbles/__init__.py"
TRANSCRIPT = "src/voicewell/session/transcript/__init__.py"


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
    shelf `shelf` holding English's Test set, `fingerprint`."""

    shelf: FakeHomeShelf
    fingerprint: str
    benchmark_folder: Path
    # The Mac's one clock, which every run reads.
    clock: SteppedClock = field(default_factory=SteppedClock)
    # Each run's translator, standing in for Haiku, translating, in the order played.
    translators: list[FakeTranslator] = field(default_factory=list)

    def __post_init__(self) -> None:
        # English's Clips are the set the test made.
        language_material(self.benchmark_folder.parent, "eng_Latn", "clips", {"test": self.fingerprint})

    @property
    def material(self) -> BenchmarkMaterial:
        """The Benchmark's material every run reads: the test's own."""
        return a_material(self.benchmark_folder.parent)

    def asked(self, asked: Sequence[str]) -> Command:
        """What scripts/bench `asked` names."""
        return command_asked(asked, self.material, self.translation)

    def translation(self, direction: TranslationDirection, config: Config) -> TranslationBenchmark:
        haiku = FakeTranslator(self.clock, 0.0, model=config.translation.model)
        self.translators.append(haiku)
        return TranslationBenchmark(direction, haiku, haiku.sent, FakeQualityEstimator())


def results_of(run: Path) -> dict[str, Any]:
    results: dict[str, Any] = json.loads((run / "results.json").read_text())
    return results


def gpus_making_stored_outputs(
    tmp_path: Path,
    shelf: FakeHomeShelf,
    test_set: str,
    each_clip: timedelta = timedelta(0),
) -> tuple[FakeRunPod, MakingStoredModelOutputs]:
    """RunPod's fake with A5000s free, each GPU hearing nothing through the Listener's fake, each clip taking
    `each_clip`; and the make-stored-model-outputs command's way to rent them, sending a tiny checkout's code."""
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
        test_set, BUILDS, CardPicker(runpod, clock), {"TIGRIS_HOME_SECRET": "secret"}, checkout
    )
    return runpod, gpus


def a_mac(shelf: FakeHomeShelf, tmp_path: Path) -> Mac:
    return Mac(shelf, tmp_path / "benchmark", SteppedClock())


def usable(shelf: FakeHomeShelf, fingerprint: str, tmp_path: Path) -> list[str]:
    """The Clips of the set `fingerprint` with Stored model outputs that replay for today's models, in set order."""
    clips = kept_clips(fingerprint, shelf, tmp_path / "benchmark" / "test-sets")
    replaying = StoredModelOutputsOnShelf(a_mac(shelf, tmp_path), BUILDS).usable_of(clips)
    return [clip.name for clip in clips if clip.name in replaying]


def numbered(condition: str, numbers: range) -> list[str]:
    return [f"{condition}-{number}" for number in numbers]


# Each line of a tiny Clip is six words, half a second each, and its Clip ends in quiet, so its last words are heard.
LINE_WORDS = ("apple", "banana", "cherry", "dates", "elder", "figs")
QUIET_AT_THE_END_SECONDS = 5.0


@dataclass(frozen=True)
class Line:
    """A line of a tiny Clip: who says it, and when it starts, in seconds."""

    speaker: str
    at: float

    @property
    def end(self) -> float:
        return self.at + len(LINE_WORDS) * WORD_SECONDS


def a_two_phone_set(
    shelf: FakeHomeShelf,
    clips: Mapping[str, Sequence[Line]],
    gpu: Path,
) -> str:
    """The fingerprint of a Test set kept on `shelf`: each Clip of its lines, heard by two Phones over
    talk-loud noise, in a Condition named by its Speakers, with its Stored model outputs heard on a GPU in `gpu`."""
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
                line.speaker,
                line.at,
                " ".join(LINE_WORDS),
                heard_by={"phone-1": 0.1, "phone-2": 0.1},
            )
            for line in clips[clip.name]
        ]
        hear(shelf, clip, FakeListener(script, BUILDS), A5000)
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
        playing.config,
    )


# A Speaker talking alone, a line every 4 seconds from the start.
ALONE = [Line("ann", number * 4.0) for number in range(4)]


def a_config(tmp_path: Path, name: str, **entries: str) -> Path:
    """A Config file named `name` in the test's folder, as the owner makes one for a run: the shipped Config, each of
    `entries` written as given."""
    file = tmp_path / f"{name}.toml"
    text = SHIPPED_CONFIG.read_text()
    for entry, value in entries.items():
        text = re.sub(rf"^{entry} = .*$", f"{entry} = {value}", text, flags=re.M)
    file.write_text(text)
    return file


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


class TestPlayingAConfig:
    def test_a_config_changing_what_haiku_is_sent_asks_afresh_only_what_no_run_asked_before(
        self, tmp_path: Path
    ) -> None:
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        other_model = run_again(
            tmp_path, (*ENGLISH_TO_KOREAN, str(a_config(tmp_path, "another-haiku", model='"another-haiku"'))), mac
        )
        shipped_again = run_again(tmp_path, ENGLISH_TO_KOREAN, mac)

        asked = {run: results_of(run)["Translation requests"] for run in (first, other_model, shipped_again)}
        # Another model is asked everything the first run asked; the shipped Config's model, again, nothing.
        assert asked[other_model] == asked[first] and asked[first]["fresh"] > 0
        assert asked[shipped_again]["fresh"] == 0
        assert [len(translator.requests) > 0 for translator in mac.translators] == [True, True, False]
