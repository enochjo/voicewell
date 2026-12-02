"""Playing a side in a checkout: both ends of playing one side of a Bench run, its code main's or the branch's, as
Sides' `Side` promises. A side is played by the code of a checkout of its own in a process of its own
(`PlayedInCheckout`), as a Bench run on the Mac plays each side. It is asked its question as `bench-side`'s
arguments, answered by `bench_side`, the command that checkout's `bench-side` runs, with a `SideHere` playing, and
hands its answer over as written text, how the side played as one block, the one way a side played in a process of
its own hands its scores to the Bench run that asked. That run reads them by measure name, as main's code may be older
than the branch's (ADR 142):

- a measure the block lacks, or a count behind it, or that it names not measured, is not measured;
- a measure this code doesn't know is left out;
- a block without what this code must read in it, as its clips or a clip's name or Card, can't be read, which stops
  the run as a Bench bug.

The question and the written answer are read by every version of this code still played as main, so whoever changes
either keeps older and newer versions able to read each other (ADR 142). This module is the only one that knows how
they are written, down to each Test clip's results in the answer; a results file never holds these blocks, and lays a
side out its own way."""

import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import threading
import traceback
from collections.abc import Collection, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import torch

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, WayOfHearing
from voicewell.bench.replaying.replay import PlayedBack, Unheard, replay, unkept
from voicewell.bench.replaying.scoring import score
from voicewell.bench.replaying.measures import MEASURES, ClipResult, Measure, Unscored
from voicewell.bench.replaying.sides.playing import Played
from voicewell.bench.replaying.test_clip_set import (
    FETCHES_AT_ONCE,
    Recipe,
    TestClip,
    TestClipSet,
    open_test_clip_set,
)
from voicewell.bench.bench_rental import Stopped
from voicewell.hearing import heard_with
from voicewell.renting import card_named

# The checkout this code runs from: main's or a branch's, whose code a GPU the Bench rents for its side runs (ADR 130).
CHECKOUT = Path(__file__).parents[5]


def code_of(checkout: Path) -> dict[str, bytes]:
    """The code of `checkout`, each file by its path there, as a side's `code` is and a GPU is sent it: the Python
    project, its lock file and its source."""
    files = {name: (checkout / name).read_bytes() for name in ("pyproject.toml", "uv.lock")}
    for path in (checkout / "src").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            files[str(path.relative_to(checkout))] = path.read_bytes()
    return files


class PlayedInCheckout:
    """The side of a Bench run named `name`, played by the code of the checkout in `folder`, by that checkout's own
    `bench-side` in a process of its own, started there by the command `bench_side` with each ask's arguments after
    it; asked as `Side` promises, its answer read back as that `bench-side` writes it. Its code is read whole as it is
    made, at the start of the run. Stopped, with what `bench-side` said, when it exits other than cleanly; and, as a
    Bench bug, when its answer can't be read (ADR 142)."""

    def __init__(self, name: str, folder: Path, bench_side: Sequence[str]) -> None:
        self.name = name
        self._checkout = folder
        self._code = code_of(folder)
        self._bench_side = bench_side

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def stale(
        self, test_clip_set: TestClipSet, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        answer = self._answer(_Ask(test_clip_set.fingerprint, dict.fromkeys(test_clips), card_kind, stale_only=True))
        return answer if isinstance(answer, Stopped) else read_stale(answer)

    def play(
        self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None
    ) -> Played | Stopped:
        answer = self._answer(_Ask(test_clip_set.fingerprint, test_clips, card_kind, stale_only=False))
        return answer if isinstance(answer, Stopped) else read_played(self.name, answer)

    def _answer(self, ask: "_Ask") -> str | Stopped:
        """`ask`'s answer, as `written` writes it; Stopped when `bench-side` exits other than cleanly."""
        # Its own code opens the set by its fingerprint, against its own recipes.
        with tempfile.TemporaryDirectory() as answering:
            answer = Path(answering) / "answer.json"
            ran = subprocess.run(
                [*self._bench_side, *ask.arguments(answer)], cwd=self._checkout, capture_output=True, text=True
            )
            if ran.returncode != 0:
                return Stopped(f"{self.name}'s own Bench stopped: {(ran.stdout + ran.stderr)[-4000:]}")
            return answer.read_text()


def bench_side(side: "SideHere", scenarios: Sequence[Recipe], local_copies: Path, arguments: Sequence[str]) -> None:
    """The command a checkout's `bench-side` runs, `side` the code of that checkout, whose recipes are `scenarios`:
    answers the ask put as `arguments`, `[--card <kind>] [--stale] <fingerprint> <file> <Test clip>[=<kind>]...`. It
    first opens the set kept under the fingerprint on `side`'s Home shelf, its copy on this machine in `local_copies`,
    as `open_test_clip_set` opens it. Then, with `--stale`, finds which Test clips named have no Recorded hearing kept
    as `side`'s code would hear them, made on the kind of Card named after `--card` when one is, playing nothing;
    without it, plays each clip named from `side`'s Recorded hearings, made on that kind of Card, trying first those
    made on the kind named after the clip's name when one is, and scores it. Writes its answer to the file, as `written` writes it. Exits 1 saying why when the set can't be
    opened."""
    ask, answer_file = _Ask.read(arguments)
    opened = open_test_clip_set(scenarios, ask.fingerprint, side.shelf, local_copies)
    if isinstance(opened, Stopped):
        sys.exit(opened.reason)
    Path(answer_file).write_text(ask.answered_by(side, opened))


@dataclass(frozen=True)
class _Ask:
    """One ask of a side, as `bench_side` answers it: of the set kept under `fingerprint`, which of the Test clips
    named in `test_clips` are stale, when `stale_only`, or how it plays them, each tried first on the kind of Card
    `test_clips` gives it; on the kind of Card named `card_kind` when it names one."""

    fingerprint: str
    test_clips: Mapping[str, str | None]
    card_kind: str | None
    stale_only: bool

    def arguments(self, answer_file: Path) -> list[str]:
        """This ask as `bench-side`'s arguments, its answer to be written to `answer_file`."""
        return [
            *([] if self.card_kind is None else ["--card", self.card_kind]),
            *(["--stale"] if self.stale_only else []),
            self.fingerprint,
            str(answer_file),
            *(name if first_on is None else f"{name}={first_on}" for name, first_on in self.test_clips.items()),
        ]

    @classmethod
    def read(cls, arguments: Sequence[str]) -> tuple["_Ask", str]:
        """The ask `arguments` put, as `arguments` writes it, and the file its answer is to be written to."""
        card_kind, rest = card_named(arguments)
        stale_only = rest[:1] == ["--stale"]
        fingerprint, answer_file, *test_clips = rest[1:] if stale_only else rest
        first_on = {name: card or None for name, _, card in (clip.partition("=") for clip in test_clips)}
        return cls(fingerprint, first_on, card_kind, stale_only), answer_file

    def answered_by(self, side: "SideHere", test_clip_set: TestClipSet) -> str:
        """`side`'s answer to this ask, of `test_clip_set`, the set kept under this ask's fingerprint, as `written`
        writes it."""
        if self.stale_only:
            return written(side.stale(test_clip_set, self.test_clips, self.card_kind))
        return written(side.play(test_clip_set, self.test_clips, self.card_kind))


def written(answer: Played | dict[str, Unheard]) -> str:
    """One side's answer, as one side hands it to the Bench run that asked: how it played, as `_answer_block` writes it,
    or which of its Test clips' hearings are stale, as `Side` promises; `read_played` or `read_stale` reads it back."""
    if not isinstance(answer, Played):
        return json.dumps({"stale": {name: unheard.why for name, unheard in answer.items()}})
    return json.dumps(_answer_block(answer, MEASURES))


def written_lacking(played: Played, lacking: Collection[str]) -> str:
    """How a side `played`, as `written` writes it, but as code that doesn't have the measures named in `lacking` yet
    would: without them, or the counts behind them (ADR 142). It stands in for main's code older than this, for the
    side's fake (ADR 150)."""
    assert set(lacking) <= {measure.name for measure in MEASURES}, lacking
    return json.dumps(_answer_block(played, [measure for measure in MEASURES if measure.name not in lacking]))


def read_stale(text: str) -> dict[str, Unheard]:
    """One side's answer to which of its Test clips' hearings are stale, from what `written` wrote."""
    return {name: Unheard(why) for name, why in json.loads(text)["stale"].items()}


def read_played(side: str, text: str) -> Played | Stopped:
    """How the side named `side` played, from what `written` wrote, by main's code too, as `_answer_read` reads it (ADR
    142); Stopped, as a Bench bug, when it can't be read."""
    try:
        played = _answer_read(json.loads(text))
    # Correct code on either side never writes it (ADR 142).
    except (ValueError, _Unreadable) as unreadable:
        return Stopped(f"A Bench bug: {side}'s answer couldn't be read ({unreadable}).")
    return played


class SideHere:
    """A side named `name` played by the code of this process, of the commit named `commit`, from the Recorded hearings
    on the Home shelf `shelf` made by a Listener whose models are at `builds`: what answers each ask of a side, as
    `Side`'s `stale` and `play` promise, as `bench_side` asks it in a checkout's `bench-side`, with the Test clip set it
    opened."""

    def __init__(self, name: str, commit: str, shelf: HomeShelf, builds: tuple[str, ...]) -> None:
        self.name = name
        self.builds = builds
        # Offered, as `bench_side` opens the Test clip set from the side's own Home shelf before it has an ask's set.
        self.shelf = shelf
        self._commit = commit
        self._hearings = HearingsShelf(shelf)

    def stale(
        self, test_clip_set: TestClipSet, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard]:
        clips = test_clip_set.test_clips_named(test_clips)
        # Each clip's hearings are looked up on the Home shelf at once, as the set's files are fetched.
        with ThreadPoolExecutor(FETCHES_AT_ONCE) as looking_up:
            outcomes = looking_up.map(lambda clip: unkept(clip, self.builds, self._hearings, card_kind), clips)
            return {clip.name: unheard for clip, unheard in zip(clips, outcomes, strict=True) if unheard is not None}

    def play(self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played:
        clips = test_clip_set.test_clips_named(test_clips)
        played = {}
        heard_from: set[WayOfHearing] = set()
        if clips:
            # Each clip plays in a process of its own, so clips play on all the Mac's cores at once (#105). The end of
            # a pipe this process holds closes however it ends, even killed outright, so its clip players end with it
            # rather than wait forever for clips (#141).
            side_alive, held_by_side = _CLIP_PLAYERS_START.Pipe(duplex=False)
            with (
                closing(side_alive),
                closing(held_by_side),
                ProcessPoolExecutor(
                    min(_CLIP_PLAYERS_EACH, len(clips)), _CLIP_PLAYERS_START, _start_playing, (self.shelf, side_alive)
                ) as players,
            ):
                outcomes = players.map(
                    _clip_played,
                    clips,
                    [self.builds] * len(clips),
                    [card_kind] * len(clips),
                    [test_clips[clip.name] for clip in clips],
                )
                for clip, (outcome, way) in zip(clips, outcomes, strict=True):
                    played[clip.name] = outcome
                    if way is not None:
                        heard_from.add(way)
        played_with = {"commit": self._commit, **asdict(heard_with(self.builds))}
        return Played(played_with, played, frozenset(heard_from))


# How many Test clips one side plays at once; both sides of a run on a branch play at once, so it plays twice as many.
# On the owner's Mac (M1, 8 GB), both sides' 180 clips took 12.0 min with 4 each and 13.5 min with 3; the Mac's memory,
# about 700 MB a clip, is what holds it back, so 8 at once already reach into swap (#105;
# docs/research/the-bench-on-the-macs-cores.md).
_CLIP_PLAYERS_EACH = 4
# Each clip player is started as a copy of one process that has already loaded the code a clip is played by, so a
# side starts its players in a moment rather than each loading the code afresh.
_CLIP_PLAYERS_START = multiprocessing.get_context("forkserver")
_CLIP_PLAYERS_START.set_forkserver_preload([__name__])
# The Hearings shelf a clip player fetches Recorded hearings from, its Home shelf handed to it as it starts.
_hearings: HearingsShelf


def _start_playing(shelf: HomeShelf, side_alive: Connection) -> None:
    """Readies a clip player to play clips from Recorded hearings on `shelf` for the side that holds the other end of
    `side_alive`, and to end itself once that side has ended, whether between clips or in the middle of one."""
    global _hearings
    _hearings = HearingsShelf(shelf)
    threading.Thread(target=_end_with, args=(side_alive,), daemon=True).start()
    # The clip players already fill the Mac's cores, so each plays on one.
    torch.set_num_threads(1)


def _end_with(side_alive: Connection) -> None:
    """Ends this clip player once the side holding the other end of `side_alive` has closed it, as its process does
    however it ends. The side never writes to it, so the wait ending any other way is a bug; that too ends the clip
    player, which breaks the side's pool of clip players and so fails its play rather than leave the player unwatched."""
    try:
        side_alive.recv_bytes()
    finally:
        os._exit(1)


def _clip_played(
    clip: TestClip, builds: tuple[str, ...], card_kind: str | None, first_on: str | None
) -> tuple[ClipResult | Unheard | Unscored, WayOfHearing | None]:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises, and the way of hearing it
    played from, None when it played from none."""
    match replay(clip, builds, _hearings, card_kind, first_on):
        case Unheard() as unheard:
            return unheard, None
        case PlayedBack() as played_back:
            return _scored(clip, played_back), played_back.way


def _scored(clip: TestClip, played_back: PlayedBack) -> ClipResult | Unscored:
    """`clip`, `played_back` from its Recorded hearing, scored, as `SideHere.play` promises."""
    try:
        scored = score(played_back.transcript, clip.answer_key, clip.best_hearing())
    # Rather than lose the run's other scores and what its remake cost (ADR 142).
    except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
        traceback.print_exc()
        return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
    return ClipResult.of(clip.name, scored, played_back)


class _Unreadable(Exception):
    """A side's scores were written without what this code must read in them, as a Test clip's name or Card, so they
    can't be read at all (ADR 142)."""


def _answer_block(played: Played, measures: Sequence[Measure]) -> dict[str, object]:
    """How a side `played`, as one block of plain values, which `_answer_read` reads back, by code that has the
    `measures`."""
    return {
        "played_with": played.played_with,
        "heard_from": sorted(played.heard_from),
        "clips": {
            name: {"scored": _clip_in_answer(outcome, measures)}
            if isinstance(outcome, ClipResult)
            else {"unheard" if isinstance(outcome, Unheard) else "unscored": outcome.why}
            for name, outcome in played.clips.items()
        },
    }


def _answer_read(block: Any) -> Played:
    """How a side played, from a block `_answer_block` wrote, by main's code too: whatever else the block holds is left
    out. Raises _Unreadable when it lacks what this code must read in it."""
    match block:
        case {
            "played_with": dict(played_with),
            "heard_from": list(heard_from),
            "clips": dict(clips),
        }:
            pass
        case _:
            raise _Unreadable(f"a side's scores written as {block!r:.200}")
    played: dict[str, ClipResult | Unheard | Unscored] = {}
    for name, outcome in clips.items():
        match outcome:
            case {"scored": dict(measures)}:
                played[name] = _clip_from_answer(measures)
            case {"unheard": str(why)}:
                played[name] = Unheard(why)
            case {"unscored": str(why)}:
                played[name] = Unscored(why)
            case _:
                raise _Unreadable(f"{name} written as {outcome!r}")
    return Played(played_with, played, frozenset(map(WayOfHearing, heard_from)))


def _clip_in_answer(clip: ClipResult, measures: Sequence[Measure]) -> dict[str, object]:
    """A scored Test clip's results as a block holds them, by code that has the `measures`: each of them and the counts
    behind it, null when not measured, with the names of those not measured (ADR 142), and what else a result holds."""
    # By name, as a clip played in a clip player's process holds copies of the Measures.
    held = {measure.name for measure in measures}
    return {
        "name": clip.name,
        **{measure.name: value for measure, value in clip.measures.items() if measure.name in held},
        **{count: clip.counts[count] for measure in measures for count in measure.counts},
        "words_said": clip.words_said,
        "largest_place_gap_samples": clip.largest_place_gap_samples,
        "place_gap_warning": clip.place_gap_warning,
        "card": clip.card,
        "not_measured": [measure.name for measure in clip.not_measured if measure.name in held],
    }


# What a clip's results hold besides its measures.
_BESIDE_THE_MEASURES = {"name", "words_said", "largest_place_gap_samples", "place_gap_warning", "card"}


def _clip_from_answer(written: Mapping[str, Any]) -> ClipResult:
    """A scored Test clip's results, as `_clip_in_answer` writes them, by main's code too (ADR 142): each measure it
    lacks, or a count behind it, or names not measured, is not measured; whatever this code doesn't know is left out.
    Raises _Unreadable when it lacks anything else a result holds."""
    if missing := sorted(_BESIDE_THE_MEASURES - written.keys()):
        raise _Unreadable(f"a Test clip's result without {missing}")
    listed = written.get("not_measured", ())
    unmeasured = tuple(
        measure for measure in MEASURES if measure.name in listed or not set(measure.fields) <= written.keys()
    )
    # Each not measured, and each count behind it, as null, as this code writes it.
    values = {**written, **{field: None for measure in unmeasured for field in measure.fields}}
    return ClipResult(
        name=values["name"],
        measures={measure: values[measure.name] for measure in MEASURES},
        words_said=values["words_said"],
        counts={count: values[count] for measure in MEASURES for count in measure.counts},
        largest_place_gap_samples=values["largest_place_gap_samples"],
        place_gap_warning=values["place_gap_warning"],
        card=values["card"],
        not_measured=unmeasured,
    )
