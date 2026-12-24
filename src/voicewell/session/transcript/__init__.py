"""The Transcript: a session's lines in order, each a Voice's, made from what Hearing hears at each beat. Beside each change,
whoever watches is told why it was made, in the events of `events`."""

from dataclasses import dataclass
from pathlib import Path

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import HeardBeat
from voicewell.session.transcript.changes import Line, SpeechMoved, TranscriptChange
from voicewell.session.transcript.decoding import Decoder, RememberedDecoding
from voicewell.session.transcript.events import TranscriptEvent
from voicewell.session.transcript.lines import Lines
from voicewell.session.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.word_scorer import WordScorerNumbers
from voicewell.session.transcript.words import Words
from voicewell.session.watcher import Watcher
from voicewell.shared.desk_link import EnrolledVoice
from voicewell.shared.wire import read_any_version

__all__ = [
    "LEARNED_NUMBERS",
    "SHIPPED_SCORERS",
    "Line",
    "RememberedDecoding",
    "Scorers",
    "SpeechMoved",
    "Transcript",
    "TranscriptChange",
    "TranscriptEvent",
    "VoiceDecisionNumbers",
]


@dataclass(frozen=True)
class Scorers:
    """The Coefficients of the two learned scorers, fitted together: `voice_decision` joins Local speakers to Voices, and
    `word_scorer` picks what was said."""

    voice_decision: VoiceDecisionNumbers
    word_scorer: WordScorerNumbers


# The Scorers every real session plays by, written by scripts/bench fit-scorers, which fits them on every Clip of English's
# Test set, labelled from the Reference.
LEARNED_NUMBERS = Path(__file__).with_name("learned_numbers.json")
SHIPPED_SCORERS = read_any_version(LEARNED_NUMBERS.read_text(), Scorers)


class Transcript:
    """A session's lines, from the beats Hearing hands on, each answered with what it changed. `enrolled` are the Group's
    Enrolled voices as the session starts; `entries` and `scorers` say how words are picked and lines cut; and
    `remembered` is where decoded words are kept, if they are."""

    def __init__(
        self,
        enrolled: tuple[EnrolledVoice, ...],
        entries: WordsAndLines,
        scorers: Scorers,
        remembered: RememberedDecoding | None,
        watcher: Watcher,
    ) -> None:
        self._who = WhoSaidIt(enrolled, scorers.voice_decision, entries.turns_remembered_seconds, self._follow, watcher)
        self._words = Words(
            Decoder(entries, remembered), scorers.word_scorer, self._who, entries.line_pause_seconds, watcher
        )
        self._lines = Lines(entries, self._who, watcher)
        # Up to where every word was final when it last answered.
        self._final_to = self._words.final_to

    def take(self, heard_beat: HeardBeat, source_languages: frozenset[str]) -> TranscriptChange:
        """Takes a beat as Hearing hands it on, in a session whose Source languages are `source_languages` just now, such as
        "eng_Latn", and answers with what it changed. Words already heard stay as they were written."""
        # Who is talking is settled before the words are picked, so each word goes to its own voice's row.
        self._who.hear(heard_beat.heard)
        self._lines.take(heard_beat, self._words.take(heard_beat, source_languages))
        return self._changed()

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        """Makes final the words of `phone`, every Grid run of it heard, that no Phone still heard is to hear; saves the
        lines whose last word came from a Phone ended; ends its Live lines with no word final; answers what changed."""
        self._who.heard_to_the_end(phone)
        self._lines.heard_to_the_end(phone, self._words.heard_to_the_end(phone))
        return self._changed()

    def name(self, voice: int, name: str) -> TranscriptChange:
        """Gives the Voice numbered `voice` the Voice name `name`, and answers with what it changed. A number
        no voice has now, such as one just merged into another, names nobody."""
        self._who.name(voice, name)
        return self._changed()

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> TranscriptChange:
        """Follows a change made elsewhere to the Group's Enrolled voice whose id is `voice_id`, now `voice`, or
        forgotten if None, and answers with what it changed here: never that change itself."""
        self._who.changed_elsewhere(voice_id, voice)
        return self._changed()

    def _follow(self, change: Merged | Moved) -> None:
        self._words.follow(change)
        self._lines.follow(change)

    def _changed(self) -> TranscriptChange:
        moved, lines = self._lines.changed()
        names, keep, forget = self._who.changed()
        final_to, self._final_to = self._final_to, self._words.final_to
        return TranscriptChange(names, moved, lines, self._words.heard_to, final_to, keep, forget)
