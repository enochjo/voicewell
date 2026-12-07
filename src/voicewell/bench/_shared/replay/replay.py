"""Replay from Recorded hearings on the Hearings shelf (spec #58), on the Mac, free."""

import asyncio
from dataclasses import dataclass

from voicewell.home_shelf import HomeShelf
from voicewell.bench._shared.replay.hearings_shelf import HearingsShelf
from voicewell.bench._shared.test_clip_set.storage import TestClip
from voicewell.bench._shared.replay.translating import (
    AsHeard,
    ClipReading,
    Translated,
    TranslatingWithReferences,
    Unanswered,
)
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Refused, Replay, Replayed
from voicewell.hearing.candidates import TODAY, Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.played_table import PlayedTable

# The command that plays the Bench, as stage 2's and stage 3's messages name it.
BENCH = "scripts/bench"
# ADR 100's limit on cost.
ROOM_PHONES = 10
DOLLARS_AN_HOUR_ALLOWED = 1


@dataclass(frozen=True)
class Here:
    builds: tuple[str, ...]
    shelf: HomeShelf
    candidate: Candidate = TODAY


@dataclass(frozen=True)
class PlayedBack:
    played: PlayedTable
    replayed: Replayed
    card: str
    dollars_an_hour_for_a_room: float
    translation: AsHeard | Translated | Unanswered


@dataclass(frozen=True)
class Unheard:
    """`why` is plain English naming the clip and any Phone."""

    why: str


def replay(
    clip: TestClip,
    builds: tuple[str, ...],
    candidate: Candidate,
    hearings: HearingsShelf,
    reading: AsHeard | TranslatingWithReferences,
    voices: GroupVoices,
) -> PlayedBack | Unheard:
    """Plays the first kept hearing that replays, in the order they were kept, so a run plays the same Card's hearing
    as the runs before it (spec #58); a hearing is fetched only once every one before it has refused (#105)."""
    refusals = []
    remembered = voices.remembered()
    for kept in hearings.kept_of(hearings.way_needed(clip, builds, candidate)):
        heard_on = kept.heard_on()
        replaying = Replay(kept.read())
        clip_reading = ClipReading(reading)
        with hearing_times(candidate.times_heard):
            played = asyncio.run(clip.play(replaying, clip_reading, voices))
        match replaying.outcome():
            case Replayed() as replayed:
                # Transcribing follows the people talking, not the Phones (ADR 120).
                dollars = float(heard_on.dollars_per_hour) * (replayed.listening * ROOM_PHONES + replayed.transcribing)
                return PlayedBack(played, replayed, heard_on.name, dollars, clip_reading.translation(clip.name, played))
            case Refused(phone, why):
                # A play that refused to replay names nobody for the Group's later sessions.
                voices.keep(remembered)
                refusals.append(f"{clip.name} {phone} {why}")
    if not refusals:
        return Unheard(
            f"{clip.name} has no Recorded hearing of its audio heard with today's builds, window seconds, times heard, "
            "converter and listening"
        )
    return Unheard("; ".join(refusals))


def the_runs_group() -> GroupVoices:
    """A fresh Group voices for one run, kept in memory, so no other run reads it and runs repeat exactly (spec #470)."""
    return GroupVoices.kept_in_memory()
