"""Every message between the Session app and a Phone, each defined once (ADR 111): a Phone's state and the Saved lines
on its text connection, and the tap and the timing checks on its audio connection."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class HostsPhone:
    """Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
    other Phone that arrives with it in as a Guest's Phone while the session runs, and the path under the Session
    address where this Phone alone opens its audio connection."""

    invite: str
    audio_path: str
    kind: Literal["hosts_phone"] = "hosts_phone"


@dataclass(frozen=True)
class GuestsPhone:
    """Tells a Phone that its session is ready and it is a Guest's Phone, with the path under the Session address
    where this Phone alone opens its audio connection."""

    audio_path: str
    kind: Literal["guests_phone"] = "guests_phone"


# A Phone's state, one kind for each state a Phone can be in, told once, as it is let in (ADR 111).
type PhoneState = HostsPhone | GuestsPhone


@dataclass(frozen=True)
class LineSaved:
    """Sends a Phone one Saved line to show: its `id`, which no other line of the session has; the Temporary voice
    credited with it, numbered from 1; its `words`, each followed by one space but the last; and when it was said,
    `said_at`, its first word's start on the session's clock, in seconds from the session's start. A line sent again
    with the same id replaces the one shown."""

    id: int
    voice: int
    words: str
    said_at: float
    kind: Literal["line_saved"] = "line_saved"


# Every message the Session app sends a Phone on its text connection: its state, once, as it is let in, and then each
# Saved line as it is saved (ADR 111).
type ToPhone = PhoneState | LineSaved


@dataclass(frozen=True)
class TimingCheck:
    """Asks a Phone, on its audio connection, the time on its own clock, to be answered at once with
    TimingCheckAnswered carrying the same `number`."""

    number: int
    kind: Literal["timing_check"] = "timing_check"


# Every message the Session app sends a Phone on its audio connection.
type ToRecorder = TimingCheck


@dataclass(frozen=True)
class TappedToRecord:
    """Tells the session, as the first message on a Phone's audio connection, that the person tapped to record, and
    the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 120). The Phone's Recording starts
    here: its first sample is the first it heard after the tap, which it heard when its own clock read `at`.

    A Phone's own clock reads in seconds from any starting point it likes, the same one for every message it sends.
    """

    rate: int
    at: float
    kind: Literal["tapped_to_record"] = "tapped_to_record"


@dataclass(frozen=True)
class TimingCheckAnswered:
    """Answers the TimingCheck numbered `number`, sent as soon as it arrived, with the time on the Phone's own clock
    when it answered, `at`, in seconds from the same starting point as its TappedToRecord's."""

    number: int
    at: float
    kind: Literal["timing_check_answered"] = "timing_check_answered"


# Every message a Phone sends as text on its audio connection.
type FromPhone = TappedToRecord | TimingCheckAnswered
