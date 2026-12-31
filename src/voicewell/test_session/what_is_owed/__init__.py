from collections import Counter
from collections.abc import Sequence

from voicewell.session.ids import TurnId
from voicewell.session.messages import CaughtUp, HostsCredits, PeopleHere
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
    PlayedPhone,
    ReadingOf,
    Settles,
    TimePasses,
    TranslationOf,
    phrases_in,
)
from voicewell.test_session.what_is_owed.reader import Reader
from voicewell.test_session.what_is_owed.sentences import GIVEN_UP_ON_AFTER_SECONDS, Sentences
from voicewell.test_session.what_is_owed.translations import Translations

__all__ = ["FORGETS_A_LANGUAGE_AFTER_SECONDS", "GIVEN_UP_ON_AFTER_SECONDS", "WhatIsOwed"]

FORGETS_A_LANGUAGE_AFTER_SECONDS = 60.0
_ENDS_LEFT_EMPTY_SECONDS = 300.0
_MOST_STILL_ASKED = 2
_HOST = "a"


class NamesGiven:
    def __init__(self) -> None:
        self._to_be_kept: str | None = None
        self._named: set[TurnId] = set()

    def follow(self, moment: Moment) -> None:
        event = moment.event
        if isinstance(event, Names):
            self._to_be_kept = event.name if event.remember else None
            self._named.add(event.turn)
            for phone in moment.phones.values():
                assert _name_over(phone, event.turn) == event.name, f"{phone.audio_key} doesn't read a name just given"
        elif isinstance(event, IsAnswered) and event.how == "was renamed elsewhere":
            if event.question == KeepingOf(self._to_be_kept or "") and len(self._named) == 1:
                (turn,) = self._named
                for phone in moment.phones.values():
                    shown = _name_over(phone, turn)
                    assert shown in {None, NAME_ELSEWHERE}, f"{phone.audio_key} still reads the old name {shown}"
            self._to_be_kept = None

    def check_that_all_are_kept(self, kept: Sequence[str]) -> None:
        assert self._to_be_kept is None or self._to_be_kept in kept, f"the name {self._to_be_kept} is never kept"


class WhatIsOwed:
    def __init__(self) -> None:
        self._sentences = Sentences()
        self._translations = Translations(self._sentences)
        self._names = NamesGiven()
        self._readers: dict[str, Reader] = {}
        self._from_the_start: set[str] = set()
        self._asked: Sequence[Asked] = ()
        self._carried_on: TurnId | None = None
        self._unread_seconds: dict[str, float] = {}
        self._empty_seconds = 0.0
        self._credits_low = False
        self._is_over = False

    def sees(self, moment: Moment) -> None:
        self._takes_in_what_was_said(moment)
        self._takes_in_what_was_done(moment)
        self._takes_in_a_translation(moment)
        self._names.follow(moment)
        for asked in moment.asked:
            if asked not in self._asked:
                self._is_asked(asked)
        self._asked = moment.asked
        self._check(moment)

    def sees_all_go_well(self, moment: Moment) -> None:
        assert not moment.asked, "the session still asks, though all it asked is answered"
        assert moment.all_saved, "a voice is never saved"
        self._names.check_that_all_are_kept(moment.names_kept)

    def _takes_in_what_was_said(self, moment: Moment) -> None:
        read = {language for language in SPEAKABLE if self._is_read(language)}
        event = moment.event
        more = event.phrase if isinstance(event, IsSaid | Settles) else None
        is_new = more is not None and not self._sentences.was_heard(more)
        changed = self._sentences.follow(moment)
        self._carried_on = self._sentences.phrases[more].turn if more is not None and is_new else None
        for turn in changed:
            self._translations.follow(turn, read=read)
            for reader in self._readers.values():
                reader.follows(turn, is_gone=turn not in self._sentences.now)

    def _takes_in_what_was_done(self, moment: Moment) -> None:
        match moment.event:
            case Arrives(name):
                self._readers[name] = Reader(moment.phones[name])
                self._empty_seconds = 0.0
            case Leaves(name):
                self._from_the_start.discard(name)
                self._reads_no_more(self._readers.pop(name).language)
            case Chooses(name, language):
                self._chooses(name, language=language)
            case EndsIt() | FrontDeskEndsIt():
                self._is_over |= moment.event in {EndsIt(_HOST), FrontDeskEndsIt()}
            case CreditsAre(low):
                self._credits_low = low
            case TimePasses(seconds):
                self._translations.are_waited_for(moment.asked)
                self._time_passes(seconds)
            case IsSaid() | Settles() | Goes() | IsAnswered() | Names():
                pass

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

    def _chooses(self, name: str, *, language: LanguageCode) -> None:
        reader = self._readers[name]
        before = reader.language
        if not self._is_read(language):
            self._translations.are_wanted_again(language)
        if before is None or not self._is_read(language):
            coming = {
                turn for other in SPEAKABLE if self._is_read(other) for turn in self._translations.coming_in(other)
            }
            self._translations.are_followed(coming | self._sentences.still_changing, into=language)
        if before is None:
            reader.begins(language, self._translations.known_in(language))
            if not self._sentences.anything_was_said:
                self._from_the_start.add(name)
        else:
            reader.changes_to(language, self._translations, is_over=self._is_over)
        self._reads_no_more(before)
        self._unread_seconds.pop(language, None)

    def _is_asked(self, asked: Asked) -> None:
        match asked.question:
            case ReadingOf() | JudgingOf():
                assert not self._is_over, "a sentence is looked into after the end"
                self._sentences.are_looked_into(asked)
            case TranslationOf() as translation:
                assert not self._is_over, "Haiku is asked for a caption after the end"
                readers = [each for each in self._readers.values() if each.language == translation.into]
                turn = self._sentences.settled_as(translation.words)
                assert turn is not None, f"Haiku is asked for {translation}, which is no Turn as it stands"
                is_wanted = any(reader.waits_for(turn) for reader in readers)
                was_just_left = translation.into in self._unread_seconds
                assert is_wanted or was_just_left, f"Haiku is asked for {translation}, which nobody waits for"
                self._translations.is_asked(asked, of=translation, turn=turn)
            case KeepingOf() | Forgetting():
                pass

    def _check(self, moment: Moment) -> None:
        assert moment.is_over == self._is_over, "the session goes on" if self._is_over else "it ended for no reason"
        if not self._is_over:
            self._sentences.check_that_each_settles(moment.asked)
        for name, reader in self._readers.items():
            self._check_what_is_told(name, reader)
            reader.check(self._translations, carried_on=self._carried_on, is_over=self._is_over)
            reader.check_that_nothing_said_is_missing(self._sentences.phrases.values())
        translations = [asked.question for asked in moment.asked if isinstance(asked.question, TranslationOf)]
        out = Counter((each.into, min(phrases_in(each.words))) for each in translations)
        assert max(out.values(), default=0) <= _MOST_STILL_ASKED, (
            f"Haiku is still asked what a newer question replaced: {out}"
        )
        for turn in self._sentences.now:
            seen_by = [reader.phone for reader in self._readers.values() if turn in reader.shown]
            told = {(phone.screen.said_by.get(turn), _name_over(phone, turn)) for phone in seen_by}
            assert len(told) <= 1, f"two Phones disagree on who said turn {turn}"
        for newcomer in [reader for reader in self._readers.values() if reader.is_new]:
            newcomer.is_new = False
            read = newcomer.phone.read_as_it_caught_up
            assert read == len(newcomer.shown), f"{newcomer.phone.audio_key} caught up before it had read all"
            self._check_the_order(newcomer)

    def _check_what_is_told(self, name: str, reader: Reader) -> None:
        told = reader.phone.last_told
        here, caught_up = PeopleHere(len(self._readers)), None if reader.language is None else CaughtUp()
        credits_are = HostsCredits(self._credits_low) if name == _HOST else None
        assert told.get(PeopleHere) == here, f"{name} was last told {told.get(PeopleHere)}, not {here}"
        assert told.get(CaughtUp) == caught_up, f"{name} was last told {told.get(CaughtUp)}, not {caught_up}"
        assert told.get(HostsCredits) == credits_are, f"{name} was last told {told.get(HostsCredits)}"
        assert reader.phone.screen.ended == self._is_over, f"{name} isn't told how the session stands"

    def _check_the_order(self, newcomer: Reader) -> None:
        for name in self._from_the_start:
            theirs = [turn for turn in self._readers[name].shown if turn in newcomer.shown]
            newcomers = [turn for turn in newcomer.shown if turn in self._readers[name].shown]
            assert theirs == newcomers, f"{newcomer.phone.audio_key} reads the turns in another order than {name}"


def _name_over(phone: PlayedPhone, turn: TurnId) -> str | None:
    voice = phone.screen.said_by.get(turn)
    return None if voice is None else phone.screen.names.get(voice)
