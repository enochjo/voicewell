"""The Bench, from the outside: a reading of a plan, as scripts/bench runs it, on a tiny Test clip set each test makes
for itself, with the Home shelf, the clock and the translator faked, and each Test clip's Recorded hearing heard by
the Listener's fake from a script the test writes. The Bench's readings themselves are judged, never tested."""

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

# The Bench's interface offers its commands with their outside systems handed in (see `voicewell.bench`), so these
# tests enter where scripts/bench does.
from voicewell.bench import (
    BenchMaterial,
    Checkouts,
    GpuHearing,
    Hearing,
    Labelling,
    Mac,
    RecordedHearings,
    Translation,
    bench,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_test_clips,
    label_meetings,
    side,
    watching_page,
)
from voicewell.bench.translation.meaning_scorer.fake import FakeMeaningScorer
from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.claude_code import ClaudeCode, Ran
from voicewell.claude_code.fake import FakeStarter, Started
from voicewell.clock.stepped import SteppedClock
from voicewell.hearing.listener.fake import FakeListener
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.renting import Card, Renting
from voicewell.renting.runpod.fake import FakeRunPod

# The models' builds the Listener's fake is at, and a Card its hearings were heard on.
BUILDS = ("speech model 1", "diarizer 1")
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24, "NVIDIA")


# A Typical table as a Test clip set keeps it: eight people, each 1 m from the Phone, in its room.
A_TYPICAL_TABLE = {
    "people": [{"person": f"listener-{number}", "nearest_phone_metres": 1.0} for number in range(8)],
    "reverberation_seconds": 0.4,
    "room_metres": [6.0, 5.0, 2.8],
    "other_tables": [],
}


def a_test_clip_set(shelf: FakeHomeShelf, clips: Sequence[str]) -> str:
    """The fingerprint of a Test clip set kept on `shelf` as the Bench's is, of `clips` by name, each made in the
    situation its name starts with: a one-Phone Test clip at a Typical table where nobody talks, its Phone hearing 5 s
    of steady noise. The set's record names no spoken languages, as sets made before they were named."""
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
            "format": "test clip set 3",
            "test_clips": [
                {
                    "name": name,
                    "scenario": name.rsplit("-", 1)[0],
                    "phones": [phone],
                    "answer_key": [],
                    "layout": A_TYPICAL_TABLE,
                }
                for name, phone, _ in kept
            ],
        }
    ).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    for name, _, flac_bytes in kept:
        shelf.put(f"test-clip-sets/{fingerprint}/{name}/phone-1.flac", flac_bytes)
    shelf.put(f"test-clip-sets/{fingerprint}/set.json", description)
    return fingerprint


def a_material(tmp_path: Path) -> BenchMaterial:
    """The Bench material in the test's folder, made by hand: English said, with its Test meetings, kept labels and
    Test clip set where a test made them, and English → Korean's Meaning-strayed limit of 5.0."""
    folder = tmp_path / "material"
    pair = folder / "eng_Latn-kor_Hang" / "pair.json"
    pair.parent.mkdir(parents=True, exist_ok=True)
    pair.write_text(json.dumps({"meaning_strayed": 5.0}))
    # How a mixed table is played.
    (folder / "tables.json").write_text(json.dumps({"hearing": "each language's own Test clips"}))
    # What runs played before plans named their languages.
    (folder / "runs-naming-no-languages.json").write_text(
        json.dumps({"translation": "eng_Latn → kor_Hang", "hearing": "eng_Latn"})
    )
    return BenchMaterial(folder)


def spoken_material(tmp_path: Path, code: str, kind: str, kept: dict[str, Any]) -> None:
    """Keeps `kept` as the spoken language `code`'s material of `kind`, "meetings" or "clips", in the test's folder."""
    file = tmp_path / "material" / code / f"{kind}.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(kept))


def a_plan(bench_folder: Path, settings: str, name: str = "2026-12-14-0930-short-replies") -> Path:
    """A plan the agent wrote in the Mac's Bench folder, with `settings` as its settings block."""
    plan = bench_folder / "plans" / f"{name}.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(
        f"---\n{settings}\n---\n\n# Do short replies show sooner?\n\n"
        "**What is tested and why.** Short replies, as the change is about them.\n\n"
        "**What to look at.** First shown on the picked short replies, and plain turns beside them.\n\n"
        "**Not tested.** Translation.\n"
    )
    return plan


def git(checkout: Path, *arguments: str) -> str:
    """What git prints, run in `checkout` with `arguments`, as a person committing there would run it."""
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(
        ["git", *identity, *arguments], cwd=checkout, capture_output=True, text=True, check=True
    ).stdout.strip()


# The Bench material, as code keeps it; and the file of it code holds once its plans name their languages.
MATERIAL = "src/voicewell/bench/material"
NAMING_NO_LANGUAGES = f"{MATERIAL}/runs-naming-no-languages.json"
# Every spoken language these tests play, each of which committed code has Test meetings and clips of.
SPOKEN_IN_TESTS = ("eng_Latn", "kor_Hang", "spa_Latn", "fra_Latn", "khm_Khmr")


def committed(checkout: Path, code: str) -> str:
    """Commits code.py saying `code` and models.txt naming BUILDS in `checkout`, as code whose plans name their
    languages, with Bench material for every language these tests play and for mixed tables, and returns the commit.
    Its sides play the test's own material whatever the code's holds."""
    (checkout / "code.py").write_text(f"{code}\n")
    (checkout / "models.txt").write_text("\n".join(BUILDS) + "\n")
    shutil.rmtree(checkout / MATERIAL, ignore_errors=True)
    for spoken in SPOKEN_IN_TESTS:
        (checkout / MATERIAL / spoken).mkdir(parents=True)
        (checkout / MATERIAL / spoken / "clips.json").write_text(json.dumps({"test": "the test's"}))
        (checkout / MATERIAL / spoken / "meetings.json").write_text(json.dumps({"test": ["the test's"]}))
    (checkout / MATERIAL / "tables.json").write_text(json.dumps({"hearing": "each language's own Test clips"}))
    (checkout / NAMING_NO_LANGUAGES).write_text(
        json.dumps({"translation": "eng_Latn → kor_Hang", "hearing": "eng_Latn"})
    )
    git(checkout, "add", "--all")
    git(checkout, "commit", "--quiet", "--message", code)
    return git(checkout, "rev-parse", "HEAD")


def a_working_copy(tmp_path: Path) -> Path:
    """The working copy in the test's folder, made the first time it is asked for: on the branch "try-it", whose one
    commit, "after", split off main's "before". Each commit's code.py says which code it is, and its models.txt the builds of the models it hears with."""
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
    """Plays the Bench's side command as scripts/bench would in a checkout, but in this process, the checkout's code
    being only what this test committed: hearing with the models its models.txt names, on a Mac whose Bench folder is
    `bench_folder`. Notes each command played."""

    shelf: FakeHomeShelf
    fingerprint: str
    bench_folder: Path
    played: list[str] = field(default_factory=list)
    # How long Haiku takes to answer, in seconds on the Mac's clock; whether the code after the change translates into
    # Hangul, so its Korean no longer matches the English; the Meaning scorer standing in for MetricX; and how many asks each side's Haiku answers before
    # failing every one.
    haiku_seconds: float = 0.0
    after_in_hangul: bool = False
    haiku_answers: int | None = None
    meaning_scorer: FakeMeaningScorer = field(default_factory=FakeMeaningScorer)
    # Each Translation side played's translator, standing in for Haiku, in the order played.
    haiku: list[FakeTranslator] = field(default_factory=list)
    # The Mac's one clock, which the reading and both its sides read.
    clock: SteppedClock = field(default_factory=SteppedClock)
    # What guesses each "…" on a Hearing side, standing in for Haiku: one for the whole reading, so every side asks it.
    guesser: FakeTranslator | None = None

    def __post_init__(self) -> None:
        # English's Test clips are the set the test made.
        spoken_material(self.bench_folder.parent, "eng_Latn", "clips", {"test": self.fingerprint, "fitting": None})

    @property
    def material(self) -> BenchMaterial:
        """The Bench material the code of both sides reads: the test's own."""
        return a_material(self.bench_folder.parent)

    def hearing(self, fingerprint: str, builds: tuple[str, ...]) -> Hearing:
        """The Hearing route as scripts/bench builds it, hearing with `builds`."""
        if self.guesser is None:
            self.guesser = FakeTranslator(self.clock, 0)
        return Hearing(self.material, builds, self.guesser, self.guesser.sent)

    def translation(self, clock: SteppedClock, checkout: Path | None = None) -> Translation:
        """The Translation route as scripts/bench builds it in `checkout`, Haiku translating on `clock`."""
        after = checkout is not None and (checkout / "code.py").read_text() == "after\n"
        haiku = FakeTranslator(clock, self.haiku_seconds, in_hangul=after and self.after_in_hangul)
        haiku.answers_left = self.haiku_answers
        return Translation(self.material, haiku, haiku.sent, self.meaning_scorer)

    def __call__(self, checkout: Path, asked: Sequence[str]) -> None:
        self.played.append(asked[0])
        clock = self.clock
        builds = tuple((checkout / "models.txt").read_text().split("\n")[:-1])
        translation = self.translation(clock, checkout)
        assert isinstance(translation.translator, FakeTranslator)
        self.haiku.append(translation.translator)
        side(
            asked,
            Mac(self.shelf, self.bench_folder, clock),
            (self.hearing(self.fingerprint, builds), translation),
        )


def read(plan: Path, shelf: FakeHomeShelf, fingerprint: str, bench_folder: Path, sides: Sides | None = None) -> Path:
    """The folder of the one reading of `plan`'s run, as `read_run` reads it, holding its two sides."""
    [reading] = [
        folder for folder in read_run(plan, shelf, fingerprint, bench_folder, sides).iterdir() if folder.is_dir()
    ]
    return reading


def read_run(
    plan: Path, shelf: FakeHomeShelf, fingerprint: str, bench_folder: Path, sides: Sides | None = None
) -> Path:
    """The run folder of a reading of `plan`, as scripts/bench reads it, on a Mac whose Bench folder is
    `bench_folder`, from the Test clip set `fingerprint` on `shelf`, asked from the working copy beside that folder,
    its sides played by `sides`: a folder for each of its readings."""
    sides = sides or Sides(shelf, fingerprint, bench_folder)
    clock = sides.clock
    return bench(
        plan,
        Mac(shelf, bench_folder, clock),
        (sides.hearing(fingerprint, BUILDS), sides.translation(clock)),
        Checkouts(a_working_copy(bench_folder.parent), sides),
    )


def results_of(run: Path) -> dict[str, Any]:
    results: dict[str, Any] = json.loads((run / "after" / "results.json").read_text())
    return results


def gpus_hearing(
    tmp_path: Path,
    shelf: FakeHomeShelf,
    test_clip_set: str,
    fitting_clip_set: str = "none made",
    each_clip: timedelta = timedelta(0),
) -> tuple[FakeRunPod, GpuHearing]:
    """RunPod's fake, with A5000s free, each GPU booting to hear its order with the Listener's fake, which hears
    nothing, each clip taking `each_clip`; and the remaking command's way to rent them, sending a tiny checkout's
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
    gpus = GpuHearing(
        test_clip_set, fitting_clip_set, BUILDS, Renting(runpod, clock), {"TIGRIS_HOME_SECRET": "secret"}, checkout
    )
    return runpod, gpus


def a_mac(shelf: FakeHomeShelf, tmp_path: Path) -> Mac:
    return Mac(shelf, tmp_path / "bench", SteppedClock())


def usable(shelf: FakeHomeShelf, fingerprint: str, tmp_path: Path) -> list[str]:
    """The Test clips of the set `fingerprint` with a Recorded hearing that replays for today's models, in set order."""
    clips = kept_test_clips(fingerprint, shelf, tmp_path / "bench" / "test-clip-sets")
    replaying = RecordedHearings(shelf, BUILDS).usable_of(clips, tmp_path / "bench" / "recorded-hearings")
    return [clip.name for clip in clips if clip.name in replaying]


def numbered(situation: str, numbers: range) -> list[str]:
    return [f"{situation}-{number}" for number in numbers]


class TestTheHearingCommand:
    def test_a_gpu_whose_clips_take_too_long_stops_hearing_in_time_to_end_itself_before_its_2_hour_stop(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, numbered("tiny", range(1, 21)))
        # 10 minutes a clip, far slower than planned: by the 2-hour stop, less 5 minutes to end, 11 clips are heard.
        runpod, gpus = gpus_hearing(tmp_path, shelf, made, each_clip=timedelta(minutes=10))

        said = hear_on_gpus(["every"], a_mac(shelf, tmp_path), gpus)
        runpod.boot()

        assert said.startswith("Rented 1 GPU to hear 20 clips:")
        assert usable(shelf, made, tmp_path) == numbered("tiny", range(1, 12))
        assert (list(runpod.ended), runpod.running) == (["gpu-1"], {})


# The meaning labels Opus decides, written by hand, and the file in the test's folder the labelling command keeps
# English's in.
MEANING = ("name", "number", "question", "half sentence", "idiom", "points back", "turns on one word")

# A meeting's turn, as AMI keeps it: its speaker's letter, when it starts and ends, and its words, spread evenly.
type AmiTurn = tuple[str, float, float, str]


def ami_transcripts(bench_folder: Path, meetings: Mapping[str, Sequence[AmiTurn]]) -> None:
    """A tiny copy of AMI's transcripts on the Mac, holding `meetings`, as AMI's own zip lays them out, and English's
    Test meetings in the Bench material beside the Mac's Bench folder: all of them."""
    spoken_material(bench_folder.parent, "eng_Latn", "meetings", {"source": "ami", "test": list(meetings)})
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
    (bench_folder / "sources" / "ami").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bench_folder / "sources" / "ami" / "ami_public_manual_1.6.2.zip", "w") as kept:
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
    keeping its labels in the test's Bench material."""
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
    """`meetings` kept on the Mac as AMI keeps them, their meaning labels made, and sides reading them."""
    ami_transcripts(tmp_path / "bench", meetings)
    labelled(tmp_path, tuple(meetings))
    return Sides(shelf, "no test clip set", tmp_path / "bench")


# A Translation plan: its route, labels and how many Moments, and nothing else.
TRANSLATION = "route: translation\nlanguages: eng_Latn → kor_Hang\nlabels: [short reply]\nmoments: 100"


def a_translation_reading(tmp_path: Path, **sides: Any) -> Path:
    """The run folder of a reading of a Translation plan picking 100 short replies from two meetings of 50 exchanges,
    its sides played as `sides` say."""
    shelf = FakeHomeShelf(SteppedClock())
    played = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
    for name, value in sides.items():
        setattr(played, name, value)
    return read(a_plan(tmp_path / "bench", TRANSLATION), shelf, "no test clip set", tmp_path / "bench", played)


class TestATranslationReading:
    def test_every_turn_played_is_scored_by_lag_erasure_and_meaning_score_kept_stretch_by_stretch(
        self, tmp_path: Path
    ) -> None:
        run = a_translation_reading(tmp_path)

        results = results_of(run)
        first = results["stretches"][0]
        assert where(first) == ("EN2001a", 0.0, 4.0, [1])
        # The turns around each Moment are scored too: A's before it and C's, begun before its Bubble closed.
        said = {word for stretch in results["stretches"] for c in stretch["first_shown"] for word in c["said"].split()}
        assert {"apple", "banana", "yes", "dates", "elder"} <= said
        assert all(clause["read"] == f"[kor_Hang] {clause['said'].upper()}" for clause in first["first_shown"])
        assert first["finally_shown"] == [
            {key: clause[key] for key in ("said", "read", "meaning_score")} for clause in first["first_shown"]
        ]
        assert first["characters_taken_back"] == 0
        assert first["characters_shown"] == sum(len(clause["read"].replace(" ", "")) for clause in first["first_shown"])
        assert results["Erasure"] == {"per_100_characters": 0.0}
        assert results["Meaning score"] == {"first_shown": 0.0, "finally_shown": 0.0}
        # Each word is final 2.1 s after said, handed to the Bubbles at the next beat, 2.25 s, and the translator's
        # answer shows a beat later.
        assert results["Lag"] == {"typical_s": 2.5, "slowest_s": 2.5}
        assert results["Translation asks"]["asks"] > 0
        assert results["Played"] == {"seconds": 400.0}

    def test_lag_leaves_out_the_time_haiku_takes_to_answer(self, tmp_path: Path) -> None:
        run = a_translation_reading(tmp_path, haiku_seconds=5.0)

        # Before asked Haiku afresh; after's asks were all remembered from before's.
        results = json.loads((run / "before" / "results.json").read_text())
        assert results["Lag"] == {"typical_s": 2.5, "slowest_s": 2.5}
        # Haiku's waits still took their time on the Mac.
        assert results["took_seconds"] >= 5.0 * results["Translation asks"]["fresh"] > 0

    def test_korean_that_strays_from_its_english_moves_the_meaning_score_up(self, tmp_path: Path) -> None:
        run = a_translation_reading(tmp_path, after_in_hangul=True)

        before = json.loads((run / "before" / "results.json").read_text())
        assert before["Meaning score"] == {"first_shown": 0.0, "finally_shown": 0.0}
        after = results_of(run)["Meaning score"]
        # Every word in Hangul misses its English, but for each "…" and figure, which stay as they were.
        assert 20.0 < after["first_shown"] == after["finally_shown"] < 25.0
        said = (run / "comparison.md").read_text()
        assert f"- Meaning score, as first shown: 0 → {round(after['first_shown'], 2):g} (+" in said
        assert "- Lag, typical: 2.5 s → 2.5 s (0 s), within noise (chance alone: 0 to 0)." in said


def where(stretch: dict[str, Any]) -> tuple[str, float, float, list[int]]:
    """Where a stretch kept in results.json was played: its meeting, from and to, and its Moments' turns."""
    return stretch["meeting"], stretch["from_s"], stretch["to_s"], stretch["moments"]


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
    def test_a_change_the_translator_makes_on_every_turn_is_marked_beyond_noise(self, tmp_path: Path) -> None:
        run = a_translation_reading(tmp_path, after_in_hangul=True)

        lines = figure_lines(run)
        assert set(lines) == {
            "Lag, typical",
            "Lag, slowest 1 in 10",
            "Erasure, characters taken back per 100 shown",
            "Meaning score, as first shown",
            "Meaning score, as finally shown",
        }
        for name in ("Meaning score, as first shown", "Meaning score, as finally shown"):
            assert lines[name]["mark"] == "beyond", lines[name]
            assert lines[name]["difference"].startswith("+")
            assert 0 < float(lines[name]["low"]) <= float(lines[name]["high"])
        assert lines["Lag, typical"]["mark"] == "within"

    def test_an_unchanged_after_shows_no_moved_figure(self, tmp_path: Path) -> None:
        run = a_translation_reading(tmp_path)

        lines = figure_lines(run)
        assert len(lines) == 5
        assert all(line["mark"] == "within" and line["before"] == line["after"] for line in lines.values())
        assert "- No other figure moved." in (run / "comparison.md").read_text()


def a_kept_translation_run(runs: Path, clauses: Mapping[str, Sequence[dict[str, Any]]]) -> str:
    """The name of a Translation run kept in `runs` whose sides each played one stretch, EN2002a from 1530 s to 1550 s,
    holding the Clauses `clauses` gives that side, English → Korean though its results name no languages; its Watching
    files as today's code keeps them."""
    run = runs / "2026-12-14-0930-kept"
    for played, kept in clauses.items():
        stretch = {
            "place": "EN2002a 1530",
            "meeting": "EN2002a",
            "from_s": 1530.0,
            "to_s": 1550.0,
            "moments": [510],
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
                            "lag_s": each["lag_s"],
                            "meaning_score": each["meaning_score"],
                        }
                    ],
                }
                for each in kept
            ],
            "readers": [{"spoken": "eng_Latn", "reading": "kor_Hang", "received": []}],
        }
        (run / played).mkdir(parents=True)
        (run / played / "results.json").write_text(json.dumps({"route": "translation", "stretches": []}))
        (run / played / "watching.json").write_text(
            json.dumps({"layout": 8, "plan": "kept", "started": "2026-12-14T09:30:00", "stretches": [stretch]})
        )
    (run / "comparison.json").write_text(json.dumps({"before": {"kept_from": None}, "figures": {}}))
    return run.name


def clause(
    english: str, korean: str = "회의", said_s: float = 1.0, lag_s: float = 2.0, meaning_score: float = 0.0
) -> dict[str, Any]:
    """A Clause a side kept as first shown, its English and its Korean: by default quick and keeping its meaning."""
    return {
        "english": english,
        "korean": korean,
        "said_s": said_s,
        "shown_s": said_s + lag_s,
        "lag_s": lag_s,
        "meaning_score": meaning_score,
    }


class TestTranslationFlags:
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
            (clause("hi", meaning_score=5.0), []),
            (clause("hi", meaning_score=5.01), ["Meaning strayed"]),
            (clause("hi", lag_s=5.0), []),
            (clause("hi", lag_s=5.01), ["Slow to appear"]),
            (
                clause("hi", "hi " + "가" * 24, lag_s=9.0, meaning_score=9.0),
                ["Haiku explained instead of translating", "Meaning strayed", "Slow to appear"],
            ),
        ],
    )
    def test_each_rule_flags_a_clause_only_past_its_limit(
        self, tmp_path: Path, kept: dict[str, Any], kinds: list[str]
    ) -> None:
        run = a_kept_translation_run(tmp_path / "runs", {"before": [], "after": [kept]})

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [flag["kind"] for flag in watched["flags"]] == kinds
        assert all(flag["status"] == "new" for flag in watched["flags"])
