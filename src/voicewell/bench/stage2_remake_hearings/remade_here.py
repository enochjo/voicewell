"""Remade here (spec #433): finding which Recorded hearings don't replay, and remaking them on one rented GPU."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.bench.replay import (
    AS_HEARD,
    ROOM_PHONES,
    HearingsShelf,
    Here,
    PlayedBack,
    TestClip,
    TestClipSet,
    TurnToPlay,
    Unheard,
    replay,
    taking,
    the_runs_group,
)
from voicewell.bench.stage2_remake_hearings.remaking import Order, Remaking
from voicewell.bench.run_record import Stopped
from voicewell.hearing.candidates import TODAY, Candidate

_BENCH = "scripts/bench"


@dataclass(frozen=True)
class HearingsRemade:
    said: str


def remade_here(
    test_clip_set: TestClipSet,
    test_clips: Sequence[TestClip],
    heres: Sequence[Here],
    *,
    turn: TurnToPlay,
    remaking: Remaking,
    code: Mapping[str, bytes],
) -> HearingsRemade:
    """Remakes, on one rented GPU, only the hearings that don't replay, and returns once it is rented, never waiting
    on it; the GPU keeps each hearing as soon as it is heard, so the next remake carries on (spec #531). With nothing
    missing it rents nothing and says whether each candidate's Card keeps up (#528)."""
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
    try:
        gpu, card = remaking.remake(test_clip_set, order)
    except Stopped as stopped:
        whys = "; ".join(unheard.why for unheard in missing.values())
        raise Stopped(f"{whys}. Remaking them stopped: {stopped}") from None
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
    hearings, voices = HearingsShelf(here.shelf), the_runs_group()
    return {clip.name: replay(clip, here.builds, here.candidate, hearings, AS_HEARD, voices) for clip in test_clips}


def _keeps_up(candidate: Candidate, by_clip: Mapping[str, PlayedBack | Unheard]) -> str:
    # Worked out as the cost is (ADR 120).
    played_back = [played for played in by_clip.values() if isinstance(played, PlayedBack)]
    busiest = max(played_back, key=lambda played: played.dollars_an_hour_for_a_room)
    busy = busiest.replayed.listening * ROOM_PHONES + busiest.replayed.transcribing
    keeps_up = "keeps up" if busy < 1 else "doesn't keep up"
    return (
        f"- {candidate.name}: heard on the {busiest.card}, a room of {ROOM_PHONES} Phones keeps its GPU busy "
        f"{busy:.2f} s for each second of audio, so that Card {keeps_up}.\n"
    )
