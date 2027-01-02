from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

import pytest
from searched import seeds, tries

from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.messages import Bubble, CaughtUp, HostsCredits, PeopleHere, plain
from voicewell.shared.languages import SPEAKABLE
from voicewell.test_session.played_orders import (
    Arrives,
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
    ReadingOf,
    Settles,
    TimePasses,
    TranslationOf,
    every_order,
    phrases_in,
    random_orders,
)
from voicewell.test_session.what_is_owed import (
    FORGETS_A_LANGUAGE_AFTER_SECONDS,
    GIVEN_UP_ON_AFTER_SECONDS,
    Owed,
    OwedToReader,
    WhatIsOwed,
)

LANGUAGES = ENGLISH, KOREAN, KHMER = SPEAKABLE
TWO_READERS = Cast(speakers=1, phrases=2, phones=("a", "b"), languages=LANGUAGES, names=(), translated=True)
ONE_PHRASE = replace(TWO_READERS, phrases=1)
TWO_SENTENCES = Cast(speakers=2, phrases=3, phones=("a", "b"), languages=(ENGLISH, KOREAN), names=(), translated=True)
EVERYONE = Cast(
    speakers=2, phrases=5, phones=("a", "b", "c"), languages=LANGUAGES, names=("Ann", "Bob"), translated=True
)
ONE_LONG_SENTENCE = replace(TWO_READERS, phrases=3)
LONG_TURNS, LONGEST_TURNS = replace(TWO_READERS, phrase_seconds=9.0), replace(TWO_READERS, phrase_seconds=21.0)

ONE, TWO, THREE = PhraseId(1), PhraseId(2), PhraseId(3)
WORDS, MORE, STILL_MORE = "point 1", "point 2", "point 3"
READING, JUDGING, INTO_KOREAN = ReadingOf(ONE, WORDS), JudgingOf(ONE, "Point 1."), TranslationOf(WORDS, KOREAN)

READ_IN_KOREAN = (Arrives("a"), Chooses("a", KOREAN), IsSaid(ONE, WORDS))
SAID_AND_READ_IN_KOREAN = (*READ_IN_KOREAN, Settles(ONE, WORDS))
PAUSED_WHILE_BEING_TRANSLATED = (*SAID_AND_READ_IN_KOREAN, IsSaid(TWO, MORE, ONE), Goes(TWO))
READ_BEFORE_MORE_WAS_SAID = (
    *SAID_AND_READ_IN_KOREAN,
    IsAnswered(INTO_KOREAN, "is translated", 0.0, 0),
    IsSaid(TWO, MORE, ONE),
    Settles(TWO, MORE, ONE),
)
GOES_ON_AFTER_A_LONG_TURN, GOES_ON_AFTER_THE_LONGEST_TURN = (
    (*READ_IN_KOREAN, Settles(ONE, WORDS, seconds=cast.phrase_seconds), IsSaid(TWO, MORE, ONE))
    for cast in (LONG_TURNS, LONGEST_TURNS)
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
    *(IsSaid(TWO, MORE, ONE), Chooses("a", KHMER), *A_LANGUAGE_IS_FORGOTTEN, Settles(TWO, MORE, ONE)),
)
ONLY_KHMER_WAITS = (
    *(Arrives("b"), Chooses("b", KHMER), IsSaid(ONE, WORDS), Leaves("b")),
    *(TimePasses(FORGETS_A_LANGUAGE_AFTER_SECONDS), Settles(ONE, WORDS), IsAnswered(READING, "fails", 0.0, 0)),
    *(Arrives("a"), Chooses("a", KOREAN), Arrives("b"), Chooses("b", KHMER)),
)
THE_FIRST_IS_SAID_AFTER_THE_SECOND = (
    *(Arrives("a"), Chooses("a", ENGLISH), IsSaid(ONE, WORDS), IsSaid(TWO, MORE)),
    *(Goes(ONE), IsSaid(ONE, f"{WORDS} and more"), Arrives("b")),
)
A_LATER_READING_IS_JUDGED_FIRST = (
    *(*SAID_AND_READ_IN_KOREAN, IsAnswered(READING, "finds other words", 0.0, 0)),
    *(IsAnswered(JudgingOf(ONE, "joint 1"), "is judged", 0.0, 0), Settles(TWO, MORE, ONE)),
    *(IsAnswered(ReadingOf(TWO, "joint 1 point 2"), "finds other words", 0.0, 0), Settles(THREE, STILL_MORE, TWO)),
    IsAnswered(ReadingOf(THREE, "joint 1 point 2 point 3"), "confirms the words", 0.0, 0),
    IsAnswered(JudgingOf(THREE, "Point 3."), "is judged", 0.0, 0),
)
TWO_PEOPLE_ARE_REMEMBERED = (
    *(Arrives("a"), Chooses("a", ENGLISH)),
    *(IsSaid(ONE, WORDS), Settles(ONE, WORDS), IsSaid(TWO, MORE), Settles(TWO, MORE)),
    *(Names("a", TurnId(1), "Ann", remember=True), Names("a", TurnId(2), "Bob", remember=True)),
)

MOST_TRANSLATIONS_ASKED_AT_ONCE = 2

SAYINGS, TAPS = (IsSaid, Settles, Goes), (Arrives, Leaves, Chooses, Names, EndsIt)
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


@pytest.mark.parametrize(
    ("cast", "begins", "steps"),
    [
        (ONE_PHRASE, (), 4),
        (TWO_READERS, (), 3),
        (TWO_READERS, SAID_AND_READ_IN_KOREAN, 2),
        (TWO_READERS, PAUSED_WHILE_BEING_TRANSLATED, 2),
        (TWO_READERS, READ_BEFORE_MORE_WAS_SAID, 2),
        (TWO_READERS, KOREAN_FAILED_AND_WAS_LEFT, 2),
        (TWO_READERS, LEFT_AS_HAIKU_HANGS, 2),
        (TWO_READERS, LEFT_WITH_MORE_TO_COME, 2),
        (TWO_READERS, ONLY_KHMER_WAITS, 2),
        (ONE_LONG_SENTENCE, A_LATER_READING_IS_JUDGED_FIRST, 1),
        (TWO_SENTENCES, THE_FIRST_IS_SAID_AFTER_THE_SECOND, 2),
        (LONG_TURNS, GOES_ON_AFTER_A_LONG_TURN, 2),
        (LONGEST_TURNS, GOES_ON_AFTER_THE_LONGEST_TURN, 2),
    ],
)
def test_no_short_order_of_events_leaves_a_phone_behind(cast: Cast, begins: Sequence[Event], steps: int) -> None:
    tried = every_order(cast, EveryoneGetsTheirDue, begins=begins, steps=tries(steps, nightly=steps + 1))

    assert {IsSaid, Settles, IsAnswered, TimePasses, Chooses, Leaves} <= tried.events


def test_no_long_order_of_events_leaves_a_phone_behind_or_loses_a_name() -> None:
    any_start = random_orders(EVERYONE, EveryoneGetsTheirDue, begins=(), seeds=seeds(600, nightly=5000))
    two_remembered = random_orders(
        EVERYONE, EveryoneGetsTheirDue, begins=TWO_PEOPLE_ARE_REMEMBERED, seeds=seeds(150, nightly=1000)
    )

    assert any_start.events | two_remembered.events == EVERY_EVENT
    assert any_start.answers | two_remembered.answers == EVERY_ANSWER


class EveryoneGetsTheirDue:
    def __init__(self) -> None:
        self._what_is_owed = WhatIsOwed()
        self._name_to_keep: str | None = None

    def sees(self, moment: Moment) -> None:
        owed = self._what_is_owed.after(moment)
        self._name_to_keep = owed.name_to_keep
        assert moment.is_over == owed.is_over, "the session goes on" if owed.is_over else "it ended for no reason"
        _asks_only_what_it_needs(moment, owed)
        for name, phone in moment.phones.items():
            _is_told_how_things_stand(phone, owed, is_host=name == owed.host)
            _reads_what_was_said(phone, owed.readers[name])
        _all_agree_on_who_said_what(moment, owed)
        if owed.newcomer is not None:
            _reads_all_in_the_order_the_others_do(moment, owed, newcomer=moment.phones[owed.newcomer])

    def sees_all_go_well(self, moment: Moment) -> None:
        assert not moment.asked, "the session still asks, though all it asked is answered"
        assert moment.all_saved, "a voice is never saved"
        assert self._name_to_keep in {None, *moment.names_kept}, f"the name {self._name_to_keep} is never kept"


def _asks_only_what_it_needs(moment: Moment, owed: Owed) -> None:
    asked = [each for each in owed.newly_asked if not isinstance(each, KeepingOf | Forgetting)]
    assert set(asked) <= owed.may_be_asked, f"{asked} is asked, where only {owed.may_be_asked} is worth asking"
    assert len(set(asked)) == len(asked), f"the same is asked twice at once: {asked}"
    assert not owed.left_waiting, f"Phrases {owed.left_waiting} never settle"
    translations = [each.question for each in moment.asked if isinstance(each.question, TranslationOf)]
    at_once = Counter((each.into, min(phrases_in(each.words))) for each in translations)
    most = max(at_once.values(), default=0)
    assert most <= MOST_TRANSLATIONS_ASKED_AT_ONCE, f"what a newer question replaced is still asked: {translations}"


def _is_told_how_things_stand(phone: PlayedPhone, owed: Owed, *, is_host: bool) -> None:
    told = phone.last_told
    assert told.get(PeopleHere) == PeopleHere(len(owed.readers))
    assert told.get(CaughtUp) == (None if phone.language is None else CaughtUp())
    assert told.get(HostsCredits) == (HostsCredits(owed.credits_low) if is_host else None)
    assert phone.screen.ended == owed.is_over, f"{phone.audio_key} isn't told how the session stands"


def _reads_what_was_said(phone: PlayedPhone, owed: OwedToReader) -> None:
    shown = {bubble.id: bubble for bubble in phone.screen.bubbles}
    assert owed.due <= shown.keys(), f"{phone.audio_key} never sees a Turn it waits for"
    for turn, bubble in shown.items():
        assert bubble in owed.may_read[turn], f"{phone.audio_key} reads {bubble}, not one of {owed.may_read[turn]}"
    if owed.reads_on_from is not None and (now := shown.get(owed.reads_on_from.id)) is not None:
        assert _goes_on(now, before=owed.reads_on_from), f"{phone.audio_key} loses words of {owed.reads_on_from}: {now}"


def _goes_on(now: Bubble, *, before: Bubble) -> bool:
    return plain(now.caption).startswith(plain(before.caption)) and plain(now.heard or ()).startswith(
        plain(before.heard or ())
    )


def _all_agree_on_who_said_what(moment: Moment, owed: Owed) -> None:
    phones = moment.phones.values()
    for turn in {bubble.id for phone in phones for bubble in phone.screen.bubbles}:
        seen_by = [phone for phone in phones if any(turn == bubble.id for bubble in phone.screen.bubbles)]
        told = {(phone.screen.said_by.get(turn), _name_over(turn, phone)) for phone in seen_by}
        assert len(told) == 1, f"two Phones disagree on who said Turn {turn}"
    for turn, names in owed.names.items():
        read = {_name_over(turn, phone) for phone in phones}
        assert read <= names, f"{read} is read over Turn {turn}, not {names}"


def _name_over(turn: TurnId, phone: PlayedPhone) -> str | None:
    voice = phone.screen.said_by.get(turn)
    return None if voice is None else phone.screen.names.get(voice)


def _reads_all_in_the_order_the_others_do(moment: Moment, owed: Owed, *, newcomer: PlayedPhone) -> None:
    read = [bubble.id for bubble in newcomer.screen.bubbles]
    assert newcomer.read_as_it_caught_up == len(read), f"{newcomer.audio_key} caught up before it had read all"
    for name in owed.from_the_start:
        others = [bubble.id for bubble in moment.phones[name].screen.bubbles]
        both = {*read} & {*others}
        in_order = [turn for turn in others if turn in both]
        assert [turn for turn in read if turn in both] == in_order, f"{newcomer.audio_key} reads in another order"
