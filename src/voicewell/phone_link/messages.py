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
    """Sends a Phone one Saved line to show: its `id`, which no other Saved line of the session has; the Temporary
    voice credited with it, numbered from 1; its `words`, each followed by one space but the last; when it was said,
    `said_at`, its first word's start on the session's clock, in seconds from the session's start; and the id of the
    Live line it replaces, `live_line`, whose final words are its words. A line sent again with the same id replaces
    the one shown."""

    id: int
    voice: int
    words: str
    said_at: float
    live_line: int
    kind: Literal["line_saved"] = "line_saved"


@dataclass(frozen=True)
class LiveLine:
    """Sends a Phone one Live line to show, as it is now: its `id`, which no other Live line of the session has; its
    words heard so far, those that are `final` and then those that may still change, `provisional`, each followed by
    one space but the last; and when it was said, `said_at`, on the session's clock in seconds from the session's
    start. It shows no voice (ADR 121). With no words yet, it shows listening dots. A Live line sent again with the
    same id replaces the one shown, until its Saved line replaces it or it ends."""

    id: int
    final: str
    provisional: str
    said_at: float
    kind: Literal["live_line"] = "live_line"


@dataclass(frozen=True)
class LiveLineEnded:
    """Tells a Phone that the Live line `id` ended with no words final, so no Saved line replaces it: it shows it no
    more."""

    id: int
    kind: Literal["live_line_ended"] = "live_line_ended"


@dataclass(frozen=True)
class VoiceChanged:
    """Tells a Phone that every Saved line it shows credited to the Temporary voice numbered `was` is credited to the
    one numbered `voice` from now on, as the two were joined; its words and when it was said are unchanged
    (ADR 121)."""

    was: int
    voice: int
    kind: Literal["voice_changed"] = "voice_changed"


# Every message the Session app sends a Phone on its text connection: its state, once, as it is let in, and then each
# Saved line as it is saved, each Live line as it changes and ends, and each change of its Saved lines' voice
# (ADR 111).
type ToPhone = PhoneState | LineSaved | LiveLine | LiveLineEnded | VoiceChanged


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
