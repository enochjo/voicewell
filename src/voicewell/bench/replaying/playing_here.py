"""Playing here (spec #433): the Test clips a Bench command asks for, played by the code of this process, one clip at a
time, each from its Recorded hearing and scored by tcpWER; and remaking, on a rented GPU, those with no Recorded hearing
that replays, a command of its own that a Bench run never takes."""

import traceback
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HearingsShelf
from voicewell.bench.replaying.measures import ClipResult, PlayedClip, Unscored
from voicewell.bench.replaying.remaking import Order, Remade, Remaking
from voicewell.bench.replaying.replay import PlayedBack, Unheard, replay
from voicewell.bench.replaying.scoring import score
from voicewell.bench.replaying.test_clip_set import TestClip, TestClipSet
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.run_record import Stopped
from voicewell.hearing import heard_with

# The command that remakes missing Recorded hearings, as a Bench run that lacks one names it.
REMAKE_HEARINGS = "scripts/bench remake-hearings"


@dataclass(frozen=True)
class Here:
    """The code that plays: this process's, whose Listener's models are at `builds`, finding Recorded hearings on
    `shelf`."""

    builds: tuple[str, ...]
    shelf: HomeShelf


@dataclass(frozen=True)
class Played:
    """The Test clips played here: what they were `played_with`, everything besides the audio that changes what the
    models hear (ADR 141); and how each played, by its name."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult | Unscored]


@dataclass(frozen=True)
class NotPlayed:
    """Some Test clips have no Recorded hearing that replays, so the run keeps no results: `why`, naming them and the
    command that remakes them, in plain English."""

    why: str


@dataclass(frozen=True)
class HearingsRemade:
    """What remaking ended in: the `remade` rental, None when nothing was missing; the folder `logs` its GPU's logs
    are kept in; and what it `said`, in plain English, for the owner: what it remade of how many missing, what it
    rented, for how long and what it cost, which clips it didn't reach, its warnings, and where its logs are."""

    remade: Remade | None
    logs: Path
    said: str


def played_here(test_clips: Sequence[TestClip], here: Here, *, turn: TurnToPlay) -> Played | NotPlayed:
    """Every one of `test_clips` played by `here`, in this process, one clip at a time, in `turn`,
    taken as `taking` takes it and held only while playing: each from a Recorded hearing on `here`'s shelf made as its
    Listener would hear it, as `replay` picks it, and scored by tcpWER against its Answer key (ADR 142); Unscored, saying why, when its Transcript can't be scored, its traceback
    printed, the run going on. It never rents.

    NotPlayed, naming each clip and REMAKE_HEARINGS, when any clip has no Recorded hearing heard as `here` hears, found
    before anything is played or a turn taken; or when, played, every hearing of any clip refuses to replay."""
    played_with = asdict(heard_with(here.builds))
    hearings = HearingsShelf(here.shelf)
    if none_kept := [clip.name for clip in test_clips if not hearings.kept_of(hearings.way_needed(clip, here.builds))]:
        return NotPlayed(
            f"No Test clip was played: {_and(none_kept)} {'has' if len(none_kept) == 1 else 'have'} no Recorded "
            f"hearing heard as this code hears. {_remake_them()}"
        )
    played: dict[str, ClipResult | Unscored] = {}
    refused: list[str] = []
    with taking(turn):
        for clip in test_clips:
            match replay(clip, here.builds, hearings):
                case Unheard(why):
                    refused.append(why)
                case PlayedBack() as played_back:
                    played[clip.name] = _scored(clip, played_back)
    if refused:
        return NotPlayed(f"No results were kept: {'; '.join(refused)}. {_remake_them()}")
    return Played(played_with, played)


def remade_here(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    here: Here,
    *,
    turn: TurnToPlay,
    remaking: Remaking,
    code: Mapping[str, bytes],
    logs: Path,
) -> HearingsRemade | Stopped:
    """Remakes the Recorded hearings missing of `test_clips`, of `test_clip_set`: each clip is replayed by `here`, one
    at a time, in `turn`, as `played_here` replays it, and only those with no Recorded hearing that replays are remade,
    on one GPU through `remaking`, heard by `code`, each file at its path in the checkout, what the GPU left kept in
    the folder `logs`. Each hearing is kept on the Home shelf as soon as it is heard, so a remake that stops keeps what
    it made, and the next carries on with what is still missing. Those remade are replayed again, to check they replay.
    Nothing is rented when nothing is missing.

    Stopped, saying why, when the remake stops, or when a hearing it brought home still won't replay, saying where the
    GPU's logs are."""
    with taking(turn):
        missing = _unheard(test_clips, here)
    if not missing:
        return HearingsRemade(
            None,
            logs,
            "Every Test clip a full Bench run plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n",
        )
    order = Order(code, [clip for clip in test_clips if clip.name in missing])
    remade = remaking.remake(test_clip_set, order, logs)
    if isinstance(remade, Stopped):
        return Stopped(f"{_whys(missing)}. Remaking them stopped: {remade.reason}")
    with taking(turn):
        still = _unheard(order.test_clips, here)
    if wont_replay := {name: refused for name, refused in still.items() if name in remade.brought_home}:
        return Stopped(remade.yet_wont_replay(_whys(wont_replay)))
    # A remake that returns ran its GPU's work to its end or to its hour, so only one whose hour ran out leaves any.
    assert remade.ran_out or not still, still
    lines = [
        remade.remade_the_recorded_hearings_of(f"{len(missing) - len(still)} of {len(missing)} Test clips missing"),
        *(f"- {remade.didnt_reach(name)}." for name in still),
        *(f"- {warning}" for warning in remade.receipt.warnings()),
        remade.receipt.where_logs_are(),
    ]
    return HearingsRemade(remade, logs, "\n".join(lines) + "\n")


def _unheard(test_clips: Sequence[TestClip], here: Here) -> dict[str, Unheard]:
    """Each of `test_clips` with no Recorded hearing that replays as `here` hears, by its name, and why."""
    hearings = HearingsShelf(here.shelf)
    return {
        clip.name: unheard for clip in test_clips if isinstance(unheard := replay(clip, here.builds, hearings), Unheard)
    }


def _remake_them() -> str:
    """What to do about Test clips with no Recorded hearing that replays."""
    return f"Run {REMAKE_HEARINGS} to remake them on a rented GPU, then run the Bench again."


def _and(names: Sequence[str]) -> str:
    """`names` as a person lists them, as "a, b and c"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _scored(clip: TestClip, played_back: PlayedBack) -> ClipResult | Unscored:
    """`clip`, `played_back` from its Recorded hearing, scored; Unscored as `played_here` promises."""
    try:
        scored = score(played_back.played, clip.answer_key, clip.best_hearing())
    # Rather than lose the run's other scores (ADR 142).
    except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
        traceback.print_exc()
        return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
    return ClipResult.of(PlayedClip.of(clip.name, scored, played_back))


def _whys(unheard: Mapping[str, Unheard]) -> str:
    """Why each `unheard` Test clip has no Recorded hearing that replays."""
    return "; ".join(clip.why for clip in unheard.values())
