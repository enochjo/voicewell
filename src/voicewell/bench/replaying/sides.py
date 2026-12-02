"""The sides a Bench run plays (spec #58, story 80): main's code and the branch's, each playing the same Test clips from
its own Recorded hearings and scoring them by its own code, and asked first whether any of its hearings are stale;
each labelled with what it played, so main's can be kept and shown again while nothing it plays changes (ADR 72)."""

import hashlib
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from voicewell.bench.replaying.hearings_shelf import WayOfHearing
from voicewell.bench.replaying.measures import ClipResult
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.test_clip_set import TestClipSet
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.stopped import Stopped

if TYPE_CHECKING:
    from voicewell.bench.replaying.mains_kept_scores import KeptSide, MainsKeptScores


@dataclass(frozen=True)
class Unscored:
    """A Test clip whose Recorded hearing replayed but whose Transcript couldn't be scored, and why (ADR 71)."""

    why: str


@dataclass(frozen=True)
class Played:
    """How one side played its Test clips: what it `played_with`, as the results file holds it, its `commit` and
    everything besides the audio that changes what the models hear (ADRs 46, 68); each clip's outcome, by its name;
    every file of its code `loaded` to play them, each by its path in its checkout; and each way of hearing its clips
    were played from, `heard_from`, none when nothing was played now, which clearing notes as the side's branch's."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult | Unheard | Unscored]
    loaded: frozenset[str]
    heard_from: frozenset[WayOfHearing]


# The lock file, by its path in a checkout, which pins every library's version.
LOCK_FILE = "uv.lock"


@dataclass(frozen=True)
class Label:
    """What a side's scores were played with (ADR 72): the contents of every file of its code loaded to play them, by
    its path in the checkout, the lock file's, and the Test clip set's fingerprint. Two labels are equal only when
    every file's contents are, byte for byte."""

    code: dict[str, str]
    lock: str
    test_clip_set: str

    @classmethod
    def of(cls, loaded: Collection[str], code: Mapping[str, bytes], fingerprint: str) -> "Label | None":
        """The label of the files `loaded` of `code`, each file by its path in the checkout, played on the set kept
        under `fingerprint`; None when `code` lacks one of them."""
        if not set(loaded) <= set(code):
            return None
        return cls({path: _contents(code[path]) for path in sorted(loaded)}, _contents(code[LOCK_FILE]), fingerprint)

    def holds_for(self, code: Mapping[str, bytes], fingerprint: str) -> bool:
        """Whether `code`, played on the set kept under `fingerprint`, would play exactly what this label says: the
        same set, the same lock file, and every file it names the same, so the same files are loaded too."""
        return Label.of(self.code, code, fingerprint) == self


def _contents(file: bytes) -> str:
    """A file's contents, as a label holds them."""
    return hashlib.sha256(file).hexdigest()


@dataclass(frozen=True)
class Labelled:
    """A side played in this ask, its scores to keep for later runs by its `label`."""

    label: Label


@dataclass(frozen=True)
class Reused:
    """Main's side shown from a kept side whose `label` holds for main's code now, with nothing played: Main's kept
    scores."""

    label: Label


@dataclass(frozen=True)
class Unlabelled:
    """A side played in this ask whose scores aren't kept: the run named a kind of Card, or a clip wasn't heard."""


@dataclass(frozen=True)
class Edited:
    """A side played in this ask whose scores aren't kept, as a file of its code it loaded, or the lock file, changed
    between the start of the run and the end of its playing."""


# How a side's scores are kept for later runs, as `scores` promises.
type Kept = Labelled | Reused | Unlabelled | Edited


@dataclass(frozen=True)
class Scores:
    """Every side's scores: how each played, by its name, and how each is `kept`."""

    sides: dict[str, Played]
    kept: dict[str, Kept]


@dataclass(frozen=True)
class Unchanged:
    """Nothing was played, as the branch's code would play exactly what a kept side of main's did: nothing the Bench
    plays changed."""


@dataclass(frozen=True)
class Stale:
    """Nothing was played, as some Test clips' Recorded hearings are stale or missing: on each side, by its name, each
    such clip's name with why it is Unheard; none for a side whose hearings are all kept."""

    sides: dict[str, dict[str, Unheard]]


class Side(Protocol):
    """The code one side of a Bench run plays, main's or the branch's, as its `name` says, such as "main"."""

    name: str

    def code(self) -> Mapping[str, bytes]:
        """This side's code as it was when the run started, each file by its path in its checkout: the Python project,
        its lock file and its source. A GPU remaking its Recorded hearings is sent it, and its label is made of it."""
        ...

    def code_now(self) -> Mapping[str, bytes]:
        """This side's code as it is now, as `code` gives it."""
        ...

    def stale(
        self, test_clip_set: TestClipSet, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        """Each Test clip named in `test_clips`, of `test_clip_set`, for which the Home shelf keeps no Recorded hearing
        made as this side's code would hear it, on the kind of Card named `card_kind` when it names one: Unheard,
        saying why, by the clip's name; none when every clip has one. Nothing is played. Stopped when a side played by
        code of its own can't open the set."""
        ...

    def play(
        self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None
    ) -> Played | Stopped:
        """What this side played with, and each Test clip named in `test_clips`, of `test_clip_set`, played on this
        machine from this side's Recorded hearing, made on the kind of Card named `card_kind` when it names one, as
        `replay` picks it, trying first those made on the kind `test_clips` gives the clip, when it gives one; and
        scored by tcpWER against its Answer key (ADR 66), by its name; Unheard, saying why, when it has no Recorded
        hearing that replays; Unscored, saying why, when its Transcript can't be scored, its traceback printed; with
        every file of its code loaded to play them. Stopped when a side played by code of its own can't open the set, or
        when its answer can't be read, a Bench bug (ADR 75)."""
        ...


@dataclass(frozen=True)
class Playing:
    """What is played: Test clips of `test_clip_set`, on `branch`, this run's own side, and beside it on `main` when
    main plays too, None when the run's side plays alone; from hearings on the kind of Card named `card_kind` when it
    names one, main's shown from `kept` when one holds for its code now, in `turn`."""

    main: Side | None
    branch: Side
    test_clip_set: TestClipSet
    card_kind: str | None
    kept: "MainsKeptScores"
    turn: TurnToPlay

    @property
    def sides(self) -> tuple[Side, ...]:
        """Every side played, main's first when it plays."""
        return (self.branch,) if self.main is None else (self.main, self.branch)


def scores(playing: Playing, clip_names: Mapping[str, Collection[str]]) -> Scores | Stale | Unchanged | Stopped:
    """Each of `playing`'s sides, main's first when it plays, playing the Test clips `clip_names` names for it, by its
    name, as `playing` plays them and `Side` promises; or, with nothing played, Stale, naming every clip on any side
    with no Recorded hearing kept. Stopped, saying which side, when one can't open the set.

    Every side plays at once (#105). A branch's clip is played from a hearing made on the Card main played it from
    where it has one, so both sides' moves hold one Card's noise (spec #58, story 64): one that first played from
    another Card's is played again, once main's has played, just as when the branch played after main.

    When main's side plays beside a branch and no kind of Card is named, main's is Reused from the newest side of `kept`
    whose label holds for main's code now, with nothing played or looked up for it: Main's kept scores (ADR 72). When
    that label holds for the branch's code too, the answer is Unchanged, and nothing is played or looked up on either
    side. Every side played is Labelled with what it played, unless a kind of Card is named or a clip it
    plays is Unheard; or unless, by the end of its playing, a file its label would hold, or the lock file, isn't as its
    `code` was at the start of the run: Edited.

    Sides are played only in `turn`, taken as `taking` takes it once nothing is Stale or Unchanged, so a run waits for
    every earlier run in its lane on this machine, and held for every side until the answer is given (#117)."""
    main, branch, test_clip_set, card_kind = playing.main, playing.branch, playing.test_clip_set, playing.card_kind
    fingerprint = test_clip_set.fingerprint
    reused = _mains_kept(playing)
    if reused is not None and reused.label.holds_for(branch.code(), fingerprint):
        return Unchanged()
    to_play = (branch,) if reused is not None else playing.sides
    stale = _at_once(to_play, lambda side: side.stale(test_clip_set, clip_names[side.name], card_kind))
    if isinstance(stale, Stopped):
        return stale
    if any(stale.values()):
        return Stale({side.name: {} for side in playing.sides} | stale)
    # Taken once every hearing is found kept, so never while GPUs remake.
    with taking(playing.turn):
        played: dict[str, Played] = {}
        # A branch beside Main's kept scores plays each clip first from a hearing on the Card main's was played from.
        first_on: dict[str, str] = {}
        if main is not None and reused is not None:
            played[main.name] = _reused_clips(reused.played, clip_names[main.name])
            first_on = _cards_of(reused.played.clips)
        played_now = _at_once(
            to_play,
            lambda side: side.play(
                test_clip_set, {name: first_on.get(name) for name in clip_names[side.name]}, card_kind
            ),
        )
        if isinstance(played_now, Stopped):
            return played_now
        played |= played_now
        if main is not None:
            played[branch.name] = _on_mains_cards(
                playing, played[branch.name], played[main.name], clip_names[branch.name]
            )
        kept_as: dict[str, Kept] = {
            side.name: _kept_as(side, played[side.name], fingerprint, card_kind) for side in to_play
        }
        if main is not None and reused is not None:
            kept_as[main.name] = Reused(reused.label)
        return Scores(played, kept_as)


def _mains_kept(playing: Playing) -> "KeptSide | None":
    """The kept side `playing` shows main's from, as `scores` promises: the newest of its `kept` whose label holds
    for main's code now, when main plays beside the branch and no kind of Card is named; None otherwise."""
    if playing.main is None or playing.card_kind is not None:
        return None
    return playing.kept.holding_for(playing.main.code(), playing.test_clip_set.fingerprint)


def _reused_clips(kept: Played, names: Collection[str]) -> Played:
    """How main's kept side played the Test clips named in `names`, of all it `kept`, with nothing played now."""
    return Played(kept.played_with, {name: kept.clips[name] for name in names}, kept.loaded, frozenset())


def _cards_of(clips: Mapping[str, ClipResult | Unheard | Unscored]) -> dict[str, str]:
    """The kind of Card each of `clips` that scored was played from, by its name."""
    return {name: outcome.card for name, outcome in clips.items() if isinstance(outcome, ClipResult)}


def _on_mains_cards(playing: Playing, branchs: Played, mains: Played, names: Collection[str]) -> Played:
    """How `playing`'s branch played the Test clips named in `names`, `branchs` with each that played from another kind of Card
    than main's did in `mains` played again from a hearing on main's, as `scores` promises."""
    again = {
        name: card
        for name, card in _cards_of({name: mains.clips[name] for name in names if name in mains.clips}).items()
        if not (isinstance(theirs := branchs.clips[name], ClipResult) and theirs.card == card)
    }
    if not again:
        return branchs
    replayed = playing.branch.play(playing.test_clip_set, again, playing.card_kind)
    assert not isinstance(replayed, Stopped), "the side opened the set a moment ago"
    return Played(
        branchs.played_with,
        branchs.clips | replayed.clips,
        branchs.loaded | replayed.loaded,
        branchs.heard_from | replayed.heard_from,
    )


def _kept_as(side: Side, played: Played, fingerprint: str, card_kind: str | None) -> Labelled | Unlabelled | Edited:
    """How `side`, which `played` on the set kept under `fingerprint`, on the kind of Card named `card_kind` if any,
    is kept, as `scores` promises."""
    unheard = any(isinstance(outcome, Unheard) for outcome in played.clips.values())
    if card_kind is not None or unheard:
        return Unlabelled()
    # Replaying's own modules are always loaded, so a side that played loaded some file; a label of none would hold
    # for any code with the same lock file.
    assert played.loaded, f"{side.name} played having loaded no file of its code"
    label = Label.of(played.loaded, side.code(), fingerprint)
    # Every file a side loaded is in its checkout, whose code was read whole at the start of the run.
    assert label is not None, sorted(played.loaded - set(side.code()))
    if not label.holds_for(side.code_now(), fingerprint):
        return Edited()
    return Labelled(label)


def _at_once[T](sides: Sequence[Side], ask: Callable[[Side], T | Stopped]) -> dict[str, T] | Stopped:
    """What `ask` answers for each of `sides`, all asked at once, by the side's name; Stopped, saying which side, when
    one can't open the set."""
    with ThreadPoolExecutor(len(sides)) as sides_at_once:
        asking = {side.name: sides_at_once.submit(ask, side) for side in sides}
    answers = {}
    for side_name, answering in asking.items():
        if isinstance(answer := answering.result(), Stopped):
            return Stopped(f"{side_name} can't be played: {answer.reason}")
        answers[side_name] = answer
    return answers
