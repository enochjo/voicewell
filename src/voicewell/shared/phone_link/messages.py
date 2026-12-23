"""Every message between the Session app and a Phone, each defined once: a Phone's state, its lines and its
Bubbles, and its choice of Target language, on its text connection, and the tap and the timing checks on its audio
connection; and the Target languages a Phone may choose from."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from voicewell.shared import languages


@dataclass(frozen=True)
class HostsPhone:
    """Tells a Phone that its session is ready and it is the Host's Phone, with the session's invite, which lets any
    other Phone that arrives with it in as a Guest's Phone while the session runs, the path under the Session address
    where this Phone alone opens its audio connection, and the name of the Group the session is held for."""

    invite: str
    audio_path: str
    group_name: str
    kind: Literal["hosts_phone"] = "hosts_phone"


@dataclass(frozen=True)
class GuestsPhone:
    """Tells a Phone that its session is ready and it is a Guest's Phone, with the path under the Session address
    where this Phone alone opens its audio connection, and the name of the Group the session is held for."""

    audio_path: str
    group_name: str
    kind: Literal["guests_phone"] = "guests_phone"


# A Phone's state, one kind for each state a Phone can be in, told once, as it is let in.
type PhoneState = HostsPhone | GuestsPhone


@dataclass(frozen=True)
class LineSaved:
    """Sends a Phone one Saved line to show: its `id`, unique in the session; the Voice credited with it,
    numbered from 1; its `words`, in the order said; `said_at`, its first word's start in seconds from the session's
    start; and the Live line it replaces. A line sent again with the same id replaces the one shown."""

    id: int
    voice: int
    words: tuple[str, ...]
    said_at: float
    live_line: int
    kind: Literal["line_saved"] = "line_saved"


@dataclass(frozen=True)
class LiveLine:
    """Sends a Phone one Live line to show, as it is now: its `id`, unique in the session; its words heard so far, the
    `final` ones then the `provisional` ones that may still change; and `said_at`, in seconds from the session's start.
    It shows no voice, and listening dots until it has words. Sent again with the same id, it replaces the one shown."""

    id: int
    final: tuple[str, ...]
    provisional: tuple[str, ...]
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
    """Tells a Phone that each of the Saved lines `lines`, by id, credited to the Voice numbered `was`, is credited to
    the one numbered `voice` from now on: a person's lines moved to the Voice they turned out to be, every line of
    `was` if the two were merged. Their words and when they were said are unchanged."""

    was: int
    voice: int
    lines: tuple[int, ...]
    kind: Literal["voice_changed"] = "voice_changed"


@dataclass(frozen=True)
class VoiceNamed:
    """Tells a Phone that the Voice numbered `voice` has the Voice name `name` from now on: every line it
    shows credited to that voice shows the name, those shown already too, until it is told another name for it."""

    voice: int
    name: str
    kind: Literal["voice_named"] = "voice_named"


@dataclass(frozen=True)
class Corrected:
    """Tells a Phone that moving lines between voices just renamed the Saved lines `lines` and made each of the Bubbles
    `bubbles` one, each sent before this. For a moment the Phone marks what the move changed of each Bubble it shows,
    its Voice or else only the words it changed, so a reader sees what changed."""

    lines: tuple[int, ...]
    bubbles: tuple[int, ...]
    kind: Literal["corrected"] = "corrected"


@dataclass(frozen=True)
class Bubble:
    """Sends a Phone one Bubble to show, in its Target language, as it is now: its `id`, shared
    only with the same speech in other languages; its voice, or 0 until its first Saved line; its `translated` words,
    then its Partial words, `spoken`, marked as still changing, then the Speaking cue while `speaking`, marked `not_translated` when no Phone speaks its language; and
    beneath, the words `heard` its translation is of. A Bubble sent again with the same id replaces the one shown."""

    id: int
    voice: int
    translated: tuple[str, ...]
    spoken: tuple[str, ...]
    heard: tuple[str, ...]
    speaking: bool
    not_translated: bool
    kind: Literal["bubble"] = "bubble"


@dataclass(frozen=True)
class BubbleEnded:
    """Tells a Phone that the Bubble `id` shows no more, as every word it showed was taken back."""

    id: int
    kind: Literal["bubble_ended"] = "bubble_ended"


# How a Phone changed the session's languages: "joined", let in or choosing what it speaks for the first time; "left";
# or "changed" what it speaks.
type SessionChange = Literal["joined", "left", "changed"]


@dataclass(frozen=True)
class SessionLanguages:
    """Tells a Phone the session's Source languages, `spoken`, in TARGET_LANGUAGES' order, and how many Phones are
    `here`, as a Phone made the `change`. `language` is the one that Phone speaks, or spoke if it left, None if it is
    yet to choose; `yours`, whether it is this Phone, which has by then been sent every Bubble so far in the language it
    first chose."""

    spoken: tuple[str, ...]
    here: int
    change: SessionChange
    language: str | None
    yours: bool
    kind: Literal["session_languages"] = "session_languages"


@dataclass(frozen=True)
class VoicesNotRead:
    """Tells the Host's Phone that its Group's Enrolled voices couldn't be read, so no one will be recognised or
    remembered this session."""

    kind: Literal["voices_not_read"] = "voices_not_read"


@dataclass(frozen=True)
class HostsCredits:
    """Tells the Host's Phone, as it is let in and at each change, whether its Credits are `low`, so the session soon
    ends unless more are bought."""

    low: bool
    kind: Literal["hosts_credits"] = "hosts_credits"


@dataclass(frozen=True)
class SessionEnded:
    """Tells a Phone that its session has ended, for everyone: nothing more is shown of it."""

    kind: Literal["session_ended"] = "session_ended"


# Every message the Session app sends a Phone on its text connection: its state, once, as it is let in, then any of the
# others, each as it happens.
type ToPhone = (
    PhoneState
    | LineSaved
    | LiveLine
    | LiveLineEnded
    | VoiceChanged
    | VoiceNamed
    | Corrected
    | Bubble
    | BubbleEnded
    | SessionLanguages
    | VoicesNotRead
    | HostsCredits
    | SessionEnded
)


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
    the rate the Phone records at, in samples a second; a rate the Phone link doesn't take closes the connection. The
    Recording starts with the first sample heard after the tap, when the Phone's own clock read `at`, in seconds from
    any starting point, the same for every message it sends."""

    # Read as any number, so a Phone stating a rate with a fraction is refused rather than its tap going unread.
    rate: float
    at: float
    kind: Literal["tapped_to_record"] = "tapped_to_record"


@dataclass(frozen=True)
class TimingCheckAnswered:
    """Answers the TimingCheck numbered `number`, sent as soon as it arrived, with the time on the Phone's own clock
    when it answered, `at`, in seconds from the same starting point as its TappedToRecord's."""

    number: int
    at: float
    kind: Literal["timing_check_answered"] = "timing_check_answered"


# Every rate a Phone may record at, in samples a second: every whole number from 8,000 to 96,000, the least and most
# any phone's mic records at, so a Phone stating another can't break its Recording's hearing.
RATES = range(8_000, 96_001)

# Every message a Phone sends as text on its audio connection.
type FromPhone = TappedToRecord | TimingCheckAnswered


@dataclass(frozen=True)
class NameVoice:
    """Asks the session, on a Phone's text connection, to give the Voice numbered `voice` the Voice name
    `name`, as someone at the Phone named it."""

    voice: int
    name: str
    kind: Literal["name_voice"] = "name_voice"


# Every Target language a Phone may choose, by its code, with its name in its own script, in the order it is offered.
TARGET_LANGUAGES: Mapping[str, str] = {code: languages.own_name(code) for code in languages.readable()}

# The BCP 47 language subtag a browser gives a device set to each of TARGET_LANGUAGES, by its code, so a Phone starts
# in its device's language.
READING_LANGUAGE_DEVICE_TAGS: Mapping[str, str] = {code: languages.device_tag(code) for code in languages.readable()}


@dataclass(frozen=True)
class TargetLanguageChosen:
    """Tells the session, on a Phone's text connection, that its reader chose `language` as My language, one of
    TARGET_LANGUAGES by its code, from now on: it reads in it, and the session hears it spoken if it may. One naming
    any other is no message. A Phone that hasn't chosen reads no Bubbles and speaks nothing."""

    language: str
    kind: Literal["reading_language_chosen"] = "reading_language_chosen"


@dataclass(frozen=True)
class EndSession:
    """Asks the session, on the Host's Phone's text connection, to end for everyone, as the Host confirmed. From a
    Guest's Phone it ends nothing."""

    kind: Literal["end_session"] = "end_session"


# Every message a Phone sends on its text connection, at any time once it is let in, each handed to the Session app
# with the Phone that sent it.
type FromPhoneOnText = NameVoice | TargetLanguageChosen | EndSession
