"""The Benchmark, from the outside: a run, as scripts/bench diarization or translation <from>→<to> plays it, on a tiny Test
set each test makes for itself, with the Home shelf, the clock and the translator faked, and each Clip's Stored model
outputs heard by the Listener's fake from a script the test writes. Only what would cost money or mislead the comparison
the owner reads is tested; the Benchmark's figures themselves are judged, never tested."""

import asyncio
import hashlib
import io
import json
import multiprocessing
import re
import runpy
import subprocess
import time
import warnings
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile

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
    SHIPPED_CONFIG,
    Config,
    Stopped,
    TranslationBenchmark,
    TranslationDirection,
    Mac,
    StoredModelOutputsOnShelf,
    play,
    command_asked,
    fit_scorers,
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
# Where the shipped Config is kept among Voicewell's code.
SHIPPED_IN_THE_CODE = "src/voicewell/config.toml"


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
    # Each run's translator, standing in for Haiku, translating, in the order played.
    translators: list[FakeTranslator] = field(default_factory=list)
    # How many runs play on it at once.
    runs_at_once: int = 2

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

    def translation(self, direction: TranslationDirection, config: Config) -> TranslationBenchmark:
        haiku = FakeTranslator(self.clock, 0.0, in_hangul=self.in_hangul, model=config.translation.model)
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
    return Mac(shelf, tmp_path / "benchmark", SteppedClock(), 1)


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
    under, which sounds like nobody else's, so is a Voice of its own; when it starts, in seconds; whether the
    Listener's fake hears it at all; whether its Phones' Diarizers hear it as a second Local speaker of that name's;
    whose voice it sounds like, if not its own; and whether the Reference holds it, or it was heard but nobody said
    it."""

    speaker: str
    heard_as: str
    at: float
    heard: bool = True
    second_local_speaker: bool = False
    sounds_like: str | None = None
    said: bool = True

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
                    "condition": f"{len({line.speaker for line in said if line.said})} speakers heard by 2 phones",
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
                        if line.said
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
                heard_as=f"{line.heard_as} again" if line.second_local_speaker else None,
                sounds_like=line.sounds_like,
            )
            for line in clips[clip.name]
            if line.heard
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
        Mac(mac.shelf, mac.benchmark_folder, mac.clock, mac.runs_at_once),
        Conditions(mac.material, BUILDS, working_copy),
        playing.part,
        PlayedOn(git(working_copy, "rev-parse", "HEAD"), False),
        playing.config,
    )


# A Speaker talking alone, heard as one Voice.
ALONE = lines([("ann", "ann")] * 4)
# Two Speakers taking turns, each heard as a Voice of their own.
TWO_TAKING_TURNS = lines([("ann", "ann"), ("bob", "bob")] * 2)
# The Diarization benchmark's tiny Test set: enough Clips of two Speakers for each to be held out in turn.
TWO_CLIPS = {"two-1": TWO_TAKING_TURNS, "two-2": TWO_TAKING_TURNS}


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


class TestReportingDeletionsAndInsertions:
    def test_the_diarization_benchmark_reports_each_conditions_deletions_and_insertions_beside_the_last_kept_run(
        self, tmp_path: Path
    ) -> None:
        # Ann's second line is never heard, so a quarter of the words said are Deletions; and two lines nobody said are
        # heard well after the last, so words as many as half those said are Insertions.
        missing_a_line = [*TWO_TAKING_TURNS[:2], Line("ann", "ann", TWO_TAKING_TURNS[2].at, heard=False)]
        missing_a_line.append(TWO_TAKING_TURNS[3])
        missing_a_line += [Line("ann", "ann", 24.0, said=False), Line("bob", "bob", 28.0, said=False)]
        first, mac = a_run_and_its_mac(tmp_path, ("diarization",), {"two-1": missing_a_line, "two-2": missing_a_line})

        conditions = results_of(first)["conditions"]
        # Played heard by 1 Phone and by 2.
        assert len(conditions) == 2
        for condition in conditions:
            assert condition["Deletions"] == {"median": 0.25}
            assert condition["Insertions"] == {"median": 0.5}
            assert [clip["Deletions"] for clip in condition["clips"]] == [0.25, 0.25]
            assert [clip["Insertions"] for clip in condition["clips"]] == [0.5, 0.5]
        said = said_of(first)
        assert said.count("- Deletions: median 25%\n") == 2
        assert said.count("- Insertions: median 50%\n") == 2
        # The last kept run as if it had shown fewer words, and fewer wrongly.
        kept = results_of(first)
        kept["conditions"][0]["Deletions"] = {"median": 0.5}
        kept["conditions"][0]["Insertions"] = {"median": 0.25}
        (first / "results.json").write_text(json.dumps(kept))

        again = run_again(tmp_path, ("diarization",), mac)

        said = said_of(again)
        assert said.count("- Deletions: median 50% → 25%\n") == 1
        assert said.count("- Insertions: median 25% → 50%\n") == 1
        moved = [condition["moved"] for condition in comparison_of(again)["conditions"]]
        assert moved == [
            {
                "Deletions.median": {"last_run": 0.5, "this_run": 0.25},
                "Insertions.median": {"last_run": 0.25, "this_run": 0.5},
            }
        ]


class TestReportingTheWordErrorRate:
    def test_the_diarization_benchmark_reports_each_conditions_word_error_rate_pooled_over_its_clips(
        self, tmp_path: Path
    ) -> None:
        # One Clip says four lines but one is never heard and two nobody said are heard: three lines' words wrong. The
        # other says two lines, both heard right. Pooled, half the six lines' words are wrong, though the Clips' own
        # Word error rates are 75% and 0%.
        missing_a_line = [*TWO_TAKING_TURNS[:2], Line("ann", "ann", TWO_TAKING_TURNS[2].at, heard=False)]
        missing_a_line.append(TWO_TAKING_TURNS[3])
        missing_a_line += [Line("ann", "ann", 24.0, said=False), Line("bob", "bob", 28.0, said=False)]
        first, mac = a_run_and_its_mac(
            tmp_path, ("diarization",), {"two-1": missing_a_line, "two-2": TWO_TAKING_TURNS[:2]}
        )

        for condition in results_of(first)["conditions"]:
            assert condition["Word error rate"] == {"pooled": 0.5}
            assert [clip["Word error rate"] for clip in condition["clips"]] == [0.75, 0.0]
        assert said_of(first).count("- Word error rate: pooled 50%\n") == 2
        # The last kept run as if it had got fewer words wrong.
        kept = results_of(first)
        kept["conditions"][0]["Word error rate"] = {"pooled": 0.25}
        (first / "results.json").write_text(json.dumps(kept))

        again = run_again(tmp_path, ("diarization",), mac)

        assert said_of(again).count("- Word error rate: pooled 25% → 50%\n") == 1
        moved = [condition["moved"] for condition in comparison_of(again)["conditions"]]
        assert moved == [{"Word error rate.pooled": {"last_run": 0.25, "this_run": 0.5}}]


def a_learned_numbers_file(path: Path) -> Path:
    """A learned numbers' file at `path`, as scripts/fit-scorers writes it, holding each scorer with no numbers yet."""
    path.write_text(
        "from voicewell.transcript.voice_decision import VoiceDecisionNumbers\n"
        "from voicewell.transcript.word_scorer import WordScorerNumbers\n\n"
        "VOICE_DECISION = VoiceDecisionNumbers(\n)\n"
        "WORD_SCORER = WordScorerNumbers(\n)\n"
    )
    return path


class TestFittingTheScorers:
    def test_fit_scorers_writes_the_word_scorers_coefficients_beside_the_voice_decisions(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        mac = TheMac(shelf, a_two_phone_set(shelf, TWO_CLIPS, tmp_path / "a GPU"), tmp_path / "benchmark")
        written_to = a_learned_numbers_file(tmp_path / "learned_numbers.py")
        fitting = mac.asked(["fit-scorers", str(written_to)])
        assert isinstance(fitting, FitScorers)

        said = fit_scorers(
            Mac(shelf, mac.benchmark_folder, mac.clock, 1),
            mac.material,
            BUILDS,
            the_working_copy(tmp_path),
            written_to,
            fitting.config,
        )

        # The file, run, holds both scorers' numbers, each fitted.
        written = runpy.run_path(str(written_to))
        for name in ("WORD_SCORER", "VOICE_DECISION"):
            numbers = vars(written[name])
            assert numbers and any(value != 0 for value in numbers.values())
        assert "word scorer" in said

    def test_a_diarization_run_plays_each_clip_with_a_word_scorer_fitted_on_the_other_clips(
        self, tmp_path: Path
    ) -> None:
        run, _ = a_run_and_its_mac(tmp_path, ("diarization",), TWO_CLIPS)

        fits = results_of(run)["Cross-validation"]
        assert {play: fit["learned from"] for play, fit in fits.items()} == {
            "two-1, 1 phone": ["two-2"],
            "two-1, 2 phones": ["two-2"],
            "two-2, 1 phone": ["two-1"],
            "two-2, 2 phones": ["two-1"],
        }
        for fit in fits.values():
            assert fit["word scorer"] and all(isinstance(value, float) for value in fit["word scorer"].values())


class TestCountingVoiceChanges:
    def test_the_diarization_benchmark_counts_the_voice_changes_a_reader_sees_beside_the_last_kept_run(
        self, tmp_path: Path
    ) -> None:
        # Partway through, Ann is heard as a second Local speaker; in one Clip its first line sounds like Bob's, so it
        # is shown as his until she has said more.
        def late_split(sounds_like: str | None) -> list[Line]:
            return [
                *TWO_TAKING_TURNS[:2],
                Line("ann", "ann", 8.0, second_local_speaker=True, sounds_like=sounds_like),
                Line("ann", "ann", 12.0, second_local_speaker=True),
                Line("ann", "ann", 16.0, second_local_speaker=True),
            ]

        clips = {"two-1": late_split(None), "two-2": late_split(None), "two-3": late_split("bob")}
        first, mac = a_run_and_its_mac(tmp_path, ("diarization",), clips)

        for condition in results_of(first)["conditions"]:
            steady, also_steady, moved = (clip["Voice changes"] for clip in condition["clips"])
            assert steady == also_steady == 0 and moved >= 1
            assert condition["Voice changes"]["median"] == 0
        assert said_of(first).count("- Voice changes: median 0\n") == 2
        # The last kept run as if a Voice had changed in every Clip.
        kept = results_of(first)
        for condition in kept["conditions"]:
            condition["Voice changes"] = {"median": 1.0}
        (first / "results.json").write_text(json.dumps(kept))

        again = run_again(tmp_path, ("diarization",), mac)

        assert said_of(again).count("- Voice changes: median 1 → 0\n") == 2


class TestPlayingAConfig:
    def test_a_run_given_a_config_plays_it_keeps_it_in_its_run_folder_and_names_it(self, tmp_path: Path) -> None:
        config = a_config(tmp_path, "pause-0.5", line_pause_seconds="0.5")

        run, _ = a_run_and_its_mac(tmp_path, ("diarization", str(config)), TWO_CLIPS)

        assert (run / "config.toml").read_text() == config.read_text()
        assert "Played the Config pause-0.5.toml, not the shipped one." in said_of(run).splitlines()

    def test_a_run_given_no_config_plays_the_shipped_config(self, tmp_path: Path) -> None:
        run, _ = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})

        assert (run / "config.toml").read_text() == SHIPPED_CONFIG.read_text()
        assert "Played the shipped Config." in said_of(run).splitlines()

    def test_a_changed_words_and_lines_entry_remakes_training_examples_and_who_spoke_whens_hand_offs(
        self, tmp_path: Path
    ) -> None:
        _, diarizing = a_run_and_its_mac(tmp_path / "diarization", ("diarization",), TWO_CLIPS)
        _, translating = a_run_and_its_mac(tmp_path / "translation", ENGLISH_TO_KOREAN, {"alone-1": ALONE})

        diarized = run_again(
            tmp_path / "diarization",
            ("diarization", str(a_config(tmp_path, "pause-0.5", line_pause_seconds="0.5"))),
            diarizing,
        )
        translated = run_again(
            tmp_path / "translation",
            (*ENGLISH_TO_KOREAN, str(a_config(tmp_path, "pause-0.5", line_pause_seconds="0.5"))),
            translating,
        )

        assert results_of(diarized)["Training examples"] == {"made": 2, "reused": 0}
        assert results_of(translated)["Who-spoke-when's hand-offs"] == {"played": 2, "reused": 0}

    def test_a_changed_decoding_entry_decodes_every_window_afresh(self, tmp_path: Path) -> None:
        first, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})

        again = run_again(tmp_path, (*ENGLISH_TO_KOREAN, str(a_config(tmp_path, "beam-40", beam="40"))), mac)

        # Only what the run itself decoded before, for another Condition, is remembered: as much as the first run.
        assert results_of(first)["Decoding"]["fresh"]
        assert results_of(again)["Decoding"] == results_of(first)["Decoding"]

    def test_a_config_with_an_unknown_or_missing_entry_stops_the_run_naming_each(self, tmp_path: Path) -> None:
        mac = TheMac(FakeHomeShelf(SteppedClock()), "a test set", tmp_path / "benchmark")
        misspelt = a_config(tmp_path, "pause-0.5", line_pause_seconds="0.5")
        misspelt.write_text(misspelt.read_text().replace("line_pause_seconds", "line_paus_seconds"))

        with pytest.raises(Stopped) as stopped:
            mac.asked(("diarization", str(misspelt)))

        assert "words_and_lines.line_paus_seconds isn't an entry a Config holds" in str(stopped.value)
        assert "words_and_lines.line_pause_seconds is missing" in str(stopped.value)

    @pytest.mark.parametrize(
        ("section", "entry", "refused"),
        [
            ("words_and_lines", "drowned_nudge = 0.0", "words_and_lines.drowned_nudge isn't an entry"),
            ("words_and_lines", "words_remembered_seconds = 10.0", "words_remembered_seconds isn't an entry"),
            ("words_and_lines", "runner_up_texts = 4", "words_and_lines.runner_up_texts isn't an entry"),
            ("words_and_lines", "two_at_once_chance = 0.5", "words_and_lines.two_at_once_chance isn't an entry"),
            ("needs_a_word_scorer_refit", 'spot_seconds = "switched off"', "needs_a_word_scorer_refit isn't a section"),
        ],
    )
    def test_a_config_holding_a_deleted_word_scorer_entry_stops_the_run_naming_it(
        self, tmp_path: Path, section: str, entry: str, refused: str
    ) -> None:
        mac = TheMac(FakeHomeShelf(SteppedClock()), "a test set", tmp_path / "benchmark")
        holding = a_config(tmp_path, "holding")
        text = holding.read_text()
        if f"[{section}]" in text:
            text = text.replace(f"[{section}]\n", f"[{section}]\n{entry}\n")
        else:
            text += f"\n[{section}]\n{entry}\n"
        holding.write_text(text)

        with pytest.raises(Stopped) as stopped:
            mac.asked(("diarization", str(holding)))

        assert refused in str(stopped.value)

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

    def test_a_shipped_config_edited_outside_words_and_lines_reuses_training_examples_and_hand_offs(
        self, tmp_path: Path
    ) -> None:
        for checkout in ("diarization", "translation"):
            (tmp_path / checkout).mkdir()
            (the_working_copy(tmp_path / checkout) / SHIPPED_IN_THE_CODE).write_text(SHIPPED_CONFIG.read_text())
        _, diarizing = a_run_and_its_mac(tmp_path / "diarization", ("diarization",), TWO_CLIPS)
        _, translating = a_run_and_its_mac(tmp_path / "translation", ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        for checkout in ("diarization", "translation"):
            edited = the_working_copy(tmp_path / checkout) / SHIPPED_IN_THE_CODE
            text = re.sub(r"^bubble_pause_seconds = .*$", "bubble_pause_seconds = 1.2", edited.read_text(), flags=re.M)
            edited.write_text(f"# A note of the owner's.\n{text}")

        diarized = run_again(tmp_path / "diarization", ("diarization",), diarizing)
        translated = run_again(tmp_path / "translation", ENGLISH_TO_KOREAN, translating)

        assert results_of(diarized)["Training examples"] == {"made": 0, "reused": 2}
        assert results_of(translated)["Who-spoke-when's hand-offs"] == {"played": 0, "reused": 2}

    def test_a_config_with_an_entry_out_of_its_range_or_not_one_of_its_values_stops_the_run_naming_each(
        self, tmp_path: Path
    ) -> None:
        mac = TheMac(FakeHomeShelf(SteppedClock()), "a test set", tmp_path / "benchmark")
        mistyped = a_config(tmp_path, "mistyped", beam="0", line_pause_seconds="0.0", thinking='"disabeld"')

        with pytest.raises(Stopped) as stopped:
            mac.asked(("diarization", str(mistyped)))

        said = str(stopped.value)
        assert said.startswith("The Config mistyped.toml can't be played:")
        assert "words_and_lines.beam should be at least 1, not 0" in said
        assert "words_and_lines.line_pause_seconds should be over 0, not 0.0" in said
        assert "translation.thinking should be one of 'disabled', 'adaptive', not 'disabeld'" in said

    def test_a_config_switching_on_an_entry_that_is_switched_off_stops_the_run_saying_what_it_needs(
        self, tmp_path: Path
    ) -> None:
        mac = TheMac(FakeHomeShelf(SteppedClock()), "a test set", tmp_path / "benchmark")
        switched_on = a_config(tmp_path, "switched-on")
        text = switched_on.read_text()
        text = re.sub(r'^window_seconds = "switched off"$', "window_seconds = 3.0", text, flags=re.M)
        switched_on.write_text(text)

        with pytest.raises(Stopped) as stopped:
            mac.asked(("diarization", str(switched_on)))

        said = str(stopped.value)
        assert "needs_stored_model_outputs_remade.window_seconds is switched off" in said
        assert "it needs Stored model outputs remade" in said


def a_config_playing(tmp_path: Path, players: int, clips_at_once: int) -> Path:
    """A Config file in the test's folder: the shipped Config, its run played by `players`, each playing
    `clips_at_once` Clips at once."""
    file = tmp_path / f"players-{players}-{clips_at_once}.toml"
    shipped = SHIPPED_CONFIG.read_text()
    played = re.sub(r"^players = .*$", f"players = {players}", shipped, flags=re.M)
    played = re.sub(
        r"^clips_a_player_plays_at_once = .*$", f"clips_a_player_plays_at_once = {clips_at_once}", played, flags=re.M
    )
    file.write_text(played)
    return file


def played_at_once(*playing: Callable[[], Path]) -> list[Path]:
    """The run folder each of `playing` returns, every one started at once, each in a process of its own as
    scripts/bench plays it."""
    context = multiprocessing.get_context("fork")
    ends = [context.Pipe(duplex=False) for _ in playing]

    def played(each: Callable[[], Path], sent: Connection) -> None:
        sent.send(each())

    runs = [context.Process(target=played, args=(each, sent)) for each, (_, sent) in zip(playing, ends, strict=True)]
    # As the Benchmark forks its players: the test's idle threads hold no lock a run needs.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "This process .* is multi-threaded, use of fork", DeprecationWarning)
        for run in runs:
            run.start()
    folders = [got.recv() for got, _ in ends]
    for run in runs:
        run.join()
    return folders


class TestPlayingRunsAtOnce:
    def test_two_runs_started_at_once_each_finish_whole_in_their_own_folders_playing_their_own_configs(
        self, tmp_path: Path
    ) -> None:
        _, mac = a_run_and_its_mac(tmp_path, ("diarization",), TWO_CLIPS)
        low, high = (
            a_config(tmp_path, "pause-0.5", line_pause_seconds="0.5"),
            a_config(tmp_path, "pause-0.9", line_pause_seconds="0.9"),
        )

        first, second = played_at_once(
            lambda: run_again(tmp_path, ("diarization", str(low)), mac),
            lambda: run_again(tmp_path, ("diarization", str(high)), mac),
        )

        assert first != second
        assert (first / "config.toml").read_text() == low.read_text()
        assert (second / "config.toml").read_text() == high.read_text()
        assert (first / "comparison.json").exists() and (second / "comparison.json").exists()

    def test_runs_of_different_configs_each_reuse_their_own_training_examples(self, tmp_path: Path) -> None:
        _, mac = a_run_and_its_mac(tmp_path, ("diarization",), TWO_CLIPS)
        run_again(tmp_path, ("diarization", str(a_config(tmp_path, "pause-0.5", line_pause_seconds="0.5"))), mac)

        shipped_again = run_again(tmp_path, ("diarization",), mac)

        assert results_of(shipped_again)["Training examples"] == {"made": 0, "reused": 2}

    def test_two_runs_differing_only_in_players_find_the_same_figures(self, tmp_path: Path) -> None:
        one, mac = a_run_and_its_mac(tmp_path, ("diarization", str(a_config_playing(tmp_path, 1, 1))), TWO_CLIPS)

        many = run_again(tmp_path, ("diarization", str(a_config_playing(tmp_path, 3, 7))), mac)

        assert results_of(many)["conditions"] == results_of(one)["conditions"]
        assert "- Nothing moved.\n" in said_of(many)

    def test_a_run_past_the_cap_waits_for_a_turn_saying_whose_runs_it_waits_for(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _, mac = a_run_and_its_mac(tmp_path, ENGLISH_TO_KOREAN, {"alone-1": ALONE})
        mac.runs_at_once = 1
        runs_before = set((mac.benchmark_folder / "runs").iterdir())

        with ThreadPoolExecutor(1) as thread:
            with Mac(mac.shelf, mac.benchmark_folder, mac.clock, 1).turn("2026-01-01-0000-someone"):
                waiting = thread.submit(run_again, tmp_path, ENGLISH_TO_KOREAN, mac)
                said = ""
                for _ in range(600):
                    said += capsys.readouterr().out
                    if "Waiting" in said:
                        break
                    time.sleep(0.1)
                assert set((mac.benchmark_folder / "runs").iterdir()) == runs_before
            run = waiting.result()

        assert "Waiting for the run of 2026-01-01-0000-someone to end.\n" in said
        assert (run / "comparison.json").exists()
