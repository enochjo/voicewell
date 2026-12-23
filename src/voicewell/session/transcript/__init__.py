"""The Transcript: a session's Live and Saved lines in order, each credited to a Voice, made from what Hearing hears at
each beat."""

from collections.abc import Iterable
from dataclasses import dataclass

from voicewell.session.config import Config, WordsAndLines
from voicewell.session.group_voices import EnrolledVoice
from voicewell.session.hearing import HeardBeat
from voicewell.session.trace import Recorder
from voicewell.session.transcript.changes import LiveLineHeard, SavedLine, TranscriptChange, VoicesMerged, Word
from voicewell.session.transcript.learned_numbers import VOICE_DECISION, WORD_SCORER
from voicewell.session.transcript.lines import Lines
from voicewell.session.transcript.sayings import Sayings
from voicewell.session.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.word_scorer import WordScorerNumbers
from voicewell.session.transcript.word_statistics import remembering_decoding
from voicewell.session.transcript.words import Words

__all__ = [
    "Dials",
    "LiveLineHeard",
    "SavedLine",
    "Transcript",
    "TranscriptChange",
    "VoicesMerged",
    "VoiceDecisionNumbers",
    "Word",
    "remembering_decoding",
]


@dataclass(frozen=True)
class Dials:
    """The values the Transcript is made by. A session runs on those of the Config it starts with; only a played table
    may be given others, to try them. `voice_decision` joins Local speakers to Voices; `words_and_lines` pick words and
    cut lines."""

    voice_decision: VoiceDecisionNumbers
    words_and_lines: WordsAndLines
    word_scorer: WordScorerNumbers = WORD_SCORER

    @classmethod
    def of(cls, config: Config) -> "Dials":
        """The values a session playing `config` makes its Transcript by, with the shipped Coefficients."""
        return cls(VOICE_DECISION, config.words_and_lines)


class Transcript:
    """A session's Live and Saved lines, from the beats Hearing hands on, each answered with what it changed; Source
    languages are written like "eng_Latn". `enrolled` are the Group's Enrolled voices as the session starts."""

    def __init__(
        self,
        source_languages: frozenset[str],
        dials: Dials,
        enrolled: tuple[EnrolledVoice, ...],
        recorder: Recorder,
    ) -> None:
        entries = dials.words_and_lines
        say = Sayings(recorder)
        self._who = WhoSaidIt(enrolled, dials.voice_decision, entries.turns_remembered_seconds, say)
        self._words = Words(source_languages, entries, dials.word_scorer, self._who, say)
        self._lines = Lines(entries, self._who, say)

    def take(self, heard_beat: HeardBeat) -> TranscriptChange:
        """Takes a beat as Hearing hands it on, and answers with what it changed there."""
        # Who is talking is settled before the words are picked, so each word goes to its own voice's row.
        self._follow(self._who.hear(heard_beat.heard))
        self._lines.take(heard_beat, self._words.take(heard_beat))
        return self._changed()

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        """Makes final the words of `phone`, every Grid run of it heard, that no Phone still heard is to hear; saves the
        lines whose last word came from a Phone ended; ends its Live lines with no word final; answers what changed."""
        self._who.heard_to_the_end(phone)
        self._lines.heard_to_the_end(phone, self._words.heard_to_the_end(phone))
        return self._changed()

    def hear_in(self, source_languages: frozenset[str]) -> None:
        """From the next beat on, the session's Source languages are `source_languages`; words already heard stay."""
        self._words.source_languages = source_languages

    def name(self, voice: int, name: str) -> TranscriptChange:
        """Gives the Voice numbered `voice` the Voice name `name`, and answers with what it changed. A number
        no voice has now, such as one just merged into another, names nobody."""
        self._follow(self._who.name(voice, name))
        return self._changed()

    def changed_elsewhere(self, voice_id: str, voice: EnrolledVoice | None) -> TranscriptChange:
        """Follows a change made elsewhere to the Group's Enrolled voice whose id is `voice_id`, now `voice`, or
        forgotten if None, and answers with what it changed here: never that change itself."""
        self._who.changed_elsewhere(voice_id, voice)
        return self._changed()

    def _follow(self, changes: Iterable[Merged | Moved]) -> None:
        for change in changes:
            self._words.follow(change)
            self._lines.follow(change)

    def _changed(self) -> TranscriptChange:
        return TranscriptChange(*self._lines.changed(), *self._who.changed())
