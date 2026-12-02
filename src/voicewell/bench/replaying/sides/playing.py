"""The sides a Bench run plays (spec #58, story 80): main's code and the branch's, each playing the same Test clips from
its own Recorded hearings and scoring them by its own code, and asked first whether any of its hearings are stale;
or main's shown from main's newest result, played by an earlier full run that played main's code, with nothing played
for it now."""

from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from voicewell.bench.replaying.hearings_shelf import WayOfHearing
from voicewell.bench.replaying.measures import ClipResult, Unscored
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.test_clip_set import TestClipSet
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.bench_rental import Stopped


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
class NotMainsLatest:
    """Main's side played in this ask whose scores aren't kept, as it was played on main from a checkout that isn't
    main's latest commit on GitHub, holding commits or edits main doesn't, so isn't main's code (spec #359,
    story 10)."""


@dataclass(frozen=True)
class Reused:
    """Main's side shown from main's newest result, `played` by an earlier full run or Quick look that played main's
    code, with nothing played now; main having gained the commits titled `since`, newest first, since its commit,
    None when git can't find that commit on main."""

    played: Played
    since: Sequence[str] | None

    @property
    def commit(self) -> str:
        """The commit of main's code that played main's newest result."""
        return str(self.played.played_with["commit"])


# How a side's scores are kept for later runs, as `scores` promises.
type Kept = KeptAsMains | NotKept | NotMainsLatest | Reused


@dataclass(frozen=True)
class Scores:
    """Every side's scores: how each played, by its name, and how each is `kept`."""

    sides: dict[str, Played]
    kept: dict[str, Kept]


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
        its lock file and its source. A GPU remaking its Recorded hearings is sent it."""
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
        scored by tcpWER against its Answer key (ADR 142), by its name; Unheard, saying why, when it has no Recorded
        hearing that replays; Unscored, saying why, when its Transcript can't be scored, its traceback printed.
        Stopped when a side played by code of its own can't open the set, or when its answer can't be read, a Bench
        bug (ADR 142)."""
        ...


@dataclass(frozen=True)
class Playing:
    """What is played: Test clips of `test_clip_set`, on `branch`, this run's own side, and beside it main's, `main`:
    played by main's code, or Reused from main's newest result, or None when the run's side plays alone; from
    hearings on the kind of Card named `card_kind` when it names one, in `turn`; this run's own checkout holding
    main's latest commit on GitHub unless `holds_mains_latest` says not."""

    main: Side | Reused | None
    branch: Side
    test_clip_set: TestClipSet
    card_kind: str | None
    turn: TurnToPlay
    holds_mains_latest: bool

    @property
    def sides(self) -> tuple[Side, ...]:
        """Every side played now, main's first when it plays."""
        return (
            (self.main, self.branch) if self.main is not None and not isinstance(self.main, Reused) else (self.branch,)
        )


class NoMainsResult(Enum):
    """Why a branch's run had no main's newest result to compare with, and so played main."""

    # No earlier full run on the Mac played main's code.
    NONE_KEPT = auto()
    # Main's newest result was played on another Test clip set.
    ON_ANOTHER_SET = auto()
    # A results file newer than any kept main's result is in an older layout, which is never read.
    IN_AN_OLDER_LAYOUT = auto()
    # A results file newer than any kept main's result was made by code with other Measures, which is never read.
    MADE_WITH_OTHER_MEASURES = auto()


class MainsCode(Protocol):
    """Where main's code is found: main's latest commit, played as a side, whether this run's own checkout holds it,
    and the commits main has gained since an older one. The Surroundings port offers it."""

    def mains_latest(self) -> AbstractContextManager[Side]:
        """Main's side, named "main", played by the code of main's latest commit on GitHub, kept out of every branch
        and given up once played."""
        ...

    def holds_mains_latest(self) -> bool:
        """Whether this run's checkout holds main's latest commit on GitHub and nothing besides: on that commit, with
        nothing edited or added in the code a side plays; no when main's latest commit can't be fetched."""
        ...

    def mains_commits_since(self, commit: str) -> Sequence[str] | None:
        """The title of each commit main's latest commit on GitHub has gained since the commit named `commit`, newest
        first, none when it is that commit; None when main's history doesn't hold it."""
        ...


def scores(playing: Playing, clip_names: Mapping[str, Collection[str]]) -> Scores | Stale | Stopped:
    """Each of `playing`'s sides played now, main's first when it plays, playing the Test clips `clip_names` names for
    it, by its name, as `playing` plays them and `Side` promises; or, with nothing played, Stale, naming every clip on
    any side played now with no Recorded hearing kept. Stopped, saying which side, when one can't open the set. Main's
    side, when Reused, is never among them: nothing is played or looked up for it.

    Every side plays at once (#105). A branch's clip is played from a hearing made on the Card main played it from
    where it has one, main's newest result's too, so both sides' moves hold one Card's noise (spec #58, story 64): one
    that first played from another Card's is played again, once main's has played, just as when the branch played
    after main.

    Main's side played now is KeptAsMains, for later branch runs to compare with, unless a kind of Card is named or a
    clip it plays is Unheard, or it is this run's own side and its checkout doesn't hold main's latest commit, when it
    is NotMainsLatest; every other side played is NotKept, a branch's scores never counting as main's.

    Sides are played only in `turn`, taken as `taking` takes it once nothing is Stale, so a run waits for every
    earlier run in its lane on this machine, and held for every side until the answer is given (#117)."""
    main, branch, test_clip_set, card_kind = playing.main, playing.branch, playing.test_clip_set, playing.card_kind
    reused = main if isinstance(main, Reused) else None
    to_play = playing.sides
    stale = _at_once(to_play, lambda side: side.stale(test_clip_set, clip_names[side.name], card_kind))
    if isinstance(stale, Stopped):
        return stale
    if any(stale.values()):
        return Stale(stale)
    # Taken once every hearing is found kept, so never while GPUs remake.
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
        if main is not None:
            mains = reused.played if reused is not None else played[MAIN]
            played[branch.name] = _on_mains_cards(playing, played[branch.name], mains, clip_names[branch.name])
        return Scores(played, {side.name: _kept_as(playing, side, played[side.name]) for side in to_play})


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


def _kept_as(playing: Playing, side: Side, played: Played) -> KeptAsMains | NotKept | NotMainsLatest:
    """How `side`, one of `playing`'s, which `played` as it did, is kept, as `scores` promises."""
    unheard = any(isinstance(outcome, Unheard) for outcome in played.clips.values())
    if side.name != MAIN or playing.card_kind is not None or unheard:
        return NotKept()
    return NotMainsLatest() if side is playing.branch and not playing.holds_mains_latest else KeptAsMains()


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
