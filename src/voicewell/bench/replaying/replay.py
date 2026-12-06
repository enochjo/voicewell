"""Replay from Recorded hearings on the Hearings shelf (spec #58), on the Mac, free."""

import asyncio
from dataclasses import dataclass, fields

from voicewell.bench.replaying.hearings_shelf import HeardOn, HearingsShelf
from voicewell.bench.replaying.test_clip_set import TestClip
from voicewell.bench.replaying.translating import (
    AsHeard,
    ClipReading,
    ClosenessUnscored,
    Translated,
    TranslatingWithReferences,
    TranslationUnscored,
)
from voicewell.group_voices import GroupVoices
from voicewell.hearing import HeardWith, Refused, Replay, Replayed
from voicewell.hearing.candidates import Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.played_table import PlayedTable

# ADR 100's limit on cost.
ROOM_PHONES = 10
DOLLARS_AN_HOUR_ALLOWED = 1


@dataclass(frozen=True)
class PlayedBack:
    played: PlayedTable
    replayed: Replayed
    card: str
    dollars_an_hour_for_a_room: float
    translation: AsHeard | Translated | ClosenessUnscored | TranslationUnscored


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
                dollars = _dollars_an_hour_for_a_room(heard_on, replayed)
                return PlayedBack(
                    played, replayed, heard_on.card.name, dollars, clip_reading.translation(clip.name, played)
                )
            case Refused(phone, why):
                # A play that refused to replay names nobody for the Group's later sessions.
                voices.keep(remembered)
                refusals.append(f"{clip.name} {phone} {why}")
    if not refusals:
        return _none_kept(clip)
    return Unheard("; ".join(refusals))


def _dollars_an_hour_for_a_room(heard_on: HeardOn, replayed: Replayed) -> float:
    # Transcribing follows the people talking, not the Phones (ADR 120).
    return float(heard_on.card.dollars_per_hour) * (replayed.listening * ROOM_PHONES + replayed.transcribing)


def _none_kept(clip: TestClip) -> Unheard:
    *others, last = [field.name.replace("_", " ") for field in fields(HeardWith)]
    return Unheard(
        f"{clip.name} has no Recorded hearing of its audio heard with today's {', '.join(others)} and {last}"
    )
