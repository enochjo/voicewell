"""The Benchmark, from the outside: a run, as scripts/bench plays it alone or with a Translation plan, on a tiny Test
set each test makes for itself, with the Home shelf, the clock and the translator faked, and each Clip's Stored model
outputs heard by the Listener's fake from a script the test writes. The Benchmark's figures themselves are judged,
never tested."""

import asyncio
import hashlib
import io
import json
import zipfile
import re
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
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
    Diarization,
    Labelling,
    Mac,
    StoredModelOutputsOnShelf,
    Translation,
    diarization_benchmark,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_clips,
    label_meetings,
    side,
    translation_benchmark,
    viewer_page,
)
from voicewell.benchmark.translation.quality_estimator.fake import FakeQualityEstimator
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.claude_code import ClaudeCode, Ran
from voicewell.claude_code.fake import FakeStarter, Started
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
    of steady noise. The set's record names no spoken languages, as English's Training set's names none."""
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
    """The Benchmark's material in the test's folder, made by hand: English said, with its Test meetings, kept labels and
    Test set where a test made them, and English → Korean's Quality estimate limit, a Quality estimate of 5.0."""
    folder = tmp_path / "material"
    pair = folder / "eng_Latn-kor_Hang" / "pair.json"
    pair.parent.mkdir(parents=True, exist_ok=True)
    pair.write_text(json.dumps({"quality_estimate_limit": 5.0}))
    return BenchmarkMaterial(folder)


def spoken_material(tmp_path: Path, code: str, kind: str, kept: dict[str, Any]) -> None:
    """Keeps `kept` as the spoken language `code`'s material of `kind`, "meetings" or "clips", in the test's folder."""
    file = tmp_path / "material" / code / f"{kind}.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(kept))


def a_plan(benchmark_folder: Path, settings: str, name: str = "2026-12-14-0930-short-replies") -> Path:
    """A plan the agent wrote in the Mac's Benchmark folder, with `settings` as its settings block."""
    plan = benchmark_folder / "plans" / f"{name}.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(
        f"---\n{settings}\n---\n\n# Do short replies show sooner?\n\n"
        "**What is tested and why.** Short replies, as the change is about them.\n\n"
        "**What to look at.** Latency on the picked short replies, and plain turns beside them.\n\n"
        "**Not tested.** Translation.\n"
    )
    return plan


def git(checkout: Path, *arguments: str) -> str:
    """What git prints, run in `checkout` with `arguments`, as a person committing there would run it."""
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(
        ["git", *identity, *arguments], cwd=checkout, capture_output=True, text=True, check=True
    ).stdout.strip()


# The Benchmark's material, as code keeps it.
MATERIAL = "src/voicewell/benchmark/material"
# Every spoken language these tests play, each of which committed code has Test meetings and clips of.
SPOKEN_IN_TESTS = ("eng_Latn", "kor_Hang", "spa_Latn", "fra_Latn", "khm_Khmr")


def committed(checkout: Path, code: str) -> str:
    """Commits code.py saying `code` and models.txt naming BUILDS in `checkout`, with the Benchmark's material for every
    language these tests play, and returns the commit. Its sides play the test's own material whatever the code's holds."""
    (checkout / "code.py").write_text(f"{code}\n")
    (checkout / "models.txt").write_text("\n".join(BUILDS) + "\n")
    shutil.rmtree(checkout / MATERIAL, ignore_errors=True)
    for spoken in SPOKEN_IN_TESTS:
        (checkout / MATERIAL / spoken).mkdir(parents=True)
        (checkout / MATERIAL / spoken / "clips.json").write_text(json.dumps({"test": "the test's"}))
        (checkout / MATERIAL / spoken / "meetings.json").write_text(json.dumps({"test": ["the test's"]}))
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
class Sides:
    """Plays the Benchmark's side command as scripts/bench would in a checkout, but in this process, the checkout's code
    being only what this test committed: hearing with the models its models.txt names, on a Mac whose Benchmark folder
    is `benchmark_folder`. Notes each command played."""

    shelf: FakeHomeShelf
    fingerprint: str
    benchmark_folder: Path
    played: list[str] = field(default_factory=list)
    # How long Haiku takes to answer, in seconds on the Mac's clock; whether the code after the change translates into
    # Hangul, so its Korean no longer matches the English; the Quality estimator standing in for MetricX; and how many
    # Translation requests each side's Haiku answers before failing every one.
    haiku_seconds: float = 0.0
    after_in_hangul: bool = False
    haiku_answers: int | None = None
    quality_estimator: FakeQualityEstimator = field(default_factory=FakeQualityEstimator)
    # Each Translation side played's translator, standing in for Haiku, in the order played.
    haiku: list[FakeTranslator] = field(default_factory=list)
    # The Mac's one clock, which the run and both its sides read.
    clock: SteppedClock = field(default_factory=SteppedClock)
    # What guesses each "…" on a Diarization side, standing in for Haiku: one for the whole run, so every side asks it.
    guesser: FakeTranslator | None = None

    def __post_init__(self) -> None:
        # English's Clips are the set the test made.
        spoken_material(self.benchmark_folder.parent, "eng_Latn", "clips", {"test": self.fingerprint, "training": None})

    @property
    def material(self) -> BenchmarkMaterial:
        """The Benchmark's material the code of both sides reads: the test's own."""
        return a_material(self.benchmark_folder.parent)

    def diarization(self, fingerprint: str, builds: tuple[str, ...]) -> Diarization:
        """The Diarization benchmark as scripts/bench builds it, hearing with `builds`."""
        if self.guesser is None:
            self.guesser = FakeTranslator(self.clock, 0)
        return Diarization(self.material, builds, self.guesser, self.guesser.sent)

    def translation(self, clock: SteppedClock, checkout: Path | None = None) -> Translation:
        """The Translation benchmark as scripts/bench builds it in `checkout`, Haiku translating on `clock`."""
        after = checkout is not None and (checkout / "code.py").read_text() == "after\n"
        haiku = FakeTranslator(clock, self.haiku_seconds, in_hangul=after and self.after_in_hangul)
        haiku.answers_left = self.haiku_answers
        return Translation(self.material, haiku, haiku.sent, self.quality_estimator)

    def __call__(self, checkout: Path, asked: Sequence[str]) -> None:
        self.played.append(asked[0])
        clock = self.clock
        builds = tuple((checkout / "models.txt").read_text().split("\n")[:-1])
        translation = self.translation(clock, checkout)
        assert isinstance(translation.translator, FakeTranslator)
        self.haiku.append(translation.translator)
        side(
            asked,
            Mac(self.shelf, self.benchmark_folder, clock),
            (self.diarization(self.fingerprint, builds), translation),
        )


def read(
    plan: Path, shelf: FakeHomeShelf, fingerprint: str, benchmark_folder: Path, sides: Sides | None = None
) -> Path:
    """The folder of the one Language pair of `plan`'s run, as `read_run` plays it, holding its two sides."""
    [pair] = [
        folder for folder in read_run(plan, shelf, fingerprint, benchmark_folder, sides).iterdir() if folder.is_dir()
    ]
    return pair


def read_run(
    plan: Path, shelf: FakeHomeShelf, fingerprint: str, benchmark_folder: Path, sides: Sides | None = None
) -> Path:
    """The run folder of the Translation plan `plan`, as scripts/bench plays it, on a Mac whose Benchmark folder is
    `benchmark_folder`, from the Test set `fingerprint` on `shelf`, asked from the working copy beside that folder,
    its sides played by `sides`: a folder for each of its Language pairs."""
    sides = sides or Sides(shelf, fingerprint, benchmark_folder)
    clock = sides.clock
    return translation_benchmark(
        plan,
        Mac(shelf, benchmark_folder, clock),
        sides.translation(clock),
        Checkouts(a_working_copy(benchmark_folder.parent), sides),
    )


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


# The meaning labels Opus decides, written by hand, and the file in the test's folder the labelling command keeps
# English's in.
MEANING = ("name", "number", "question", "half sentence", "idiom", "points back", "turns on one word")

# A meeting's turn, as AMI keeps it: its speaker's letter, when it starts and ends, and its words, spread evenly.
type AmiTurn = tuple[str, float, float, str]


def ami_transcripts(benchmark_folder: Path, meetings: Mapping[str, Sequence[AmiTurn]]) -> None:
    """A tiny copy of AMI's transcripts on the Mac, holding `meetings`, as AMI's own zip lays them out, and English's
    Test meetings in the Benchmark's material beside the Mac's Benchmark folder: all of them."""
    spoken_material(benchmark_folder.parent, "eng_Latn", "meetings", {"source": "ami", "test": list(meetings)})
    files: dict[str, str] = {}
    for meeting, turns in meetings.items():
        for letter in sorted({turn[0] for turn in turns}):
            words: list[str] = []
            segments: list[str] = []
            number = 0
            for speaker, start, end, said in turns:
                if speaker != letter:
                    continue
                spoken = said.split()
                each = (end - start) / len(spoken)
                first = number
                for place, word in enumerate(spoken):
                    words.append(
                        f'<w nite:id="{meeting}.{letter}.words{number}" starttime="{start + place * each:.3f}" '
                        f'endtime="{start + (place + 1) * each:.3f}">{word}</w>'
                    )
                    number += 1
                # AMI marks a sentence's end as a word of its own, which is no word said.
                words.append(f'<w nite:id="{meeting}.{letter}.words{number}" punc="true">.</w>')
                number += 1
                href = f"{meeting}.{letter}.words.xml#id({meeting}.{letter}.words{first})..id({meeting}.{letter}.words{number - 2})"
                segments.append(
                    f'<segment nite:id="{meeting}.{letter}.seg{len(segments)}"><nite:child href="{href}"/></segment>'
                )
            root = '<nite:root xmlns:nite="http://nite.sourceforge.net/">'
            files[f"words/{meeting}.{letter}.words.xml"] = f"{root}{''.join(words)}</nite:root>"
            files[f"segments/{meeting}.{letter}.segments.xml"] = f"{root}{''.join(segments)}</nite:root>"
    (benchmark_folder / "sources" / "ami").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(benchmark_folder / "sources" / "ami" / "ami_public_manual_1.6.2.zip", "w") as kept:
        for name, text in files.items():
            kept.writestr(name, text)


def claude_code_printed(form: Any, *, dollars: float = 0.25, cut_off: bool = False) -> Ran:
    """What Claude Code prints when Opus fills in `form`; cut off at its longest, it holds none."""
    printed = {"type": "result", "is_error": False, "total_cost_usd": dollars, "result": json.dumps(form)}
    printed |= {"stop_reason": "max_tokens"} if cut_off else {"stop_reason": "tool_use", "structured_output": form}
    return Ran(0, json.dumps(printed))


WHOLE = "whole"
LOGGED_IN = Ran(0, json.dumps({"loggedIn": True, "authMethod": "claude.ai"}))


@dataclass
class Opus:
    """Opus as the Claude Code fake answers for it, labelling: a turn carries each meaning label it names, its spaces
    as hyphens, as "an idiom here" carries idiom. A test may set `spoiled`, replies to give, in order, before answering
    whole ones, WHOLE among them standing for a whole one."""

    spoiled: list[Ran | str | None] = field(default_factory=list)
    asked: list[dict[str, Any]] = field(default_factory=list)
    # How Claude Code says it is logged in.
    logged_in: Ran = LOGGED_IN

    def __call__(self, started: Started) -> Ran | None:
        if started.command[:3] == ("claude", "auth", "status"):
            return self.logged_in
        asked = json.loads(started.given)
        self.asked.append(asked)
        if self.spoiled and (spoiled := self.spoiled.pop(0)) != WHOLE:
            assert not isinstance(spoiled, str)
            return spoiled
        return claude_code_printed({"turns": [labelled_by_opus(turn) for turn in asked["turns"]]})


def labelled_by_opus(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "turn": turn["turn"],
        "labels": [label for label in MEANING if label.replace(" ", "-") in turn["said"].rstrip(".?").split()],
    }


def labelling(tmp_path: Path, opus: Opus, meetings: tuple[str, ...]) -> tuple[Labelling, FakeStarter]:
    """The labelling command as scripts/bench label eng_Latn builds it, English's Test meetings being `meetings`,
    keeping its labels in the test's copy of the Benchmark's material."""
    spoken_material(tmp_path, "eng_Latn", "meetings", {"source": "ami", "test": list(meetings)})
    starter = FakeStarter()
    starter.answering = opus
    environment = {"ANTHROPIC_API_KEY": "the API key", "PATH": "/usr/bin"}
    return Labelling("eng_Latn", ClaudeCode(starter, environment), a_material(tmp_path)), starter


def labelled(tmp_path: Path, meetings: tuple[str, ...]) -> None:
    """`meetings`, kept on the Mac in the test's folder, labelled by an Opus of their own."""
    label_meetings(a_mac(FakeHomeShelf(SteppedClock()), tmp_path), labelling(tmp_path, Opus(), meetings)[0])


def exchanges(count: int, numbered_from: int = 0) -> list[AmiTurn]:
    """`count` exchanges, one every 6 s: A's plain turn, B's short reply "yes", then C's plain turn, each plain turn
    ending in its speaker's letter and the exchange's number, the first numbered `numbered_from`."""
    turns: list[AmiTurn] = []
    for number in range(count):
        at, named = 6.0 * number, numbered_from + number
        turns += [("A", at, at + 1.5, f"apple banana a{named}"), ("B", at + 2, at + 2.5, "yes")]
        turns.append(("C", at + 3, at + 4.5, f"dates elder c{named}"))
    return turns


def labelled_meetings(shelf: FakeHomeShelf, tmp_path: Path, meetings: Mapping[str, Sequence[AmiTurn]]) -> Sides:
    """`meetings` kept on the Mac as AMI keeps them, their meaning labels made, and sides playing them."""
    ami_transcripts(tmp_path / "benchmark", meetings)
    labelled(tmp_path, tuple(meetings))
    return Sides(shelf, "no Test set", tmp_path / "benchmark")


# A Translation plan: its benchmark, labels and how many utterances to pick, and nothing else.
TRANSLATION = "benchmark: translation\nlanguages: eng_Latn → kor_Hang\nlabels: [short reply]\nutterances: 100"


def a_translation_run(tmp_path: Path, **sides: Any) -> Path:
    """The run folder of a Translation plan picking 100 short replies from two meetings of 50 exchanges,
    its sides played as `sides` say."""
    shelf = FakeHomeShelf(SteppedClock())
    played = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
    for name, value in sides.items():
        setattr(played, name, value)
    return read(a_plan(tmp_path / "benchmark", TRANSLATION), shelf, "no Test set", tmp_path / "benchmark", played)


class TestATranslationRun:
    def test_every_utterance_played_is_scored_by_latency_erasure_and_quality_estimate_kept_stretch_by_stretch(
        self, tmp_path: Path
    ) -> None:
        run = a_translation_run(tmp_path)

        results = results_of(run)
        first = results["stretches"][0]
        assert where(first) == ("EN2001a", 0.0, 4.0, [1])
        # The utterances around each picked utterance are scored too: A's before it and C's, begun before its Bubble closed.
        said = {
            word for stretch in results["stretches"] for c in stretch["first_clauses"] for word in c["said"].split()
        }
        assert {"apple", "banana", "yes", "dates", "elder"} <= said
        assert all(clause["read"] == f"[kor_Hang] {clause['said'].upper()}" for clause in first["first_clauses"])
        assert first["final_clauses"] == [
            {key: clause[key] for key in ("said", "read", "quality_estimate")} for clause in first["first_clauses"]
        ]
        assert first["characters_taken_back"] == 0
        assert first["characters_shown"] == sum(
            len(clause["read"].replace(" ", "")) for clause in first["first_clauses"]
        )
        assert results["Erasure"] == {"per_100_characters": 0.0}
        assert results["Quality estimate"] == {"first": 0.0, "final": 0.0}
        # Each word is final 2.1 s after said, handed to the Bubbles at the next beat, 2.25 s, and the translator's
        # answer shows a beat later.
        assert results["Latency"] == {"median_s": 2.5, "slowest_s": 2.5}
        assert results["Translation requests"]["requests"] > 0
        assert results["Played"] == {"seconds": 400.0}

    def test_latency_leaves_out_the_time_haiku_takes_to_answer(self, tmp_path: Path) -> None:
        run = a_translation_run(tmp_path, haiku_seconds=5.0)

        # Before sent Haiku fresh Translation requests; after's were all remembered from before's.
        results = json.loads((run / "before" / "results.json").read_text())
        assert results["Latency"] == {"median_s": 2.5, "slowest_s": 2.5}
        # Haiku's waits still took their time on the Mac.
        assert results["took_seconds"] >= 5.0 * results["Translation requests"]["fresh"] > 0

    def test_korean_that_strays_from_its_english_moves_the_quality_estimate_up(self, tmp_path: Path) -> None:
        run = a_translation_run(tmp_path, after_in_hangul=True)

        before = json.loads((run / "before" / "results.json").read_text())
        assert before["Quality estimate"] == {"first": 0.0, "final": 0.0}
        after = results_of(run)["Quality estimate"]
        # Every word in Hangul misses its English, but for each "…" and figure, which stay as they were.
        assert 20.0 < after["first"] == after["final"] < 25.0
        said = (run / "comparison.md").read_text()
        assert f"- Quality estimate, initial: 0 → {round(after['first'], 2):g} (+" in said
        assert "- Latency, median: 2.5 s → 2.5 s (0 s), within noise (chance alone: 0 to 0)." in said


def where(stretch: dict[str, Any]) -> tuple[str, float, float, list[int]]:
    """Where a stretch kept in results.json was played: its meeting, from and to, and the utterances picked in it."""
    return stretch["meeting"], stretch["from_s"], stretch["to_s"], stretch["utterances"]


# A Translation figure's line in comparison.md: its name, before → after with the difference, its mark and its range.
FIGURE_LINE = re.compile(
    r"^- (?P<name>[^:]+): (?P<before>\S+)(?: s)? → (?P<after>\S+)(?: s)? \((?P<difference>[^)]+)\), "
    r"(?P<mark>within|beyond) noise \(chance alone: (?P<low>\S+) to (?P<high>\S+)\)\.$",
    re.MULTILINE,
)


def figure_lines(run: Path) -> dict[str, dict[str, str]]:
    """Each Translation figure's line in a run's comparison.md, its parts by name, by the figure's name."""
    return {line["name"]: line.groupdict() for line in FIGURE_LINE.finditer((run / "comparison.md").read_text())}


class TestTheNoiseMarks:
    def test_a_change_the_translator_makes_on_every_utterance_is_marked_beyond_noise(self, tmp_path: Path) -> None:
        run = a_translation_run(tmp_path, after_in_hangul=True)

        lines = figure_lines(run)
        assert set(lines) == {
            "Latency, median",
            "Latency, slowest 1 in 10",
            "Erasure, characters taken back per 100 shown",
            "Quality estimate, initial",
            "Quality estimate, final",
        }
        for name in ("Quality estimate, initial", "Quality estimate, final"):
            assert lines[name]["mark"] == "beyond", lines[name]
            assert lines[name]["difference"].startswith("+")
            assert 0 < float(lines[name]["low"]) <= float(lines[name]["high"])
        assert lines["Latency, median"]["mark"] == "within"

    def test_an_unchanged_after_shows_no_moved_figure(self, tmp_path: Path) -> None:
        run = a_translation_run(tmp_path)

        lines = figure_lines(run)
        assert len(lines) == 5
        assert all(line["mark"] == "within" and line["before"] == line["after"] for line in lines.values())
        assert "- No other figure moved." in (run / "comparison.md").read_text()


def a_kept_translation_run(runs: Path, clauses: Mapping[str, Sequence[dict[str, Any]]]) -> str:
    """The name of a Translation run kept in `runs` whose sides each played one stretch, EN2002a from 1530 s to 1550 s,
    holding the Clauses `clauses` gives that side, English → Korean."""
    run = runs / "2026-12-14-0930-kept"
    for played, kept in clauses.items():
        stretch = {
            "place": "EN2002a 1530",
            "meeting": "EN2002a",
            "from_s": 1530.0,
            "to_s": 1550.0,
            "utterances": [510],
            "clauses": [
                {
                    "spoken": "eng_Latn",
                    "said": each["english"],
                    "said_s": each["said_s"],
                    "readings": [
                        {
                            "language": "kor_Hang",
                            "text": each["korean"],
                            "shown_s": each["shown_s"],
                            "latency_s": each["latency_s"],
                            "quality_estimate": each["quality_estimate"],
                        }
                    ],
                }
                for each in kept
            ],
            "readers": [{"spoken": "eng_Latn", "reading": "kor_Hang", "received": []}],
        }
        (run / played).mkdir(parents=True)
        (run / played / "results.json").write_text(
            json.dumps({"benchmark": "translation", "languages": "eng_Latn → kor_Hang", "stretches": []})
        )
        (run / played / "viewer.json").write_text(
            json.dumps({"layout": 14, "plan": "kept", "started": "2026-12-14T09:30:00", "stretches": [stretch]})
        )
    (run / "comparison.json").write_text(
        json.dumps({"before": {"commit": "0" * 40, "kept_from": None, "played_fresh_seconds": None}, "figures": {}})
    )
    return run.name


def clause(
    english: str, korean: str = "회의", said_s: float = 1.0, latency_s: float = 2.0, quality_estimate: float = 0.0
) -> dict[str, Any]:
    """A Clause a side kept as it first appeared, its English and its Korean: by default quick and keeping its
    meaning."""
    return {
        "english": english,
        "korean": korean,
        "said_s": said_s,
        "shown_s": said_s + latency_s,
        "latency_s": latency_s,
        "quality_estimate": quality_estimate,
    }


class TestTranslationErrors:
    @pytest.mark.parametrize(
        ("kept", "kinds"),
        [
            # A Haiku that explains writes more than six times its English → Korean's normal length of 0.49 Korean
            # characters for each English one, and at least 24 characters, spaces never counted.
            (clause("hello", "가" * 23), []),
            (clause("hello", "가" * 24), ["Haiku explained instead of translating"]),
            (clause(" hello there ", "가" * 29), []),
            (clause("hello there", "가 " * 30), ["Haiku explained instead of translating"]),
            (clause("…", "가" * 31), []),
            # Korean whose letters are mostly in words copied from the English was left untranslated.
            (clause("ab", "a가. "), []),
            (clause("ab", "ab가"), ["Left untranslated"]),
            (clause("the Budget", "budget은 예산안입니다"), []),
            (clause("the Budget", "budget은"), ["Left untranslated"]),
            (clause("the plan", "plan B"), ["Left untranslated"]),
            (clause("…", "…"), []),
            (clause("hi", quality_estimate=5.0), []),
            (clause("hi", quality_estimate=5.01), ["Quality estimate over limit"]),
            (clause("hi", latency_s=5.0), []),
            (clause("hi", latency_s=5.01), ["Slow to appear"]),
            (
                clause("hi", "hi " + "가" * 24, latency_s=9.0, quality_estimate=9.0),
                ["Haiku explained instead of translating", "Quality estimate over limit", "Slow to appear"],
            ),
        ],
    )
    def test_each_rule_finds_an_error_in_a_clause_only_past_its_limit(
        self, tmp_path: Path, kept: dict[str, Any], kinds: list[str]
    ) -> None:
        run = a_kept_translation_run(tmp_path / "runs", {"before": [], "after": [kept]})

        viewed = TestClient(viewer_page([run], tmp_path / "runs", a_material(tmp_path))).get("/viewed").json()

        assert [error["kind"] for error in viewed["errors"]] == kinds
        assert all(error["status"] == "new" for error in viewed["errors"])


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
            Said(line.heard_as, line.at, " ".join(LINE_WORDS), heard_by={"phone-1": 0.1, "phone-2": 0.1})
            for line in clips[clip.name]
        ]
        StoredModelOutputsOnShelf(shelf, BUILDS).hear(clip, FakeListener(script, BUILDS), A5000)
    return fingerprint


def a_diarization_run(tmp_path: Path, clips: Mapping[str, Sequence[Line]]) -> Path:
    """The run folder of the Diarization benchmark, with no plan, as scripts/bench alone plays it, of a Test set of
    `clips` with their Stored model outputs."""
    shelf = FakeHomeShelf(SteppedClock())
    fingerprint = a_two_phone_set(shelf, clips, tmp_path / "a GPU")
    benchmark_folder = tmp_path / "benchmark"
    sides = Sides(shelf, fingerprint, benchmark_folder)
    return diarization_benchmark(
        Mac(shelf, benchmark_folder, sides.clock),
        sides.diarization(fingerprint, BUILDS),
        Checkouts(a_working_copy(tmp_path), sides),
    )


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


class TestADiarizationRun:
    def test_a_run_with_no_plan_plays_all_four_conditions_before_and_after(self, tmp_path: Path) -> None:
        run = a_diarization_run(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        for played_by in ("before", "after"):
            played = conditions_of(run, played_by)
            assert list(played) == CONDITIONS
            assert [clip["name"] for clip in played["1 speaker heard by 1 phone"]["clips"]] == ["alone-1"]
            assert [clip["name"] for clip in played["2 speakers heard by 2 phones"]["clips"]] == ["turns-1"]
        said = (run / "comparison.md").read_text()
        assert all(f"**{condition}**" in said for condition in CONDITIONS)

    def test_a_speaker_split_over_two_voices_reads_the_share_in_the_bigger_as_coverage(self, tmp_path: Path) -> None:
        # Ann's last two lines of eight are heard as someone else's voice.
        run = a_diarization_run(tmp_path, {"alone-1": lines([("ann", "ann")] * 6 + [("ann", "ann-2")] * 2)})

        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            [clip] = conditions_of(run, "after")[condition]["clips"]
            # 18 s of her 24 s are in the Turns given her bigger voice.
            assert (clip["Coverage"], clip["speakers"], clip["voices"]) == (0.75, 1, 2)
        assert "  - alone-1: Coverage 75%; 1 speaker, 2 voices\n" in (run / "comparison.md").read_text()

    def test_two_speakers_held_by_one_voice_read_the_share_of_the_one_who_said_more_as_purity(
        self, tmp_path: Path
    ) -> None:
        # Bob's one line in four is heard in Ann's voice.
        run = a_diarization_run(tmp_path, {"turns-1": lines([("ann", "ann")] * 3 + [("bob", "ann")])})

        for condition in ("2 speakers heard by 1 phone", "2 speakers heard by 2 phones"):
            played = conditions_of(run, "after")[condition]
            [clip] = played["clips"]
            assert (clip["Purity"], clip["speakers"], clip["voices"]) == (0.75, 2, 1)
            assert played["Purity"] == {"median": 0.75, "minimum": 0.75}
        assert "  - turns-1: Coverage 100%; Purity 75%; 2 speakers, 1 voice\n" in (run / "comparison.md").read_text()

    def test_purity_is_absent_on_1_speaker_conditions(self, tmp_path: Path) -> None:
        run = a_diarization_run(tmp_path, {"alone-1": ALONE, "turns-1": TAKING_TURNS})

        played = conditions_of(run, "after")
        for condition in ("1 speaker heard by 1 phone", "1 speaker heard by 2 phones"):
            assert "Purity" not in played[condition]
            assert all("Purity" not in clip for clip in played[condition]["clips"])
        said = (run / "comparison.md").read_text().split("**")
        alone = said[said.index("1 speaker heard by 1 phone") + 1] + said[said.index("1 speaker heard by 2 phones") + 1]
        assert "Purity" not in alone
        assert "Purity" in said[said.index("2 speakers heard by 1 phone") + 1]

    def test_a_1_phone_condition_plays_only_the_first_phone(self, tmp_path: Path) -> None:
        run = a_diarization_run(tmp_path, {"alone-1": ALONE})

        viewed = json.loads((run / "after" / "viewer.json").read_text())
        heard_by = {clip["name"]: [phone["name"] for phone in clip["phones"]] for clip in viewed["clips"]}
        assert heard_by == {"alone-1, 1 phone": ["phone-1"], "alone-1, 2 phones": ["phone-1", "phone-2"]}

    def test_a_run_opens_in_the_viewer_with_a_square_for_each_condition_and_its_errors(self, tmp_path: Path) -> None:
        run = a_diarization_run(tmp_path, {"alone-1": lines([("ann", "ann")] * 6 + [("ann", "ann-2")] * 2)})

        viewed = TestClient(viewer_page([str(run)], tmp_path / "runs", a_material(tmp_path))).get("/viewed").json()

        first = viewed["first_view"]
        assert [square["name"] for square in first["squares"]] == CONDITIONS[:2]
        assert [square["place"] for square in first["squares"]] == ["alone-1, 1 phone", "alone-1, 2 phones"]
        assert {error["kind"] for error in viewed["errors"]} == {"Voice split"}
