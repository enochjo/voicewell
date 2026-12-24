"""The Viewer file: what a run keeps of each Clip it played, beside its results, exactly as the Viewer's page reads it."""

from dataclasses import dataclass

from voicewell.benchmark.parts.metric import ScoredMetric
from voicewell.benchmark.parts.part import ReadClause
from voicewell.benchmark.scoring import ClipScore
from voicewell.benchmark.test_set import Clip, Turn
from voicewell.benchmark.viewer.told import Moment, moments
from voicewell.played_table import Played, Received


@dataclass(frozen=True)
class ViewerPhone:
    """A Phone of a Clip: where the session's moments fall in its Recording, which starts at its tap, on its own clock;
    its name; its Recording's file on the Mac; and every message it was told, with when, in seconds on the session's
    clock."""

    recording_at_session_start: float
    recording_seconds_per_session_second: float
    name: str
    recording_file: str
    received: tuple[Received, ...]

    def recording_at(self, session: float) -> float:
        """The second of its Recording at the session's moment `session`, in seconds; negative before its tap."""
        return self.recording_at_session_start + self.recording_seconds_per_session_second * session


@dataclass(frozen=True)
class ViewerClip:
    """A Clip as one Condition played it: its Condition, name and Phones, the first first; its Reference, on the first Phone's
    Recording; its words as scored, and every Metric of it; what happened inside the session; and, of the reader's Phone,
    reading in the Target language, every message it was told, and each Clause it showed, first shown first."""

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
    """Each Clip a run played, in order."""

    clips: tuple[ViewerClip, ...]


def viewed(
    clip: Clip,
    condition: str,
    name: str,
    played: Played,
    score: ClipScore,
    time_limit: float,
) -> ViewerClip:
    """`clip`, `played` in `condition` and scored `score`, as the Viewer shows it under `name`, its translations given up after
    `time_limit` seconds. Its Metrics and Clauses aren't there yet, as some are known only once every Clip has played."""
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
    # A Phone that is none of the Clip's is the reader's.
    reader = [told for phone, told in played.received.items() if phone not in {each.name for each in clip.phones}]
    return ViewerClip(
        condition,
        name,
        phones,
        clip.reference,
        score,
        (),
        moments(played.happened, time_limit),
        reader[0] if reader else (),
        (),
    )
