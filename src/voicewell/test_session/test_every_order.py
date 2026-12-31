from collections.abc import Sequence
from dataclasses import replace

import pytest

from voicewell.session.ids import PhraseId, TurnId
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
    Names,
    ReadingOf,
    Settles,
    TimePasses,
    TranslationOf,
    every_order,
    random_orders,
)
from voicewell.test_session.what_is_owed import FORGETS_A_LANGUAGE_AFTER_SECONDS, GIVEN_UP_ON_AFTER_SECONDS, WhatIsOwed

LANGUAGES = ENGLISH, KOREAN, KHMER = SPEAKABLE
TWO_READERS = Cast(speakers=1, phrases=2, phones=("a", "b"), languages=LANGUAGES, names=(), translated=True)
ONE_PHRASE = replace(TWO_READERS, phrases=1)
TWO_SENTENCES = Cast(speakers=2, phrases=3, phones=("a", "b"), languages=(ENGLISH, KOREAN), names=(), translated=True)
EVERYONE = Cast(
    speakers=2, phrases=5, phones=("a", "b", "c"), languages=LANGUAGES, names=("Ann", "Bob"), translated=True
)
LONG_TURNS = replace(TWO_READERS, phrase_seconds=9.0)

ONE, TWO, WORDS, MORE = PhraseId(1), PhraseId(2), "point 1", "point 2"
READING, JUDGING, INTO_KOREAN = ReadingOf(ONE, WORDS), JudgingOf(ONE, "Point 1."), TranslationOf(WORDS, KOREAN)

SAID_AND_READ_IN_KOREAN = (Arrives("a"), Chooses("a", KOREAN), IsSaid(ONE, WORDS), Settles(ONE, WORDS))
PAUSED_WHILE_BEING_TRANSLATED = (*SAID_AND_READ_IN_KOREAN, IsSaid(TWO, MORE, ONE), Goes(TWO))
READ_BEFORE_MORE_WAS_SAID = (
    *SAID_AND_READ_IN_KOREAN,
    IsAnswered(INTO_KOREAN, "is translated", 0.0, 0),
    IsSaid(TWO, MORE, ONE),
    Settles(TWO, MORE, ONE),
)
GOES_ON_AFTER_A_LONG_TURN = (
    *(Arrives("a"), Chooses("a", KOREAN), IsSaid(ONE, WORDS)),
    *(Settles(ONE, WORDS, seconds=LONG_TURNS.phrase_seconds), IsSaid(TWO, MORE, ONE)),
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
TWO_PEOPLE_ARE_REMEMBERED = (
    *(Arrives("a"), Chooses("a", ENGLISH)),
    *(IsSaid(ONE, WORDS), Settles(ONE, WORDS), IsSaid(TWO, MORE), Settles(TWO, MORE)),
    *(Names("a", TurnId(1), "Ann", remember=True), Names("a", TurnId(2), "Bob", remember=True)),
)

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
        (ONE_PHRASE, (), 5),
        (TWO_READERS, (), 4),
        (TWO_READERS, SAID_AND_READ_IN_KOREAN, 3),
        (TWO_READERS, PAUSED_WHILE_BEING_TRANSLATED, 2),
        (TWO_READERS, READ_BEFORE_MORE_WAS_SAID, 2),
        (TWO_READERS, KOREAN_FAILED_AND_WAS_LEFT, 3),
        (TWO_READERS, LEFT_AS_HAIKU_HANGS, 2),
        (TWO_READERS, LEFT_WITH_MORE_TO_COME, 2),
        (TWO_READERS, ONLY_KHMER_WAITS, 3),
        (TWO_SENTENCES, THE_FIRST_IS_SAID_AFTER_THE_SECOND, 2),
        (LONG_TURNS, GOES_ON_AFTER_A_LONG_TURN, 3),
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
