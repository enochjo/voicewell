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
from voicewell.bench.replaying.recorded_hearings import PlayedBack, Unheard, replay, unkept
from voicewell.bench.replaying.scoring import score
from voicewell.bench.replaying.measures import ClipResult
from voicewell.bench.replaying.sides import Played, Unscored
from voicewell.bench.replaying.test_clip_set import (
    FETCHES_AT_ONCE,
    Recipe,
    Span,
    TestClip,
    open_test_clip_set,
)
from voicewell.bench.stopped import Stopped
from voicewell.hearing import heard_with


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
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        answer = self._answer(_Ask(fingerprint, dict.fromkeys(test_clips), card_kind, stale_only=True))
        return answer if isinstance(answer, Stopped) else read_stale(answer)

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        answer = self._answer(_Ask(fingerprint, test_clips, card_kind, stale_only=False))
        return answer if isinstance(answer, Stopped) else read_played(answer)

    def _answer(self, ask: "_Ask") -> str | Stopped:
        """`ask`'s answer, as `written` writes it; Stopped when the side can't answer."""
        raise NotImplementedError


class PlayedHere(_SideOfARun):
    """The side of a Bench run named `name`, played by the code of this process, as a `SideHere` of the commit named
    `commit` on `scenarios`, from the Recorded hearings on `shelf` made by a Listener whose models are at `builds`,
    keeping its copies of Test clip sets in `local_copies`; its code is that of `checkout`, read whole as it is made,
    at the start of the run. Its answer reaches the run just as a side played in its own checkout hands one over."""

    def __init__(
        self,
        name: str,
        commit: str,
        scenarios: Sequence[Recipe],
        shelf: HomeShelf,
        local_copies: Path,
        builds: tuple[str, ...],
        checkout: Path,
    ) -> None:
        super().__init__(name, checkout)
        self.builds = builds
        self._side = SideHere(name, commit, scenarios, shelf, local_copies, builds)

    def _answer(self, ask: "_Ask") -> str | Stopped:
        return ask.answered_by(self._side)


class PlayedInCheckout(_SideOfARun):
    """The side of a Bench run named `name`, played by the code of the checkout in `folder`, by that checkout's own
    `bench-side` in a process of its own, started there by the command `bench_side` with each ask's arguments after
    it; its answer read back as that `bench-side` writes it. Its code is read whole as it is made, at the start of the
    run. Stopped, with what `bench-side` said, when it exits other than cleanly."""

    def __init__(self, name: str, folder: Path, bench_side: Sequence[str]) -> None:
        super().__init__(name, folder)
        self._bench_side = bench_side

    def _answer(self, ask: "_Ask") -> str | Stopped:
        with tempfile.TemporaryDirectory() as answering:
            answer = Path(answering) / "answer.json"
            ran = subprocess.run(
                [*self._bench_side, *ask.arguments(answer)], cwd=self._checkout, capture_output=True, text=True
            )
            if ran.returncode != 0:
                return Stopped(f"{self.name}'s own Bench stopped: {(ran.stdout + ran.stderr)[-4000:]}")
            return answer.read_text()


def bench_side(side: "SideHere", arguments: Sequence[str]) -> None:
    """The command a checkout's `bench-side` runs, `side` the code of that checkout: answers the ask put as
    `arguments`, `[--card <kind>] [--stale] <fingerprint> <file> <Test clip>[=<kind>]...`. Of the set kept under the
    fingerprint, with `--stale`, finds which Test clips named have no Recorded hearing kept as `side`'s code would hear
    them, made on the kind of Card named after `--card` when one is, playing nothing; without it, plays each clip named
    from `side`'s Recorded hearings, made on that kind of Card, trying first those made on the kind named after the
    clip's name when one is, and scores it, noting every file of its code loaded to play them. Writes its answer to the
    file, as `written` writes it. Exits 1 saying why when the set can't be opened."""
    ask, answer_file = _Ask.read(arguments)
    answer = ask.answered_by(side)
    if isinstance(answer, Stopped):
        sys.exit(answer.reason)
    Path(answer_file).write_text(answer)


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
        card_kind, rest = (arguments[1], arguments[2:]) if arguments[:1] == ["--card"] else (None, arguments)
        stale_only = rest[:1] == ["--stale"]
        fingerprint, answer_file, *test_clips = rest[1:] if stale_only else rest
        first_on = {name: card or None for name, _, card in (clip.partition("=") for clip in test_clips)}
        return cls(fingerprint, first_on, card_kind, stale_only), answer_file

    def answered_by(self, side: "SideHere") -> str | Stopped:
        """`side`'s answer to this ask, as `written` writes it; Stopped when the set can't be opened."""
        answer = (
            side.stale(self.fingerprint, self.test_clips, self.card_kind)
            if self.stale_only
            else side.play(self.fingerprint, self.test_clips, self.card_kind)
        )
        return answer if isinstance(answer, Stopped) else written(answer)


def written(answer: Played | dict[str, Unheard]) -> str:
    """One side's answer, as one side hands it to the Bench run that asked: how it played, or which of its Test clips'
    hearings are stale, as `Side` promises; `read_played` or `read_stale` reads it back."""
    if not isinstance(answer, Played):
        return json.dumps({"stale": {name: unheard.why for name, unheard in answer.items()}})
    return json.dumps(
        {
            "played_with": answer.played_with,
            "loaded": sorted(answer.loaded),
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
    """How one side played, from what `written` wrote."""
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
    return Played(kept["played_with"], played, frozenset(kept["loaded"]))


class SideHere:
    """A side named `name` played by the code of this process, of the commit named `commit`, on `scenarios`, from the
    Recorded hearings on `shelf` made by a Listener whose models are at `builds`, keeping its copies of Test clip sets
    in `local_copies`: what answers each ask of a side, as `Side`'s `stale` and `play` promise, whether `PlayedHere`
    asks it in a run's own process or `bench_side` in a checkout's `bench-side`."""

    def __init__(
        self,
        name: str,
        commit: str,
        scenarios: Sequence[Recipe],
        shelf: HomeShelf,
        local_copies: Path,
        builds: tuple[str, ...],
    ) -> None:
        self.name = name
        self.builds = builds
        self._commit = commit
        self._scenarios = scenarios
        self._shelf = shelf
        self._local_copies = local_copies

    def stale(
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        opened = open_test_clip_set(self._scenarios, fingerprint, self._shelf, self._local_copies)
        if isinstance(opened, Stopped):
            return opened
        clips = [clip for clip in opened.test_clips if clip.name in test_clips]
        # Each clip's hearings are looked up on the Home shelf at once, as the set's files are fetched.
        with ThreadPoolExecutor(FETCHES_AT_ONCE) as looking_up:
            outcomes = looking_up.map(lambda clip: unkept(clip, self.builds, self._shelf, card_kind), clips)
            return {clip.name: unheard for clip, unheard in zip(clips, outcomes, strict=True) if unheard is not None}

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        opened = open_test_clip_set(self._scenarios, fingerprint, self._shelf, self._local_copies)
        if isinstance(opened, Stopped):
            return opened
        round_trips = {recipe.scenario: recipe.timing_check_round_trip_seconds for recipe in self._scenarios}
        clips = [clip for clip in opened.test_clips if clip.name in test_clips]
        played = {}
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
                    min(_CLIP_PLAYERS_EACH, len(clips)), _CLIP_PLAYERS_START, _start_playing, (self._shelf, side_alive)
                ) as players,
            ):
                outcomes = players.map(
                    _clip_played,
                    clips,
                    [self.builds] * len(clips),
                    [round_trips[clip.scenario] for clip in clips],
                    [card_kind] * len(clips),
                    [test_clips[clip.name] for clip in clips],
                )
                for clip, (outcome, loaded_there) in zip(clips, outcomes, strict=True):
                    played[clip.name] = outcome
                    loaded |= loaded_there
        return Played({"commit": self._commit, **asdict(heard_with(self.builds))}, played, loaded)


# How many Test clips one side plays at once; both sides of a run on a branch play at once, so it plays twice as many.
# On the owner's Mac (M1, 8 GB), both sides' 180 clips took 12.0 min with 4 each and 13.5 min with 3; the Mac's memory,
# about 700 MB a clip, is what holds it back, so 8 at once already reach into swap (#105;
# docs/research/the-bench-on-the-macs-cores.md).
_CLIP_PLAYERS_EACH = 4
# Each clip player is started as a copy of one process that has already loaded the code a clip is played by, so a
# side starts its players in a moment rather than each loading the code afresh.
_CLIP_PLAYERS_START = multiprocessing.get_context("forkserver")
_CLIP_PLAYERS_START.set_forkserver_preload([__name__])
# The Home shelf a clip player fetches Recorded hearings from, handed to it as it starts.
_shelf: HomeShelf


def _start_playing(shelf: HomeShelf, side_alive: Connection) -> None:
    """Readies a clip player to play clips from Recorded hearings on `shelf` for the side that holds the other end of
    `side_alive`, and to end itself once that side has ended, whether between clips or in the middle of one."""
    global _shelf
    _shelf = shelf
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
    clip: TestClip, builds: tuple[str, ...], round_trip_seconds: Span, card_kind: str | None, first_on: str | None
) -> tuple[ClipResult | Unheard | Unscored, frozenset[str]]:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises, and every file of
    Voicewell's code the clip player has loaded once it has."""
    return _outcome(clip, builds, round_trip_seconds, card_kind, first_on), files_loaded()


def _outcome(
    clip: TestClip, builds: tuple[str, ...], round_trip_seconds: Span, card_kind: str | None, first_on: str | None
) -> ClipResult | Unheard | Unscored:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises."""
    match replay(clip, builds, round_trip_seconds, _shelf, card_kind, first_on):
        case Unheard() as unheard:
            return unheard
        case PlayedBack(transcript, phones=phones) as played_back:
            try:
                scored = score(transcript, clip.answer_key, clip.heard_best(phones))
            # Rather than lose the run's other scores and what its remake cost (ADR 71).
            except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
                traceback.print_exc()
                return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
            return ClipResult.of(clip.name, scored, played_back)
