from dataclasses import dataclass

from voicewell.benchmark.parts.metric import ScoredMetric
from voicewell.benchmark.parts.part import ReadClause
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.test_set import Clip, ClipPhone, Turn
from voicewell.benchmark.viewer.told import Moment, moments
from voicewell.played_table import Played, Received


@dataclass(frozen=True)
class ClipPlay:
    condition: str
    name: str
    clip: Clip


@dataclass(frozen=True)
class ViewerPhone:
    recording_at_session_start: float
    recording_seconds_per_session_second: float
    name: str
    recording_file: str
    received: tuple[Received, ...]


@dataclass(frozen=True)
class ViewerClip:
    condition: str
    name: str
    phones: tuple[ViewerPhone, ...]
    reference: tuple[Turn, ...]
    score: ClipScore
    metrics: tuple[ScoredMetric, ...]
    moments: tuple[Moment, ...]
    reader: tuple[Received, ...]
    clauses: tuple[ReadClause, ...]


@dataclass(frozen=True)
class ViewerFile:
    clips: tuple[ViewerClip, ...]


def viewed(play: ClipPlay, played: Played, score: ClipScore) -> ViewerClip:
    clip = play.clip
    phones = tuple(_viewed_phone(phone, clip, played.received[phone.name]) for phone in clip.phones)
    reader = [told for phone, told in played.received.items() if phone not in {each.name for each in clip.phones}]
    return ViewerClip(
        play.condition,
        play.name,
        phones,
        clip.reference,
        score,
        (),
        moments(played.happened),
        reader[0] if reader else (),
        (),
    )


def _viewed_phone(phone: ClipPhone, clip: Clip, received: tuple[Received, ...]) -> ViewerPhone:
    clock_at_session_start = phone.simulated.own_clock(0.0)
    recording_at_session_start = clock_at_session_start - phone.taps_at_own_clock
    recording_seconds_per_session_second = phone.simulated.own_clock(1.0) - clock_at_session_start
    recording = str(clip.recording_of(phone))
    return ViewerPhone(
        recording_at_session_start, recording_seconds_per_session_second, phone.name, recording, received
    )
