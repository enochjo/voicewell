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
they are written, down to each Test clip's results in the answer, besides its fake, which leaves measures out of an
answer as older code would; a results file never holds these blocks, and lays a side out its own way."""

import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import threading
import traceback
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import torch

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, WayOfHearing
from voicewell.bench.replaying.replay import PlayedBack, Unheard, replay
from voicewell.bench.replaying.scoring import score
from voicewell.bench.replaying.measures import MEASURES, ClipResult, PlayedClip, Unscored
from voicewell.bench.replaying.sides.playing import OwnBenchStopped, Played
from voicewell.bench.replaying.test_clip_set import (
    Recipe,
    TestClip,
    TestClipSet,
    open_test_clip_set,
)
from voicewell.bench.run_record import Stopped
from voicewell.hearing import heard_with
from voicewell.transcript import TODAYS_DIALS, Dials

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
    made, at the start of the run. OwnBenchStopped, with what `bench-side` said, when it exits other than cleanly;
    and Stopped, as a Bench bug, when its answer can't be read (ADR 142)."""

    def __init__(self, name: str, folder: Path, bench_side: Sequence[str]) -> None:
        self.name = name
        self._checkout = folder
        self._code = code_of(folder)
        self._bench_side = bench_side

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def play(
        self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None
    ) -> Played | Stopped:
        answer = self._answer(_Ask(test_clip_set.fingerprint, test_clips, card_kind, test_clip_set.dials))
        return answer if isinstance(answer, Stopped) else read_played(self.name, answer)

    def _answer(self, ask: "_Ask") -> str | OwnBenchStopped:
        """`ask`'s answer, as `written` writes it; OwnBenchStopped when `bench-side` exits other than cleanly."""
        # Its own code opens the set by its fingerprint, against its own recipes.
        with tempfile.TemporaryDirectory() as answering:
            answer = Path(answering) / "answer.json"
            ran = subprocess.run(
                [*self._bench_side, *ask.arguments(answer)], cwd=self._checkout, capture_output=True, text=True
            )
            if ran.returncode != 0:
                return OwnBenchStopped(f"{self.name}'s own Bench stopped: {(ran.stdout + ran.stderr)[-4000:]}")
            return answer.read_text()


def bench_side(
    side: "SideHere", recipes_of: Callable[[str], Sequence[Recipe]], local_copies: Path, arguments: Sequence[str]
) -> None:
    """The command a checkout's `bench-side` runs, `side` the code of that checkout, whose recipes for the set kept
    under each fingerprint `recipes_of` gives, the Test clip set's or the Tuning clip set's:
    answers the ask put as `arguments`, `[--card <kind>] [--dials <dials>] <fingerprint> <file> <Test clip>[=<kind>]...`,
    the dials those not today's, as JSON by their names, given only when tuning, so main's code is never asked them. It
    first opens the set kept under the fingerprint on `side`'s Home shelf, its copy on this machine in `local_copies`,
    as `open_test_clip_set` opens it. Then plays each clip named from `side`'s Recorded hearings, made on the kind of
    Card named after `--card` when one is, trying first those made on the kind named after the clip's name when one is,
    and scores it, its Transcript made by the dials given. Writes its answer to the file, as `written` writes it. Exits 1 saying why when the set can't be
    opened."""
    ask, answer_file = _Ask.read(arguments)
    opened = open_test_clip_set(recipes_of(ask.fingerprint), ask.fingerprint, side.shelf, local_copies)
    if isinstance(opened, Stopped):
        sys.exit(opened.reason)
    Path(answer_file).write_text(ask.answered_by(side, opened))


def card_named(arguments: Sequence[str]) -> tuple[str | None, list[str]]:
    """The kind of Card, RunPod's own name for it, that `arguments` name first, as `--card <kind>`, and the arguments
    after it; None and all of `arguments` when they don't start so, a `--card` with no kind after it among them. It
    reads `--card` as `_Ask.arguments` writes it, and as `scripts/bench` is given it."""
    if arguments[:1] == ["--card"] and len(arguments) > 1:
        return arguments[1], list(arguments[2:])
    return None, list(arguments)


@dataclass(frozen=True)
class _Ask:
    """One ask of a side, as `bench_side` answers it: of the set kept under `fingerprint`, how it plays the Test clips
    named in `test_clips`, each tried first on the kind of Card `test_clips` gives it; on the kind of Card named
    `card_kind` when it names one; its Transcript made by `dials`."""

    fingerprint: str
    test_clips: Mapping[str, str | None]
    card_kind: str | None
    dials: Dials

    def arguments(self, answer_file: Path) -> list[str]:
        """This ask as `bench-side`'s arguments, its answer to be written to `answer_file`."""
        not_todays = {name: value for name, value in asdict(self.dials).items() if value != getattr(TODAYS_DIALS, name)}
        return [
            *([] if self.card_kind is None else ["--card", self.card_kind]),
            *([] if not not_todays else ["--dials", json.dumps(not_todays)]),
            self.fingerprint,
            str(answer_file),
            *(name if first_on is None else f"{name}={first_on}" for name, first_on in self.test_clips.items()),
        ]

    @classmethod
    def read(cls, arguments: Sequence[str]) -> tuple["_Ask", str]:
        """The ask `arguments` put, as `arguments` writes it, and the file its answer is to be written to."""
        card_kind, rest = card_named(arguments)
        dials = TODAYS_DIALS
        if rest[:1] == ["--dials"]:
            dials = Dials(**json.loads(rest[1]))
            rest = rest[2:]
        fingerprint, answer_file, *test_clips = rest
        first_on = {name: card or None for name, _, card in (clip.partition("=") for clip in test_clips)}
        return cls(fingerprint, first_on, card_kind, dials), answer_file

    def answered_by(self, side: "SideHere", test_clip_set: TestClipSet) -> str:
        """`side`'s answer to this ask, of `test_clip_set`, the set kept under this ask's fingerprint, as `written`
        writes it."""
        return written(side.play(test_clip_set.played_at(self.dials), self.test_clips, self.card_kind))


def written(played: Played) -> str:
    """One side's answer, as one side hands it to the Bench run that asked: how it `played`, as `_answer_block` writes
    it; `read_played` reads it back."""
    return json.dumps(_answer_block(played))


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
    `Side`'s `play` promises, as `bench_side` asks it in a checkout's `bench-side`, with the Test clip set it
    opened."""

    def __init__(self, name: str, commit: str, shelf: HomeShelf, builds: tuple[str, ...]) -> None:
        self.name = name
        self.builds = builds
        # Offered, as `bench_side` opens the Test clip set from the side's own Home shelf before it has an ask's set.
        self.shelf = shelf
        self._commit = commit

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
                    # Its results are read here, as a clip player hands back the record they are read from.
                    played[clip.name] = ClipResult.of(outcome) if isinstance(outcome, PlayedClip) else outcome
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
) -> tuple[PlayedClip | Unheard | Unscored, WayOfHearing | None]:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises, its record handed back
    for the side to read its results from, and the way of hearing it played from, None when it played from none."""
    match replay(clip, builds, _hearings, card_kind, first_on):
        case Unheard() as unheard:
            return unheard, None
        case PlayedBack() as played_back:
            return _scored(clip, played_back), played_back.way


def _scored(clip: TestClip, played_back: PlayedBack) -> PlayedClip | Unscored:
    """`clip`, `played_back` from its Recorded hearing, scored, as its record, or Unscored as `SideHere.play`
    promises."""
    try:
        scored = score(played_back.played, clip.answer_key, clip.best_hearing())
    # Rather than lose the run's other scores and what its remake cost (ADR 142).
    except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
        traceback.print_exc()
        return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
    return PlayedClip.of(clip.name, scored, played_back)


class _Unreadable(Exception):
    """A side's scores were written without what this code must read in them, as a Test clip's name or Card, so they
    can't be read at all (ADR 142)."""


def _answer_block(played: Played) -> dict[str, object]:
    """How a side `played`, as one block of plain values, which `_answer_read` reads back."""
    return {
        "played_with": played.played_with,
        "heard_from": sorted(played.heard_from),
        "clips": {
            name: {"scored": _clip_in_answer(outcome)}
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


def _clip_in_answer(clip: ClipResult) -> dict[str, object]:
    """A scored Test clip's results as a block holds them: each measure and the counts behind it, null when not
    measured, with the names of those not measured (ADR 142), and what else a result holds."""
    return {
        "name": clip.name,
        **{measure.name: value for measure, value in clip.measures.items()},
        **{count: clip.counts[count] for measure in MEASURES for count in measure.counts},
        "words_said": clip.words_said,
        "largest_place_gap_samples": clip.largest_place_gap_samples,
        "place_gap_warning": clip.place_gap_warning,
        "card": clip.card,
        "not_measured": [measure.name for measure in clip.not_measured],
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
