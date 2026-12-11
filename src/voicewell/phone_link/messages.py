"""Every message between the Session app and a Phone, each defined once (ADR 111): a Phone's state, its lines and its
Bubbles, and its choice of Reading language, on its text connection, and the tap and the timing checks on its audio
connection; and the Reading languages a Phone may choose from."""

from collections.abc import Mapping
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
class ShownWord:
    """One word of a line or a Bubble as a Phone shows it: its `text`, and what it is, its `kind`: a word "heard"; a
    "drowned" word, a word said there that none heard is, shown as its text in grey; or a "guessed" word, a guess of a
    Drowned word, shown marked guessed, never as heard (spec #709)."""

    text: str
    kind: Literal["heard", "drowned", "guessed"]


@dataclass(frozen=True)
class LineSaved:
    """Sends a Phone one Saved line to show: its `id`, which no other Saved line of the session has; the Temporary
    voice credited with it, numbered from 1; its `words`, in the order said; when it was said,
    `said_at`, its first word's start on the session's clock, in seconds from the session's start; and the id of the
    Live line it replaces, `live_line`, whose final words are its words. A line sent again with the same id replaces
    the one shown."""

    id: int
    voice: int
    words: tuple[ShownWord, ...]
    said_at: float
    live_line: int
    kind: Literal["line_saved"] = "line_saved"


@dataclass(frozen=True)
class LiveLine:
    """Sends a Phone one Live line to show, as it is now: its `id`, which no other Live line of the session has; its
    words heard so far, in the order said, those that are `final` and then those that may still change,
    `provisional`; and when it was said, `said_at`, on the session's clock in seconds from the session's
    start. It shows no voice (ADR 167). With no words yet, it shows listening dots. A Live line sent again with the
    same id replaces the one shown, until its Saved line replaces it or it ends."""

    id: int
    final: tuple[ShownWord, ...]
    provisional: tuple[ShownWord, ...]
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
    (ADR 167)."""

    was: int
    voice: int
    kind: Literal["voice_changed"] = "voice_changed"


@dataclass(frozen=True)
class VoiceNamed:
    """Tells a Phone that the Temporary voice numbered `voice` has the Voice name `name` from now on: every line it
    shows credited to that voice shows the name, those shown already too, until it is told another name for it
    (spec #470)."""

    voice: int
    name: str
    kind: Literal["voice_named"] = "voice_named"


@dataclass(frozen=True)
class Corrected:
    """Tells a Phone that a join of two voices just renamed the Saved lines `lines`, by id, by the voice change sent
    before this, and made the Bubbles `bubbles`, by id, each sent again before this, one with another, to be translated
    again whole: it highlights each Bubble for a moment, so a reader sees what changed (spec #709)."""

    lines: tuple[int, ...]
    bubbles: tuple[int, ...]
    kind: Literal["corrected"] = "corrected"


@dataclass(frozen=True)
class Bubble:
    """Sends a Phone one Bubble to show, in the Reading language it reads, as it is now: its `id`, which no other
    Bubble of the session has; the Temporary voice it is credited with, numbered from 1, or 0 for none, as it shows
    none until its first Saved line; its `translated` words, and after them the `spoken` words not yet translated, as
    heard, shown in grey; and the words heard before those, `heard`, whose translation is asked for or shown,
    shown in small text beneath, so a reader can check a translation against what was said; each in order. A
    Bubble sent again with the same id replaces the one shown (ADR 167)."""

    id: int
    voice: int
    translated: tuple[ShownWord, ...]
    spoken: tuple[ShownWord, ...]
    heard: tuple[ShownWord, ...]
    kind: Literal["bubble"] = "bubble"


@dataclass(frozen=True)
class BubbleEnded:
    """Tells a Phone that the Bubble `id` shows no more, as every word it showed was taken back."""

    id: int
    kind: Literal["bubble_ended"] = "bubble_ended"


# Every message the Session app sends a Phone on its text connection: its state, once, as it is let in, and then each
# Saved line as it is saved, each Live line as it changes and ends, each change of its Saved lines' voice, each
# voice's Voice name as it is given, each correction, and each Bubble in its Reading language as it changes and ends
# (ADR 111).
type ToPhone = (
    PhoneState | LineSaved | LiveLine | LiveLineEnded | VoiceChanged | VoiceNamed | Corrected | Bubble | BubbleEnded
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
    the rate the Phone records at, in samples a second, such as 48000 or 44100 (ADR 163), from 8,000 to 96,000; a Phone that
    states any other has its audio connection closed as NOT_LET_IN. The Phone's Recording starts here: its first sample
    is the first it heard after the tap, which it heard when its own clock read `at`.

    A Phone's own clock reads in seconds from any starting point it likes, the same one for every message it sends.
    """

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
# any phone's mic records at, so a Phone stating another can't break its Recording's hearing (#490).
RATES = range(8_000, 96_001)

# Every message a Phone sends as text on its audio connection.
type FromPhone = TappedToRecord | TimingCheckAnswered


@dataclass(frozen=True)
class NameVoice:
    """Asks the session, on a Phone's text connection, to give the Temporary voice numbered `voice` the Voice name
    `name`, as someone at the Phone named it (spec #470)."""

    voice: int
    name: str
    kind: Literal["name_voice"] = "name_voice"


# Every Reading language a Phone may choose, each written as its ISO 639-3 code and its script's ISO 15924 code, with
# its name in its own script: English, the spoken language, and those Anthropic publishes Claude's multilingual results
# for (spec #470).
READING_LANGUAGES: Mapping[str, str] = {
    "eng_Latn": "English",
    "spa_Latn": "Español",
    "por_Latn": "Português",
    "ita_Latn": "Italiano",
    "fra_Latn": "Français",
    "ind_Latn": "Bahasa Indonesia",
    "deu_Latn": "Deutsch",
    "arb_Arab": "العربية",
    "zho_Hans": "中文",
    "kor_Hang": "한국어",
    "jpn_Jpan": "日本語",
    "hin_Deva": "हिन्दी",
    "ben_Beng": "বাংলা",
    "swh_Latn": "Kiswahili",
    "yor_Latn": "Yorùbá",
}


# The Reading language of a Phone that hasn't chosen one: English (spec #470).
UNCHOSEN_READING_LANGUAGE = "eng_Latn"


@dataclass(frozen=True)
class ReadingLanguageChosen:
    """Tells the session, on a Phone's text connection, that its reader reads in `language`, one of
    READING_LANGUAGES by its code, from now on; one naming any other is no message. A Phone that hasn't chosen reads
    UNCHOSEN_READING_LANGUAGE."""

    language: str
    kind: Literal["reading_language_chosen"] = "reading_language_chosen"


# Every message a Phone sends on its text connection, at any time once it is let in, each handed to the Session app
# with the Phone that sent it.
type FromPhoneOnText = NameVoice | ReadingLanguageChosen
