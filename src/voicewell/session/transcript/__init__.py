from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import HeardBeat
from voicewell.session.transcript.changes import Line, SpeechMoved, TranscriptChange
from voicewell.session.transcript.decoding import DecodedWord, Decoder, NothingRemembered, RememberedDecoding
from voicewell.session.transcript.events import TranscriptEvent
from voicewell.session.transcript.lines import Lines
from voicewell.session.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.session.transcript.who_said_it import Merged, Moved, WhoSaidIt
from voicewell.session.transcript.word_scorer import WordScorerNumbers
from voicewell.session.transcript.words import Words
from voicewell.session.watcher import Watcher
from voicewell.shared.desk_link import EnrolledVoice, VoiceId
from voicewell.shared.wire import read_any_version

__all__ = [
    "LEARNED_NUMBERS",
    "SHIPPED_SCORERS",
    "DecodedWord",
    "Line",
    "NothingRemembered",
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
    voice_decision: VoiceDecisionNumbers
    word_scorer: WordScorerNumbers


LEARNED_NUMBERS = Path(__file__).with_name("learned_numbers.json")
SHIPPED_SCORERS = read_any_version(LEARNED_NUMBERS.read_text(), Scorers)


class Transcript:
    def __init__(
        self,
        enrolled: Sequence[EnrolledVoice],
        entries: WordsAndLines,
        scorers: Scorers,
        *,
        remembered: RememberedDecoding,
        watcher: Watcher[TranscriptEvent],
    ) -> None:
        self._who = WhoSaidIt(
            enrolled, scorers.voice_decision, entries.turns_remembered_seconds, follow=self._follow, watcher=watcher
        )
        self._words = Words(
            Decoder(entries, remembered),
            scorers.word_scorer,
            self._who,
            line_pause_seconds=entries.line_pause_seconds,
            watcher=watcher,
        )
        self._lines = Lines(entries, self._who, watcher)
        self._final_to = self._words.final_to

    def take(self, heard_beat: HeardBeat, source_languages: frozenset[str]) -> TranscriptChange:
        self._who.hear(heard_beat.heard)
        self._lines.take(heard_beat, self._words.take(heard_beat, source_languages))
        return self._changed()

    def heard_to_the_end(self, phone: str) -> TranscriptChange:
        self._who.heard_to_the_end(phone)
        self._lines.heard_to_the_end(phone, self._words.heard_to_the_end(phone))
        return self._changed()

    def name(self, voice: int, name: str, *, remember: bool) -> TranscriptChange:
        self._who.name(voice, name, remember=remember)
        return self._changed()

    def changed_elsewhere(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> TranscriptChange:
        self._who.changed_elsewhere(voice_id, voice)
        return self._changed()

    def _follow(self, change: Merged | Moved) -> None:
        self._words.follow(change)
        self._lines.follow(change)

    def _changed(self) -> TranscriptChange:
        lines = self._lines.changed()
        names = self._who.names_changed()
        enrolled = self._who.enrolled_changed()
        final_to, self._final_to = self._final_to, self._words.final_to
        return TranscriptChange(
            names, lines.moved, lines.lines, self._words.heard_to, final_to, enrolled.keep, enrolled.forget
        )
