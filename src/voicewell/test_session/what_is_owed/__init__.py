from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from voicewell.session.ids import PhraseId, TurnId
from voicewell.shared.languages import SPEAKABLE, LanguageCode
from voicewell.test_session.played_orders import (
    NAME_ELSEWHERE,
    Arrives,
    Asked,
    Chooses,
    CreditsAre,
    EndsIt,
    Forgetting,
    FrontDeskEndsIt,
    Goes,
    IsAnswered,
    IsSaid,
    JudgingOf,
    KeepingOf,
    Leaves,
    Moment,
    Names,
    Question,
    ReadingOf,
    Settles,
    TimePasses,
    TranslationOf,
)
from voicewell.test_session.what_is_owed.reader import OwedToReader, Reader
from voicewell.test_session.what_is_owed.translations import Translations
from voicewell.test_session.what_is_owed.what_was_said import GIVEN_UP_ON_AFTER_SECONDS, WhatWasSaid

__all__ = ["FORGETS_A_LANGUAGE_AFTER_SECONDS", "GIVEN_UP_ON_AFTER_SECONDS", "Owed", "OwedToReader", "WhatIsOwed"]

FORGETS_A_LANGUAGE_AFTER_SECONDS = 60.0
_ENDS_LEFT_EMPTY_SECONDS = 300.0
_HOST = "a"


@dataclass(frozen=True)
class Owed:
    is_over: bool
    host: str
    credits_low: bool
    readers: Mapping[str, OwedToReader]
    newcomer: str | None
    from_the_start: AbstractSet[str]
    names: Mapping[TurnId, AbstractSet[str | None]]
    name_to_keep: str | None
    newly_asked: Sequence[Question]
    may_be_asked: AbstractSet[Question]
    left_waiting: AbstractSet[PhraseId]


class _NamesGiven:
    def __init__(self) -> None:
        self.to_be_kept: str | None = None
        self._named: set[TurnId] = set()

    def after(self, moment: Moment) -> Mapping[TurnId, AbstractSet[str | None]]:
        event = moment.event
        if isinstance(event, Names):
            self.to_be_kept = event.name if event.remember else None
            self._named.add(event.turn)
            return {event.turn: {event.name}}
        if isinstance(event, IsAnswered) and event.how == "was renamed elsewhere":
            is_the_only_one = event.question == KeepingOf(self.to_be_kept or "") and len(self._named) == 1
            self.to_be_kept = None
            return {turn: {None, NAME_ELSEWHERE} for turn in self._named if is_the_only_one}
        return {}


class WhatIsOwed:
    def __init__(self) -> None:
        self._said = WhatWasSaid()
        self._translations = Translations(self._said)
        self._names = _NamesGiven()
        self._readers: dict[str, Reader] = {}
        self._from_the_start: set[str] = set()
        self._asked: Sequence[Asked] = ()
        self._unread_seconds: dict[str, float] = {}
        self._empty_seconds = 0.0
        self._credits_low = False
        self._is_over = False

    def after(self, moment: Moment) -> Owed:
        carried_on = self._takes_in_what_was_said(moment)
        newcomer = self._takes_in_what_was_done(moment)
        self._takes_in_a_translation(moment)
        names, may_be_asked = self._names.after(moment), self._may_be_asked()
        newly_asked = [asked for asked in moment.asked if asked not in self._asked]
        for asked in newly_asked:
            self._is_asked(asked)
        self._asked = moment.asked
        return Owed(
            self._is_over,
            _HOST,
            self._credits_low,
            {
                name: reader.owed(self._translations, carried_on=carried_on, is_over=self._is_over)
                for name, reader in self._readers.items()
            },
            newcomer,
            {*self._from_the_start},
            names,
            self._names.to_be_kept,
            [asked.question for asked in newly_asked],
            may_be_asked,
            set() if self._is_over else self._said.left_waiting(moment.asked),
        )

    def _takes_in_what_was_said(self, moment: Moment) -> TurnId | None:
        read = {language for language in SPEAKABLE if self._is_read(language)}
        event = moment.event
        more = event.phrase if isinstance(event, IsSaid | Settles) else None
        is_new = more is not None and not self._said.was_heard(more)
        for turn in self._said.follow(moment):
            self._translations.follow(turn, read=read)
            for reader in self._readers.values():
                reader.follows(turn, is_gone=turn not in self._said.turns)
        return self._said.phrases[more].turn if more is not None and is_new else None

    def _takes_in_what_was_done(self, moment: Moment) -> str | None:
        match moment.event:
            case Arrives(name):
                self._readers[name] = Reader(moment.phones[name])
                self._empty_seconds = 0.0
            case Leaves(name):
                self._from_the_start.discard(name)
                self._reads_no_more(self._readers.pop(name).language)
            case Chooses(name, language):
                return self._chooses(name, language=language)
            case EndsIt() | FrontDeskEndsIt():
                self._is_over |= moment.event in {EndsIt(_HOST), FrontDeskEndsIt()}
            case CreditsAre(low):
                self._credits_low = low
            case TimePasses(seconds):
                self._translations.are_waited_for(moment.asked)
                self._time_passes(seconds)
            case IsSaid() | Settles() | Goes() | IsAnswered() | Names():
                pass
        return None

    def _takes_in_a_translation(self, moment: Moment) -> None:
        if moment.answered is not None and isinstance(moment.event, IsAnswered):
            if moment.event.how == "is translated" and isinstance(moment.event.question, TranslationOf):
                self._translations.come(moment.event.question)
            elif moment.event.how == "fails":
                self._translations.fail(moment.answered)

    def _time_passes(self, seconds: float) -> None:
        unread = {language: since + seconds for language, since in self._unread_seconds.items()}
        self._unread_seconds = {
            each: since for each, since in unread.items() if since < FORGETS_A_LANGUAGE_AFTER_SECONDS
        }
        if not self._readers:
            self._empty_seconds += seconds
            self._is_over |= self._empty_seconds >= _ENDS_LEFT_EMPTY_SECONDS

    def _is_read(self, language: LanguageCode) -> bool:
        return language in self._unread_seconds or any(each.language == language for each in self._readers.values())

    def _reads_no_more(self, language: LanguageCode | None) -> None:
        if language is not None and not self._is_read(language):
            self._unread_seconds[language] = 0.0

    def _chooses(self, name: str, *, language: LanguageCode) -> str | None:
        reader = self._readers[name]
        before = reader.language
        if not self._is_read(language):
            self._translations.are_wanted_again(language)
        if before is None or not self._is_read(language):
            coming = {
                turn for other in SPEAKABLE if self._is_read(other) for turn in self._translations.coming_in(other)
            }
            self._translations.are_followed(coming | self._said.still_changing, into=language)
        reader.chooses(language, self._translations, is_over=self._is_over)
        self._reads_no_more(before)
        self._unread_seconds.pop(language, None)
        if before is None and not self._said.anything_was_said:
            self._from_the_start.add(name)
        return name if before is None else None

    def _may_be_asked(self) -> AbstractSet[Question]:
        if self._is_over:
            return set()
        translations = {
            question
            for language in SPEAKABLE
            for turn in self._said.turns
            if self._is_waited_for(turn, language)
            for question in self._translations.may_be_asked(language, turn)
        }
        return self._said.may_be_asked() | translations

    def _is_waited_for(self, turn: TurnId, language: LanguageCode) -> bool:
        readers = [each for each in self._readers.values() if each.language == language]
        return language in self._unread_seconds or any(reader.waits_for(turn) for reader in readers)

    def _is_asked(self, asked: Asked) -> None:
        match asked.question:
            case ReadingOf() | JudgingOf():
                self._said.is_looked_into(asked)
            case TranslationOf() as translation:
                self._translations.is_asked(asked, of=translation)
            case KeepingOf() | Forgetting():
                pass
