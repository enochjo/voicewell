"""Playing here (spec #433): the Test clips a Bench command asks for, played by the code of this process, one clip at a
time, each from its Recorded hearing and scored by tcpWER; and remaking, on a rented GPU, those with no Recorded hearing
that replays, a command of its own that a Bench run never takes."""

import traceback
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

from voicewell.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HearingsShelf
from voicewell.bench.replaying.measures import ClipResult, PlayedClip, Unscored
from voicewell.bench.replaying.remaking import Order, Remaking
from voicewell.bench.replaying.replay import ROOM_PHONES, PlayedBack, Unheard, replay
from voicewell.bench.replaying.scoring import score, scored_for_the_reader
from voicewell.bench.replaying.test_clip_set import TestClip, TestClipSet
from voicewell.bench.replaying.translating import (
    AS_HEARD,
    AsHeard,
    ClosenessUnscored,
    Translated,
    TranslatingWithReferences,
)
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.run_record import Stopped
from voicewell.group_voices import GroupVoices
from voicewell.hearing import heard_with
from voicewell.hearing.candidates import TODAY, Candidate
from voicewell.hearing.timeline import hearing_times

# The command that remakes missing Recorded hearings, as a Bench run that lacks one names it.
REMAKE_HEARINGS = "scripts/bench remake-hearings"
# The command that plays the Bench, which plays once a remake's hearings are all kept.
_BENCH = "scripts/bench"


@dataclass(frozen=True)
class Here:
    """The code that plays: this process's, whose Listener's models are at `builds`, finding Recorded hearings on
    `shelf`, hearing as `candidate`, today's build unless a candidate is named (spec #531)."""

    builds: tuple[str, ...]
    shelf: HomeShelf
    candidate: Candidate = TODAY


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
    """What a remake of missing Recorded hearings ended in, what it `said`, in plain English, for the owner: how many
    were missing, and what it rented to remake them, or that nothing was rented."""

    said: str


def played_here(
    test_clips: Sequence[TestClip], here: Here, *, turn: TurnToPlay, reading: AsHeard | TranslatingWithReferences
) -> Played | NotPlayed:
    """Every one of `test_clips` played by `here`, in this process, one clip at a time, in `turn`,
    taken as `taking` takes it and held only while playing: each from a Recorded hearing on `here`'s shelf made as its
    Listener would hear it, as `replay` picks it, its Stand-in Phones reading as `reading` says, and scored by tcpWER
    against its Answer key (ADR 142); Unscored, saying why, when its Transcript can't be scored, its traceback printed,
    the run going on. It never rents.

    NotPlayed, naming each clip and REMAKE_HEARINGS, when any clip has no Recorded hearing heard as `here` hears, found
    before anything is played or a turn taken; or when, played, every hearing of any clip refuses to replay."""
    candidate = here.candidate
    played_with = asdict(heard_with(here.builds, candidate.times_heard, candidate.separating))
    hearings = HearingsShelf(here.shelf)
    if none_kept := [
        clip.name for clip in test_clips if not hearings.kept_of(hearings.way_needed(clip, here.builds, candidate))
    ]:
        return NotPlayed(
            f"No Test clip was played: {_and(none_kept)} {'has' if len(none_kept) == 1 else 'have'} no Recorded "
            f"hearing heard as this code hears. {_remake_them(candidate)}"
        )
    played: dict[str, ClipResult | Unscored] = {}
    refused: list[str] = []
    voices = _the_runs_group()
    with taking(turn), hearing_times(candidate.times_heard):
        for clip in test_clips:
            match replay(clip, here.builds, candidate, hearings, reading, voices):
                case Unheard(why):
                    refused.append(why)
                case PlayedBack() as played_back:
                    played[clip.name] = _scored(clip, played_back)
    if refused:
        return NotPlayed(f"No results were kept: {'; '.join(refused)}. {_remake_them(candidate)}")
    return Played(played_with, played)


def remade_here(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    heres: Sequence[Here],
    *,
    turn: TurnToPlay,
    remaking: Remaking,
    code: Mapping[str, bytes],
) -> HearingsRemade | Stopped:
    """Starts remaking the Recorded hearings missing of `test_clips`, of `test_clip_set`, as each of `heres` hears, in
    its order, one candidate build after another (spec #531): each clip is replayed by each of `heres`, one at a time,
    in `turn`, as `played_here` replays it, and only those with no Recorded hearing that replays are remade, all on one
    GPU through `remaking`, heard by `code`, each file at its path in the checkout. It returns once
    the GPU is rented, never waiting on it: the GPU keeps each hearing on the Home shelf as soon as it is heard, so the
    next remake carries on with what is still missing, and keeps its log in `remaking`'s remake folder. Nothing is
    rented when nothing is missing; then it says, for each candidate, how busy its hearings keep the Card they were
    heard on, the cheapest that held it, and whether that Card keeps up, from the GPU time the hearings kept (#528).

    Stopped, saying why, when nothing could be rented."""
    with taking(turn):
        heard = [(here, _heard(test_clips, here)) for here in heres]
    unheard = [
        (here.candidate, {name: why for name, why in by_clip.items() if isinstance(why, Unheard)})
        for here, by_clip in heard
    ]
    missing = {f"{candidate.name} {name}": why for candidate, whys in unheard for name, why in whys.items()}
    if not missing:
        return HearingsRemade(
            "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n" + "".join(_keeps_up(here.candidate, by_clip) for here, by_clip in heard)
        )
    order = Order(
        code, [(candidate, [clip for clip in test_clips if clip.name in whys]) for candidate, whys in unheard if whys]
    )
    rented = remaking.remake(test_clip_set, order)
    if isinstance(rented, Stopped):
        return Stopped(f"{_whys(missing)}. Remaking them stopped: {rented.reason}")
    gpu, card = rented
    # Each candidate's count, so a remake after one whose hour ran out says whose hearings it skipped (spec #531).
    counts = ", ".join(f"{candidate.name}: {len(clips)}" for candidate, clips in order.heard_as)
    each = (
        ""
        if [candidate for candidate, _ in order.heard_as] == [TODAY]
        else f", counting each candidate build's apart ({counts})"
    )
    return HearingsRemade(
        f"{len(missing)} of the Test clips a Quick look plays have no Recorded hearing heard as this code hears{each}. "
        f"Rented one {card.name}, the GPU named {gpu} on RunPod, at ${card.dollars_per_hour:.2f} an hour, to remake "
        f"them; it deletes itself when done, or an hour after it boots, whatever happens. Its log is kept on the Home "
        f"shelf in {remaking.remake_folder}. Run {_BENCH} once it is done: it plays once every hearing is there.\n"
    )


def _heard(test_clips: Sequence[TestClip], here: Here) -> dict[str, PlayedBack | Unheard]:
    """Each of `test_clips` replayed as `here` hears, by its name, or why it has no Recorded hearing that replays."""
    hearings, voices = HearingsShelf(here.shelf), _the_runs_group()
    with hearing_times(here.candidate.times_heard):
        return {clip.name: replay(clip, here.builds, here.candidate, hearings, AS_HEARD, voices) for clip in test_clips}


def _keeps_up(candidate: Candidate, by_clip: Mapping[str, PlayedBack | Unheard]) -> str:
    """A line saying how busy a room of ROOM_PHONES Phones keeps the GPU `candidate`'s hearings, `by_clip`, were heard
    on, at its busiest clip: in seconds of the GPU's work for each second of audio, from the GPU time each hearing
    kept, as the cost is worked out (ADR 120); the Card keeps up while that is under one."""
    played_back = [played for played in by_clip.values() if isinstance(played, PlayedBack)]
    busiest = max(played_back, key=lambda played: played.dollars_an_hour_for_a_room)
    busy = busiest.replayed.listening * ROOM_PHONES + busiest.replayed.transcribing
    keeps_up = "keeps up" if busy < 1 else "doesn't keep up"
    return (
        f"- {candidate.name}: heard on {a_card(busiest.card)}, a room of {ROOM_PHONES} Phones keeps its GPU busy "
        f"{busy:.2f} s for each second of audio, so that Card {keeps_up}.\n"
    )


def a_card(card: str) -> str:
    """The kind of Card named `card` with its article, as "an NVIDIA L4"."""
    # RunPod's names begin with the maker's, said letter by letter or, as NVIDIA, from a vowel sound.
    return f"{'an' if card[0] in 'AEFHILMNORSX' else 'a'} {card}"


def _the_runs_group() -> GroupVoices:
    """The one Group whose sessions a run's Test clips are, in the order played (spec #470): it starts remembering
    nobody, and its file lives with the run alone, in memory, so no other run reads it and runs repeat exactly."""
    return GroupVoices.kept_in_memory()


def _remake_them(candidate: Candidate) -> str:
    """What to do about Test clips with no Recorded hearing that replays as `candidate` hears."""
    named = "" if candidate == TODAY else f" --candidate {candidate.name}"
    return f"Run {REMAKE_HEARINGS}{named} to remake them on a rented GPU, then run the Bench again."


def _and(names: Sequence[str]) -> str:
    """`names` as a person lists them, as "a, b and c"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _scored(clip: TestClip, played_back: PlayedBack) -> ClipResult | Unscored:
    """`clip`, `played_back` from its Recorded hearing, scored; Unscored as `played_here` promises."""
    try:
        scored = score(played_back.played, clip)
        # Only a clip whose every live translation answered is scored for its reader (spec #470).
        answered = isinstance(played_back.translation, Translated | ClosenessUnscored)
        reader = scored_for_the_reader(played_back.played) if answered else None
    # Rather than lose the run's other scores (ADR 142).
    except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
        traceback.print_exc()
        return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
    return ClipResult.of(PlayedClip.of(clip.name, scored, reader, played_back))


def _whys(unheard: Mapping[str, Unheard]) -> str:
    """Why each `unheard` Test clip has no Recorded hearing that replays."""
    return "; ".join(clip.why for clip in unheard.values())
