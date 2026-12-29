from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from typing import Literal

import pytest

from voicewell.session.ids import TurnId
from voicewell.session.messages import Bubble, CaughtUp, HostsCredits, PeopleHere, Progress
from voicewell.shared.languages import Language
from voicewell.test_session.played_orders import (
    NAME_ELSEWHERE,
    SPOKEN,
    Arrives,
    Asked,
    Cast,
    Chooses,
    CreditsAre,
    EndsIt,
    Event,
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
    Question,
    ReadingOf,
    Settles,
    SettlesWithMore,
    TimePasses,
    TranslationOf,
    every_order,
    random_orders,
    translated,
)

LANGUAGES = ENGLISH, KOREAN, KHMER = SPOKEN, Language("kor_Hang"), Language("khm_Khmr")
TWO_READERS = Cast(turns=1, phones=("a", "b"), languages=LANGUAGES, names=())
TWO_SENTENCES = Cast(turns=2, phones=("a", "b"), languages=(ENGLISH, KOREAN), names=())
EVERYONE = Cast(turns=2, phones=("a", "b", "c"), languages=LANGUAGES, names=("Ann", "Bob"))
HOST = "a"

GIVEN_UP_ON_AFTER_SECONDS = 8.0
FORGETS_A_LANGUAGE_AFTER_SECONDS = 60.0
ENDS_LEFT_EMPTY_SECONDS = 300.0

ONE, TWO, WORDS = TurnId(1), TurnId(2), "point 1"
WITH_MORE = f"{WORDS} and more"
READING, JUDGING, INTO_KOREAN = ReadingOf(ONE, WORDS), JudgingOf(ONE, WORDS), TranslationOf(ONE, WORDS, KOREAN)

SAID_AND_READ_IN_KOREAN = (Arrives("a"), Chooses("a", KOREAN), IsSaid(ONE, WORDS), Settles(ONE, WORDS))
PAUSED_WHILE_BEING_TRANSLATED = (*SAID_AND_READ_IN_KOREAN, IsSaid(ONE, WITH_MORE), Settles(ONE, WORDS))
READ_BEFORE_MORE_WAS_SAID = (
    *SAID_AND_READ_IN_KOREAN,
    IsAnswered(INTO_KOREAN, "is translated", 0.0, 0),
    IsSaid(ONE, WITH_MORE),
    SettlesWithMore(ONE, WITH_MORE),
)
KOREAN_FAILED_AND_WAS_LEFT = (
    *SAID_AND_READ_IN_KOREAN,
    IsAnswered(READING, "confirms the words", 0.0, 0),
    IsAnswered(JUDGING, "is judged", 0.0, 0),
    IsAnswered(INTO_KOREAN, "fails", 0.0, 0),
    Leaves("a"),
    TimePasses(FORGETS_A_LANGUAGE_AFTER_SECONDS),
    Arrives("b"),
    Chooses("b", KHMER),
)

A_LANGUAGE_IS_FORGOTTEN = (
    TimePasses(GIVEN_UP_ON_AFTER_SECONDS),
    TimePasses(FORGETS_A_LANGUAGE_AFTER_SECONDS - GIVEN_UP_ON_AFTER_SECONDS),
)
LEFT_AS_HAIKU_HANGS = (
    *(*SAID_AND_READ_IN_KOREAN, IsAnswered(READING, "fails", 0.0, 0)),
    *(Chooses("a", KHMER), Chooses("a", KOREAN), *A_LANGUAGE_IS_FORGOTTEN),
)
LEFT_WITH_MORE_TO_COME = (
    *(*SAID_AND_READ_IN_KOREAN, IsAnswered(INTO_KOREAN, "is translated", 0.0, 0)),
    *(IsSaid(ONE, WITH_MORE), Chooses("a", KHMER), *A_LANGUAGE_IS_FORGOTTEN, SettlesWithMore(ONE, WITH_MORE)),
)
ONLY_KHMER_WAITS = (
    *(Arrives("b"), Chooses("b", KHMER), IsSaid(ONE, WORDS), Leaves("b")),
    *(TimePasses(FORGETS_A_LANGUAGE_AFTER_SECONDS), Settles(ONE, WORDS), IsAnswered(READING, "fails", 0.0, 0)),
    *(Arrives("a"), Chooses("a", KOREAN), Arrives("b"), Chooses("b", KHMER)),
)
THE_FIRST_IS_SAID_AFTER_THE_SECOND = (
    *(Arrives("a"), Chooses("a", ENGLISH), IsSaid(ONE, WORDS), IsSaid(TWO, "point 2")),
    *(Goes(ONE), IsSaid(ONE, WITH_MORE), Arrives("b")),
)
TWO_PEOPLE_ARE_REMEMBERED = (
    *(Arrives("a"), Chooses("a", ENGLISH)),
    *(IsSaid(ONE, WORDS), Settles(ONE, WORDS), IsSaid(TWO, "point 2"), Settles(TWO, "point 2")),
    *(Names("a", ONE, "Ann", remember=True), Names("a", TWO, "Bob", remember=True)),
)

SAYINGS, TAPS = (IsSaid, Settles, SettlesWithMore, Goes), (Arrives, Leaves, Chooses, Names, EndsIt)
EVERY_EVENT = frozenset((*SAYINGS, *TAPS, IsAnswered, TimePasses, CreditsAre, FrontDeskEndsIt))
EVERY_ANSWER = frozenset(
    {
        *((ReadingOf, how) for how in ("confirms the words", "finds other words", "finds no words", "fails")),
        *((JudgingOf, how) for how in ("is judged", "fails")),
        *((TranslationOf, how) for how in ("is translated", "fails")),
        *((KeepingOf, how) for how in ("is kept", "was renamed elsewhere", "fails")),
        *((Forgetting, how) for how in ("is forgotten", "fails")),
    }
)


@dataclass(frozen=True)
class Turn:
    words: str
    stands: Literal["being said", "being looked into", "as it stays"]


class Sentences:
    def __init__(self) -> None:
        self.now: dict[TurnId, Turn] = {}
        self.settled_as: dict[TurnId, str] = {}
        self.anything_was_said = False
        self._looked_into: list[Asked] = []

    @property
    def still_changing(self) -> AbstractSet[TurnId]:
        return {turn for turn, now in self.now.items() if now.stands != "as it stays"}

    def are_looked_into(self, asked: Asked) -> None:
        self._looked_into.append(asked)

    def follow(self, moment: Moment) -> Sequence[TurnId]:
        match moment.event:
            case IsSaid(turn) | Settles(turn) | SettlesWithMore(turn) | Goes(turn):
                return self._becomes(turn, self._as_said(moment.event))
            case IsAnswered() if moment.answered in self._looked_into:
                return self._is_found(moment.event)
            case TimePasses():
                return self._left_as_heard(moment.asked)
            case (
                IsAnswered() | CreditsAre() | FrontDeskEndsIt() | Arrives() | Leaves() | Chooses() | Names() | EndsIt()
            ):
                return []

    def _as_said(self, event: IsSaid | Settles | SettlesWithMore | Goes) -> Turn | None:
        match event:
            case IsSaid(words=words):
                self.anything_was_said = True
                return Turn(words, "being said")
            case Settles(words=words) | SettlesWithMore(words=words):
                self.settled_as[event.turn] = words
                return Turn(words, "being looked into")
            case Goes():
                return None

    def _left_as_heard(self, asked: Sequence[Asked]) -> Sequence[TurnId]:
        late = [each for each in self._looked_into if each in asked and each.seconds >= GIVEN_UP_ON_AFTER_SECONDS]
        turns = [each.question.turn for each in late if isinstance(each.question, ReadingOf)]
        left = [turn for turn in turns if self.now[turn].stands != "as it stays"]
        for turn in left:
            self.now[turn] = replace(self.now[turn], stands="as it stays")
        return left

    def _is_found(self, answer: IsAnswered) -> Sequence[TurnId]:
        question, how = answer.question, answer.how
        assert isinstance(question, ReadingOf | JudgingOf), "only a sentence is looked into"
        if how in {"confirms the words", "finds other words"}:
            return []
        if how == "finds no words":
            return self._becomes(question.turn, None)
        if how == "fails":
            return self._becomes(question.turn, replace(self.now[question.turn], stands="as it stays"))
        self.settled_as[question.turn] = question.words
        return self._becomes(question.turn, Turn(question.words, "as it stays"))

    def _becomes(self, turn: TurnId, now: Turn | None) -> Sequence[TurnId]:
        if now is None:
            del self.now[turn]
            self.settled_as.pop(turn, None)
        else:
            self.now[turn] = now
        self._looked_into = [asked for asked in self._looked_into if _turn_of(asked) != turn]
        return [turn]

    def check_that_each_settles(self, asked: Sequence[Asked]) -> None:
        looked_into = {_turn_of(each) for each in self._looked_into if each in asked}
        for turn, now in self.now.items():
            assert now.stands in {"being said", "as it stays"} or turn in looked_into, f"{turn} never settles"


@dataclass(frozen=True)
class Translation:
    asked: Asked
    words: str
    came_to_nothing: bool = False


class Translations:
    def __init__(self, sentences: Sentences) -> None:
        self._sentences = sentences
        self._latest: dict[tuple[Language, TurnId], Translation] = {}
        self._came: dict[tuple[Language, TurnId], str] = {}
        self._followed_in: set[tuple[Language, TurnId]] = set()
        self._wanted_on: set[tuple[Language, TurnId]] = set()

    def follow(self, turn: TurnId, *, read: AbstractSet[Language], went_on: bool) -> None:
        now = self._sentences.now.get(turn)
        if now is None:
            self._latest = {key: latest for key, latest in self._latest.items() if key[1] != turn}
            self._came = {key: words for key, words in self._came.items() if key[1] != turn}
            self._followed_in = {key for key in self._followed_in if key[1] != turn}
            return
        self._followed_in |= {(language, turn) for language in read}
        if now.stands != "being said":
            came = {key for key, words in self._came.items() if key[1] == turn and words == now.words}
            self._latest = {key: latest for key, latest in self._latest.items() if key not in came}
        if went_on:
            self._wanted_on |= {key for key in self._latest if key[1] == turn}
        if now.stands != "being said" and (SPOKEN, turn) in self._followed_in:
            self._came[SPOKEN, turn] = now.words

    def is_asked(self, asked: Asked, *, of: TranslationOf) -> None:
        key, now = (of.into, of.turn), self._sentences.now[of.turn]
        latest = self._latest.get(key)
        assert now.stands != "being said", f"Haiku is asked about {of} while it is still being said"
        assert now.words == of.words, f"Haiku is asked about {of}, where {now.words} was said"
        assert self._came.get(key) != of.words, f"Haiku is asked for {of}, which came already"
        if latest is not None and latest.words == of.words:
            assert latest.came_to_nothing, f"Haiku is asked for {of} twice at once"
            assert key in self._wanted_on, f"Haiku is asked again for {of}, given up on already"
        self._latest[key] = Translation(asked, of.words)
        self._wanted_on.discard(key)

    def come(self, of: TranslationOf) -> None:
        latest, now = self._latest.get((of.into, of.turn)), self._sentences.now.get(of.turn)
        if latest is None or now is None or latest.words != of.words:
            return
        if self._came.get((of.into, of.turn), "") != self._sentences.settled_as.get(of.turn):
            self._came[of.into, of.turn] = of.words

    def fail(self, asked: Asked) -> None:
        for key, latest in self._latest.items():
            if latest.asked is asked and self._came.get(key) != latest.words:
                self._comes_to_nothing(key, replace(latest, came_to_nothing=True))

    def are_waited_for(self, asked: Sequence[Asked]) -> None:
        for key, latest in self._latest.items():
            is_late = latest.asked in asked and latest.asked.seconds >= GIVEN_UP_ON_AFTER_SECONDS
            if is_late and not latest.came_to_nothing and self._came.get(key) != latest.words:
                self._comes_to_nothing(key, replace(latest, came_to_nothing=True))

    def _comes_to_nothing(self, key: tuple[Language, TurnId], latest: Translation) -> None:
        self._latest[key] = latest
        if key not in self._wanted_on:
            self._came.pop(key, None)

    def are_wanted_again(self, language: Language) -> None:
        self._wanted_on |= {key for key, each in self._latest.items() if key[0] == language and each.came_to_nothing}

    def are_followed(self, turns: AbstractSet[TurnId], *, into: Language) -> None:
        self._followed_in |= {(into, turn) for turn in turns}
        if into == SPOKEN:
            now = self._sentences.now
            self._came |= {(SPOKEN, turn): now[turn].words for turn in turns if now[turn].stands != "being said"}

    def known_in(self, language: Language) -> AbstractSet[TurnId]:
        return {turn for into, turn in self._followed_in if into == language}

    def coming_in(self, language: Language) -> AbstractSet[TurnId]:
        return {
            turn
            for (into, turn), latest in self._latest.items()
            if into == language and not latest.came_to_nothing and self._sentences.now[turn].stands != "being said"
            if self._stands(turn, language) == "on_its_way"
        }

    def is_left_unfinished(self, turn: TurnId, *, into: Language, is_over: bool) -> bool:
        now = self._sentences.now[turn]
        return (into, turn) in self._followed_in and (
            (now.stands != "as it stays" and not is_over) or self._stands(turn, into) != "written"
        )

    def bubble(self, turn: TurnId, language: Language, *, is_over: bool) -> Bubble | None:
        is_asked_for = self._stands(turn, language) is not None
        return self.words_kept(turn, language, is_over=is_over) if is_asked_for or is_over else None

    def words_kept(self, turn: TurnId, language: Language, *, is_over: bool) -> Bubble | None:
        now, stands = self._sentences.now.get(turn), self._stands(turn, language)
        if now is None:
            return None
        came = now.words if language == SPOKEN and now.stands != "being said" else self._came.get((language, turn))
        if is_over:
            stands = "written" if stands == "written" else "not_captioned"
        progress = "on_its_way" if stands is None or (now.stands != "as it stays" and not is_over) else stands
        if came is None:
            return Bubble(turn, "", now.words, progress)
        caption = _with_more(came if language == SPOKEN else translated(came, into=language), now=now.words, of=came)
        return Bubble(turn, caption, None if language == SPOKEN else now.words, progress)

    def _stands(self, turn: TurnId, language: Language) -> Progress | None:
        now, latest = self._sentences.now.get(turn), self._latest.get((language, turn))
        if now is None or now.stands == "being said":
            return "on_its_way"
        if language == SPOKEN or self._came.get((language, turn)) == now.words:
            return "written"
        if latest is None or latest.words != now.words:
            return None
        if not latest.came_to_nothing:
            return "on_its_way"
        return None if (language, turn) in self._wanted_on else "not_captioned"


class Reader:
    def __init__(self, phone: PlayedPhone) -> None:
        self.phone = phone
        self.language: Language | None = None
        self.is_new = False
        self.shown: Mapping[TurnId, Bubble] = {}
        self._due: set[TurnId] = set()
        self._awaits: set[TurnId] = set()
        self._still_reads_in: dict[TurnId, Language] = {}

    def follows(self, turn: TurnId, *, is_gone: bool) -> None:
        if is_gone:
            self._due.discard(turn)
            self._awaits.discard(turn)
            self._still_reads_in.pop(turn, None)
        elif self.language is not None:
            self._due.add(turn)
            self._awaits.add(turn)

    def begins(self, language: Language, due: AbstractSet[TurnId]) -> None:
        self.language, self.is_new, self._due = language, True, {*due}

    def changes_to(self, language: Language, translations: Translations, *, is_over: bool) -> None:
        assert self.language is not None, "a reader changes from one language to another"
        unfinished = {turn for turn, bubble in self.shown.items() if bubble.progress != "written"}
        still_to_come = {
            turn for turn in self.shown if translations.is_left_unfinished(turn, into=language, is_over=is_over)
        }
        self._awaits = unfinished | still_to_come | (self._awaits & self._still_reads_in.keys())
        self._still_reads_in = dict.fromkeys(self.shown, self.language) | self._still_reads_in
        self.language = language

    def check(self, translations: Translations, *, is_over: bool) -> None:
        shown_before, self.shown = self.shown, {bubble.id: bubble for bubble in self.phone.screen.bubbles}
        assert self._due <= self.shown.keys(), f"{self.phone.audio_key} never sees a sentence it waits for"
        for bubble in self.shown.values():
            assert self.language is not None, f"{self.phone.audio_key} reads before it has chosen a language"
            wanted = translations.bubble(bubble.id, self.language, is_over=is_over)
            before = self._before(bubble.id, translations, is_over=is_over)
            translations.are_followed({bubble.id} if self.waits_for(bubble.id) else set(), into=self.language)
            self._check_bubble(bubble, wanted=wanted, before=before)
            if bubble == wanted and before is not None:
                is_lost = shown_before.get(bubble.id) == before and _is_better(before, than=wanted)
                assert not is_lost, f"{before} is lost to {wanted}"

    def waits_for(self, turn: TurnId) -> bool:
        is_shown = any(turn == bubble.id for bubble in self.phone.screen.bubbles)
        return turn in self._awaits or (is_shown and turn not in self._still_reads_in)

    def _before(self, turn: TurnId, translations: Translations, *, is_over: bool) -> Bubble | None:
        read_in = self._still_reads_in.get(turn)
        return None if read_in is None else translations.words_kept(turn, read_in, is_over=is_over)

    def _check_bubble(self, bubble: Bubble, *, wanted: Bubble | None, before: Bubble | None) -> None:
        name = self.phone.audio_key
        assert bubble in {wanted, before}, f"{name} reads {bubble}, not {wanted} or {before}"
        if bubble == wanted:
            self._still_reads_in.pop(bubble.id, None)
            return
        if bubble.progress == "written" and bubble.id not in self._awaits:
            return
        assert wanted is not None, f"{name} is left with {bubble}, and nobody is asked for more"
        assert _is_better(bubble, than=wanted), f"{name} still reads {bubble}, not {wanted}"


class NamesGiven:
    def __init__(self) -> None:
        self._to_be_kept: str | None = None
        self._named: set[TurnId] = set()

    def is_given(self, event: Names, phones: Mapping[str, PlayedPhone]) -> None:
        self._to_be_kept = event.name if event.remember else None
        self._named.add(event.turn)
        for phone in phones.values():
            assert _name_over(phone, event.turn) == event.name, f"{phone.audio_key} doesn't read a name just given"

    def changed_elsewhere(self, question: Question, phones: Mapping[str, PlayedPhone]) -> None:
        if question == KeepingOf(self._to_be_kept or "") and len(self._named) == 1:
            (turn,) = self._named
            for phone in phones.values():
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
        self._unread_seconds: dict[Language, float] = {}
        self._empty_seconds = 0.0
        self._credits_low = False
        self._is_over = False

    def sees(self, moment: Moment) -> None:
        self._takes_in_what_was_said(moment)
        self._takes_in_what_was_done(moment)
        self._takes_in_an_answer(moment)
        for asked in moment.asked:
            if asked not in self._asked:
                self._is_asked(asked)
        self._asked = moment.asked
        self._check(moment)

    def sees_all_go_well(self, moment: Moment) -> None:
        assert len(moment.asked) == 0, "the session still asks, though all it asked is answered"
        assert moment.names_kept is not None, "a voice is never saved"
        self._names.check_that_all_are_kept(moment.names_kept)

    def _takes_in_what_was_said(self, moment: Moment) -> None:
        read = {language for language in LANGUAGES if self._is_read(language)}
        went_on = isinstance(moment.event, IsSaid | Settles | SettlesWithMore)
        if isinstance(moment.event, Names):
            self._names.is_given(moment.event, moment.phones)
        for turn in self._sentences.follow(moment):
            self._translations.follow(turn, read=read, went_on=went_on)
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
                self._is_over |= moment.event in {EndsIt(HOST), FrontDeskEndsIt()}
            case CreditsAre(low):
                self._credits_low = low
            case TimePasses(seconds):
                self._translations.are_waited_for(moment.asked)
                self._time_passes(seconds)
            case IsSaid() | Settles() | SettlesWithMore() | Goes() | IsAnswered() | Names():
                pass

    def _takes_in_an_answer(self, moment: Moment) -> None:
        if moment.answered is not None and isinstance(moment.event, IsAnswered):
            if moment.event.how == "is translated" and isinstance(moment.event.question, TranslationOf):
                self._translations.come(moment.event.question)
            elif moment.event.how == "fails":
                self._translations.fail(moment.answered)
            elif moment.event.how == "was renamed elsewhere":
                self._names.changed_elsewhere(moment.event.question, moment.phones)

    def _time_passes(self, seconds: float) -> None:
        unread = {language: since + seconds for language, since in self._unread_seconds.items()}
        self._unread_seconds = {
            each: since for each, since in unread.items() if since < FORGETS_A_LANGUAGE_AFTER_SECONDS
        }
        if not self._readers:
            self._empty_seconds += seconds
            self._is_over |= self._empty_seconds >= ENDS_LEFT_EMPTY_SECONDS

    def _is_read(self, language: Language) -> bool:
        return language in self._unread_seconds or any(each.language == language for each in self._readers.values())

    def _reads_no_more(self, language: Language | None) -> None:
        if language is not None and not self._is_read(language):
            self._unread_seconds[language] = 0.0

    def _chooses(self, name: str, *, language: Language) -> None:
        reader = self._readers[name]
        before = reader.language
        if not self._is_read(language):
            self._translations.are_wanted_again(language)
        if before is None or not self._is_read(language):
            coming = {
                turn for other in LANGUAGES if self._is_read(other) for turn in self._translations.coming_in(other)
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
                is_wanted = any(reader.waits_for(translation.turn) for reader in readers)
                was_just_left = translation.into in self._unread_seconds
                assert is_wanted or was_just_left, f"Haiku is asked for {translation}, which nobody waits for"
                self._translations.is_asked(asked, of=translation)
            case KeepingOf() | Forgetting():
                pass

    def _check(self, moment: Moment) -> None:
        assert moment.is_over == self._is_over, "the session goes on" if self._is_over else "it ended for no reason"
        if not self._is_over:
            self._sentences.check_that_each_settles(moment.asked)
        for name, reader in self._readers.items():
            self._check_what_is_told(name, reader)
            reader.check(self._translations, is_over=self._is_over)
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
        credits_are = HostsCredits(self._credits_low) if name == HOST else None
        assert told.get(PeopleHere) == here, f"{name} was last told {told.get(PeopleHere)}, not {here}"
        assert told.get(CaughtUp) == caught_up, f"{name} was last told {told.get(CaughtUp)}, not {caught_up}"
        assert told.get(HostsCredits) == credits_are, f"{name} was last told {told.get(HostsCredits)}"
        assert reader.phone.screen.ended == self._is_over, f"{name} isn't told how the session stands"

    def _check_the_order(self, newcomer: Reader) -> None:
        for name in self._from_the_start:
            theirs = [turn for turn in self._readers[name].shown if turn in newcomer.shown]
            newcomers = [turn for turn in newcomer.shown if turn in self._readers[name].shown]
            assert theirs == newcomers, f"{newcomer.phone.audio_key} reads the turns in another order than {name}"


def _is_better(before: Bubble, *, than: Bubble) -> bool:
    if before.progress == "written":
        return than.progress != "written"
    return bool(before.caption) and not than.caption and than.progress == before.progress


def _with_more(words: str, *, now: str, of: str) -> str:
    return " ".join([words, *now.split()[len(of.split()) :]])


def _turn_of(asked: Asked) -> TurnId | None:
    return None if isinstance(asked.question, KeepingOf | Forgetting) else asked.question.turn


def _name_over(phone: PlayedPhone, turn: TurnId) -> str | None:
    voice = phone.screen.said_by.get(turn)
    return None if voice is None else phone.screen.names.get(voice)


@pytest.mark.parametrize(
    ("cast", "begins", "steps"),
    [
        (TWO_READERS, (), 5),
        (TWO_READERS, SAID_AND_READ_IN_KOREAN, 3),
        (TWO_READERS, PAUSED_WHILE_BEING_TRANSLATED, 2),
        (TWO_READERS, READ_BEFORE_MORE_WAS_SAID, 2),
        (TWO_READERS, KOREAN_FAILED_AND_WAS_LEFT, 3),
        (TWO_READERS, LEFT_AS_HAIKU_HANGS, 2),
        (TWO_READERS, LEFT_WITH_MORE_TO_COME, 2),
        (TWO_READERS, ONLY_KHMER_WAITS, 3),
        (TWO_SENTENCES, THE_FIRST_IS_SAID_AFTER_THE_SECOND, 2),
    ],
)
def test_no_short_order_of_events_leaves_a_phone_behind(cast: Cast, begins: Sequence[Event], steps: int) -> None:
    tried = every_order(cast, WhatIsOwed, begins=begins, steps=steps)

    assert {IsSaid, Settles, IsAnswered, TimePasses, Chooses, Leaves} <= tried.events


def test_no_long_order_of_events_leaves_a_phone_behind_or_loses_a_name() -> None:
    any_start = random_orders(EVERYONE, WhatIsOwed, begins=(), seeds=range(2500))
    two_remembered = random_orders(EVERYONE, WhatIsOwed, begins=TWO_PEOPLE_ARE_REMEMBERED, seeds=range(500))

    assert any_start.events | two_remembered.events == EVERY_EVENT
    assert any_start.answers | two_remembered.answers == EVERY_ANSWER
