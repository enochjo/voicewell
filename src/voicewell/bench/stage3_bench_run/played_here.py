"""Playing here (spec #433): a Bench run on the Mac, never renting a GPU."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass

from voicewell.bench._shared.replay import (
    BENCH,
    AsHeard,
    HearingsShelf,
    Here,
    PlayedBack,
    Translated,
    TranslatingWithReferences,
    Unheard,
    replay,
    the_runs_group,
)
from voicewell.bench._shared.mac import TurnToPlay, taking
from voicewell.bench._shared.test_clip_set.storage import TestClip
from voicewell.bench.stage3_bench_run.measures import ClipResult
from voicewell.bench.stage3_bench_run.scoring import score, scored_for_the_reader
from voicewell.bench._shared.stopped import Stopped
from voicewell.hearing import heard_with
from voicewell.hearing.candidates import TODAY, Candidate


@dataclass(frozen=True)
class Played:
    """`played_with` is everything besides the audio that changes what the models hear (ADR 141)."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult]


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
    voices = the_runs_group()
    with taking(turn):
        for clip in test_clips:
            match replay(clip, here.builds, candidate, hearings, reading, voices):
                case Unheard(why):
                    raise Stopped(f"No results were kept: {why}. {_remake_them(candidate)}")
                case PlayedBack() as played_back:
                    played[clip.name] = _scored(clip, played_back)
    return Played(played_with, played)


def _remake_them(candidate: Candidate) -> str:
    named = "" if candidate == TODAY else f" --candidate {candidate.name}"
    return f"Run {BENCH} remake-hearings{named} to remake them on a rented GPU, then run the Bench again."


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
