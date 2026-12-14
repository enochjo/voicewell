"""The Bench, from the outside: a reading of a plan, as scripts/bench runs it, on a tiny Test clip set each test makes
for itself, with the Home shelf, the clock and the translator faked, and each Test clip's Recorded hearing heard by
the Listener's fake from a script the test writes. The Bench's readings themselves are judged, never tested."""

import asyncio
import hashlib
import io
import json
import zipfile
import re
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

# The Bench's interface offers its commands with their outside systems handed in (see `voicewell.bench`), so these
# tests enter where scripts/bench does.
from voicewell.bench import (
    AnswerSheetMaking,
    Checkouts,
    GpuHearing,
    Hearing,
    Labelling,
    Mac,
    RecordedHearings,
    Stopped,
    Translation,
    bench,
    hear_on_gpus,
    heard_on_the_gpu,
    kept_answer_sheet,
    kept_test_clips,
    label_meetings,
    make_answer_sheet,
    side,
)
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

# Each exchange of a tiny Test clip lasts 3 seconds: ann's plain turn of three words, then bob's one-word short reply,
# then a second of quiet.
EXCHANGE_SECONDS = 3.0
PLAIN_WORDS = ("apple", "banana", "cherry")
# Bob's replies take turns, so no reply is like another within the 5-second collar a word may be placed in.
SHORT_REPLIES_SAID = ("yes", "no", "sure", "right", "okay")
# Each tiny Test clip ends in quiet, so its last words are heard to the end.
QUIET_AT_THE_END_SECONDS = 5.0


def turns_of(exchanges: int) -> list[dict[str, Any]]:
    """The Answer key of a tiny Test clip of `exchanges` exchanges, in the Test clip set's own form."""
    turns = []
    for number in range(exchanges):
        start = number * EXCHANGE_SECONDS
        reply = start + len(PLAIN_WORDS) * WORD_SECONDS
        plain = [
            {"text": word, "start_s": start + place * WORD_SECONDS, "end_s": start + (place + 1) * WORD_SECONDS}
            for place, word in enumerate(PLAIN_WORDS)
        ]
        turns.append({"speaker": "ann", "start_s": start, "end_s": reply, "words": plain})
        short = [
            {
                "text": SHORT_REPLIES_SAID[number % len(SHORT_REPLIES_SAID)],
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
    shelf: FakeHomeShelf, clips: Mapping[str, int | HandMade], joined_late: frozenset[str] = frozenset()
) -> str:
    """The fingerprint of a Test clip set kept on `shelf` as the Bench's is, by name, each made in the situation its
    name starts with: each either made by hand, or a one-Phone Test clip of so many exchanges at a Typical table. Each
    Phone hears steady noise as loud as talk, so the Listener's fake hears its script; the same Phone audio at the
    same place in another set. The Phone of each clip in `joined_late` joins 2 s in."""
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
    description = json.dumps(
        {
            "format": "test clip set 3",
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


def heard(shelf: FakeHomeShelf, fingerprint: str, tmp_path: Path, hearings: dict[str, int]) -> None:
    """Keeps a Recorded hearing of each Test clip named in `hearings`, its so many exchanges heard as said by the
    Listener's fake on a GPU, every word as loud as the next on its first Phone."""
    kept = RecordedHearings(shelf, BUILDS)
    for clip in kept_test_clips(fingerprint, shelf, tmp_path / "a GPU"):
        if clip.name not in hearings:
            continue
        script = []
        for number in range(hearings[clip.name]):
            start = number * EXCHANGE_SECONDS
            reply = start + len(PLAIN_WORDS) * WORD_SECONDS
            script.append(Said("ann", start, " ".join(PLAIN_WORDS), heard_by={"phone-1": 0.1}))
            reply_said = SHORT_REPLIES_SAID[number % len(SHORT_REPLIES_SAID)]
            script.append(Said("bob", reply, reply_said, heard_by={"phone-1": 0.1}))
        kept.hear(clip, FakeListener(script, BUILDS), A5000)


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


def committed(checkout: Path, code: str) -> str:
    """Commits code.py saying `code` and models.txt naming BUILDS in `checkout`, and returns the commit."""
    (checkout / "code.py").write_text(f"{code}\n")
    (checkout / "models.txt").write_text("\n".join(BUILDS) + "\n")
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
    """Plays the Bench's side command as scripts/bench would in a checkout, but in this process, the checkout's code
    being only what this test committed: hearing with the models its models.txt names, on a Mac whose Bench folder is
    `bench_folder`. Notes each command played."""

    shelf: FakeHomeShelf
    fingerprint: str
    bench_folder: Path
    played: list[str] = field(default_factory=list)
    # The Test meetings a Translation reading picks from, and Opus as Claude Code answers for it.
    meetings: tuple[str, ...] = ()
    opus: "Opus" = field(default_factory=lambda: Opus())

    def translation(self, clock: SteppedClock) -> Translation:
        """The Translation route as scripts/bench builds it, Haiku translating on `clock`."""
        starter = FakeStarter()
        starter.answering = self.opus
        return Translation(
            self.meetings,
            FakeTranslator(clock, 0),
            ClaudeCode(starter, {"PATH": "/usr/bin"}),
            self.bench_folder.parent / MEANING_LABELS,
        )

    def __call__(self, checkout: Path, asked: Sequence[str]) -> None:
        self.played.append(asked[0])
        clock = SteppedClock()
        builds = tuple((checkout / "models.txt").read_text().split("\n")[:-1])
        side(
            asked,
            Mac(self.shelf, self.bench_folder, clock),
            (Hearing(self.fingerprint, builds, FakeTranslator(clock, 0)), self.translation(clock)),
        )


def read(plan: Path, shelf: FakeHomeShelf, fingerprint: str, bench_folder: Path, sides: Sides | None = None) -> Path:
    """The run folder of a reading of `plan`, as scripts/bench reads it, on a Mac whose Bench folder is
    `bench_folder`, from the Test clip set `fingerprint` on `shelf`, asked from the working copy beside that folder,
    its sides played by `sides`."""
    clock = SteppedClock()
    sides = sides or Sides(shelf, fingerprint, bench_folder)
    return bench(
        plan,
        Mac(shelf, bench_folder, clock),
        (Hearing(fingerprint, BUILDS, FakeTranslator(clock, 0)), sides.translation(clock)),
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
                "route: hearing\nlabels: [short replies]\nmoments: 100\nmeasures: [tcpWER]",
                'The hearing route has no label "short replies".',
            ),
            (
                "route: hearing\nlabels: [short reply]\nmoments: 100\nmeasures: [Understood at]",
                'The hearing route scores no Measure "Understood at".',
            ),
            (
                "route: translation\nlabels: [short reply]\nmoments: 100\nmeasures: [Judge]\ndials:\n  dropped: lots",
                "The plan's dial dropped can't be read: give it as a number.",
            ),
            (
                "route: translation\nlabels: [short reply]\nmoments: 100\nmeasures: [Judge]\ndials:\n  dropped: 120",
                "The plan's dial dropped is 120: give it from 0 to 100.",
            ),
            (
                "route: hearing\nlabels: [short reply]\nmoments: 100\nmeasures: [tcpWER]\ndials:\n  dropped: 0.3",
                'The hearing route has no dial "dropped".',
            ),
            (
                "route: hearing\nlabels: [short reply]\nmoments: 60\nmeasures: [tcpWER]",
                "The plan asks for 60 Moments; a reading needs at least 100.",
            ),
        ],
    )
    def test_a_plan_that_cant_be_measured_is_refused_in_one_line_before_anything_is_picked(
        self, tmp_path: Path, settings: str, refusal: str
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        made = a_test_clip_set(shelf, {"tiny-1": 2})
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
    plan = a_plan(tmp_path / "bench", f"route: hearing\nlabels: [{labels}]\nmoments: 100\nmeasures: [tcpWER]")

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
    nothing, each clip taking `each_clip`; and the hearing command's way to rent them, sending a tiny checkout's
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


# The meaning labels Opus decides, written by hand, and the file in the test's folder the labelling command keeps them in.
MEANING = ("name", "number", "question", "half sentence", "idiom", "points back", "turns on one word")
MEANING_LABELS = "meaning-labels.json"

# A meeting's turn, as AMI keeps it: its speaker's letter, when it starts and ends, and its words, spread evenly.
type AmiTurn = tuple[str, float, float, str]


def ami_transcripts(bench_folder: Path, meetings: Mapping[str, Sequence[AmiTurn]]) -> None:
    """A tiny copy of AMI's transcripts on the Mac, holding `meetings`, as AMI's own zip lays them out."""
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
    (bench_folder / "ami").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(bench_folder / "ami" / "ami_public_manual_1.6.2.zip", "w") as kept:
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
    """Opus as the Claude Code fake answers for it: labelling, a turn carries each meaning label it names, its spaces
    as hyphens, as "an idiom here" carries idiom. Writing the answer sheet, each turn's Korean is its words in capitals, cut into one clause
    asking for its last word, plus one question aimed at each of its labels; the best case answers each right. Judging
    a reader, a version holding the right answer in capitals answers it right, and any other leaves it unanswered;
    nothing is invented. A test may set `spoiled`, replies to give, in order, before answering whole ones, WHOLE among
    them standing for a whole one."""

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
        if "item" in asked["turns"][0]:
            return claude_code_printed({"turns": [judged_by_opus(turn) for turn in asked["turns"]]})
        if "said" in asked["turns"][0]:
            return claude_code_printed({"turns": [labelled_by_opus(turn) for turn in asked["turns"]]})
        if "korean" in asked["turns"][0]:
            return claude_code_printed(
                {
                    "turns": [
                        {"turn": turn["turn"], "verdicts": [["right"] * len(c["questions"]) for c in turn["clauses"]]}
                        for turn in asked["turns"]
                    ]
                }
            )
        return claude_code_printed({"turns": [written_by_opus(turn) for turn in asked["turns"]]})


def judged_by_opus(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "item": turn["item"],
        "clauses": [
            {
                "clause": clause["clause"],
                "verdicts": [
                    {
                        "version": version["version"],
                        "answers": [
                            "right" if q["right_answer"].upper() in version["korean"].split() else "unanswered"
                            for q in clause["questions"]
                        ],
                    }
                    for version in clause["versions"]
                ],
            }
            for clause in turn["clauses"]
        ],
        "invented_shown": [],
        "invented_best_case": [],
    }


def labelled_by_opus(turn: dict[str, Any]) -> dict[str, Any]:
    return {
        "turn": turn["turn"],
        "labels": [label for label in MEANING if label.replace(" ", "-") in turn["said"].split()],
    }


def written_by_opus(turn: dict[str, Any]) -> dict[str, Any]:
    words = turn["words"]
    aimed = [
        {"question": f"What does the {label} say?", "answer": words[-1], "aimed_at": label} for label in turn["labels"]
    ]
    general = {"question": "What is its last word?", "answer": words[-1], "aimed_at": ""}
    return {
        "turn": turn["turn"],
        "korean": " ".join(words).upper(),
        "clauses": [{"first": 0, "last": len(words) - 1, "questions": [general, *aimed]}],
    }


def labelling(tmp_path: Path, opus: Opus, meetings: tuple[str, ...]) -> tuple[Labelling, FakeStarter]:
    """The labelling command as scripts/bench label builds it, keeping its labels in the test's folder."""
    starter = FakeStarter()
    starter.answering = opus
    environment = {"ANTHROPIC_API_KEY": "the API key", "PATH": "/usr/bin"}
    return Labelling(meetings, ClaudeCode(starter, environment), tmp_path / MEANING_LABELS), starter


def labelled(tmp_path: Path, meetings: tuple[str, ...]) -> None:
    """`meetings`, kept on the Mac in the test's folder, labelled by an Opus of their own."""
    label_meetings(a_mac(FakeHomeShelf(SteppedClock()), tmp_path), labelling(tmp_path, Opus(), meetings)[0])


def making(tmp_path: Path, opus: Opus, meetings: tuple[str, ...]) -> tuple[AnswerSheetMaking, FakeStarter]:
    """The answer sheet command as scripts/bench answer-sheet builds it, `meetings` labelled first."""
    labelled(tmp_path, meetings)
    starter = FakeStarter()
    starter.answering = opus
    environment = {"ANTHROPIC_API_KEY": "the API key", "PATH": "/usr/bin"}
    return AnswerSheetMaking(meetings, ClaudeCode(starter, environment), tmp_path / MEANING_LABELS), starter


# Two short meetings: in the first, B's "yeah" is a short reply, and A's long turn and C's talk over each other.
LONG_TURN = " ".join(f"w{number}" for number in range(31))
TWO_MEETINGS: dict[str, list[AmiTurn]] = {
    "EN2001a": [
        ("A", 0.0, 2.0, "shall we start"),
        ("B", 2.5, 3.0, "yeah"),
        ("A", 4.0, 20.0, LONG_TURN),
        ("C", 5.0, 19.0, "hang on a second please"),
    ],
    "IS1009b": [("A", 0.0, 3.0, "the remote control"), ("B", 3.5, 6.0, "costs twelve euros")],
}


UNAIMED = {"first": 0, "last": 0, "questions": [{"question": "Who agrees?", "answer": "A", "aimed_at": ""}]}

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
        # Turns 145 to 149: exchange 48's B and C, then exchange 49's A, B and C.
        assert second["before"] == [
            {"speaker": "B", "said": "yes"},
            {"speaker": "C", "said": "dates elder c48"},
            {"speaker": "A", "said": "apple banana a49"},
            {"speaker": "B", "said": "yes"},
            {"speaker": "C", "said": "dates elder c49"},
        ]
        assert second["turns"][0] == {"turn": 150, "speaker": "A", "said": "apple banana a50"}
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
                "The meaning labels aren't made for IS1009b, so nothing was picked: make them with scripts/bench label.",
            ),
            (
                lambda kept: kept.update(version=2),
                "The meaning labels were made at labelling version 2, not 1, so nothing was picked: make them again "
                "with scripts/bench label.",
            ),
            (
                lambda kept: [
                    kept["labels"].remove("idiom"),
                    *(each.pop("idiom") for each in kept["meetings"].values()),
                ],
                'The meaning labels hold no "idiom", so nothing was picked: make them again with scripts/bench label.',
            ),
        ],
    )
    def test_the_plan_check_refuses_a_label_the_labels_file_lacks(
        self, tmp_path: Path, spoiling: Any, refusal: str
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        sides = meetings_with_a_sheet(shelf, tmp_path, {"EN2001a": exchanges(50), "IS1009b": exchanges(50)})
        kept = kept_labels(tmp_path)
        spoiling(kept)
        (tmp_path / MEANING_LABELS).write_text(json.dumps(kept))
        plan = a_plan(tmp_path / "bench", TRANSLATED.replace("[short reply]", "[idiom]"))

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
        sides = meetings_with_a_sheet(shelf, tmp_path, LABELLED_MEETINGS)
        plan = a_plan(tmp_path / "bench", TRANSLATED.replace("[short reply]", f"[{labels}]"))

        with pytest.raises(Stopped) as stopped:
            read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == refusal


class TestTheAnswerSheet:
    def test_opus_writes_each_meetings_judged_clauses_and_best_case_in_one_form_of_each_kind_through_the_subscription(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", TWO_MEETINGS)
        opus = Opus()
        asking, starter = making(tmp_path, opus, ("EN2001a", "IS1009b"))

        said = make_answer_sheet(a_mac(shelf, tmp_path), asking)

        sheet = kept_answer_sheet(shelf, "IS1009b")
        assert sheet is not None
        assert [turn.korean for turn in sheet] == ["THE REMOTE CONTROL", "COSTS TWELVE EUROS"]
        assert [(c.first, c.last) for turn in sheet for c in turn.clauses] == [(0, 2), (0, 2)]
        question = sheet[1].clauses[0].questions[0]
        assert (question.asked.question, question.asked.answer, question.best_case) == (
            "What is its last word?",
            "euros",
            "right",
        )
        assert said == "Made the answer sheet for 2 meetings, asking Opus 4 times for $1.00 of the subscription."
        # Opus is asked for forms, never billing the API key, one to write each meeting and one to judge its best case.
        forms = [each for each in starter.started if each.command[:2] == ("claude", "-p")]
        assert len(forms) == 4
        assert all("--json-schema" in each.command for each in forms)
        assert all("ANTHROPIC_API_KEY" not in each.environment for each in starter.started)

    def test_each_turn_has_a_key_question_aimed_at_each_of_its_labels(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", TWO_MEETINGS)
        opus = Opus()
        asking, _ = making(tmp_path, opus, ("EN2001a",))

        make_answer_sheet(a_mac(shelf, tmp_path), asking)

        sheet = kept_answer_sheet(shelf, "EN2001a")
        assert sheet is not None
        assert [sorted(turn.labels) for turn in sheet] == [
            ["plain"],
            ["short reply"],
            ["long turn", "talked over"],
            ["talked over"],
        ]
        assert [sorted(q.aimed_at for c in turn.clauses for q in c.questions if q.aimed_at) for turn in sheet] == [
            [],
            ["short reply"],
            ["long turn", "talked over"],
            ["talked over"],
        ]

    @pytest.mark.parametrize(
        "spoiled",
        [
            pytest.param(
                [claude_code_printed({"turns": [{"turn": 0, "korean": "YES", "clauses": [UNAIMED]}]})],
                id="no question aimed at a label",
            ),
            pytest.param(
                [claude_code_printed({"turns": [{"turn": 0, "korean": "YES", "clauses": []}]})],
                id="a word in no clause",
            ),
            pytest.param([claude_code_printed({"turns": []})], id="a turn left out"),
            pytest.param(
                [WHOLE, claude_code_printed({"turns": [{"turn": 0, "verdicts": [["right"]]}]})], id="a verdict left out"
            ),
        ],
    )
    def test_a_form_malformed_or_cut_off_is_asked_for_again(
        self, tmp_path: Path, spoiled: list[Ran | str | None]
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", {"IS1009b": [("A", 0.0, 0.8, "yes")]})
        asking, _ = making(tmp_path, Opus(spoiled=list(spoiled)), ("IS1009b",))

        said = make_answer_sheet(a_mac(shelf, tmp_path), asking)

        sheet = kept_answer_sheet(shelf, "IS1009b")
        assert sheet is not None
        assert [(q.aimed_at, q.best_case) for c in sheet[0].clauses for q in c.questions] == [
            (None, "right"),
            ("short reply", "right"),
        ]
        assert said.startswith("Made the answer sheet for 1 meeting, asking Opus 3 times")

    def test_sheets_kept_at_an_older_version_are_all_made_again(self, tmp_path: Path) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        ami_transcripts(tmp_path / "bench", TWO_MEETINGS)
        for meeting in TWO_MEETINGS:
            shelf.put(f"answer-sheet/1/{meeting}.json", b'{"version": 1, "turns": []}')
        asking, _ = making(tmp_path, Opus(), ("EN2001a", "IS1009b"))

        remade = make_answer_sheet(a_mac(shelf, tmp_path), asking)

        assert remade.startswith("Made the answer sheet for 2 meetings, asking Opus 4 times")
        assert kept_answer_sheet(shelf, "EN2001a") is not None


class TestMakingByOpus:
    """What the labelling and answer sheet commands share, shown through the labelling command."""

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


def meetings_with_a_sheet(shelf: FakeHomeShelf, tmp_path: Path, meetings: Mapping[str, Sequence[AmiTurn]]) -> Sides:
    """`meetings` kept on the Mac as AMI keeps them, their answer sheet made, and sides reading them."""
    ami_transcripts(tmp_path / "bench", meetings)
    make_answer_sheet(a_mac(shelf, tmp_path), making(tmp_path, Opus(), tuple(meetings))[0])
    return Sides(shelf, "no test clip set", tmp_path / "bench", meetings=tuple(meetings))


# A Translation plan with hearing's mistakes at their defaults, seeded, before played once to keep tests quick.
MADE_UP_HEARING = (
    "route: translation\nlabels: [short reply]\nmoments: 100\nmeasures:\n  - Understood at\n  - Misleading shown\n"
    "  - Misled for\n  - Rewordings\n  - Lost, wrong and invented\n  - Translation asks\n  - Judge\n"
    "dials:\n  random_seed: 7\n  repeats: 1"
)
# The same plan with every mistake dialled to none, so the transcripts' true words play as said.
TRANSLATED = (
    f"{MADE_UP_HEARING}\n  dropped: 0\n  misheard: 0\n  ellipsis: 0\n  wrong_speaker: 0\n  corrections: 0\n"
    "  delay_first_shown: 0\n  delay_final: 0"
)
NOTHING_LOST = {
    "lost_per_100_clauses": 0.0,
    "wrong_per_100_clauses": 0.0,
    "invented_per_100_clauses": 0.0,
    "best_case_lost_per_100_clauses": 0.0,
    "best_case_wrong_per_100_clauses": 0.0,
    "best_case_invented_per_100_clauses": 0.0,
    "limit": "reported, no limit",
}


def understood(name: str) -> dict[str, Any]:
    """A row of 100 turns, each one Judged clause, every one understood 1.75 s after said: its Bubble closed 1.5 s
    after it, and the answer showed at the next beat."""
    return {
        "row": name,
        "turns": 100,
        "clauses": 100,
        "Understood at": {"typical_s": 1.75, "slowest_s": 1.75, "limit": "3 s or less typical, 6 s or less slowest"},
        "Misleading shown": {"per_100_clauses": 0.0, "put_right_per_100_clauses": 0.0, "limit": "under 5 in 100"},
        "Misled for": {"typical_s": None, "slowest_s": None, "limit": "reported, no limit"},
        "Rewordings": {"per_100_clauses": 0.0, "limit": "reported, no limit"},
        "Lost, wrong and invented": NOTHING_LOST,
    }


class TestATranslationReading:
    @pytest.mark.parametrize(
        ("through_the_api", "sheet_made_for", "refusal"),
        [
            (
                True,
                ("EN2001a", "IS1009b"),
                "Claude Code isn't logged in through the Claude subscription, so nothing played: run claude auth "
                "login, then scripts/check-accounts.",
            ),
            (
                False,
                ("EN2001a",),
                "The answer sheet isn't made for IS1009b, so nothing played: make it with scripts/bench answer-sheet.",
            ),
        ],
    )
    def test_it_stops_before_playing_anything_unless_claude_code_is_on_the_subscription_and_the_answer_sheet_is_made(
        self, tmp_path: Path, through_the_api: bool, sheet_made_for: tuple[str, ...], refusal: str
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        meetings = {"EN2001a": exchanges(50), "IS1009b": exchanges(50)}
        meetings_with_a_sheet(shelf, tmp_path, {name: meetings[name] for name in sheet_made_for})
        ami_transcripts(tmp_path / "bench", meetings)
        labelled(tmp_path, tuple(meetings))
        sides = Sides(shelf, "no test clip set", tmp_path / "bench", meetings=tuple(meetings))
        if through_the_api:
            sides.opus.logged_in = Ran(0, json.dumps({"loggedIn": True, "authMethod": "console"}))

        with pytest.raises(Stopped) as stopped:
            read(a_plan(tmp_path / "bench", TRANSLATED), shelf, "no test clip set", tmp_path / "bench", sides)

        assert str(stopped.value) == refusal
        assert sides.played == []
        assert not (tmp_path / "bench" / "runs").exists()


class TestTranslationBeforeAndAfter:
    def test_with_no_plain_turn_played_long_enough_to_judge_it_says_ordinary_talk_went_unmeasured(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        # Only short replies, so no plain turn plays beside them.
        replies: list[AmiTurn] = [("B", 2.0 * k, 2.0 * k + 0.5, "yes") for k in range(50)]
        sides = meetings_with_a_sheet(shelf, tmp_path, {"EN2001a": replies, "IS1009b": replies})

        run = read(a_plan(tmp_path / "bench", TRANSLATED), shelf, "no test clip set", tmp_path / "bench", sides)

        assert [row["row"] for row in results_of(run)["rows"]] == ["short reply"]
        assert (
            "- No plain turns were played beside the picked ones, so this reading can't show whether ordinary talk "
            "moved." in (run / "comparison.md").read_text()
        )


class TestThePickedSection:
    def test_the_bench_writes_into_the_plan_what_it_picked_what_playing_it_takes_and_each_measures_limit(
        self, tmp_path: Path
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        replies: list[AmiTurn] = [("B", 2.0 * k, 2.0 * k + 0.5, "yes") for k in range(50)]
        sides = meetings_with_a_sheet(shelf, tmp_path, {"EN2001a": replies, "IS1009b": replies})
        plan = a_plan(tmp_path / "bench", TRANSLATED.replace("  - Understood at\n", "  - Understood at: 4\n"))

        read(plan, shelf, "no test clip set", tmp_path / "bench", sides)

        section = plan.read_text().split("## Picked\n\n")[1]
        assert section.startswith(
            "Written by the Bench; delete this section to pick again. Turns are numbered from 1, in the order begun.\n\n"
            "| Meeting | Turns | Labels |\n| --- | --- | --- |\n| EN2001a | 1, 2, 3, 4, 5, "
        )
        assert "| IS1009b | 1, 2, 3, 4, 5, " in section
        assert (
            "\nExpected: 3.8 min of transcript in 2 stretches from 2 meetings, played through Haiku and judged by Opus, "
            "about 5 min a side; before plays once, so about 10 min in all.\n" in section
        )
        assert section.endswith(
            "Each Measure shown, and the limit beside it:\n\n"
            "- Understood at: 4 s or less typical, 8 s or less slowest\n"
            "- Misleading shown: under 5 in 100\n"
            "- Misled for: reported, no limit\n"
            "- Rewordings: reported, no limit\n"
            "- Lost, wrong and invented: reported, no limit\n"
            "- Translation asks: reported, no limit\n"
            "- Judge: reported, no limit\n"
        )
