from dataclasses import dataclass

from voicewell.benchmark.parts.metric import ScoredMetric
from voicewell.benchmark.parts.part import ReadClause
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.test_set import Clip, Turn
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

    def recording_at(self, session: float) -> float:
        return self.recording_at_session_start + self.recording_seconds_per_session_second * session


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


def viewed(play: ClipPlay, played: Played, score: ClipScore, time_limit: float) -> ViewerClip:
    clip = play.clip
    phones = tuple(
        ViewerPhone(
            phone.simulated.own_clock(0.0) - phone.taps_at_own_clock,
            phone.simulated.own_clock(1.0) - phone.simulated.own_clock(0.0),
            phone.name,
            str(clip.recording_of(phone)),
            played.received[phone.name],
        )
        for phone in clip.phones
    )
    reader = [told for phone, told in played.received.items() if phone not in {each.name for each in clip.phones}]
    return ViewerClip(
        play.condition,
        play.name,
        phones,
        clip.reference,
        score,
        (),
        moments(played.happened, time_limit),
        reader[0] if reader else (),
        (),
    )
