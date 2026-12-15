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
    Stopped,
    Translation,
    bench,
    filed_by_language,
    first_view_said,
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
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.renting import Card, Renting
from voicewell.renting.runpod.fake import FakeRunPod

# The models' builds the Listener's fake is at, and a Card its hearings were heard on.
BUILDS = ("speech model 1", "diarizer 1")
A5000 = Card("NVIDIA RTX A5000", Decimal("0.27"), 24, "NVIDIA")

# One Khmer letter, ក, with a vowel sign below and a sign above stacked on it: one character to a reader.
KHMER_LETTER = "\u1780\u17bb\u17c6"

# Each exchange of a tiny Test clip lasts 3 seconds: ann's plain turn of three words, then bob's one-word short reply,
# then a second of quiet.
EXCHANGE_SECONDS = 3.0
PLAIN_WORDS = ("apple", "banana", "cherry")
# Bob's replies take turns, so no reply is like another within the 5-second collar a word may be placed in.
SHORT_REPLIES_SAID = ("yes", "no", "sure", "right", "okay")
# Each tiny Test clip ends in quiet, so its last words are heard to the end.
QUIET_AT_THE_END_SECONDS = 5.0


def turns_of(
    exchanges: int, plain_words: Sequence[str] = PLAIN_WORDS, replies: Sequence[str] = SHORT_REPLIES_SAID
) -> list[dict[str, Any]]:
    """The Answer key of a tiny Test clip of `exchanges` exchanges, in the Test clip set's own form, said in
    `plain_words` and `replies` of the same lengths as English's."""
    turns = []
    for number in range(exchanges):
        start = number * EXCHANGE_SECONDS
        reply = start + len(plain_words) * WORD_SECONDS
        plain = [
            {"text": word, "start_s": start + place * WORD_SECONDS, "end_s": start + (place + 1) * WORD_SECONDS}
            for place, word in enumerate(plain_words)
        ]
        turns.append({"speaker": "ann", "start_s": start, "end_s": reply, "words": plain})
        short = [
            {
                "text": replies[number % len(replies)],
                "start_s": reply,
                "end_s": reply + WORD_SECONDS,
            }
        ]
        turns.append({"speaker": "bob", "start_s": reply, "end_s": reply + WORD_SECONDS, "words": short})
    return turns


@dataclass(frozen=True)
class HandMade:
    """A Test clip made by hand to try the labels' rules: its Answer key, how far each talker sits from their nearest
    Phone (1 m unless named), each Phone after the first by its `taps_at_own_clock`, `clock_offset` and `drift_ppm`,
    and its room, by default a Typical table's."""

    answer_key: list[dict[str, Any]]
    nearest_phone_metres: dict[str, float] = field(default_factory=dict)
    later_phones: tuple[tuple[float, float, float], ...] = ()
    people: int = 8
    reverberation_seconds: float = 0.4
    other_tables: int = 0


def said(speaker: str, start: float, end: float, words: int = 1) -> dict[str, Any]:
    """A turn of an Answer key, its words spread evenly across it."""
    each = (end - start) / words
    timed = [
        {"text": f"word{place}", "start_s": start + place * each, "end_s": start + (place + 1) * each}
        for place in range(words)
    ]
    return {"speaker": speaker, "start_s": start, "end_s": end, "words": timed}


def a_test_clip_set(
    shelf: FakeHomeShelf,
    clips: Mapping[str, int | HandMade],
    joined_late: frozenset[str] = frozenset(),
    spoken_languages: Sequence[str] | None = None,
) -> str:
    """The fingerprint of a Test clip set kept on `shelf` as the Bench's is, by name, each made in the situation its
    name starts with: each either made by hand, or a one-Phone Test clip of so many exchanges at a Typical table. Each
    Phone hears steady noise as loud as talk, so the Listener's fake hears its script; the same Phone audio at the
    same place in another set. The Phone of each clip in `joined_late` joins 2 s in. The set's record names its
    `spoken_languages` when given, and names none, as sets made before they were named, when not."""
    kept: list[tuple[str, list[dict[str, Any]], dict[str, bytes], HandMade]] = []
    for name, asked in clips.items():
        made = HandMade(turns_of(asked)) if isinstance(asked, int) else asked
        joins = ((2.0 if name in joined_late else 0.0, 0.0, 0.0), *made.later_phones)
        seconds = max((turn["end_s"] for turn in made.answer_key), default=0.0) + QUIET_AT_THE_END_SECONDS
        noise = np.random.default_rng(len(kept)).normal(0, 0.2, round(seconds * 48_000)).clip(-1, 1)
        flac = io.BytesIO()
        soundfile.write(flac, (noise * 32767).astype(np.int16), 48_000, format="FLAC", subtype="PCM_16")
        phones = [
            {
                "name": f"phone-{number}",
                "file": f"{name}/phone-{number}.flac",
                "sha256": hashlib.sha256(flac.getvalue()).hexdigest(),
                "taps_at_own_clock": taps,
                "clock_offset": offset,
                "drift_ppm": drift,
                "missing": [],
                "round_trips": [0.0, 0.0],
                "seed": len(kept),
            }
            for number, (taps, offset, drift) in enumerate(joins, start=1)
        ]
        kept.append(
            (
                name,
                phones,
                {f"{name}/phone-{number}.flac": flac.getvalue() for number in range(1, len(joins) + 1)},
                made,
            )
        )
    named = {} if spoken_languages is None else {"spoken_languages": list(spoken_languages)}
    description = json.dumps(
        {
            "format": "test clip set 3",
            **named,
            "test_clips": [
                {
                    "name": name,
                    "scenario": name.rsplit("-", 1)[0],
                    "phones": phones,
                    "answer_key": made.answer_key,
                    "layout": layout_of(made),
                }
                for name, phones, _, made in kept
            ],
        }
    ).encode()
    fingerprint = hashlib.sha256(description).hexdigest()
    for _, _, files, _ in kept:
        for file, flac_bytes in files.items():
            shelf.put(f"test-clip-sets/{fingerprint}/{file}", flac_bytes)
    shelf.put(f"test-clip-sets/{fingerprint}/set.json", description)
    return fingerprint


def layout_of(made: HandMade) -> dict[str, Any]:
    """As the Test clip set keeps it: everyone at the table, talkers first, and the room."""
    talkers = list(dict.fromkeys(turn["speaker"] for turn in made.answer_key))
    seated = talkers + [f"listener-{number}" for number in range(made.people - len(talkers))]
    return {
        "people": [
            {"person": person, "nearest_phone_metres": made.nearest_phone_metres.get(person, 1.0)} for person in seated
        ],
        "reverberation_seconds": made.reverberation_seconds,
        "room_metres": [6.0, 5.0, 2.8],
        "other_tables": [{"clatter": [], "from_s": 0.0}] * made.other_tables,
    }


def heard(
    shelf: FakeHomeShelf,
    fingerprint: str,
    tmp_path: Path,
    hearings: dict[str, int],
    ann_heard: Mapping[int, Said | None] | None = None,
    builds: tuple[str, str] = BUILDS,
    plain_words: Sequence[str] = PLAIN_WORDS,
    replies: Sequence[str] = SHORT_REPLIES_SAID,
) -> None:
    """Keeps a Recorded hearing of each Test clip named in `hearings`, its so many exchanges of `plain_words` and
    `replies` heard as said by the Listener's fake, at `builds`, on a GPU, every word as loud as the next on its first
    Phone, but ann's line of each exchange numbered in `ann_heard`, heard as given there or not at all."""
    kept = RecordedHearings(shelf, builds)
    for clip in kept_test_clips(fingerprint, shelf, tmp_path / "a GPU"):
        if clip.name not in hearings:
            continue
        script = []
        for number in range(hearings[clip.name]):
            start = number * EXCHANGE_SECONDS
            reply = start + len(plain_words) * WORD_SECONDS
            ann = Said("ann", start, " ".join(plain_words), heard_by={"phone-1": 0.1})
            if (instead := (ann_heard or {}).get(number, ann)) is not None:
                script.append(instead)
            reply_said = replies[number % len(replies)]
            script.append(Said("bob", reply, reply_said, heard_by={"phone-1": 0.1}))
        kept.hear(clip, FakeListener(script, builds), A5000)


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
# Every spoken language these tests play, each of which committed code has Test meetings and clips of unless told not.
SPOKEN_IN_TESTS = ("eng_Latn", "kor_Hang", "spa_Latn", "fra_Latn", "khm_Khmr")


def committed(checkout: Path, code: str, names_languages: bool = True, lacking: Sequence[str] = ()) -> str:
    """Commits code.py saying `code` and models.txt naming BUILDS in `checkout`, as code whose plans name their
    languages unless `names_languages` is False, with Bench material for every language these tests play and for mixed
    tables but those `lacking`, and returns the commit. Its sides play the test's own material whatever the code's holds."""
    (checkout / "code.py").write_text(f"{code}\n")
    (checkout / "models.txt").write_text("\n".join(BUILDS) + "\n")
    shutil.rmtree(checkout / MATERIAL, ignore_errors=True)
    for spoken in SPOKEN_IN_TESTS:
        if spoken not in lacking:
            (checkout / MATERIAL / spoken).mkdir(parents=True)
            (checkout / MATERIAL / spoken / "clips.json").write_text(json.dumps({"test": "the test's"}))
            (checkout / MATERIAL / spoken / "meetings.json").write_text(json.dumps({"test": ["the test's"]}))
    if "tables" not in lacking:
        (checkout / MATERIAL / "tables.json").write_text(json.dumps({"hearing": "each language's own Test clips"}))
    naming = checkout / NAMING_NO_LANGUAGES
    if names_languages:
        naming.parent.mkdir(parents=True, exist_ok=True)
        naming.write_text(json.dumps({"translation": "eng_Latn → kor_Hang", "hearing": "eng_Latn"}))
    elif naming.exists():
        naming.unlink()
    git(checkout, "add", "--all")
    git(checkout, "commit", "--quiet", "--message", code)
    return git(checkout, "rev-parse", "HEAD")


def a_working_copy(tmp_path: Path, before_lacking: Sequence[str] = ()) -> Path:
    """The working copy in the test's folder, made the first time it is asked for: on the branch "try-it", whose one
    commit, "after", split off main's "before", whose Bench material lacks each language of `before_lacking`. Each
    commit's code.py says which code it is, and its models.txt the builds of the models it hears with."""
    folder = tmp_path / "working copy"
    if not folder.exists():
        folder.mkdir()
        git(folder, "init", "--quiet", "--initial-branch", "main")
        (folder / ".gitignore").write_text(".venv/\n")
        committed(folder, "before", lacking=before_lacking)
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
    # Hangul, so its Korean no longer matches the English; what both sides write each letter as, if anything but
    # itself; and the Meaning scorer standing in for MetricX; and how many asks each side's Haiku answers before
    # failing every one.
    haiku_seconds: float = 0.0
    after_in_hangul: bool = False
    each_letter_as: str | None = None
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
        haiku = FakeTranslator(
            clock, self.haiku_seconds, in_hangul=after and self.after_in_hangul, each_letter_as=self.each_letter_as
        )
        haiku.answers_left = self.haiku_answers
        return Translation(self.material, haiku, haiku.sent, self.meaning_scorer)

    def __call__(self, checkout: Path, asked: Sequence[str]) -> None:
        self.played.append(asked[0])
        clock = self.clock
        builds = tuple((checkout / "models.txt").read_text().split("\n")[:-1])
        translation = self.translation(clock, checkout)
        assert isinstance(translation.translator, FakeTranslator)
        self.haiku.append(translation.translator)
        if not (checkout / NAMING_NO_LANGUAGES).exists():
            asked = self.as_older_code_reads(asked)
        side(
            asked,
            Mac(self.shelf, self.bench_folder, clock),
            (self.hearing(self.fingerprint, builds), translation),
        )

    # The plans each side played by code older than plans naming their languages was handed, as it was handed them.
    older_plans: list[str] = field(default_factory=list)

    def as_older_code_reads(self, asked: Sequence[str]) -> list[str]:
        """`asked`, of code older than plans naming their languages: which refuses a plan naming them, as it knew no
        such setting, and plays any other as every run of its route played then, here by today's code told so."""
        plan = Path(asked[1])
        text = plan.read_text()
        self.older_plans.append(text)
        if re.search(r"^languages:", text, re.MULTILINE):
            raise Stopped('A plan has no setting "languages".')
        route = re.search(r"^route: (\w+)$", text, re.MULTILINE)
        assert route is not None
        then = json.loads((self.bench_folder.parent / "material" / "runs-naming-no-languages.json").read_text())
        told = plan.parent / "told" / plan.name
        told.parent.mkdir(exist_ok=True)
        told.write_text(text.replace("---\n", f"---\nlanguages: {then[route.group(1)]}\n", 1))
        return [asked[0], str(told), *asked[2:]]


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


class TestThePlanCheck:
    @pytest.mark.parametrize(
        ("settings", "refusal"),
        [
            ("route: hearng\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]", '"hearng" is no Bench route.'),
            (
                "route: hearing\nlanguages: eng_Latn\nlabels: [short replies]\nmoments: 100\nmeasures: [tcpWER]",
                'The hearing route has no label "short replies".',
            ),
            (
                "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [Understood at]",
                'The hearing route scores no Measure "Understood at".',
            ),
            (
                "route: translation\nlanguages: eng_Latn → kor_Hang\nlabels: [short reply]\nmoments: 100\ndials:\n  dropped: 0",
                "The translation route takes no dials: its made-up hearing mistakes are fixed at real hearing's rates.",
            ),
            (
                "route: translation\nlanguages: eng_Latn → kor_Hang\nlabels: [short reply]\nmoments: 100\nmeasures: [Translation asks]",
                "The translation route takes no Measures: it shows every one it scores, with no limits.",
            ),
            (
                "route: translation\nlanguages: eng_Latn → kor_Hang\nlabels: [plain]\nmoments: 100",
                'The translation route has no label "plain".',
            ),
            (
                "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]\ndials:\n  dropped: 0.3",
                'The hearing route has no dial "dropped".',
            ),
            (
                "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 60\nmeasures: [tcpWER]",
                "The plan asks for 60 Moments; a reading needs at least 100.",
            ),
            (
                "route: translation\nlabels: [short reply]\nmoments: 100",
                "The plan names no languages: give its Language pair, spoken → reading, on Translation, or its spoken "
                "language on Hearing.",
            ),
            (
                "route: hearing\nlanguages: eng_Latn → kor_Hang\nlabels: [short reply]\nmoments: 100",
                "Hearing hears one spoken language, so its plan names it with no arrow.",
            ),
            (
                "route: translation\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100",
                "Translation reads a Language pair, so its plan names it as spoken → reading.",
            ),
            (
                "route: translation\nlanguages: eng_Latn -> eng_Latn\nlabels: [short reply]\nmoments: 100",
                "English → English is no Language pair: nothing would be translated.",
            ),
            (
                "route: translation\nlanguages: xxx_Latn → kor_Hang\nlabels: [short reply]\nmoments: 100",
                '"xxx_Latn" is no language Voicewell knows.',
            ),
            (
                "route: translation\nlanguages: eng_Latn + kor_Hang + eng_Latn\nlabels: [short reply]\nmoments: 100",
                "The plan's set of languages names one twice.",
            ),
            (
                "route: translation\nlanguages: [eng_Latn → kor_Hang, eng_Latn -> kor_Hang]\nlabels: [short reply]\n"
                "moments: 100",
                "The plan's languages name one reading twice.",
            ),
            (
                "route: translation\nlanguages: eng_Latn → kor_Hang + spa_Latn\nlabels: [short reply]\nmoments: 100",
                "The plan's languages can't be read: give one pair or language, a list of them, or a set, such as "
                "a + b + c.",
            ),
            (
                "route: translation\nlanguages: [eng_Latn → kor_Hang, eng_Latn]\nlabels: [short reply]\nmoments: 100",
                "Translation reads a Language pair, so its plan names it as spoken → reading.",
            ),
            (
                "route: hearing\nlanguages: kor_Hang + spa_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]",
                "Korean + Spanish has no Test clips yet.",
            ),
        ],
    )
    def test_a_plan_that_cant_be_measured_is_refused_in_one_line_before_anything_is_picked(
        self, tmp_path: Path, settings: str, refusal: str
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        plan = a_plan(tmp_path / "bench", settings)

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, made, tmp_path / "bench")

        assert str(stopped.value) == refusal
        assert "## Picked" not in plan.read_text()
        assert not (tmp_path / "bench" / "runs").exists()


def carrying(tmp_path: Path, labels: str, clips: Mapping[str, int | HandMade]) -> int:
    """How many Moments of a Test clip set of `clips`, none of them heard, carry every one of `labels`, as the plan
    check counts them when it refuses."""
    shelf = FakeHomeShelf(SteppedClock())
    made = a_test_clip_set(shelf, clips)
    plan = a_plan(
        tmp_path / "bench", f"route: hearing\nlanguages: eng_Latn\nlabels: [{labels}]\nmoments: 100\nmeasures: [tcpWER]"
    )

    with pytest.raises(Stopped) as stopped:
        read(plan, shelf, made, tmp_path / "bench")

    found = re.fullmatch(r"Only 0 Moments .*; even hearing every Test clip would give only (\d+)\.", str(stopped.value))
    assert found is not None, str(stopped.value)
    return int(found.group(1))


class TestTheLabels:
    def test_a_turn_over_1_s_is_talked_over_when_half_its_words_share_time_with_another_talkers_turn_over_1_s(
        self, tmp_path: Path
    ) -> None:
        clips = {
            # Half of Ann's 4 words share time with Bob's 1.5 s turn, which shares time with hers: both talked over.
            "over-1": HandMade([said("ann", 0.0, 4.0, 4), said("bob", 2.5, 4.0)]),
            # Bob's turn lasts just 1 s, so it talks over nobody and is a short reply, not talked over.
            "over-2": HandMade([said("ann", 0.0, 4.0, 4), said("bob", 3.0, 4.0)]),
            # Only 1 of Ann's 4 words shares time with Bob's turn; all of his shares time with hers.
            "over-3": HandMade([said("ann", 0.0, 4.0, 4), said("bob", 3.2, 4.7)]),
            # Bob starts as Ann stops: they touch but share no time.
            "over-4": HandMade([said("ann", 0.0, 2.0, 2), said("bob", 2.0, 4.0)]),
            # Ann's own turns, one over another, never talk over her.
            "over-5": HandMade([said("ann", 0.0, 4.0, 4), said("ann", 1.0, 3.0)]),
        }

        assert carrying(tmp_path, "talked over", clips) == 3

    def test_a_talkers_first_turn_in_each_clip_is_a_new_voice(self, tmp_path: Path) -> None:
        clips = {
            "voices-1": HandMade(
                [said("ann", 0, 2), said("bob", 3, 5), said("ann", 6, 8), said("carl", 9, 11), said("bob", 12, 14)]
            ),
            "voices-2": HandMade([said("ann", 0, 2), said("ann", 3, 5)]),
        }

        assert carrying(tmp_path, "new voice", clips) == 4

    def test_a_turn_lasting_1_s_or_less_is_a_short_reply(self, tmp_path: Path) -> None:
        clips = {
            "replies-1": HandMade([said("ann", 0, 0.4), said("bob", 1, 2), said("ann", 3, 4.01), said("bob", 5, 8)]),
        }

        assert carrying(tmp_path, "short reply", clips) == 2

    def test_a_phone_just_joined_a_turn_when_it_joined_on_the_first_phones_clock_in_the_10_s_before_it_or_during_it(
        self, tmp_path: Path
    ) -> None:
        # phone-2 is there by 0.5 s, so joined nobody's turn. phone-3 taps in at 20.5 s on its own clock, which runs
        # 0.5 s ahead of the first Phone's: it joined at 20 s.
        clip = HandMade(
            [
                said("ann", 1.0, 2.0),
                said("ann", 5.0, 9.0),
                said("ann", 19.0, 21.0),
                said("ann", 21.5, 22.5),
                said("ann", 30.0, 30.2),
                said("ann", 30.3, 31.0),
            ],
            later_phones=((0.4, 0.0, 0.0), (20.5, 0.5, 0.0)),
        )

        # During the turn at 19 s, and in the 10 s before those at 21.5 s and 30 s.
        assert carrying(tmp_path, "Phone just joined", {"joins-1": clip}) == 3

    def test_a_talker_whose_nearest_phone_is_1_5_m_or_more_away_is_far_from_every_phone(self, tmp_path: Path) -> None:
        clip = HandMade(
            [said("ann", 0, 2), said("bob", 3, 5), said("ann", 6, 8), said("carl", 9, 11)],
            nearest_phone_metres={"ann": 1.5, "bob": 1.49, "carl": 2.0},
        )

        assert carrying(tmp_path, "far from every Phone", {"far-1": clip}) == 3

    def test_a_turn_carrying_no_turn_label_is_plain_whatever_its_room(self, tmp_path: Path) -> None:
        turns = [said("ann", 0, 3), said("ann", 4, 7), said("bob", 8, 8.8), said("bob", 10, 13)]
        clips = {
            "plain-1": HandMade(turns),
            "plain-2": HandMade(turns, other_tables=3, reverberation_seconds=1.4, people=12),
        }

        # In each clip, Ann's second turn and Bob's second.
        assert carrying(tmp_path, "plain", clips) == 4

    @pytest.mark.parametrize(("label", "carrying_it"), [("noisy room", 2), ("echoey room", 3), ("big table", 5)])
    def test_every_moment_of_a_clip_carries_the_rooms_labels_beyond_a_typical_table(
        self, tmp_path: Path, label: str, carrying_it: int
    ) -> None:
        def turns(count: int) -> list[dict[str, Any]]:
            return [said("ann", 3 * number, 3 * number + 2) for number in range(count)]

        clips = {
            "room-1": HandMade(turns(1)),
            # Other tables talking.
            "room-2": HandMade(turns(2), other_tables=2),
            # Echoing longer than a Typical table's longest, 0.5 s.
            "room-3": HandMade(turns(3), reverberation_seconds=1.3),
            # More people than a Typical table's most, 10.
            "room-4": HandMade(turns(5), people=12),
            # As echoey and as full as a Typical table gets.
            "room-5": HandMade(turns(7), reverberation_seconds=0.5, people=10),
        }

        assert carrying(tmp_path, label, clips) == carrying_it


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
    def test_asked_for_fitting_clips_it_also_hears_each_one_never_heard_or_whose_hearing_no_longer_replays(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 1, "tiny-2": 1})
        # The Fitting set's first two clips send the Test set's audio, so share their hearings, but its tiny-2's Phone
        # joins later, so the hearing kept of that audio no longer replays for it.
        fitting = a_test_clip_set(shelf, {"tiny-1": 1, "tiny-2": 1, "tiny-3": 1}, joined_late=frozenset({"tiny-2"}))
        heard(shelf, made, tmp_path, {"tiny-1": 1, "tiny-2": 1})
        runpod, gpus = gpus_hearing(tmp_path, shelf, made, fitting)

        said = hear_on_gpus(["fitting"], a_mac(shelf, tmp_path), gpus)
        runpod.boot()

        assert said.startswith("Rented 1 GPU to hear 2 clips:")
        assert usable(shelf, fitting, tmp_path) == ["tiny-1", "tiny-2", "tiny-3"]
        assert usable(shelf, made, tmp_path) == ["tiny-1", "tiny-2"]

    def test_a_gpu_whose_clips_take_too_long_stops_hearing_in_time_to_end_itself_before_its_2_hour_stop(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, dict.fromkeys(numbered("tiny", range(1, 21)), 0))
        # 10 minutes a clip, far slower than planned: by the 2-hour stop, less 5 minutes to end, 11 clips are heard.
        runpod, gpus = gpus_hearing(tmp_path, shelf, made, each_clip=timedelta(minutes=10))

        said = hear_on_gpus(["every"], a_mac(shelf, tmp_path), gpus)
        runpod.boot()

        assert said.startswith("Rented 1 GPU to hear 20 clips:")
        assert usable(shelf, made, tmp_path) == numbered("tiny", range(1, 12))
        assert (list(runpod.ended), runpod.running) == (["gpu-1"], {})

    def test_with_nothing_left_to_hear_it_rents_nothing(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 1})
        heard(shelf, made, tmp_path, {"tiny-1": 1})
        runpod, gpus = gpus_hearing(tmp_path, shelf, made)

        said = hear_on_gpus([], a_mac(shelf, tmp_path), gpus)

        assert said == "Every clip asked for already has a Recorded hearing that replays, so no GPU was rented."
        assert runpod.started_with == {}


class TestRecordedHearingsBySpokenLanguage:
    def test_a_hearing_made_for_korean_is_not_found_for_the_same_audio_heard_as_english(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        # The same audio at the same place in both sets, one said in Korean, one in English.
        korean = a_test_clip_set(shelf, {"tiny-1": 1}, spoken_languages=["kor_Hang"])
        english = a_test_clip_set(shelf, {"tiny-1": 1}, spoken_languages=["eng_Latn"])
        heard(shelf, korean, tmp_path, {"tiny-1": 1})

        assert (usable(shelf, korean, tmp_path), usable(shelf, english, tmp_path)) == (["tiny-1"], [])

    def test_a_set_whose_record_names_no_spoken_languages_is_heard_as_english(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        before = a_test_clip_set(shelf, {"tiny-1": 1})
        named = a_test_clip_set(shelf, {"tiny-1": 1}, spoken_languages=["eng_Latn"])
        heard(shelf, before, tmp_path, {"tiny-1": 1})

        assert usable(shelf, named, tmp_path) == ["tiny-1"]


def kept_before_filing_by_language(shelf: FakeHomeShelf, bench_folder: Path) -> None:
    """Lays out every Recorded hearing on `shelf`, and each copy of one in `bench_folder`, as they were kept before
    hearings were filed by their spoken language, each kept again in the order it was; and AMI's transcripts where the
    Mac kept them before source audio was filed by collection."""
    kept_at = shelf.kept_at("recorded-hearings/")
    for name in sorted(kept_at, key=lambda name: kept_at[name]):
        _, _, after = name.removeprefix("recorded-hearings/").partition("/")
        shelf.put(f"recorded-hearings/{after}", shelf.files.pop(name))
    copies = bench_folder / "recorded-hearings"
    for language in list(copies.iterdir()) if copies.exists() else []:
        for audio in list(language.iterdir()):
            audio.rename(copies / audio.name)
        language.rmdir()
    if (bench_folder / "sources" / "ami").exists():
        (bench_folder / "sources" / "ami").rename(bench_folder / "ami")


class TestFilingHearingsByLanguage:
    def test_english_hearings_kept_before_replay_after_filing_with_no_gpu_rented_and_nothing_fetched_again(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 1, "tiny-2": 1})
        heard(shelf, made, tmp_path, {"tiny-1": 1, "tiny-2": 1})
        assert usable(shelf, made, tmp_path) == ["tiny-1", "tiny-2"]
        kept_before_filing_by_language(shelf, tmp_path / "bench")
        copies_before = sorted(path.name for path in (tmp_path / "bench").rglob("*.json.gz"))

        said = filed_by_language(a_mac(shelf, tmp_path))
        runpod, gpus = gpus_hearing(tmp_path, shelf, made)

        assert said == (
            "Filed 2 Recorded hearings as English on the Home shelf, and 2 copies of them on the Mac, so they replay "
            "as before; no GPU was rented."
        )
        assert hear_on_gpus([], a_mac(shelf, tmp_path), gpus).endswith("so no GPU was rented.")
        assert runpod.started_with == {}
        assert sorted(path.name for path in (tmp_path / "bench").rglob("*.json.gz")) == copies_before

    def test_filing_again_changes_nothing(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 1})
        heard(shelf, made, tmp_path, {"tiny-1": 1})
        usable(shelf, made, tmp_path)
        kept_before_filing_by_language(shelf, tmp_path / "bench")
        filed_by_language(a_mac(shelf, tmp_path))
        shelf_once = shelf.kept_at("")
        mac_once = sorted(str(path.relative_to(tmp_path)) for path in (tmp_path / "bench").rglob("*"))

        said = filed_by_language(a_mac(shelf, tmp_path))

        assert said == "Every Recorded hearing was already filed by language; nothing changed."
        assert (
            shelf.kept_at(""),
            sorted(str(path.relative_to(tmp_path)) for path in (tmp_path / "bench").rglob("*")),
        ) == (
            shelf_once,
            mac_once,
        )

    def test_amis_transcripts_are_filed_under_their_collection(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", LABELLED_MEETINGS)
        kept_before_filing_by_language(shelf, tmp_path / "bench")

        filed_by_language(a_mac(shelf, tmp_path))

        assert (tmp_path / "bench" / "sources" / "ami" / "ami_public_manual_1.6.2.zip").exists()
        assert not (tmp_path / "bench" / "ami").exists()


# The meaning labels Opus decides, written by hand, and the file in the test's folder the labelling command keeps
# English's in.
MEANING = ("name", "number", "question", "half sentence", "idiom", "points back", "turns on one word")
MEANING_LABELS = "material/eng_Latn/labels.json"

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


# Two short meetings, each turn naming the meaning labels the Opus fake labels it with.
LABELLED_MEETINGS: dict[str, list[AmiTurn]] = {
    "EN2001a": [
        ("A", 0.0, 2.0, "a question for you"),
        ("B", 2.5, 3.0, "yeah"),
        ("A", 4.0, 6.0, "an idiom with a number"),
    ],
    "IS1009b": [("A", 0.0, 3.0, "the remote control"), ("B", 3.5, 6.0, "it turns-on-one-word")],
}


def kept_labels(tmp_path: Path) -> dict[str, Any]:
    kept: dict[str, Any] = json.loads((tmp_path / MEANING_LABELS).read_text())
    return kept


def turns_labelled(asked: dict[str, Any]) -> list[int]:
    return [turn["turn"] for turn in asked["turns"]]


class TestTheMeaningLabels:
    def test_opus_labels_each_meetings_turns_through_the_subscription_into_a_file_of_meeting_turn_and_labels_alone(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", LABELLED_MEETINGS)
        asking, starter = labelling(tmp_path, Opus(), ("EN2001a", "IS1009b"))

        said = label_meetings(a_mac(shelf, tmp_path), asking)

        nothing: dict[str, list[int]] = {label: [] for label in sorted(MEANING)}
        assert kept_labels(tmp_path) == {
            "version": 1,
            "labels": sorted(MEANING),
            "meetings": {
                "EN2001a": nothing | {"question": [0], "idiom": [2], "number": [2]},
                "IS1009b": nothing | {"turns on one word": [1]},
            },
        }
        # AMI's words are never kept in git.
        kept = (tmp_path / MEANING_LABELS).read_text()
        assert not any(word in kept for word in ("you", "yeah", "remote", "control", "with"))
        assert said == "Made the meaning labels for 2 meetings, asking Opus 2 times for $0.50 of the subscription."
        forms = [each for each in starter.started if each.command[:2] == ("claude", "-p")]
        assert len(forms) == 2
        assert all("--json-schema" in each.command for each in forms)
        # Opus is told the meeting's language by its name, and nothing of what it will be read in.
        instructions = forms[0].command[forms[0].command.index("--system-prompt") + 1]
        assert "a meeting held in English" in instructions
        assert "Korean" not in instructions
        assert all("ANTHROPIC_API_KEY" not in each.environment for each in starter.started)

    def test_a_meeting_is_asked_in_runs_of_150_numbered_turns_in_order_each_with_the_5_turns_before_it(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", {"IS1009b": exchanges(134)})
        opus = Opus()
        asking, _ = labelling(tmp_path, opus, ("IS1009b",))

        label_meetings(a_mac(shelf, tmp_path), asking)

        assert sorted(turns_labelled(asked) for asked in opus.asked) == [
            list(range(0, 150)),
            list(range(150, 300)),
            list(range(300, 402)),
        ]
        second = next(asked for asked in opus.asked if asked["turns"][0]["turn"] == 150)
        # Turns 145 to 149: exchange 48's B and C, then exchange 49's A, B and C, each as AMI wrote it, punctuation
        # kept.
        assert second["before"] == [
            {"speaker": "B", "said": "yes."},
            {"speaker": "C", "said": "dates elder c48."},
            {"speaker": "A", "said": "apple banana a49."},
            {"speaker": "B", "said": "yes."},
            {"speaker": "C", "said": "dates elder c49."},
        ]
        assert second["turns"][0] == {"turn": 150, "speaker": "A", "said": "apple banana a50."}
        assert opus.asked[0]["before"] == []

    @pytest.mark.parametrize(
        "spoiled",
        [
            pytest.param([claude_code_printed({"turns": [{"turn": 0, "labels": []}]})], id="a turn left out"),
            pytest.param(
                [claude_code_printed({"turns": [{"turn": 0, "labels": ["slang"]}, {"turn": 1, "labels": []}]})],
                id="a label no route has",
            ),
            pytest.param(
                [claude_code_printed({"turns": [{"turn": 1, "labels": []}, {"turn": 0, "labels": []}]})],
                id="out of order",
            ),
        ],
    )
    def test_a_form_malformed_or_cut_off_is_asked_for_again(
        self, tmp_path: Path, spoiled: list[Ran | str | None]
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", {"IS1009b": LABELLED_MEETINGS["IS1009b"]})
        asking, _ = labelling(tmp_path, Opus(spoiled=list(spoiled)), ("IS1009b",))

        said = label_meetings(a_mac(shelf, tmp_path), asking)

        assert kept_labels(tmp_path)["meetings"]["IS1009b"]["turns on one word"] == [1]
        assert said.startswith("Made the meaning labels for 1 meeting, asking Opus 2 times")

    def test_labels_made_at_an_older_labelling_version_are_all_made_again(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", LABELLED_MEETINGS)
        opus = Opus()
        asking, _ = labelling(tmp_path, opus, ("EN2001a", "IS1009b"))
        label_meetings(a_mac(shelf, tmp_path), asking)
        older = kept_labels(tmp_path) | {"version": 0}
        (tmp_path / MEANING_LABELS).write_text(json.dumps(older))

        relabelled = label_meetings(a_mac(shelf, tmp_path), asking)

        assert (
            relabelled == "Made the meaning labels for 2 meetings, asking Opus 2 times for $0.50 of the subscription."
        )
        assert kept_labels(tmp_path)["version"] == 1
        assert len(opus.asked) == 4

    @pytest.mark.parametrize(
        ("spoiling", "refusal"),
        [
            (
                lambda kept: kept["meetings"].pop("IS1009b"),
                "The meaning labels aren't made for IS1009b, so nothing was picked: make them with scripts/bench label eng_Latn.",
            ),
            (
                lambda kept: kept.update(version=2),
                "The meaning labels were made at labelling version 2, not 1, so nothing was picked: make them again "
                "with scripts/bench label eng_Latn.",
            ),
            (
                lambda kept: [
                    kept["labels"].remove("idiom"),
                    *(each.pop("idiom") for each in kept["meetings"].values()),
                ],
                'The meaning labels hold no "idiom", so nothing was picked: make them again with scripts/bench label '
                "eng_Latn.",
            ),
        ],
    )
    def test_the_plan_check_refuses_a_label_the_labels_file_lacks(
        self, tmp_path: Path, spoiling: Any, refusal: str
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        kept = kept_labels(tmp_path)
        spoiling(kept)
        (tmp_path / MEANING_LABELS).write_text(json.dumps(kept))
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("[short reply]", "[idiom]"))

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == refusal
        assert "## Picked" not in plan.read_text()

    @pytest.mark.parametrize(
        ("labels", "refusal"),
        [
            # 1 in 2 meetings: 100 would take 200 Test meetings.
            (
                "idiom",
                "Only 1 Moments in the 2 Test meetings carry idiom, short of 100; at that rate 100 would take 200 Test "
                "meetings.",
            ),
            (
                "idiom, question",
                "Only 0 Moments in the 2 Test meetings carry idiom + question, short of 100; no number of Test "
                "meetings would make 100.",
            ),
        ],
    )
    def test_the_plan_check_refuses_meaning_labels_carried_by_too_few_moments_saying_how_many_meetings_100_would_take(
        self, tmp_path: Path, labels: str, refusal: str
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, LABELLED_MEETINGS)
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("[short reply]", f"[{labels}]"))

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == refusal

    def test_a_turn_is_long_past_12_s_of_speech_whatever_its_words(self, tmp_path: Path) -> None:
        # Each A's slow turn of a few words lasts over 12 s; B's quick turn of 40 words lasts 10 s, and C's 12 s exactly,
        # so only A's are long.
        meetings: dict[str, list[AmiTurn]] = {
            "EN2001a": [("A", 0.0, 13.0, "well I think"), ("B", 14.0, 24.0, " ".join(["yes"] * 40))],
            "IS1009b": [("A", 0.0, 12.5, "the remote control"), ("C", 13.0, 25.0, "so")],
        }
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, meetings)
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("[short reply]", "[long turn]"))

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == (
            "Only 2 Moments in the 2 Test meetings carry long turn, short of 100; at that rate 100 would take 100 Test "
            "meetings."
        )


class TestMakingByOpus:
    """Making by Opus, shown through the labelling command."""

    def test_a_form_never_filled_in_whole_stops_in_one_line_keeping_the_meetings_made_so_running_again_carries_on(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", LABELLED_MEETINGS)
        opus = Opus()
        asking, _ = labelling(tmp_path, opus, ("IS1009b",))
        label_meetings(a_mac(shelf, tmp_path), asking)
        opus.spoiled = [None] * 3
        asking, _ = labelling(tmp_path, opus, ("EN2001a", "IS1009b"))

        with pytest.raises(Stopped) as stopped:
            label_meetings(a_mac(shelf, tmp_path), asking)
        asked_before_again = len(opus.asked)
        again = label_meetings(a_mac(shelf, tmp_path), asking)
        once_all_are_made = label_meetings(a_mac(shelf, tmp_path), asking)

        assert str(stopped.value) == (
            "Opus filled in no whole form for EN2001a's turns 1 to 3 in 3 tries, so it stopped; the meetings already "
            "made are kept, so running it again carries on."
        )
        assert asked_before_again == 4
        assert again == "Made the meaning labels for 1 meeting, asking Opus 1 times for $0.25 of the subscription."
        assert once_all_are_made == "Every meeting already has its meaning labels, so Opus wasn't asked."
        assert sorted(kept_labels(tmp_path)["meetings"]) == ["EN2001a", "IS1009b"]
        assert len(opus.asked) == 5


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


class TestTheMaterial:
    def test_a_translation_plan_whose_spoken_language_has_no_test_meetings_is_refused_in_one_sentence(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("eng_Latn → kor_Hang", "kor_Hang → eng_Latn"))

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == "Korean has no Test meetings yet."
        assert "## Picked" not in plan.read_text()

    def test_a_hearing_plan_whose_language_has_no_test_clips_is_refused_in_one_sentence(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, made, tmp_path, {"tiny-1": 100})
        plan = a_plan(tmp_path / "bench", HEARING_PLAN.replace("eng_Latn", "kor_Hang"))

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, made, tmp_path / "bench")

        assert str(stopped.value) == "Korean has no Test clips yet."

    def test_a_pair_written_with_a_plain_arrow_reads_as_the_same_pair(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("→", "->"))

        run = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert results_of(run)["languages"] == "eng_Latn → kor_Hang"

    def test_an_old_run_naming_no_languages_is_watched_as_english_into_korean_by_its_meaning_strayed_limit(
        self, tmp_path: Path
    ) -> None:
        run = a_kept_translation_run(
            tmp_path / "runs",
            {"before": [], "after": [clause("hi", meaning_score=6.0), clause("so", meaning_score=8.0)]},
            naming_its_languages=False,
        )
        material = a_material(tmp_path)
        (tmp_path / "material" / "eng_Latn-kor_Hang" / "pair.json").write_text(json.dumps({"meaning_strayed": 7.0}))

        watched = TestClient(watching_page([run], tmp_path / "runs", material)).get("/watched").json()

        assert [(flag["kind"], flag["said"]) for flag in watched["flags"]] == [("Meaning strayed", "so")]
        assert watched["pairs"] == [{"spoken": "eng_Latn", "reading": "kor_Hang", "meaning_strayed_past": 7.0}]
        assert [(language["code"], language["name"]) for language in watched["languages"]] == [
            ("eng_Latn", "English"),
            ("kor_Hang", "Korean"),
        ]
        (stretch,) = watched["after"]["stretches"]
        assert [(c["spoken"], c["said"], [r["language"] for r in c["readings"]]) for c in stretch["clauses"]] == [
            ("eng_Latn", "hi", ["kor_Hang"]),
            ("eng_Latn", "so", ["kor_Hang"]),
        ]
        assert [(r["spoken"], r["reading"]) for r in stretch["readers"]] == [("eng_Latn", "kor_Hang")]

    def test_an_old_hearing_run_is_watched_as_english_heard(self, tmp_path: Path) -> None:
        run = a_kept_run(tmp_path / "runs", {"before": [], "after": [wrong("missed", 0, "kiwi", 0.0)]}, layout=7)

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [(language["code"], language["name"]) for language in watched["languages"]] == [("eng_Latn", "English")]
        assert watched["spoken"] == ["eng_Latn"]
        assert [(flag["kind"], flag["spoken"], flag["reading"]) for flag in watched["flags"]] == [
            ("Missed words", "eng_Latn", None)
        ]
        assert [clip["name"] for clip in watched["after"]["clips"]] == ["tiny-1"]


# A turn of an AI Hub debate, as its labelling JSON keeps it: its speaker's id, when it starts and ends, and its form,
# the transcriber's own notation in it.
type AiHubTurn = tuple[str, float, float, str]


def aihub_transcripts(bench_folder: Path, meetings: Mapping[str, Sequence[AiHubTurn]]) -> None:
    """A tiny copy of AI Hub's sample of meeting speech (dataset 464) on the Mac, holding `meetings` as its zip lays
    them out, its folder names in Korean, and Korean's Test meetings in the Bench material: all of them."""
    spoken_material(bench_folder.parent, "kor_Hang", "meetings", {"source": "aihub-464", "test": list(meetings)})
    kept = bench_folder / "sources" / "aihub-464" / "New_Sample.zip"
    kept.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(kept, "w") as sample:
        for meeting, turns in meetings.items():
            utterances = [
                {"id": f"{meeting}.1.1.{number}", "start": f"{start:.3f}", "end": f"{end:.3f}", "speaker_id": speaker}
                | {"speaker_role": "토론자", "form": form, "original_form": form}
                for number, (speaker, start, end, form) in enumerate(turns, start=1)
            ]
            labelling = {"metadata": {"title": meeting}, "speaker": [], "utterance": utterances}
            sample.writestr(
                f"라벨링데이터/TL1/공중파방송/의료/{meeting}.json", json.dumps(labelling, ensure_ascii=False)
            )
            sample.writestr(f"원천데이터/TS1/공중파방송/의료/{meeting}.wav", b"")


# A Korean debate's turns, each in AI Hub's notation: a figure said in words then written in figures, a borrowed word
# said in Hangul then written in Latin letters, filler words drawn out with a tilde, a range written with one, music
# tagged, speech no one could make out, a speaker no one knew, and a set phrase marked as an idiom on its written side.
AIHUB_DEBATE: list[AiHubTurn] = [
    ("DG0001", 0.0, 70.7, "(())"),
    ("DG0003", 70.7, 76.9, "어~ 보험료가 (십 점 이 퍼센트나)/(10.2퍼센트나) 올랐습니다."),
    ("?", 76.9, 79.0, "(엘에스디 와)/(lsd와) 같은 /(bgm) 약물 (())"),
    ("DG0002", 79.0, 82.5, "그~ (이삼 년)/(2~3년) 전부터 그랬죠?"),
    ("DG0003", 82.5, 86.0, "(토론은 여기에서 마무리하도록 하겠습니다)/(idiom)"),
]


class TestKoreanTestMeetings:
    def test_opus_labels_ai_hubs_turns_on_their_written_side_punctuation_kept_and_noise_left_out(
        self, tmp_path: Path
    ) -> None:
        aihub_transcripts(tmp_path / "bench", {"DGBAH21000195": AIHUB_DEBATE})
        opus = Opus()
        starter = FakeStarter()
        starter.answering = opus
        asking = Labelling("kor_Hang", ClaudeCode(starter, {"PATH": "/usr/bin"}), a_material(tmp_path))

        said = label_meetings(a_mac(FakeHomeShelf(SteppedClock()), tmp_path), asking)

        [asked] = opus.asked
        assert asked["turns"] == [
            {"turn": 0, "speaker": "DG0003", "said": "어 보험료가 10.2퍼센트나 올랐습니다."},
            {"turn": 1, "speaker": "?", "said": "lsd와 같은 약물"},
            {"turn": 2, "speaker": "DG0002", "said": "그 2~3년 전부터 그랬죠?"},
            {"turn": 3, "speaker": "DG0003", "said": "토론은 여기에서 마무리하도록 하겠습니다"},
        ]
        assert said.startswith("Made the meaning labels for 1 meeting")
        assert list(json.loads((tmp_path / "material" / "kor_Hang" / "labels.json").read_text())["meetings"]) == [
            "DGBAH21000195"
        ]

    def test_a_korean_into_english_reading_plays_ai_hubs_written_side_heard_without_punctuation(
        self, tmp_path: Path
    ) -> None:
        # 120 exchanges: a figure said in words, written in figures, then a short reply drawn out with a tilde.
        debate: list[AiHubTurn] = []
        for number in range(120):
            debate.append(
                ("DG0001", 6.0 * number, 6.0 * number + 3.0, "(십 점 이 퍼센트나)/(10.2퍼센트나) 올랐습니다.")
            )
            debate.append(("DG0002", 6.0 * number + 4.0, 6.0 * number + 4.5, "네~"))
        aihub_transcripts(tmp_path / "bench", {"DGBAH21000195": debate})
        starter = FakeStarter()
        starter.answering = Opus()
        shelf = FakeHomeShelf(SteppedClock())
        label_meetings(
            a_mac(shelf, tmp_path),
            Labelling("kor_Hang", ClaudeCode(starter, {"PATH": "/usr/bin"}), a_material(tmp_path)),
        )
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("eng_Latn → kor_Hang", "kor_Hang → eng_Latn"))

        run = read(
            plan, shelf, "no test clip set", tmp_path / "bench", Sides(shelf, "no test clip set", tmp_path / "bench")
        )

        clauses = [clause for stretch in results_of(run)["stretches"] for clause in stretch["first_shown"]]
        said = {word for clause in clauses for word in clause["said"].split()}
        # Made-up hearing hears the words as the speech model would write them: no punctuation, but for "…".
        assert {"10.2퍼센트나", "올랐습니다", "네"} <= said <= {"10.2퍼센트나", "올랐습니다", "네", "…"}
        assert all(clause["read"].startswith("[eng_Latn] ") for clause in clauses)


def said_like_english(tmp_path: Path, *codes: str) -> None:
    """Gives each of `codes` English's Test meetings and kept labels as its own, so each is spoken in a reading."""
    english = tmp_path / "material" / "eng_Latn"
    for code in codes:
        shutil.copytree(english, tmp_path / "material" / code, dirs_exist_ok=True)


def a_run_of(tmp_path: Path, languages: str, *spoken: str, **sides: Any) -> Path:
    """The run folder of a Translation plan of `languages`, its every spoken language among `spoken` given English's
    two meetings of 50 exchanges and their labels, its sides played as `sides` say."""
    shelf = FakeHomeShelf(SteppedClock())
    played = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
    said_like_english(tmp_path, *spoken)
    for name, value in sides.items():
        setattr(played, name, value)
    plan = a_plan(tmp_path / "bench", TRANSLATION.replace("eng_Latn → kor_Hang", languages))
    return read_run(plan, shelf, "no test clip set", tmp_path / "bench", played)


class TestSeveralReadings:
    def test_a_set_of_three_languages_plays_six_readings_each_in_its_own_folder_and_scored_on_its_own(
        self, tmp_path: Path
    ) -> None:
        run = a_run_of(tmp_path, "eng_Latn + spa_Latn + fra_Latn", "spa_Latn", "fra_Latn")

        folders = sorted(folder.name for folder in run.iterdir() if folder.is_dir())
        assert folders == sorted(
            [
                "eng_Latn-spa_Latn",
                "eng_Latn-fra_Latn",
                "spa_Latn-eng_Latn",
                "spa_Latn-fra_Latn",
                "fra_Latn-eng_Latn",
                "fra_Latn-spa_Latn",
            ]
        )
        for folder in folders:
            spoken, reading = folder.split("-")
            for played in ("before", "after"):
                results = json.loads((run / folder / played / "results.json").read_text())
                assert results["languages"] == f"{spoken} → {reading}"
                first = results["stretches"][0]["first_shown"][0]
                # The translator's fake marks each Clause with the Reading language it wrote it in.
                assert first["read"].startswith(f"[{reading}] ")
            assert "Lag, typical" in (run / folder / "comparison.md").read_text()

    def test_a_plan_with_readings_lacking_material_is_refused_whole_one_sentence_for_each_gap(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("eng_Latn → kor_Hang", "eng_Latn + kor_Hang + khm_Khmr"))

        with pytest.raises(Stopped) as stopped:
            read_run(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == "Korean has no Test meetings yet. Khmer has no Test meetings yet."
        assert "## Picked" not in plan.read_text()
        assert sides.played == []
        assert not (tmp_path / "bench" / "runs").exists()

    def test_each_reading_picks_its_own_moments_under_its_languages_and_keeps_its_own_before(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(
            tmp_path / "bench",
            TRANSLATION.replace("eng_Latn → kor_Hang", "[eng_Latn → kor_Hang, eng_Latn -> spa_Latn]"),
        )

        first = read_run(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        second = read_run(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        section = plan.read_text().split("## Picked\n\n")[1]
        korean = section.index("### eng_Latn → kor_Hang\n\n| Meeting | Turns | Labels |\n")
        spanish = section.index("### eng_Latn → spa_Latn\n\n| Meeting | Turns | Labels |\n")
        assert korean < spanish
        # Each reading picks 100 Moments: every short reply of the two meetings.
        assert section.count("| EN2001a | 2, 5, 8, ") == 2
        # The first run played before and after of each reading; the second only after, each before kept.
        assert sides.played == ["play"] * 6
        for pair in ("eng_Latn-kor_Hang", "eng_Latn-spa_Latn"):
            assert (second / pair / "before" / "results.json").read_text() == (
                first / pair / "before" / "results.json"
            ).read_text()
            assert f"kept from run {first.name}," in (second / pair / "comparison.md").read_text()

    def test_a_run_of_three_languages_is_watched_whole_each_clause_once_with_every_reader_beside_it(
        self, tmp_path: Path
    ) -> None:
        run = a_run_of(tmp_path, "eng_Latn + spa_Latn + fra_Latn", "spa_Latn", "fra_Latn")

        watched = (
            TestClient(watching_page([run.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        assert watched["run"] == run.name
        assert [(language["code"], language["name"]) for language in watched["languages"]] == [
            ("eng_Latn", "English"),
            ("spa_Latn", "Spanish"),
            ("fra_Latn", "French"),
        ]
        assert watched["spoken"] == ["eng_Latn", "spa_Latn", "fra_Latn"]
        every_pair = [
            ("eng_Latn", "spa_Latn"),
            ("eng_Latn", "fra_Latn"),
            ("spa_Latn", "eng_Latn"),
            ("spa_Latn", "fra_Latn"),
            ("fra_Latn", "eng_Latn"),
            ("fra_Latn", "spa_Latn"),
        ]
        assert [(pair["spoken"], pair["reading"], pair["meaning_strayed_past"]) for pair in watched["pairs"]] == [
            (*pair, None) for pair in every_pair
        ]
        # Every language here is "said" from English's meetings, so each stretch holds each Clause once per language
        # it was said in, read by the other two.
        first = watched["after"]["stretches"][0]
        assert [
            (c["spoken"], c["said"], [(r["language"], r["text"]) for r in c["readings"]]) for c in first["clauses"][:3]
        ] == [
            (
                "eng_Latn",
                "apple banana elder",
                [("spa_Latn", "[spa_Latn] APPLE BANANA ELDER"), ("fra_Latn", "[fra_Latn] APPLE BANANA ELDER")],
            ),
            (
                "spa_Latn",
                "apple banana elder",
                [("eng_Latn", "[eng_Latn] APPLE BANANA ELDER"), ("fra_Latn", "[fra_Latn] APPLE BANANA ELDER")],
            ),
            (
                "fra_Latn",
                "apple banana elder",
                [("eng_Latn", "[eng_Latn] APPLE BANANA ELDER"), ("spa_Latn", "[spa_Latn] APPLE BANANA ELDER")],
            ),
        ]
        assert [(reader["spoken"], reader["reading"]) for reader in first["readers"]] == every_pair
        assert len(watched["after"]["stretches"]) == len(
            json.loads((run / "eng_Latn-spa_Latn" / "after" / "results.json").read_text())["stretches"]
        )
        # Each pair's figures and Flags are its own.
        assert list(dict.fromkeys((mark["spoken"], mark["reading"]) for mark in watched["whole_run"])) == every_pair
        assert [mark["name"] for mark in watched["whole_run"]][:5] == [
            "Lag, typical",
            "Lag, slowest 1 in 10",
            "Erasure, characters taken back per 100 shown",
            "Meaning score, as first shown",
            "Meaning score, as finally shown",
        ]
        assert {(flag["spoken"], flag["reading"]) for flag in watched["flags"]} == set(every_pair)

    def test_one_reading_of_a_run_can_still_be_watched_alone(self, tmp_path: Path) -> None:
        run = a_run_of(tmp_path, "[eng_Latn → kor_Hang, spa_Latn → eng_Latn]", "spa_Latn")
        runs = tmp_path / "bench" / "runs"

        watched = (
            TestClient(watching_page([f"{run.name}/spa_Latn-eng_Latn"], runs, a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        assert watched["run"] == run.name
        assert watched["spoken"] == ["spa_Latn"]
        clause = watched["after"]["stretches"][0]["clauses"][0]
        assert clause["readings"][0]["text"].startswith("[eng_Latn] ")


class TestBeforeCodeOlderThanLanguages:
    """The code before a change may be older than plans naming their languages: it refuses a plan naming them, and
    plays only what every run of its route played then."""

    @staticmethod
    def older_before(tmp_path: Path) -> None:
        """The working copy, its branch split off a main older than plans naming their languages."""
        folder = tmp_path / "working copy"
        folder.mkdir()
        git(folder, "init", "--quiet", "--initial-branch", "main")
        (folder / ".gitignore").write_text(".venv/\n")
        committed(folder, "before", names_languages=False)
        git(folder, "switch", "--quiet", "--create", "try-it")
        committed(folder, "after")

    def test_before_is_handed_the_plan_without_its_languages_when_they_are_what_it_played(self, tmp_path: Path) -> None:
        self.older_before(tmp_path)
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})

        run = read(a_plan(tmp_path / "bench", TRANSLATION), shelf, "no test clip set", tmp_path / "bench", sides)

        # Only before's code was older: it was handed the plan with no languages, and played what runs played then.
        [handed] = sides.older_plans
        assert "languages" not in handed
        assert "route: translation" in handed
        assert "| EN2001a | 2, 5, 8, " in handed
        assert json.loads((run / "before" / "results.json").read_text())["Played"] == results_of(run)["Played"]

    def test_a_pair_it_never_played_is_a_first_reading_played_after_alone(self, tmp_path: Path) -> None:
        self.older_before(tmp_path)
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        said_like_english(tmp_path, "kor_Hang")
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("eng_Latn → kor_Hang", "eng_Latn + kor_Hang"))

        run = read_run(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        # Before played what runs played then, English read in Korean, and nothing of Korean read in English.
        assert (run / "eng_Latn-kor_Hang" / "before").is_dir()
        assert not (run / "kor_Hang-eng_Latn" / "before").exists()
        [handed] = sides.older_plans
        assert "languages" not in handed


class TestAFirstReading:
    """A reading the code before a change can't play, its language having no material there, plays after alone, saying
    it has nothing before to compare; any other reading of the plan still plays both sides."""

    def test_a_language_with_no_material_before_the_change_plays_after_alone_and_says_so(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": HandMade(turns_of(100, KOREAN_PLAIN_WORDS, KOREAN_REPLIES))})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, plain_words=KOREAN_PLAIN_WORDS, replies=KOREAN_REPLIES)
        spoken_material(tmp_path, "kor_Hang", "clips", {"test": made, "fitting": None})
        a_working_copy(tmp_path, before_lacking=["kor_Hang"])
        sides = Sides(shelf, made, tmp_path / "bench")
        plan = "route: hearing\nlanguages: kor_Hang\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]"

        run = read(a_plan(tmp_path / "bench", plan), shelf, made, tmp_path / "bench", sides)

        assert sorted(kept.name for kept in run.iterdir()) == ["after", "comparison.json", "comparison.md"]
        assert sides.played == ["unheard", "play"]
        assert not (tmp_path / "bench" / "before-code").exists()
        comparison = json.loads((run / "comparison.json").read_text())
        assert comparison["before"]["first_reading"] is True
        said = (run / "comparison.md").read_text()
        assert "- Plain turns: 0 wrong characters per 100 said." in said
        assert re.search(
            r"- This is a first reading: the code before this change, commit \w{7}, can't play Korean, so only after "
            r"played, with nothing before to compare\.",
            said,
        )
        first = "Korean: a first reading, with nothing before to compare."
        assert first in capsys.readouterr().out
        assert first in first_view_said(run.parent, a_material(tmp_path))

    def test_a_plan_plays_before_for_each_reading_before_can_play_and_after_alone_for_the_rest(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        said_like_english(tmp_path, "kor_Hang")
        a_working_copy(tmp_path, before_lacking=["kor_Hang"])
        plan = a_plan(tmp_path / "bench", TRANSLATION.replace("eng_Latn → kor_Hang", "eng_Latn + kor_Hang"))

        run = read_run(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert (run / "eng_Latn-kor_Hang" / "before" / "results.json").is_file()
        assert not (run / "kor_Hang-eng_Latn" / "before").exists()
        assert "Lag, typical: 2.5 s → 2.5 s" in (run / "eng_Latn-kor_Hang" / "comparison.md").read_text()
        first = (run / "kor_Hang-eng_Latn" / "comparison.md").read_text()
        assert "- Lag, typical: 2.5 s." in first
        assert "This is a first reading" in first
        with TestClient(watching_page([str(run)], tmp_path / "bench" / "runs", a_material(tmp_path))) as page:
            watched = page.get("/watched").json()
        assert (
            "Korean read in English: a first reading, with nothing before to compare." in watched["first_view"]["notes"]
        )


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

    def test_erasure_counts_visible_characters_so_a_khmer_letter_with_stacked_signs_counts_once(
        self, tmp_path: Path
    ) -> None:
        # Haiku writes each letter as កុំ: one letter, with a vowel sign below and a sign above, three code points.
        run = a_translation_reading(tmp_path, each_letter_as=KHMER_LETTER)

        first = results_of(run)["stretches"][0]
        assert "កុំ" in first["first_shown"][0]["read"]
        # Each clause, as the translator's fake writes it before putting it into Khmer, has one visible character for
        # each of its characters but spaces.
        assert first["characters_shown"] == sum(
            len(f"[kor_Hang] {clause['said'].upper()}".replace(" ", "")) for clause in first["first_shown"]
        )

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

    def test_it_says_how_long_the_reading_took_and_what_the_route_cant_see_and_never_pass_or_fail(
        self, tmp_path: Path
    ) -> None:
        run = a_translation_reading(tmp_path, haiku_seconds=0.5, after_in_hangul=True)

        said = (run / "comparison.md").read_text()
        assert results_of(run)["Translation asks"]["failed"] == 0
        assert "no reply" not in said
        # Only Haiku's waits take time on the Mac's clock: after's, inside the reading, and before's, played fresh.
        after = results_of(run)["took_seconds"]
        before = json.loads((run / "before" / "results.json").read_text())["took_seconds"]
        assert after > 0 and before > 0
        assert f"- The reading took {round(after):d} s, {round(after):d} s of it playing and scoring after." in said
        assert f"that took {round(before):d} s, which isn't part of the minute." in said
        assert (
            "- What this route can't see: how the translator uses long memory, a faster or slower translator, a single "
            "wrong number or name, a slight lean toward textbook Korean order, invented content as its own count, and "
            "hearing getting worse." in said
        )
        for unsaid in ("pass", "fail", "seed", "repeat", "plain", "Judge", "judge"):
            assert unsaid not in said

    def test_it_stops_in_one_line_keeping_nothing_when_the_meaning_scorer_cant_load(self, tmp_path: Path) -> None:
        unloadable = FakeMeaningScorer()
        unloadable.fails = True

        with pytest.raises(Stopped) as stopped:
            a_translation_reading(tmp_path, meaning_scorer=unloadable)

        assert str(stopped.value) == (
            "The Meaning score model couldn't be downloaded or loaded, so the reading kept nothing."
        )
        assert not list((tmp_path / "bench" / "runs").iterdir())


class TestMeaningScoresRemembered:
    def test_no_clause_is_scored_twice_in_a_reading_even_when_first_and_finally_shown_alike(
        self, tmp_path: Path
    ) -> None:
        scorer = FakeMeaningScorer()

        run = a_translation_reading(tmp_path, meaning_scorer=scorer)

        before = json.loads((run / "before" / "results.json").read_text())
        pairs = {
            (clause["said"], clause["read"])
            for stretch in before["stretches"]
            for shown in ("first_shown", "finally_shown")
            for clause in stretch[shown]
        }
        # Each Clause shown is the same Korean first and finally, and both meetings say the same words: each pair is
        # scored once, by before, and after, the same code, scores nothing afresh.
        assert sorted(scorer.asked) == sorted(pairs)
        assert before["Meaning scores"] == {"fresh": len(pairs), "remembered": 0}
        assert results_of(run)["Meaning scores"] == {"fresh": 0, "remembered": len(pairs)}
        assert results_of(run)["Meaning score"] == before["Meaning score"]

    def test_a_reading_whose_pairs_are_all_remembered_never_loads_the_scorer(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(tmp_path / "bench", TRANSLATION)
        first = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        sides.meaning_scorer = FakeMeaningScorer()
        sides.meaning_scorer.fails = True

        second = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        remembered = results_of(first)["Meaning scores"]["remembered"]
        assert results_of(second)["Meaning scores"] == {"fresh": 0, "remembered": remembered}
        assert results_of(second)["stretches"] == results_of(first)["stretches"]
        assert (
            f"- The Meaning score model scored 0 Clauses fresh for after, so it wasn't loaded, and took {remembered} "
            "scores from earlier readings." in (second / "comparison.md").read_text()
        )

    def test_a_pair_is_scored_fresh_once_the_scorer_is_another_model(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(tmp_path / "bench", TRANSLATION)
        first = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        sides.meaning_scorer = FakeMeaningScorer()
        sides.meaning_scorer.model = "another fake"

        second = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        scored = json.loads((first / "before" / "results.json").read_text())["Meaning scores"]["fresh"]
        assert results_of(second)["Meaning scores"] == {"fresh": scored, "remembered": 0}
        assert (
            f"- The Meaning score model scored {scored} Clauses fresh for after, and took 0 scores from earlier "
            "readings." in (second / "comparison.md").read_text()
        )


def where(stretch: dict[str, Any]) -> tuple[str, float, float, list[int]]:
    """Where a stretch kept in results.json was played: its meeting, from and to, and its Moments' turns."""
    return stretch["meeting"], stretch["from_s"], stretch["to_s"], stretch["moments"]


class TestTranslationBeforeAndAfter:
    def test_before_plays_once_on_a_commit_and_is_kept_and_every_reading_of_a_plan_gets_the_same_made_up_mistakes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        plan = a_plan(tmp_path / "bench", TRANSLATION)

        first = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        played_by_the_first = list(sides.played)
        second = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert played_by_the_first == ["play", "play"]
        # The second reading plays only after: before is kept from the first.
        assert sides.played == ["play", "play", "play"]
        assert (second / "before" / "results.json").read_text() == (first / "before" / "results.json").read_text()
        tallies = [
            json.loads((run / side / "results.json").read_text())["Made-up hearing"]
            for run in (first, second)
            for side in ("before", "after")
        ]
        assert all(tally == tallies[0] for tally in tallies)
        assert tallies[0]["dropped_share"] > 0
        assert tallies[0]["misheard_share"] > 0
        assert "random_seed" not in capsys.readouterr().out
        said = (second / "comparison.md").read_text()
        assert "with the same made-up mistakes" in said
        assert "random_seed" not in said
        assert f"kept from run {first.parent.name}," in said
        assert "played before fresh" not in said
        said_first = (first / "comparison.md").read_text()
        assert "kept from run" not in said_first
        assert re.search(
            r"^- This reading played before fresh, as none was kept for this commit and plan; that took \d+ s, which "
            r"isn't part of the minute\.$",
            said_first,
            re.MULTILINE,
        )

    def test_after_asks_haiku_nothing_when_the_code_changes_no_translation_ask(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        sides.haiku_seconds = 5.0

        run = read(a_plan(tmp_path / "bench", TRANSLATION), shelf, "no test clip set", tmp_path / "bench", sides)

        before = json.loads((run / "before" / "results.json").read_text())
        after = results_of(run)
        asks = before["Translation asks"]["asks"]
        haiku_before, haiku_after = sides.haiku
        # Both meetings say the same words, so before already asks some asks twice, the second time remembered.
        fresh = len(haiku_before.asked)
        assert 0 < fresh < asks
        assert before["Translation asks"] | {"per_minute": None} == {
            "asks": asks,
            "fresh": fresh,
            "remembered": asks - fresh,
            "failed": 0,
            "unseen": 0,
            "per_minute": None,
        }
        assert before["Haiku"] == {"dollars": fresh / 100}
        # Every ask after made is word for word one before made, so each is answered at once from the replies kept.
        assert after["Translation asks"] == before["Translation asks"] | {"fresh": 0, "remembered": asks, "failed": 0}
        assert after["Haiku"] == {"dollars": 0.0}
        assert haiku_after.asked == []
        assert after["took_seconds"] < 5.0
        assert after["stretches"] == before["stretches"]
        said = (run / "comparison.md").read_text()
        assert f"- After asked Haiku 0 asks fresh, for $0, and answered {asks} from remembered replies." in said
        assert "- No other figure moved." in said

    def test_an_ask_changed_by_the_code_goes_to_haiku_and_is_then_remembered(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        # After asks for Hangul: the same words, under other instructions.
        sides.after_in_hangul = True
        plan = a_plan(tmp_path / "bench", TRANSLATION)

        first = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        second = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        _, first_after, second_after = sides.haiku
        asked_first = results_of(first)["Translation asks"]
        assert asked_first["fresh"] == len(first_after.asked) > 0
        assert results_of(first)["Haiku"] == {"dollars": asked_first["fresh"] / 100}
        assert second_after.asked == []
        assert results_of(second)["Translation asks"] == asked_first | {"fresh": 0, "remembered": asked_first["asks"]}
        assert results_of(second)["stretches"] == results_of(first)["stretches"]

    def test_asks_haiku_never_answered_are_counted_side_by_side_and_said(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        sides.haiku_answers = 50

        run = read(a_plan(tmp_path / "bench", TRANSLATION), shelf, "no test clip set", tmp_path / "bench", sides)

        haiku_before, haiku_after = (len(haiku.asked) for haiku in sides.haiku)
        before = json.loads((run / "before" / "results.json").read_text())["Translation asks"]
        after = results_of(run)["Translation asks"]
        assert before["failed"] == haiku_before - 50 > 0
        assert after["failed"] == max(0, haiku_after - 50)
        assert (
            f"- Haiku gave no reply to {before['failed']} of before's fresh asks and {after['failed']} of after's; their "
            "words waited for the next ask, so showed later." in (run / "comparison.md").read_text()
        )

    def test_every_stretch_plays_at_once_never_with_more_than_100_asks_out_to_haiku(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(100), "IS1009b": exchanges(100, 100)})
        plan = a_plan(
            tmp_path / "bench",
            "route: translation\nlanguages: eng_Latn → kor_Hang\nlabels: [short reply]\nmoments: 200",
        )

        read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        haiku_before, _ = sides.haiku
        assert haiku_before.most_at_once == 100

    def test_each_stretch_plays_from_the_turn_before_its_moment_until_the_moments_bubble_closes(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        # Each "yes" follows A's turn, which began 2 s before it; its Bubble closes 1.5 s after it, at C's pause.
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})

        run = read(a_plan(tmp_path / "bench", TRANSLATION), shelf, "no test clip set", tmp_path / "bench", sides)

        played = [where(stretch) for stretch in results_of(run)["stretches"]]
        assert len(played) == 100
        assert played[:2] == [("EN2001a", 0.0, 4.0, [1]), ("EN2001a", 6.0, 10.0, [4])]

    def test_stretches_overlapping_in_one_meeting_play_as_one(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        # A "yes" every 2 s: each stretch starts at the "yes" before, inside the stretch before it.
        replies: list[AmiTurn] = [("B", 2.0 * k, 2.0 * k + 0.5, "yes") for k in range(50)]
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": replies, "IS1009b": replies})

        run = read(a_plan(tmp_path / "bench", TRANSLATION), shelf, "no test clip set", tmp_path / "bench", sides)

        assert [where(stretch) for stretch in results_of(run)["stretches"]] == [
            ("EN2001a", 0.0, 100.0, list(range(50))),
            ("IS1009b", 0.0, 100.0, list(range(50))),
        ]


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

    def test_reading_the_same_two_sides_twice_gives_the_same_marks_and_ranges(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        sides.after_in_hangul = True
        plan = a_plan(tmp_path / "bench", TRANSLATION)

        first = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        second = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert figure_lines(first) == figure_lines(second)
        assert len(figure_lines(first)) == 5


class TestThePickedSection:
    def test_the_bench_writes_into_a_translation_plan_what_it_picked_with_no_limits(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        replies: list[AmiTurn] = [("B", 2.0 * k, 2.0 * k + 0.5, "yes") for k in range(50)]
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": replies, "IS1009b": replies})
        plan = a_plan(tmp_path / "bench", TRANSLATION)

        read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        section = plan.read_text().split("## Picked\n\n")[1]
        assert section.startswith(
            "Written by the Bench; delete this section to pick again. Turns are numbered from 1, in the order begun.\n\n"
            "| Meeting | Turns | Labels |\n| --- | --- | --- |\n| EN2001a | 1, 2, 3, 4, 5, "
        )
        assert "| IS1009b | 1, 2, 3, 4, 5, " in section
        assert "limit" not in section
        assert "Measure" not in section
        assert "Expected" not in section

    def test_the_bench_writes_into_a_hearing_plan_what_it_picked_what_playing_it_takes_and_each_measures_limit(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, made, tmp_path, {"tiny-1": 100})
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER, First shown: 2, Erasure]",
        )

        read(plan, shelf, made, tmp_path / "bench")

        section = plan.read_text().split("## Picked\n\n")[1]
        assert section.startswith(
            "Written by the Bench; delete this section to pick again. Turns are numbered from 1, in Answer key order."
            "\n\n| Test clip | Turns | Labels |\n| --- | --- | --- |\n| tiny-1 | 2, 4, 6, "
        )
        assert "\nExpected: 304 s of audio from 1 Test clip played whole, about 49 s a side once warm.\n" in section
        assert section.endswith(
            "Each Measure shown, and the limit beside it:\n\n"
            "- tcpWER: reported, no limit\n"
            "- First shown: 2 s or less, typical and slowest\n"
            "- Erasure: under 0.2\n"
        )


def a_kept_run(
    runs: Path,
    wrong_words: Mapping[str, Sequence[dict[str, Any]]],
    who_is_who: Sequence[dict[str, Any]] = (),
    lines: Mapping[str, Sequence[dict[str, Any]]] | None = None,
    language: str | None = None,
    layout: int = 8,
) -> str:
    """The name of a Hearing run kept in `runs` whose sides each played the Test clip "tiny-1", ann's three turns then
    bob's, said in `language`, or naming none, with the words `wrong_words` gives that side shown wrong, the lines
    `lines` gives it shown, and `who_is_who`, as its Watching file in `layout` keeps them."""
    run = runs / "2026-12-14-0930-kept"
    answer_key = [
        {"speaker": "ann", "start_s": 0.0, "end_s": 1.5, "words": []},
        {"speaker": "ann", "start_s": 3.0, "end_s": 4.5, "words": []},
        {"speaker": "ann", "start_s": 6.0, "end_s": 7.5, "words": []},
        {"speaker": "bob", "start_s": 7.5, "end_s": 8.0, "words": []},
    ]
    for played, wrong in wrong_words.items():
        clip = {
            "situation": "tiny",
            "name": "tiny-1",
            "phones": [],
            "answer_key": answer_key,
            "scores": [],
            "wrong_words": list(wrong),
            "lines": list((lines or {}).get(played, [])),
            "who_is_who": list(who_is_who),
            "intestines": [],
        }
        (run / played).mkdir(parents=True)
        results = {"route": "hearing", "rows": []} | ({} if language is None else {"languages": language})
        (run / played / "results.json").write_text(json.dumps(results))
        (run / played / "watching.json").write_text(
            json.dumps({"layout": layout, "plan": "kept", "started": "2026-12-14T09:30:00", "clips": [clip]})
        )
    (run / "comparison.json").write_text(json.dumps({"before": {"kept_from": None}, "rows": []}))
    return run.name


def wrong(kind: str, turn: int, said: str, start_s: float, shown: str = "", voice: str | None = None) -> dict[str, Any]:
    """A word said in `turn` from `start_s`, for half a second, that a side kept as shown wrong."""
    return {
        "kind": kind,
        "turn": turn,
        "said": said,
        "start_s": start_s,
        "end_s": start_s + 0.5,
        "shown": shown,
        "voice": voice,
    }


def line(voice: str, words: str, start_s: float, end_s: float) -> dict[str, Any]:
    """A line a side kept as shown, heard from `start_s` to `end_s`, shown quickly."""
    return {"voice": voice, "words": words, "start_s": start_s, "end_s": end_s, "first_shown_s": 0.5, "slow": False}


class TestWatching:
    def test_it_serves_a_hearing_run_both_its_sides_its_flags_and_its_recordings(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {99: None})
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]",
        )
        first = read(plan, shelf, made, tmp_path / "bench")
        second = read(plan, shelf, made, tmp_path / "bench")
        runs = tmp_path / "bench" / "runs"

        fresh = TestClient(watching_page([first.parent.name], runs, a_material(tmp_path))).get("/watched").json()
        page = TestClient(watching_page([str(second)], runs, a_material(tmp_path)))
        watched = page.get("/watched").json()

        assert (fresh["run"], fresh["kept_from"]) == (first.parent.name, None)
        assert (watched["run"], watched["kept_from"]) == (second.parent.name, first.parent.name)
        for played in ("before", "after"):
            (clip,) = watched[played]["clips"]
            assert (clip["situation"], clip["name"]) == ("tiny", "tiny-1")
            assert [phone["name"] for phone in clip["phones"]] == ["phone-1"]
            assert [word["text"] for word in clip["answer_key"][0]["words"]] == ["apple", "banana", "cherry"]
            assert [row["row"] for row in clip["scores"]] == ["short reply", "plain turns"]
        # The last of ann's lines, never heard, is flagged on both sides, whether the before side played fresh or not.
        for served in (fresh, watched):
            assert served["flags"] == [
                {
                    "kind": "Missed words",
                    "status": "still there",
                    "spoken": "eng_Latn",
                    "reading": None,
                    "place": "tiny-1",
                    "from_s": 297.0,
                    "to_s": 298.5,
                    "said": "ann: apple banana cherry",
                    "before": "",
                    "after": "",
                }
            ]
        recording = page.get("/recordings/tiny-1/phone-1")
        assert recording.content == shelf.get(f"test-clip-sets/{made}/tiny-1/phone-1.flac")
        assert page.get("/recordings/tiny-1/phone-9").status_code == 404

    @pytest.mark.parametrize(
        ("kept", "refusal"),
        [
            (
                {"after": ("hearing", None)},
                "The after side of 2026-12-14-0930-old was played by code older than this Watching page; read its plan again to watch it.",
            ),
            (
                {"before": ("hearing", {"plan": "old", "started": "2026-12-01T09:30:00", "clips": []})},
                "The before side of 2026-12-14-0930-old was played by code older than this Watching page; read its plan again to watch it.",
            ),
            (
                {
                    "before": (
                        "hearing",
                        {"layout": 6, "plan": "old", "started": "2026-12-01T09:30:00", "clips": [], "stretches": []},
                    )
                },
                "The before side of 2026-12-14-0930-old was played by code older than this Watching page; read its plan again to watch it.",
            ),
            (
                {"before": ("translation", None), "after": ("translation", None)},
                "The before side of 2026-12-14-0930-old was played by code older than this Watching page; read its plan again to watch it.",
            ),
        ],
    )
    def test_it_refuses_in_one_line_a_run_older_than_watching(
        self, tmp_path: Path, kept: dict[str, tuple[str, dict[str, Any] | None]], refusal: str
    ) -> None:
        run = tmp_path / "runs" / "2026-12-14-0930-old"
        today = {"layout": 8, "plan": "old", "started": "2026-12-01T09:30:00", "clips": []}
        for played in ("before", "after"):
            route, watching = kept.get(played, ("hearing", today))
            (run / played).mkdir(parents=True)
            (run / played / "results.json").write_text(json.dumps({"route": route}))
            if watching is not None:
                (run / played / "watching.json").write_text(json.dumps(watching))

        with pytest.raises(Stopped) as stopped:
            watching_page([run.name], tmp_path / "runs", a_material(tmp_path))

        assert str(stopped.value) == refusal

    def test_it_refuses_in_one_line_a_run_stopped_before_its_comparison(self, tmp_path: Path) -> None:
        run = a_kept_run(tmp_path / "runs", {"before": [], "after": []})
        (tmp_path / "runs" / run / "comparison.json").unlink()

        with pytest.raises(Stopped) as stopped:
            watching_page([run], tmp_path / "runs", a_material(tmp_path))

        assert str(stopped.value) == f"{run} stopped before comparing its sides, so there is nothing to watch."

    def test_each_side_keeps_every_word_shown_wrong(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        # Words said once only, so where a word went wrong is plain, not shifted onto a like turn.
        answer_key = turns_of(100)
        for turn, words in ((20, "kiwi lemon mango"), (40, "nutmeg olive pepper"), (60, "quince radish sage")):
            for word, text in zip(answer_key[turn]["words"], words.split(), strict=True):
                word["text"] = text
        made = a_test_clip_set(shelf, {"tiny-1": HandMade(answer_key)})
        heard(
            shelf,
            made,
            tmp_path,
            {"tiny-1": 100},
            {
                10: None,
                # Heard as said, but not as the Answer key has it.
                20: Said("ann", 60.0, "nutmeg ollie pepper", heard_by={"phone-1": 0.1}),
                30: Said("bob", 90.0, "quince radish sage", heard_by={"phone-1": 0.1}),
            },
        )
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]",
        )
        run = read(plan, shelf, made, tmp_path / "bench")

        watched = (
            TestClient(watching_page([run.parent.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        for played in ("before", "after"):
            (clip,) = watched[played]["clips"]
            assert clip["wrong_words"] == [
                {
                    "kind": "missed",
                    "turn": 20,
                    "said": "kiwi",
                    "start_s": 30.0,
                    "end_s": 30.5,
                    "shown": "",
                    "voice": None,
                },
                {
                    "kind": "missed",
                    "turn": 20,
                    "said": "lemon",
                    "start_s": 30.5,
                    "end_s": 31.0,
                    "shown": "",
                    "voice": None,
                },
                {
                    "kind": "missed",
                    "turn": 20,
                    "said": "mango",
                    "start_s": 31.0,
                    "end_s": 31.5,
                    "shown": "",
                    "voice": None,
                },
                {
                    "kind": "misheard",
                    "turn": 40,
                    "said": "olive",
                    "start_s": 60.5,
                    "end_s": 61.0,
                    "shown": "ollie",
                    "voice": "voice 1",
                },
                {
                    "kind": "wrong person",
                    "turn": 60,
                    "said": "quince",
                    "start_s": 90.0,
                    "end_s": 90.5,
                    "shown": "quince",
                    "voice": "voice 2",
                },
                {
                    "kind": "wrong person",
                    "turn": 60,
                    "said": "radish",
                    "start_s": 90.5,
                    "end_s": 91.0,
                    "shown": "radish",
                    "voice": "voice 2",
                },
                {
                    "kind": "wrong person",
                    "turn": 60,
                    "said": "sage",
                    "start_s": 91.0,
                    "end_s": 91.5,
                    "shown": "sage",
                    "voice": "voice 2",
                },
            ]

    @pytest.mark.parametrize(
        ("measures", "slow"),
        [("[tcpWER, First shown: 1.2]", (False, True, False)), ("[tcpWER]", (True, True, True))],
    )
    def test_a_line_shown_is_slow_only_past_first_shown_limit(
        self, tmp_path: Path, measures: str, slow: tuple[bool, ...]
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {1: None})
        plan = a_plan(
            tmp_path / "bench",
            f"route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: {measures}",
        )
        run = read(plan, shelf, made, tmp_path / "bench")

        watched = (
            TestClient(watching_page([run.parent.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        # Ann's second line was never heard, so the third shown is bob's second reply.
        for played in ("before", "after"):
            (clip,) = watched[played]["clips"]
            assert clip["lines"][:3] == [
                {
                    "voice": "voice 1",
                    "words": "apple banana cherry",
                    "start_s": 0.0,
                    "end_s": 1.484375,
                    "first_shown_s": 1.2,
                    "slow": slow[0],
                },
                {
                    "voice": "voice 2",
                    "words": "yes",
                    "start_s": 1.5,
                    "end_s": 1.984375,
                    "first_shown_s": 2.2,
                    "slow": slow[1],
                },
                {
                    "voice": "voice 2",
                    "words": "no",
                    "start_s": 4.5,
                    "end_s": 4.984375,
                    "first_shown_s": 1.2,
                    "slow": slow[2],
                },
            ]

    def test_each_side_keeps_which_voices_each_speaker_was_shown_as(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        # dan speaks once, after the last exchange, and is never heard; ann says one line's words once only, so where
        # they went is plain.
        answer_key = [*turns_of(100), said("dan", 300.0, 300.5)]
        for word, text in zip(answer_key[60]["words"], ("quince", "radish", "sage"), strict=True):
            word["text"] = text
        made = a_test_clip_set(shelf, {"tiny-1": HandMade(answer_key)})
        # That line is heard as a third voice's.
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {30: Said("carol", 90.0, "quince radish sage", {"phone-1": 0.1})})
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]",
        )
        run = read(plan, shelf, made, tmp_path / "bench")

        watched = (
            TestClient(watching_page([run.parent.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        for played in ("before", "after"):
            (clip,) = watched[played]["clips"]
            assert clip["who_is_who"] == [
                {"speaker": "ann", "voices": ["voice 1", "voice 3"], "words_shown": 300},
                {"speaker": "bob", "voices": ["voice 2"], "words_shown": 100},
                {"speaker": "dan", "voices": [], "words_shown": 0},
            ]
        assert [flag for flag in watched["flags"] if flag["kind"] == "Voice split"] == [
            {
                "kind": "Voice split",
                "status": "still there",
                "spoken": "eng_Latn",
                "reading": None,
                "place": "tiny-1",
                "from_s": 90.0,
                "to_s": 91.5,
                "said": "ann: quince radish sage",
                "before": "voice 3: quince radish sage",
                "after": "voice 3: quince radish sage",
            }
        ]

    def test_it_serves_a_translation_run_its_clauses_and_what_its_reader_was_sent(self, tmp_path: Path) -> None:
        run = a_translation_reading(tmp_path)

        watched = (
            TestClient(watching_page([run.parent.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        assert (watched["run"], watched["route"]) == (run.parent.name, "translation")
        for played in ("before", "after"):
            assert len(watched[played]["stretches"]) == len(
                json.loads((run / played / "results.json").read_text())["stretches"]
            )
        first = watched["after"]["stretches"][0]
        assert (first["place"], first["meeting"], first["from_s"], first["to_s"], first["moments"]) == (
            "EN2001a 0",
            "EN2001a",
            0.0,
            4.0,
            [1],
        )
        # Made-up hearing misheard A's "a0" as "elder" and missed B's "yes"; A's last word ended 1.5 s in, C's 4.5 s
        # in, and each Clause showed 2.5 s after.
        assert [
            (c["spoken"], c["said"], c["said_s"], [tuple(reading.values()) for reading in c["readings"]])
            for c in first["clauses"]
        ] == [
            ("eng_Latn", "apple banana elder", 1.5, [("kor_Hang", "[kor_Hang] APPLE BANANA ELDER", 4.0, 2.5, 0.0)]),
            ("eng_Latn", "dates elder c0", 4.5, [("kor_Hang", "[kor_Hang] DATES ELDER C0", 7.0, 2.5, 0.0)]),
        ]
        assert [(language["code"], language["name"]) for language in watched["languages"]] == [
            ("eng_Latn", "English"),
            ("kor_Hang", "Korean"),
        ]
        assert watched["spoken"] == ["eng_Latn"]
        assert watched["pairs"] == [{"spoken": "eng_Latn", "reading": "kor_Hang", "meaning_strayed_past": 5.0}]
        ((reader, received),) = [((r["spoken"], r["reading"]), r["received"]) for r in first["readers"]]
        assert reader == ("eng_Latn", "kor_Hang")

        # The reader sees the Speaking cue from when A's first words reach the Bubbles until A's Korean shows, the
        # Bubble sent again at each beat its words change; then the same for C.
        sent = [
            (
                got["at"],
                got["message"]["id"],
                " ".join(w["text"] for w in got["message"]["translated"]),
                got["message"]["speaking"],
            )
            for got in received
        ]
        assert sent == [
            (2.25, 0, "", True),
            (2.75, 0, "", True),
            (3.25, 0, "", True),
            (3.75, 0, "", True),
            (4.0, 0, "[kor_Hang] APPLE BANANA ELDER", False),
            (5.25, 1, "", True),
            (5.75, 1, "", True),
            (6.25, 1, "", True),
            (6.75, 1, "", True),
            (7.0, 1, "[kor_Hang] DATES ELDER C0", False),
        ]


class TestHearingFlags:
    def test_words_shown_wrong_make_one_flag_a_kind_a_turn(self, tmp_path: Path) -> None:
        kept = [
            wrong("missed", 0, "kiwi", 0.0),
            wrong("missed", 0, "lemon", 0.5),
            wrong("misheard", 1, "olive", 3.5, "ollie", "voice 1"),
            wrong("missed", 1, "pepper", 4.0),
            wrong("wrong person", 2, "quince", 6.0, "quince", "voice 2"),
            wrong("wrong person", 2, "radish", 6.5, "radish", "voice 2"),
        ]
        run = a_kept_run(tmp_path / "runs", {"before": kept, "after": kept})

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert watched["flags"] == [
            {
                "kind": "Missed words",
                "status": "still there",
                "spoken": "eng_Latn",
                "reading": None,
                "place": "tiny-1",
                "from_s": 0.0,
                "to_s": 1.0,
                "said": "ann: kiwi lemon",
                "before": "",
                "after": "",
            },
            {
                "kind": "Misheard",
                "status": "still there",
                "spoken": "eng_Latn",
                "reading": None,
                "place": "tiny-1",
                "from_s": 3.5,
                "to_s": 4.0,
                "said": "ann: olive",
                "before": "voice 1: ollie",
                "after": "voice 1: ollie",
            },
            {
                "kind": "Missed words",
                "status": "still there",
                "spoken": "eng_Latn",
                "reading": None,
                "place": "tiny-1",
                "from_s": 4.0,
                "to_s": 4.5,
                "said": "ann: pepper",
                "before": "",
                "after": "",
            },
            {
                "kind": "Wrong person",
                "status": "still there",
                "spoken": "eng_Latn",
                "reading": None,
                "place": "tiny-1",
                "from_s": 6.0,
                "to_s": 7.0,
                "said": "ann: quince radish",
                "before": "voice 2: quince radish",
                "after": "voice 2: quince radish",
            },
        ]

    def test_a_voice_split_is_a_word_shown_under_its_speakers_other_voice(self, tmp_path: Path) -> None:
        kept = [
            wrong("wrong person", 1, "olive", 3.5, "olive", "voice 3"),
            wrong("wrong person", 2, "quince", 6.0, "quince", "voice 2"),
            wrong("wrong person", 3, "yes", 7.5, "yes", "voice 3"),
        ]
        run = a_kept_run(
            tmp_path / "runs",
            {"before": kept, "after": kept},
            [
                {"speaker": "ann", "voices": ["voice 1", "voice 3"], "words_shown": 9},
                {"speaker": "bob", "voices": ["voice 2"], "words_shown": 1},
            ],
        )

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [(flag["kind"], flag["said"], flag["after"]) for flag in watched["flags"]] == [
            ("Voice split", "ann: olive", "voice 3: olive"),
            ("Wrong person", "ann: quince", "voice 2: quince"),
            ("Wrong person", "bob: yes", "voice 3: yes"),
        ]

    def test_words_of_a_language_scored_in_characters_are_said_as_written(self, tmp_path: Path) -> None:
        kept = [wrong("misheard", 0, "이", 0.0, "이", "voice 2"), wrong("misheard", 0, "번", 0.5, "번", "voice 2")]
        kept += [wrong("missed", 1, "회", 3.0), wrong("missed", 1, "의", 3.5)]
        run = a_kept_run(tmp_path / "runs", {"before": [], "after": kept}, language="kor_Hang")

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [(f["kind"], f["spoken"], f["said"], f["after"]) for f in watched["flags"]] == [
            ("Misheard", "kor_Hang", "ann: 이번", "voice 2: 이번"),
            ("Missed words", "kor_Hang", "ann: 회의", ""),
        ]

    def test_a_flag_is_new_still_there_or_fixed_beside_what_each_side_showed_in_its_turn(self, tmp_path: Path) -> None:
        run = a_kept_run(
            tmp_path / "runs",
            {
                "before": [wrong("missed", 0, "kiwi", 0.0), wrong("misheard", 1, "olive", 3.5, "ollie", "voice 1")],
                "after": [
                    wrong("missed", 0, "lemon", 0.5),
                    wrong("missed", 1, "olive", 3.5),
                    wrong("wrong person", 3, "yes", 7.5, "yes", "voice 1"),
                ],
            },
            lines={
                "before": [
                    line("voice 1", "lemon", 0.5, 1.0),
                    line("voice 1", "ollie pepper", 3.5, 4.5),
                    line("voice 2", "yes", 7.5, 8.0),
                ],
                "after": [
                    line("voice 1", "kiwi", 0.0, 0.5),
                    line("voice 1", "pepper", 4.0, 4.5),
                    line("voice 1", "yes", 7.5, 8.0),
                ],
            },
        )

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [
            (flag["kind"], flag["status"], flag["from_s"], flag["before"], flag["after"]) for flag in watched["flags"]
        ] == [
            # A Flag on both sides stays still there though its words moved within the turn.
            ("Missed words", "still there", 0.5, "", ""),
            ("Missed words", "new", 3.5, "voice 1: ollie pepper", ""),
            ("Misheard", "fixed", 3.5, "voice 1: ollie", "voice 1: pepper"),
            ("Wrong person", "new", 7.5, "voice 2: yes", "voice 1: yes"),
        ]


def a_kept_translation_run(
    runs: Path,
    clauses: Mapping[str, Sequence[dict[str, Any]]],
    languages: str | None = None,
    naming_its_languages: bool = True,
) -> str:
    """The name of a Translation run kept in `runs` whose sides each played one stretch, EN2002a from 1530 s to 1550 s,
    holding the Clauses `clauses` gives that side, in `languages`, or naming none, as English → Korean; its Watching
    files as today's code keeps them, or as code before they named their languages kept them."""
    run = runs / "2026-12-14-0930-kept"
    spoken, reading = (languages or "eng_Latn → kor_Hang").split(" → ")
    for played, kept in clauses.items():
        stretch = {
            "place": "EN2002a 1530",
            "meeting": "EN2002a",
            "from_s": 1530.0,
            "to_s": 1550.0,
            "moments": [510],
        }
        if naming_its_languages:
            stretch |= {
                "clauses": [
                    {
                        "spoken": spoken,
                        "said": each["english"],
                        "said_s": each["said_s"],
                        "readings": [
                            {
                                "language": reading,
                                "text": each["korean"],
                                "shown_s": each["shown_s"],
                                "lag_s": each["lag_s"],
                                "meaning_score": each["meaning_score"],
                            }
                        ],
                    }
                    for each in kept
                ],
                "readers": [{"spoken": spoken, "reading": reading, "received": []}],
            }
        else:
            stretch |= {"clauses": list(kept), "received": []}
        (run / played).mkdir(parents=True)
        results = {"route": "translation", "stretches": []} | ({} if languages is None else {"languages": languages})
        (run / played / "results.json").write_text(json.dumps(results))
        (run / played / "watching.json").write_text(
            json.dumps(
                {
                    "layout": 8 if naming_its_languages else 7,
                    "plan": "kept",
                    "started": "2026-12-14T09:30:00",
                    "stretches": [stretch],
                }
            )
        )
    (run / "comparison.json").write_text(json.dumps({"before": {"kept_from": None}, "figures": {}}))
    return run.name


def clause(
    english: str, korean: str = "회의", said_s: float = 1.0, lag_s: float = 2.0, meaning_score: float = 0.0
) -> dict[str, Any]:
    """A Clause a side kept as first shown, as code before Watching files named their languages kept it: by default
    read in Korean, quick and keeping its meaning."""
    return {
        "english": english,
        "korean": korean,
        "said_s": said_s,
        "shown_s": said_s + lag_s,
        "lag_s": lag_s,
        "meaning_score": meaning_score,
    }


class TestTranslationFlags:
    def test_clauses_left_untranslated_are_fixed_once_in_hangul(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = labelled_meetings(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        sides.after_in_hangul = True
        plan = a_plan(tmp_path / "bench", TRANSLATION)
        first = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        second = read(plan, shelf, "no test clip set", tmp_path / "bench", sides)
        runs = tmp_path / "bench" / "runs"

        fresh = TestClient(watching_page([first.parent.name], runs, a_material(tmp_path))).get("/watched").json()
        reused = TestClient(watching_page([second.parent.name], runs, a_material(tmp_path))).get("/watched").json()

        assert reused["kept_from"] == first.parent.name
        for served in (fresh, reused):
            left = [flag for flag in served["flags"] if flag["kind"] == "Left untranslated"]
            # The fake writes the English in capitals after a "[kor_Hang]" tag: copied, where its words outweigh the
            # tag's letters, as in "[kor_Hang] APPLE BANANA ELDER" but not "[kor_Hang] YES".
            assert {flag["status"] for flag in left} == {"fixed"}
            assert "yes" not in {flag["said"] for flag in left}
            # Hangul holds none of the English words in capitals the fake Meaning scorer looks for.
            assert {(flag["kind"], flag["status"]) for flag in served["flags"]} == {
                ("Left untranslated", "fixed"),
                ("Meaning strayed", "new"),
            }
            assert left[0] == {
                "kind": "Left untranslated",
                "status": "fixed",
                "spoken": "eng_Latn",
                "reading": "kor_Hang",
                "place": "EN2001a 0",
                "from_s": 1.5,
                "to_s": 4.0,
                "said": "apple banana elder",
                "before": "[kor_Hang] APPLE BANANA ELDER",
                "after": fresh["after"]["stretches"][0]["clauses"][0]["readings"][0]["text"],
            }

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

    @pytest.mark.parametrize(
        ("kept", "kinds"),
        [
            # English runs about twice as long as the Korean it translates, so this is an ordinary translation.
            (clause("회의를 시작합시다", "Let's get this meeting started, shall we, everyone"), []),
            # Past six times that, at 98 letters for these 8 Korean ones, Haiku explained.
            (clause("회의를 시작합시다", "a" * 97), []),
            (clause("회의를 시작합시다", "a " * 98), ["Haiku explained instead of translating"]),
            # Korean copied into the English was left untranslated, whatever script it is in.
            (clause("회의를 시작합시다", "회의를 시작합시다."), ["Left untranslated"]),
            (clause("회의를 시작합시다", "Let's start 회의를"), []),
            # No Meaning-strayed limit is kept for Korean → English yet, so no score is past it.
            (clause("회의", "The meeting", meaning_score=25.0), []),
        ],
    )
    def test_a_korean_into_english_clause_is_flagged_by_its_own_pair(
        self, tmp_path: Path, kept: dict[str, Any], kinds: list[str]
    ) -> None:
        run = a_kept_translation_run(tmp_path / "runs", {"before": [], "after": [kept]}, "kor_Hang → eng_Latn")

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [flag["kind"] for flag in watched["flags"]] == kinds

    def test_a_pair_with_no_meaning_strayed_limit_reports_meaning_scores_and_flags_none_strayed(
        self, tmp_path: Path
    ) -> None:
        run = a_kept_translation_run(
            tmp_path / "runs",
            {"before": [], "after": [clause("hola", "hello", meaning_score=24.0)]},
            "spa_Latn → eng_Latn",
        )

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert watched["pairs"] == [{"spoken": "spa_Latn", "reading": "eng_Latn", "meaning_strayed_past": None}]
        assert [
            r["meaning_score"] for s in watched["after"]["stretches"] for c in s["clauses"] for r in c["readings"]
        ] == [24.0]
        assert watched["flags"] == []

    def test_a_pair_with_no_normal_length_ratio_yet_flags_no_haiku_explaining(self, tmp_path: Path) -> None:
        # French's length against English isn't measured yet, so even 200 letters for "bonjour" aren't judged.
        run = a_kept_translation_run(
            tmp_path / "runs", {"before": [], "after": [clause("bonjour", "a " * 200)]}, "fra_Latn → eng_Latn"
        )

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert watched["flags"] == []

    def test_a_flag_is_matched_by_kind_stretch_and_clause(self, tmp_path: Path) -> None:
        run = a_kept_translation_run(
            tmp_path / "runs",
            {
                "before": [
                    clause("the meeting", "회의", 4.0, lag_s=12.5),
                    clause("the meeting", "그 회의", 6.0),
                    clause("to", "to", 7.0),
                ],
                "after": [
                    clause("the meeting", "회의", 4.5, lag_s=6.0),
                    clause("the meeting", "그 회의", 6.5, lag_s=8.0),
                    clause("to", "에", 7.0, meaning_score=6.0),
                ],
            },
        )

        watched = TestClient(watching_page([run], tmp_path / "runs", a_material(tmp_path))).get("/watched").json()

        assert [
            (flag["kind"], flag["status"], flag["from_s"], flag["to_s"], flag["said"], flag["before"], flag["after"])
            for flag in watched["flags"]
        ] == [
            ("Slow to appear", "still there", 4.5, 10.5, "the meeting", "회의", "회의"),
            ("Slow to appear", "new", 6.5, 14.5, "the meeting", "그 회의", "그 회의"),
            ("Left untranslated", "fixed", 7.0, 9.0, "to", "to", "에"),
            ("Meaning strayed", "new", 7.0, 9.0, "to", "to", "에"),
        ]
        assert {flag["place"] for flag in watched["flags"]} == {"EN2002a 1530"}


# The plan of a Hearing reading of short replies, scored by every Measure that times what was shown.
HEARING_PLAN = (
    "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER, First shown, Final]"
)


def a_mumbled_clip(shelf: FakeHomeShelf, tmp_path: Path) -> str:
    """The fingerprint of a Test clip set of one Test clip of 100 exchanges, heard with ann's first line mumbled, so it
    shows "…" and is guessed."""
    made = a_test_clip_set(shelf, {"tiny-1": 100})
    mumbled = Said("ann", 0.0, " ".join(PLAIN_WORDS), heard_by={"phone-1": 0.1}, mumbled=True)
    heard(shelf, made, tmp_path, {"tiny-1": 100}, {0: mumbled})
    return made


def watched_moments(side: Path, label: str) -> list[float]:
    """When each moment labelled `label` happened in a side's one Test clip, in seconds on the session's clock."""
    (clip,) = json.loads((side / "watching.json").read_text())["clips"]
    return [moment["at"] for moment in clip["intestines"] if moment["label"] == label]


class TestAHearingReading:
    def test_erasure_counts_visible_characters_taken_back_for_each_saved_one_as_translations_does(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, made, tmp_path, {"tiny-1": 100})
        plan = "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [Erasure]"

        run = read(a_plan(tmp_path / "bench", plan), shelf, made, tmp_path / "bench")

        short_replies = next(row for row in results_of(run)["rows"] if row["row"] == "short reply")
        # Each 5 replies in turn, "yes", "no", "sure", "right" and "okay", saved as said: 18 visible characters.
        assert short_replies["saved_characters"] == 20 * 18
        assert short_replies["Erasure"] == {"per_saved_character": 0.0, "limit": "under 0.2"}


# A plain turn said in Korean, borrowing an English word, and Korean short replies.
KOREAN_PLAIN_WORDS = ("이번", "quarter의", "예산은")
KOREAN_REPLIES = ("네", "아니요", "좋아요", "맞아요", "그래요")


class TestHearingScoredInCharacters:
    def test_a_korean_reading_counts_wrong_characters_a_misheard_borrowed_word_once(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": HandMade(turns_of(100, KOREAN_PLAIN_WORDS, KOREAN_REPLIES))})
        # Ann's 51st line heard with "quarter" as "kwarter": two letters wrong, but one borrowed word.
        kwarter = Said("ann", 50 * EXCHANGE_SECONDS, "이번 kwarter의 예산은", heard_by={"phone-1": 0.1})
        heard(
            shelf,
            made,
            tmp_path,
            {"tiny-1": 100},
            {50: kwarter},
            plain_words=KOREAN_PLAIN_WORDS,
            replies=KOREAN_REPLIES,
        )
        spoken_material(tmp_path, "kor_Hang", "clips", {"test": made, "fitting": None})
        plan = "route: hearing\nlanguages: kor_Hang\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]"

        run = read(a_plan(tmp_path / "bench", plan), shelf, made, tmp_path / "bench")

        plain = next(row for row in results_of(run)["rows"] if row["row"] == "plain turns")
        # Each plain turn is 7 characters, "quarter" one of them: 이 번 quarter 의 예 산 은.
        assert (plain["words_said"], plain["wrong_words"]) == (plain["turns"] * 7, 1)
        assert "Plain turns: 0.14 → 0.14 wrong characters per 100 said" in (run / "comparison.md").read_text()


# A Hearing plan of English and Korean at one table, scored by tcpWER alone.
MIXED_PLAN = "route: hearing\nlanguages: eng_Latn + kor_Hang\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]"


def a_mixed_table(shelf: FakeHomeShelf, tmp_path: Path, english_heard: Mapping[int, Said | None] | None = None) -> str:
    """English's Test clip set, of one clip of 100 exchanges, its ann's lines heard as `english_heard` says, and
    Korean's of one of 100 Korean exchanges, each heard, kept in the test's Bench material; English's fingerprint."""
    english = a_test_clip_set(shelf, {"tiny-1": 100})
    heard(shelf, english, tmp_path, {"tiny-1": 100}, english_heard)
    korean = a_test_clip_set(
        shelf, {"tiny-1": HandMade(turns_of(100, KOREAN_PLAIN_WORDS, KOREAN_REPLIES))}, spoken_languages=["kor_Hang"]
    )
    heard(shelf, korean, tmp_path, {"tiny-1": 100}, plain_words=KOREAN_PLAIN_WORDS, replies=KOREAN_REPLIES)
    spoken_material(tmp_path, "kor_Hang", "clips", {"test": korean, "fitting": None})
    return english


# Ann's 41st line says a Korean word the speech model barely hears, spelling it in Latin letters a little likelier.
KOREAN_WORD_HEARD_IN_LATIN = {
    40: Said(
        "ann",
        40 * EXCHANGE_SECONDS,
        "apple 바나나 cherry",
        heard_by={"phone-1": 0.1},
        misheard_by={"phone-1": "apple ban cherry"},
        unsure=True,
        mumbled=True,
    )
}
# Hangul, the script Korean is written in.
HANGUL = re.compile(r"[\uac00-\ud7a3]")


def decoded(run: Path, side: str) -> dict[str, int]:
    """How many of `side`'s windows were decoded fresh and how many taken from those the Mac remembers."""
    return dict(json.loads((run / side / "results.json").read_text())["Decoding"])


class TestAMixedTable:
    """A Hearing plan naming a set of languages replays each one's own Test clips with all of them its Spoken
    languages, giving each language its own error rate."""

    def test_a_korean_word_dropped_when_english_alone_is_kept_and_each_language_has_its_own_error_rate(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        english = a_mixed_table(shelf, tmp_path, KOREAN_WORD_HEARD_IN_LATIN)
        alone_plan = HEARING_PLAN.replace("[tcpWER, First shown, Final]", "[tcpWER]")

        alone = read(
            a_plan(tmp_path / "bench", alone_plan, "2026-12-14-0930-alone"), shelf, english, tmp_path / "bench"
        )
        mixed = read(
            a_plan(tmp_path / "bench", MIXED_PLAN, "2026-12-14-0931-mixed"), shelf, english, tmp_path / "bench"
        )

        def line_at_120_s(run: Path, clip: str) -> str:
            [played] = [
                each
                for each in json.loads((run / "after" / "watching.json").read_text())["clips"]
                if each["name"] == clip
            ]
            [line] = [line["words"] for line in played["lines"] if line["start_s"] == 120.0]
            return str(line)

        assert line_at_120_s(alone, "tiny-1") == "apple ban cherry"
        assert HANGUL.search(line_at_120_s(mixed, "eng_Latn:tiny-1"))
        rows = [(row["row"], row["language"]) for row in results_of(mixed)["rows"]]
        assert rows == [
            ("short reply", "eng_Latn"),
            ("plain turns", "eng_Latn"),
            ("short reply", "kor_Hang"),
            ("plain turns", "kor_Hang"),
        ]
        assert "English + Korean" in first_view_said(mixed.parent, a_material(tmp_path))
        said = (mixed / "comparison.md").read_text()
        assert re.search(r"- Plain turns in English: [\d.]+ → [\d.]+ wrong words per 100 said", said)
        assert re.search(r"- Plain turns in Korean: [\d.]+ → [\d.]+ wrong characters per 100 said", said)

    def test_it_plays_from_the_clips_recorded_hearings_hearing_nothing_anew(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        english = a_mixed_table(shelf, tmp_path)
        hearings = shelf.names("recorded-hearings/")

        run = read(a_plan(tmp_path / "bench", MIXED_PLAN), shelf, english, tmp_path / "bench")

        assert {clip["name"] for clip in results_of(run)["test_clips"]} == {"eng_Latn:tiny-1", "kor_Hang:tiny-1"}
        assert shelf.names("recorded-hearings/") == hearings

    def test_a_language_with_no_test_clips_yet_is_heard_as_spoken_and_said_unplayed(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        english = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, english, tmp_path, {"tiny-1": 100})

        run = read(a_plan(tmp_path / "bench", MIXED_PLAN), shelf, english, tmp_path / "bench")

        assert {row["language"] for row in results_of(run)["rows"]} == {"eng_Latn"}
        assert (
            "- Korean had no Test clips yet, so none were played, though it was a Spoken language of every Test clip "
            "played."
        ) in (run / "comparison.md").read_text()

    def test_its_decodings_are_remembered_apart_from_those_of_one_language(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        english = a_mixed_table(shelf, tmp_path)
        alone_plan = HEARING_PLAN.replace("[tcpWER, First shown, Final]", "[tcpWER]")
        read(a_plan(tmp_path / "bench", alone_plan, "2026-12-14-0930-alone"), shelf, english, tmp_path / "bench")
        read(
            a_plan(tmp_path / "bench", alone_plan.replace("eng_Latn", "kor_Hang"), "2026-12-14-0931-korean"),
            shelf,
            english,
            tmp_path / "bench",
        )

        run = read(a_plan(tmp_path / "bench", MIXED_PLAN, "2026-12-14-0932-mixed"), shelf, english, tmp_path / "bench")

        # Before decoded the mixed table afresh, neither language's own decodings used; after found them remembered.
        assert decoded(run, "before")["fresh"] > 0
        assert decoded(run, "after") == {"fresh": 0, "remembered": sum(decoded(run, "before").values())}

    def test_its_decodings_are_shared_by_a_plan_naming_its_languages_in_another_order(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        english = a_mixed_table(shelf, tmp_path)
        reordered = MIXED_PLAN.replace("eng_Latn + kor_Hang", "kor_Hang + eng_Latn")
        read(a_plan(tmp_path / "bench", reordered, "2026-12-14-0930-korean-first"), shelf, english, tmp_path / "bench")

        run = read(
            a_plan(tmp_path / "bench", MIXED_PLAN, "2026-12-14-0931-english-first"), shelf, english, tmp_path / "bench"
        )

        assert decoded(run, "before")["fresh"] == 0 < decoded(run, "before")["remembered"]


class TestWrongLanguage:
    def test_a_bubble_given_a_language_other_than_its_speakers_is_flagged_and_counted_in_the_runs_details(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        # Ann's 51st line heard as noise written in Hangul, which no one at an English table speaks; every other line
        # is heard in English, as said.
        noise = Said("ann", 50 * EXCHANGE_SECONDS, "사과 바나나 체리", heard_by={"phone-1": 0.1})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {50: noise})
        plan = "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]"

        run = read(a_plan(tmp_path / "bench", plan), shelf, made, tmp_path / "bench")

        watched = TestClient(watching_page([str(run)], tmp_path / "bench" / "runs", a_material(tmp_path)))
        served = watched.get("/watched").json()
        # A set kept before speakers' languages were, said in English, is every speaker's.
        (clip,) = served["after"]["clips"]
        assert {(turn["speaker"], turn["language"]) for turn in clip["answer_key"]} == {
            ("ann", "eng_Latn"),
            ("bob", "eng_Latn"),
        }
        assert [flag for flag in served["flags"] if flag["kind"] == "Wrong language"] == [
            {
                "kind": "Wrong language",
                "status": "still there",
                "spoken": "eng_Latn",
                "reading": None,
                "place": "tiny-1",
                "from_s": 150.0,
                "to_s": 151.5,
                "said": "ann, in English: apple banana cherry",
                "before": "in no language spoken here: voice 1: 사과 바나나 체리",
                "after": "in no language spoken here: voice 1: 사과 바나나 체리",
            }
        ]
        # How often it happened is in the run's details, never in its first view.
        assert results_of(run)["wrong_language"] == {"bubbles": 200, "given_wrong": 1}
        assert "- Wrong language: 1 of 200 Bubbles → 1 of 200." in (run / "comparison.md").read_text()


class TestHearingGuessesRemembered:
    def test_a_hearing_reading_reads_the_same_each_time_though_haiku_answers_otherwise_and_slower_each_time(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_mumbled_clip(shelf, tmp_path)
        sides = Sides(shelf, made, tmp_path / "bench")
        guesser = sides.hearing(made, BUILDS).guesser
        assert isinstance(guesser, FakeTranslator)
        guesser.fickle = True

        run = read(a_plan(tmp_path / "bench", HEARING_PLAN), shelf, made, tmp_path / "bench", sides)

        # Before asked the one guess fresh; after, the same ask, was answered from what before was told.
        assert len(guesser.guessed) == 1
        guessed = {
            side: json.loads((run / side / "results.json").read_text())["Haiku guesses"] for side in ("before", "after")
        }
        assert [(each["fresh"], each["remembered"]) for each in guessed.values()] == [(1, 0), (0, 1)]
        comparison = json.loads((run / "comparison.json").read_text())
        assert (comparison["rows"], comparison["test_clips"], comparison["whole_side"]) == ([], [], {})
        assert "No other figure moved." in (run / "comparison.md").read_text()

    def test_a_fresh_guess_and_a_remembered_one_each_arrive_the_fixed_wait_after_being_asked_for(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_mumbled_clip(shelf, tmp_path)
        sides = Sides(shelf, made, tmp_path / "bench")
        guesser = sides.hearing(made, BUILDS).guesser
        assert isinstance(guesser, FakeTranslator)
        guesser.fickle = True

        run = read(a_plan(tmp_path / "bench", HEARING_PLAN), shelf, made, tmp_path / "bench", sides)

        for played in ("before", "after"):
            (asked,) = watched_moments(run / played, "guess asked")
            (answered,) = watched_moments(run / played, "guessed")
            assert answered - asked == pytest.approx(2.0)

    def test_an_ask_given_no_reply_is_not_kept_so_is_asked_again_next_time(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_mumbled_clip(shelf, tmp_path)
        sides = Sides(shelf, made, tmp_path / "bench")
        guesser = sides.hearing(made, BUILDS).guesser
        assert isinstance(guesser, FakeTranslator)
        guesser.fails = True

        run = read(a_plan(tmp_path / "bench", HEARING_PLAN), shelf, made, tmp_path / "bench", sides)

        # Before's ask got no reply, so after asked it again.
        assert len(guesser.guessed) == 2
        guessed = [
            json.loads((run / side / "results.json").read_text())["Haiku guesses"] for side in ("before", "after")
        ]
        assert [(each["fresh"], each["remembered"], each["failed"]) for each in guessed] == [(1, 0, 1), (1, 0, 1)]
        assert (
            "- Haiku gave no reply to 1 of before's fresh asks and 1 of after's; those \"…\" stayed unguessed."
            in (run / "comparison.md").read_text()
        )


class TestHearingComparisonSays:
    def test_every_difference_comes_from_the_code_only_when_both_sides_remembered_guesses_with_a_fixed_wait(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        heard(shelf, made, tmp_path, {"tiny-1": 100})
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]",
        )

        first = read(plan, shelf, made, tmp_path / "bench")
        # Before kept as code older than remembered guesses kept it: with no record of how it asked Haiku.
        (kept,) = (tmp_path / "bench" / "before-sides").glob("*/before/results.json")
        kept.write_text(json.dumps({k: v for k, v in json.loads(kept.read_text()).items() if k != "Haiku guesses"}))
        second = read(plan, shelf, made, tmp_path / "bench")

        wait = "each arriving 2 s after it was asked for"
        assert (
            f"- Recordings were replayed on both sides, and Haiku's guesses were remembered, {wait} on both, so every "
            "difference comes from the code.\n"
        ) in (first / "comparison.md").read_text()
        assert (
            f"- Recordings were replayed on both sides. After's guesses were remembered, {wait}, but before's code "
            "asked Haiku live, with its real wait, so a difference may come from Haiku rather than the code.\n"
        ) in (second / "comparison.md").read_text()
        assert "Haiku guesses" not in (second / "comparison.json").read_text()


# The models' builds the working copy hears with in a test where the change is to them.
NEW_BUILDS = ("speech model 2", "diarizer 1")


class TestTheWholeRun:
    def test_on_hearing_a_figure_with_a_limit_is_better_toward_it_and_worse_away_and_one_with_none_never_moves(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        # Before the change, the models never hear two of ann's lines late on; after it, new ones never hear her second.
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {50: None, 60: None})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {1: None}, NEW_BUILDS)
        (a_working_copy(tmp_path) / "models.txt").write_text("\n".join(NEW_BUILDS) + "\n")
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER, First shown]",
        )
        run = read(plan, shelf, made, tmp_path / "bench")

        watched = (
            TestClient(watching_page([run.parent.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()
        )

        # As comparison.md says: plain turns' wrong words 2.02 → 1.01 per 100 said, First shown typical 1.2 → 1.7 s on
        # short replies and 1.7 → 3.95 s on plain turns, and nothing else moved. tcpWER has no limit, so it never moves.
        limit = "1 s or less, typical and slowest"
        assert {(mark.pop("spoken"), mark.pop("reading")) for mark in watched["whole_run"]} == {("eng_Latn", None)}
        assert [tuple(mark.values()) for mark in watched["whole_run"]] == [
            ("short reply", "tcpWER, share", "0", "0", "about the same", None),
            ("short reply", "First shown, typical", "1.2 s", "1.7 s", "worse", limit),
            ("short reply", "First shown, slowest", "2.2 s", "2.2 s", "about the same", limit),
            ("plain turns", "tcpWER, share", "0.02", "0.01", "about the same", None),
            ("plain turns", "First shown, typical", "1.7 s", "3.95 s", "worse", limit),
            ("plain turns", "First shown, slowest", "4.7 s", "4.7 s", "about the same", limit),
        ]

    def test_on_translation_each_figure_is_marked_as_the_printed_comparison_marks_it(self, tmp_path: Path) -> None:
        run = a_translation_reading(tmp_path, after_in_hangul=True)

        marks = (
            TestClient(watching_page([run.parent.name], tmp_path / "bench" / "runs", a_material(tmp_path)))
            .get("/watched")
            .json()["whole_run"]
        )

        assert [(mark["row"], mark["name"], mark["moved"], mark["limit"]) for mark in marks] == [
            (None, "Lag, typical", "about the same", None),
            (None, "Lag, slowest 1 in 10", "about the same", None),
            (None, "Erasure, characters taken back per 100 shown", "about the same", None),
            (None, "Meaning score, as first shown", "worse", None),
            (None, "Meaning score, as finally shown", "worse", None),
        ]
        lines = figure_lines(run)
        for mark in marks:
            assert (mark["before"].removesuffix(" s"), mark["after"].removesuffix(" s")) == (
                lines[mark["name"]]["before"],
                lines[mark["name"]]["after"],
            )
            assert (lines[mark["name"]]["mark"] == "beyond") == (mark["moved"] != "about the same")

    def test_a_run_of_two_pairs_marks_each_figure_of_each_pair_as_its_own_comparison_marks_it(
        self, tmp_path: Path
    ) -> None:
        run = a_run_of(tmp_path, "[eng_Latn → kor_Hang, spa_Latn → kor_Hang]", "spa_Latn", after_in_hangul=True)
        runs = tmp_path / "bench" / "runs"

        for pair in ("eng_Latn-kor_Hang", "spa_Latn-kor_Hang"):
            marks = (
                TestClient(watching_page([f"{run.name}/{pair}"], runs, a_material(tmp_path)))
                .get("/watched")
                .json()["whole_run"]
            )

            lines = figure_lines(run / pair)
            assert [(mark["name"], mark["moved"]) for mark in marks] == [
                ("Lag, typical", "about the same"),
                ("Lag, slowest 1 in 10", "about the same"),
                ("Erasure, characters taken back per 100 shown", "about the same"),
                ("Meaning score, as first shown", "worse"),
                ("Meaning score, as finally shown", "worse"),
            ]
            for mark in marks:
                assert (mark["before"].removesuffix(" s"), mark["after"].removesuffix(" s")) == (
                    lines[mark["name"]]["before"],
                    lines[mark["name"]]["after"],
                )


# The first view's key to its grid, as the end-of-run message prints it under the grid.
GRID_KEY = "  ▼ worse  ▲ better  · about the same  ? no limit yet  – not played  (a number: its new Flags)"


def new_flags(run: Path, material: BenchMaterial, pair: tuple[str, str | None]) -> int:
    """How many Flags of `pair` in `run` Watching lists as new."""
    watched = TestClient(watching_page([str(run)], run.parent, material)).get("/watched").json()
    return sum(flag["status"] == "new" and (flag["spoken"], flag["reading"]) == pair for flag in watched["flags"])


class TestTheFirstView:
    def test_a_one_pair_run_ends_with_its_verdict_a_one_square_grid_and_a_card_with_only_the_measure_that_moved(
        self, tmp_path: Path
    ) -> None:
        run = a_translation_reading(tmp_path, after_in_hangul=True).parent
        material = a_material(tmp_path)
        new = new_flags(run, material, ("eng_Latn", "kor_Hang"))
        meaning = figure_lines(run / "eng_Latn-kor_Hang")["Meaning score, as finally shown"]

        said = first_view_said(run, material)

        assert new > 0
        assert said.splitlines() == [
            "Worse in 1 of 1 Language pair",
            "           Korean",
            f"  English  ▼{new}",
            GRID_KEY,
            f"Worse: English read in Korean, {new} new Flags",
            f"  Meaning score, as finally shown: {meaning['before']} → {meaning['after']}",
        ]

    def test_adding_a_pair_adds_a_square_and_a_card_never_a_section(self, tmp_path: Path) -> None:
        run = a_run_of(tmp_path, "[eng_Latn → kor_Hang, spa_Latn → kor_Hang]", "spa_Latn", after_in_hangul=True)
        material = a_material(tmp_path)
        english, spanish = (new_flags(run, material, (code, "kor_Hang")) for code in ("eng_Latn", "spa_Latn"))
        meaning = {
            code: figure_lines(run / f"{code}-kor_Hang")["Meaning score, as finally shown"]
            for code in ("eng_Latn", "spa_Latn")
        }

        said = first_view_said(run, material)

        # Spanish → Korean has no Meaning-strayed limit, so its worse Meaning scores raise no Flag.
        assert (english > 0, spanish) == (True, 0)
        assert said.splitlines() == [
            "Worse in 2 of 2 Language pairs",
            "           Korean",
            f"  English  ▼{english}",
            "  Spanish  ▼",
            GRID_KEY,
            f"Worse: English read in Korean, {english} new Flags",
            f"  Meaning score, as finally shown: {meaning['eng_Latn']['before']} → {meaning['eng_Latn']['after']}",
            "Worse: Spanish read in Korean",
            f"  Meaning score, as finally shown: {meaning['spa_Latn']['before']} → {meaning['spa_Latn']['after']}",
            "No Meaning-strayed limit yet for Spanish read in Korean: its Meaning scores show, unflagged.",
        ]

    def test_a_steady_set_of_three_languages_with_no_limit_yet_says_nothing_got_worse_and_counts_none_about_the_same(
        self, tmp_path: Path
    ) -> None:
        run = a_run_of(tmp_path, "eng_Latn + spa_Latn + fra_Latn", "spa_Latn", "fra_Latn")

        said = first_view_said(run, a_material(tmp_path))

        assert said.splitlines() == [
            "Nothing got worse",
            "           English  Spanish  French",
            "  English           ?        ?",
            "  Spanish  ?                 ?",
            "  French   ?        ?",
            GRID_KEY,
            "No Meaning-strayed limit yet for English read in Spanish, English read in French, Spanish read in English, "
            "Spanish read in French, French read in English, French read in Spanish: their Meaning scores show, "
            "unflagged.",
        ]

    def test_a_reading_the_plan_named_but_the_run_kept_none_of_is_noted_as_not_played_and_why(
        self, tmp_path: Path
    ) -> None:
        run = a_run_of(tmp_path, "[eng_Latn → kor_Hang, spa_Latn → kor_Hang]", "spa_Latn")
        shutil.rmtree(run / "spa_Latn-kor_Hang")
        shutil.rmtree(tmp_path / "material" / "spa_Latn")

        said = first_view_said(run, a_material(tmp_path))

        assert said.splitlines() == [
            "Nothing got worse",
            "           Korean",
            "  English  ·",
            "  Spanish  –",
            GRID_KEY,
            "About the same in 1.",
            "Spanish read in Korean: not played, no Test meetings yet",
        ]

    def test_on_hearing_the_grid_is_a_line_for_each_table_and_the_card_says_each_row_that_moved(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        # As the Whole run's Hearing test: First shown gets later on both rows, and plain turns' wrong words fewer.
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {50: None, 60: None})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {1: None}, NEW_BUILDS)
        (a_working_copy(tmp_path) / "models.txt").write_text("\n".join(NEW_BUILDS) + "\n")
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER, First shown]",
        )
        run = read(plan, shelf, made, tmp_path / "bench").parent
        material = a_material(tmp_path)
        new = new_flags(run, material, ("eng_Latn", None))

        said = first_view_said(run, material)

        flags = f", {new} new Flag{'s' * (new != 1)}" if new else ""
        assert said.splitlines() == [
            "Worse in 1 of 1 table",
            f"  ▼{new or ''} English",
            GRID_KEY,
            f"Worse: English{flags}",
            "  short reply: First shown, typical: 1.2 s → 1.7 s",
            "  plain turns: First shown, typical: 1.7 s → 3.95 s",
        ]

    def test_a_hearing_table_whose_headline_measures_have_no_limit_has_no_limit_yet_even_where_they_moved(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 100})
        # As above, plain turns' wrong words get fewer; but tcpWER has no limit to judge that by.
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {50: None, 60: None})
        heard(shelf, made, tmp_path, {"tiny-1": 100}, {1: None}, NEW_BUILDS)
        (a_working_copy(tmp_path) / "models.txt").write_text("\n".join(NEW_BUILDS) + "\n")
        plan = a_plan(
            tmp_path / "bench",
            "route: hearing\nlanguages: eng_Latn\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]",
        )
        run = read(plan, shelf, made, tmp_path / "bench").parent
        material = a_material(tmp_path)
        new = new_flags(run, material, ("eng_Latn", None))

        said = first_view_said(run, material)

        assert said.splitlines() == [
            "Nothing got worse",
            f"  ?{new or ''} English",
            GRID_KEY,
            "No limit yet on the headline Measures of English: its figures show, unjudged.",
        ]
