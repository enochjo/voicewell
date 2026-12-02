"""Side playing: both ends of playing one side of a Bench run, its code main's or the branch's, as Replaying's `Side`
promises (ADR 72). A side is played in this process (`PlayedHere`), or by the code of a checkout of its own in a
process of its own (`PlayedInCheckout`), as a Bench run on the Mac plays each side. Either way it is asked the same
question, answered by a `SideHere` playing, and hands its answer over as the same written text, read back by whichever
version of the code asked (ADR 75). In a checkout of its own, the question is put as `bench-side`'s arguments and
answered by `bench_side`, the command that checkout's `bench-side` runs.

The question and the written answer are read by every version of this code still played as main, so whoever changes
either keeps older and newer versions able to read each other (ADR 75)."""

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

import torch

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.files_loaded import files_loaded, modules_loaded
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, WayOfHearing
from voicewell.bench.replaying.replay import PlayedBack, Unheard, replay, unkept
from voicewell.bench.replaying.scoring import score
from voicewell.bench.replaying.measures import ClipResult
from voicewell.bench.replaying.sides import Played, Unscored
from voicewell.bench.replaying.test_clip_set import (
    FETCHES_AT_ONCE,
    Recipe,
    TestClip,
    TestClipSet,
    open_test_clip_set,
)
from voicewell.bench.stopped import Stopped
from voicewell.hearing import heard_with

# The checkout this code runs from: main's or a branch's, whose code a GPU the Bench rents for its side runs (ADR 35).
CHECKOUT = Path(__file__).parents[5]


def code_of(checkout: Path) -> dict[str, bytes]:
    """The code of `checkout`, each file by its path there, as a side's `code` is and a GPU is sent it: the Python
    project, its lock file and its source."""
    files = {name: (checkout / name).read_bytes() for name in ("pyproject.toml", "uv.lock")}
    for path in (checkout / "src").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            files[str(path.relative_to(checkout))] = path.read_bytes()
    return files


class _SideOfARun:
    """The side of a Bench run named `name`, whose code is that of the checkout in `checkout`, read whole as it is
    made, at the start of the run; asked as `Side` promises by putting each ask to whatever plays it, its answer read
    back from the text that hands it over."""

    def __init__(self, name: str, checkout: Path) -> None:
        self.name = name
        self._checkout = checkout
        self._code = code_of(checkout)

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def code_now(self) -> Mapping[str, bytes]:
        return code_of(self._checkout)

    def stale(
        self, test_clip_set: TestClipSet, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        ask = _Ask(test_clip_set.fingerprint, dict.fromkeys(test_clips), card_kind, stale_only=True)
        answer = self._answer(ask, test_clip_set)
        return answer if isinstance(answer, Stopped) else read_stale(answer)

    def play(
        self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None
    ) -> Played | Stopped:
        answer = self._answer(_Ask(test_clip_set.fingerprint, test_clips, card_kind, stale_only=False), test_clip_set)
        return answer if isinstance(answer, Stopped) else read_played(answer)

    def _answer(self, ask: "_Ask", test_clip_set: TestClipSet) -> str | Stopped:
        """`ask`'s answer, of `test_clip_set`, as `written` writes it; Stopped when the side can't answer."""
        raise NotImplementedError


class PlayedHere(_SideOfARun):
    """The side of a Bench run named `name`, played by the code of this process, as a `SideHere` of the commit named
    `commit`, from the Recorded hearings on `shelf` made by a Listener whose models are at `builds`, on the run's own
    opened Test clip set; its code is that of `checkout`, read whole as it is made, at the start of the run. Its answer
    reaches the run just as a side played in its own checkout hands one over."""

    def __init__(self, name: str, commit: str, shelf: HomeShelf, builds: tuple[str, ...], checkout: Path) -> None:
        super().__init__(name, checkout)
        self._side = SideHere(name, commit, shelf, builds)

    def _answer(self, ask: "_Ask", test_clip_set: TestClipSet) -> str | Stopped:
        return ask.answered_by(self._side, test_clip_set)


class PlayedInCheckout(_SideOfARun):
    """The side of a Bench run named `name`, played by the code of the checkout in `folder`, by that checkout's own
    `bench-side` in a process of its own, started there by the command `bench_side` with each ask's arguments after
    it; its answer read back as that `bench-side` writes it. Its code is read whole as it is made, at the start of the
    run. Stopped, with what `bench-side` said, when it exits other than cleanly."""

    def __init__(self, name: str, folder: Path, bench_side: Sequence[str]) -> None:
        super().__init__(name, folder)
        self._bench_side = bench_side

    def _answer(self, ask: "_Ask", test_clip_set: TestClipSet) -> str | Stopped:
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
    made on the kind named after the clip's name when one is, and scores it, noting every file of its code loaded to
    play them. Writes its answer to the file, as `written` writes it. Exits 1 saying why when the set can't be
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
        card_kind, rest = card_kind_in(arguments)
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


def card_kind_in(arguments: Sequence[str]) -> tuple[str | None, list[str]]:
    """The kind of Card a command's `arguments` name, as `--card <kind>` first, as `scripts/bench` and `bench-side`
    take it, or None when they name none; and the arguments after it."""
    if arguments[:1] == ["--card"] and len(arguments) > 1:
        return arguments[1], list(arguments[2:])
    return None, list(arguments)


def written(answer: Played | dict[str, Unheard]) -> str:
    """One side's answer, as one side hands it to the Bench run that asked: how it played, or which of its Test clips'
    hearings are stale, as `Side` promises; `read_played` or `read_stale` reads it back."""
    if not isinstance(answer, Played):
        return json.dumps({"stale": {name: unheard.why for name, unheard in answer.items()}})
    return json.dumps(
        {
            "played_with": answer.played_with,
            "loaded": sorted(answer.loaded),
            "heard_from": sorted(answer.heard_from),
            "clips": {
                name: {"scored": outcome.as_written()}
                if isinstance(outcome, ClipResult)
                else {"unheard" if isinstance(outcome, Unheard) else "unscored": outcome.why}
                for name, outcome in answer.clips.items()
            },
        }
    )


def read_stale(text: str) -> dict[str, Unheard]:
    """One side's answer to which of its Test clips' hearings are stale, from what `written` wrote."""
    return {name: Unheard(why) for name, why in json.loads(text)["stale"].items()}


def read_played(text: str) -> Played:
    """How one side played, from what `written` wrote; played from no way of hearing it names when an older version of
    this code, which named none, wrote it (ADR 75)."""
    kept = json.loads(text)
    played: dict[str, ClipResult | Unheard | Unscored] = {}
    for name, outcome in kept["clips"].items():
        match outcome:
            case {"scored": measures}:
                played[name] = ClipResult.read(measures)
            case {"unheard": why}:
                played[name] = Unheard(why)
            case {"unscored": why}:
                played[name] = Unscored(why)
            case _:
                raise AssertionError(f"{name} was written as no side writes: {outcome}")
    heard_from = frozenset(map(WayOfHearing, kept.get("heard_from", ())))
    return Played(kept["played_with"], played, frozenset(kept["loaded"]), heard_from)


class SideHere:
    """A side named `name` played by the code of this process, of the commit named `commit`, from the Recorded hearings
    on the Home shelf `shelf` made by a Listener whose models are at `builds`: what answers each ask of a side, as
    `Side`'s `stale` and `play` promise, whether `PlayedHere` asks it in a run's own process or `bench_side` in a
    checkout's `bench-side`, each with the Test clip set it opened."""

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
        # The modules this process imported count too: values it hands its clip players, as the Listener's builds
        # and the Scenarios' round trips, come from files they may never load.
        loaded = modules_loaded()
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
                for clip, (outcome, way, loaded_there) in zip(clips, outcomes, strict=True):
                    played[clip.name] = outcome
                    loaded |= loaded_there
                    if way is not None:
                        heard_from.add(way)
        played_with = {"commit": self._commit, **asdict(heard_with(self.builds))}
        return Played(played_with, played, loaded, frozenset(heard_from))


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
) -> tuple[ClipResult | Unheard | Unscored, WayOfHearing | None, frozenset[str]]:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises, the way of hearing it
    played from, None when it played from none, and every file of Voicewell's code the clip player has loaded once it
    has."""
    match replay(clip, builds, _hearings, card_kind, first_on):
        case Unheard() as unheard:
            return unheard, None, files_loaded()
        case PlayedBack() as played_back:
            return _scored(clip, played_back), played_back.way, files_loaded()


def _scored(clip: TestClip, played_back: PlayedBack) -> ClipResult | Unscored:
    """`clip`, `played_back` from its Recorded hearing, scored, as `SideHere.play` promises."""
    try:
        scored = score(played_back.transcript, clip.answer_key, clip.best_hearing())
    # Rather than lose the run's other scores and what its remake cost (ADR 71).
    except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
        traceback.print_exc()
        return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
    return ClipResult.of(clip.name, scored, played_back)
