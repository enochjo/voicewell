"""The sides a Bench run plays (spec #58, story 80): main's code and the branch's, each playing the same Test clips from
its own Recorded hearings and scoring them by its own code; or main's shown from main's newest result, played by
an earlier full run that played main's code, with nothing played for it now."""

from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from voicewell.bench.replaying.hearings_shelf import WayOfHearing
from voicewell.bench.replaying.measures import ClipResult, Unscored
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.test_clip_set import TestClipSet
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.run_record import Stopped


@dataclass(frozen=True)
class Played:
    """How one side played its Test clips: what it `played_with`, as the results file holds it, its `commit` and
    everything besides the audio that changes what the models hear (ADR 141); each clip's outcome, by its name;
    and each way of hearing its clips were played from, `heard_from`, none when nothing was played now, which clearing
    notes as the side's branch's."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult | Unheard | Unscored]
    heard_from: frozenset[WayOfHearing]


# The side of a Bench run played by main's code, by its name.
MAIN = "main"


@dataclass(frozen=True)
class KeptAsMains:
    """A side played in this ask whose scores are kept as main's newest result, for later branch runs to compare
    with: main's own code, every clip heard, on whatever Card each hearing was made."""


@dataclass(frozen=True)
class NotKept:
    """A side played in this ask whose scores aren't kept: a branch's, never counted as main's; or main's, when the run
    named a kind of Card or a clip wasn't heard."""


@dataclass(frozen=True)
class Reused:
    """Main's side shown from main's newest result, `played` by an earlier Bench run that played main's code, with
    nothing played now; main having gained the commits titled `since`, newest first, since its commit, None when git
    can't find that commit on main."""

    played: Played
    since: Sequence[str] | None

    @property
    def commit(self) -> str:
        """The commit of main's code that played main's newest result."""
        return str(self.played.played_with["commit"])


@dataclass(frozen=True)
class Unplayable:
    """Main's side when main's code can't play the Test clip set the branch names, as when the branch adds a Scenario
    main's recipes lack: nothing is played, remade or kept for it, and the branch is shown alone; `why`, as main's own
    Bench last said it."""

    why: str


@dataclass(frozen=True)
class OwnBenchStopped(Stopped):
    """A side played by code of its own whose own Bench stopped before answering, as when that code can't open the
    Test clip set: `reason`, as that Bench said it, its last line last."""


# How a side's scores are kept for later runs, as `scores` promises.
type Kept = KeptAsMains | NotKept | Reused | Unplayable


@dataclass(frozen=True)
class Scores:
    """Every side's scores: how each played, by its name, and how each is `kept`; and main's side when it turned out
    `unplayable`, so only the branch's is among them."""

    sides: dict[str, Played]
    kept: dict[str, Kept]
    unplayable: Unplayable | None = None


class Side(Protocol):
    """The code one side of a Bench run plays, main's or the branch's, as its `name` says, such as "main"."""

    name: str

    def code(self) -> Mapping[str, bytes]:
        """This side's code as it was when the run started, each file by its path in its checkout: the Python project,
        its lock file and its source. A GPU remaking its Recorded hearings is sent it."""
        ...

    def play(
        self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None
    ) -> Played | Stopped:
        """What this side played with, and each Test clip named in `test_clips`, of `test_clip_set`, played on this
        machine from this side's Recorded hearing, made on the kind of Card named `card_kind` when it names one, as
        `replay` picks it, trying first those made on the kind `test_clips` gives the clip, when it gives one, its
        Transcript made by the dials `test_clip_set` plays at; and
        scored by tcpWER against its Answer key (ADR 142), by its name; Unheard, saying why, when it has no Recorded
        hearing that replays; Unscored, saying why, when its Transcript can't be scored, its traceback printed.
        OwnBenchStopped when a side played by code of its own can't open the set; Stopped when its answer can't be
        read, a Bench bug (ADR 142)."""
        ...


@dataclass(frozen=True)
class Playing:
    """What is played: Test clips of `test_clip_set`, on `branch`, this run's own side, and beside it main's, `main`:
    played by main's code, Reused from main's newest result, or Unplayable, with nothing played for it; from hearings
    on the kind of Card named `card_kind` when it names one, in `turn`."""

    main: Side | Reused | Unplayable
    branch: Side
    test_clip_set: TestClipSet
    card_kind: str | None
    turn: TurnToPlay

    @property
    def sides(self) -> tuple[Side, ...]:
        """Every side played now, main's first when it plays."""
        return (self.branch,) if isinstance(self.main, Reused | Unplayable) else (self.main, self.branch)


class MainsCode(Protocol):
    """Where main's code is found: main's latest commit, played as a side. The Surroundings port offers it."""

    def mains_latest(self) -> AbstractContextManager[Side]:
        """Main's side, named "main", played by the code of main's latest commit on GitHub, kept out of every branch
        and given up once played."""
        ...


def scores(playing: Playing, clip_names: Mapping[str, Collection[str]]) -> Scores | Stopped:
    """Each of `playing`'s sides played now, main's first when it plays, playing the Test clips `clip_names` names for
    it, by its name, as `playing` plays them and `Side` promises. Stopped, saying which side, when the branch can't open
    the set, or a side's answer can't be read. Main's side, when Reused or Unplayable, is never among them: nothing is
    played or looked up for it. When main's own Bench stops, as when main's code can't open the set the branch names,
    only the branch's scores are given, with main's side `unplayable`, saying what main's own Bench last said.

    Every side plays at once (#105). A branch's clip is played from a hearing made on the Card main played it from
    where it has one, main's newest result's too, so both sides' moves hold one Card's noise (spec #58, story 64): one
    that first played from another Card's is played again, once main's has played, just as when the branch played
    after main.

    Main's side played now is KeptAsMains, for later branch runs to compare with, unless a kind of Card is named or a
    clip it plays is Unheard; every other side played is NotKept, a branch's scores never counting as main's.

    Sides are played only in `turn`, taken as `taking` takes it, so a run waits for every earlier run in its
    lane on this machine, and held for every side until the answer is given (#117)."""
    main, branch, test_clip_set, card_kind = playing.main, playing.branch, playing.test_clip_set, playing.card_kind
    reused = main if isinstance(main, Reused) else None
    to_play = playing.sides
    # Held only while playing, so never while GPUs remake.
    with taking(playing.turn):
        # A branch beside main's newest result plays each clip first from a hearing on the Card main's was played from.
        first_on = {} if reused is None else _cards_of(reused.played.clips)
        played = _at_once(
            to_play,
            lambda side: side.play(
                test_clip_set, {name: first_on.get(name) for name in clip_names[side.name]}, card_kind
            ),
        )
        if isinstance(played, Stopped):
            return played
        unplayable = main if isinstance(main, Unplayable) else None
        if isinstance(mains_answer := played.pop(MAIN, None), OwnBenchStopped):
            unplayable = Unplayable(mains_answer.reason.strip().splitlines()[-1])
            to_play = (branch,)
        answers = {name: answer for name, answer in played.items() if isinstance(answer, Played)}
        if isinstance(mains_answer, Played):
            answers = {MAIN: mains_answer, **answers}
        if unplayable is None:
            mains = reused.played if reused is not None else answers[MAIN]
            answers[branch.name] = _on_mains_cards(playing, answers[branch.name], mains, clip_names[branch.name])
        kept: dict[str, Kept] = {side.name: _kept_as(playing, side, answers[side.name]) for side in to_play}
        return Scores(answers, kept, unplayable)


def _cards_of(clips: Mapping[str, ClipResult | Unheard | Unscored]) -> dict[str, str]:
    """The kind of Card each of `clips` that scored was played from, by its name."""
    return {name: outcome.card for name, outcome in clips.items() if isinstance(outcome, ClipResult)}


def _on_mains_cards(playing: Playing, branchs: Played, mains: Played, names: Collection[str]) -> Played:
    """How `playing`'s branch played the Test clips named in `names`, `branchs` with each that played from another
    kind of Card than main's did in `mains` played again from a hearing on main's, as `scores` promises."""
    again = {
        name: card
        for name, card in _cards_of({name: mains.clips[name] for name in names if name in mains.clips}).items()
        if not (isinstance(theirs := branchs.clips[name], ClipResult) and theirs.card == card)
    }
    if not again:
        return branchs
    replayed = playing.branch.play(playing.test_clip_set, again, playing.card_kind)
    assert not isinstance(replayed, Stopped), "the side opened the set a moment ago"
    return Played(branchs.played_with, branchs.clips | replayed.clips, branchs.heard_from | replayed.heard_from)


def _kept_as(playing: Playing, side: Side, played: Played) -> KeptAsMains | NotKept:
    """How `side`, one of `playing`'s, which `played` as it did, is kept, as `scores` promises."""
    unheard = any(isinstance(outcome, Unheard) for outcome in played.clips.values())
    if side.name != MAIN or playing.card_kind is not None or unheard:
        return NotKept()
    return KeptAsMains()


def _at_once[T](sides: Sequence[Side], ask: Callable[[Side], T | Stopped]) -> dict[str, T | OwnBenchStopped] | Stopped:
    """What `ask` answers for each of `sides`, all asked at once, by the side's name, main's OwnBenchStopped among
    them when its own Bench stopped; Stopped, saying which side, when the branch can't open the set or a side's answer
    can't be read."""
    with ThreadPoolExecutor(len(sides)) as sides_at_once:
        asking = {side.name: sides_at_once.submit(ask, side) for side in sides}
    answers: dict[str, T | OwnBenchStopped] = {}
    for side_name, answering in asking.items():
        answer = answering.result()
        if isinstance(answer, OwnBenchStopped) and side_name == MAIN:
            answers[side_name] = answer
        elif isinstance(answer, Stopped):
            return Stopped(f"{side_name} can't be played: {answer.reason}")
        else:
            answers[side_name] = answer
    return answers
