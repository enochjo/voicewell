"""Playing here and remaking (spec #433)."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

from voicewell.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HearingsShelf
from voicewell.bench.replaying.measures import ClipResult
from voicewell.bench.replaying.remaking import Order, Remaking
from voicewell.bench.replaying.replay import ROOM_PHONES, PlayedBack, Unheard, replay
from voicewell.bench.replaying.scoring import score, scored_for_the_reader
from voicewell.bench.replaying.test_clip_set import TestClip, TestClipSet
from voicewell.bench.replaying.translating import (
    AS_HEARD,
    AsHeard,
    Translated,
    TranslatingWithReferences,
)
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.run_record import Stopped
from voicewell.group_voices import GroupVoices
from voicewell.hearing import heard_with
from voicewell.hearing.candidates import TODAY, Candidate

REMAKE_HEARINGS = "scripts/bench remake-hearings"
_BENCH = "scripts/bench"


@dataclass(frozen=True)
class Here:
    builds: tuple[str, ...]
    shelf: HomeShelf
    candidate: Candidate = TODAY


@dataclass(frozen=True)
class Played:
    """`played_with` is everything besides the audio that changes what the models hear (ADR 141)."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult]


@dataclass(frozen=True)
class HearingsRemade:
    said: str


def played_here(
    test_clips: Sequence[TestClip], here: Here, *, turn: TurnToPlay, reading: AsHeard | TranslatingWithReferences
) -> Played:
    """Never rents a GPU. Stops before anything plays or a turn is taken when a Recorded hearing is missing, and at
    the first clip whose every kept hearing refuses to replay."""
    candidate = here.candidate
    played_with = asdict(heard_with(here.builds, candidate.times_heard))
    hearings = HearingsShelf(here.shelf)
    if none_kept := [
        clip.name for clip in test_clips if not hearings.kept_of(hearings.way_needed(clip, here.builds, candidate))
    ]:
        *others, last = none_kept
        listed = f"{', '.join(others)} and {last}" if others else last
        raise Stopped(
            f"No Test clip was played: {listed} {'have' if others else 'has'} no Recorded hearing heard as this code "
            f"hears. {_remake_them(candidate)}"
        )
    played: dict[str, ClipResult] = {}
    voices = _the_runs_group()
    with taking(turn):
        for clip in test_clips:
            match replay(clip, here.builds, candidate, hearings, reading, voices):
                case Unheard(why):
                    raise Stopped(f"No results were kept: {why}. {_remake_them(candidate)}")
                case PlayedBack() as played_back:
                    played[clip.name] = _scored(clip, played_back)
    return Played(played_with, played)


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
    hearings, voices = HearingsShelf(here.shelf), _the_runs_group()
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


def _the_runs_group() -> GroupVoices:
    # In memory, so no other run reads it and runs repeat exactly (spec #470).
    return GroupVoices.kept_in_memory()


def _remake_them(candidate: Candidate) -> str:
    named = "" if candidate == TODAY else f" --candidate {candidate.name}"
    return f"Run {REMAKE_HEARINGS}{named} to remake them on a rented GPU, then run the Bench again."


def _scored(clip: TestClip, played_back: PlayedBack) -> ClipResult:
    scored = score(played_back.played, clip)
    # Only a clip whose every live translation answered is scored for its reader (spec #470).
    answered = isinstance(played_back.translation, Translated)
    reader = scored_for_the_reader(played_back.played) if answered else None
    replayed = played_back.replayed
    return ClipResult(
        clip.name,
        scored,
        reader,
        played_back.dollars_an_hour_for_a_room,
        replayed.largest_place_gap,
        replayed.near_the_limit,
        played_back.card,
        played_back.translation,
    )
