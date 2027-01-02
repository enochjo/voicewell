from collections import Counter
from collections.abc import Mapping, MutableMapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from functools import partial
from typing import Literal

import pytest
from searched import seeds

from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.messages import plain
from voicewell.shared.languages import LanguageCode, SpokenLanguage
from voicewell.test_session.played_orders import (
    KOREAN_FOR,
    MADE_UP,
    NUMBERED,
    SPOKEN,
    Arrives,
    Cast,
    Chooses,
    CreditsAre,
    EndsIt,
    Event,
    FrontDeskEndsIt,
    Goes,
    IsAnswered,
    IsSaid,
    Leaves,
    Moment,
    Names,
    ReadingOf,
    Settles,
    TimePasses,
    random_orders,
)

SPOKEN_TOO: SpokenLanguage = "kor_Hang"
READS_NEITHER: LanguageCode = "khm_Khmr"
IN_EITHER_LANGUAGE = ((SPOKEN, None), (SPOKEN_TOO, None), (SPOKEN_TOO, SPOKEN), (SPOKEN, SPOKEN_TOO))
LONG_TALK = Cast(
    speakers=2,
    phrases=7,
    phones=("a",),
    languages=(READS_NEITHER,),
    names=(),
    translated=True,
    phrase_seconds=7.0,
    pause_seconds=0.2,
    says=("point place", "point place and"),
    phones_stay=True,
)
TWO_LANGUAGES = replace(LONG_TALK, phrase_seconds=3.0, speaks=IN_EITHER_LANGUAGE)
LONG_TALK_IN_TWO_LANGUAGES = replace(LONG_TALK, speaks=IN_EITHER_LANGUAGE)
WITHOUT_A_TRANSLATOR = replace(
    LONG_TALK,
    speakers=1,
    translated=False,
    says=("point place and", "point. place"),
    speaks=((SPOKEN, SPOKEN_TOO), (SPOKEN_TOO, SPOKEN)),
)
SOMEONE_READS = (Arrives("a"), Chooses("a", READS_NEITHER))
ONE, TWO, THREE, FOUR = PhraseId(1), PhraseId(2), PhraseId(3), PhraseId(4)
FIRST, SECOND, THIRD = "point 1 place 1 and 1", "point 2 place 2", "point 3 place 3 and 3"
SOMEONE_HAS_TALKED_FOR_21_SECONDS = (
    *SOMEONE_READS,
    *(Settles(ONE, FIRST, seconds=7.0), IsAnswered(ReadingOf(ONE, FIRST), "fails", 0.0, 0)),
    *(Settles(TWO, SECOND, ONE, seconds=7.0), IsAnswered(ReadingOf(TWO, f"{FIRST} {SECOND}"), "fails", 0.0, 0)),
    Settles(THREE, THIRD, TWO, seconds=7.0),
    IsAnswered(ReadingOf(THREE, f"{FIRST} {SECOND} {THIRD}"), "confirms the words", 0.0, 0),
)
SOMEONE_TALKS_ON_IN_KOREAN = (
    *SOMEONE_READS,
    Settles(ONE, "요점 1. 장소 1", seconds=7.0, language=SPOKEN_TOO, or_else=SPOKEN),
    Settles(TWO, "요점 2 장소 2 또 2", ONE, seconds=7.0, language=SPOKEN_TOO, or_else=SPOKEN),
    IsSaid(THREE, "point 3. place 3", TWO),
    IsSaid(FOUR, "point 4 place 4 and 4", THREE),
)

ENGLISH_FOR: Mapping[str, str] = {korean: english for english, korean in KOREAN_FOR.items()}
ORDERS_IT_HAPPENS_IN = 15

type Happening = Literal[
    "goes on in a new Bubble",
    "a Phrase is parted",
    "a Phrase is read in another language",
    "a Phrase is parted as it settles in a language it fits less",
    "a Phrase settles before it is shown, and moves the one before",
]


@pytest.mark.parametrize(
    ("cast", "begins", "expected"),
    [
        (LONG_TALK, SOMEONE_HAS_TALKED_FOR_21_SECONDS, {"goes on in a new Bubble", "a Phrase is parted"}),
        (TWO_LANGUAGES, SOMEONE_READS, {"goes on in a new Bubble", "a Phrase is read in another language"}),
        (
            LONG_TALK_IN_TWO_LANGUAGES,
            SOMEONE_HAS_TALKED_FOR_21_SECONDS,
            {"goes on in a new Bubble", "a Phrase is parted", "a Phrase is read in another language"},
        ),
        (
            WITHOUT_A_TRANSLATOR,
            SOMEONE_TALKS_ON_IN_KOREAN,
            {
                "goes on in a new Bubble",
                "a Phrase is parted",
                "a Phrase is read in another language",
                "a Phrase is parted as it settles in a language it fits less",
                "a Phrase settles before it is shown, and moves the one before",
            },
        ),
    ],
    ids=["for long", "in two languages", "for long in two languages", "without a Translator"],
)
def test_who_talks_on_has_every_word_read_once_and_in_order(
    cast: Cast, begins: Sequence[Event], expected: AbstractSet[Happening]
) -> None:
    happened = Counter[Happening]()

    random_orders(cast, partial(EveryWordIsReadOnce, happened), begins=begins, seeds=seeds(300, nightly=2000))

    assert {each for each, orders in happened.items() if orders >= ORDERS_IT_HAPPENS_IN} == expected, f"{happened}"


@dataclass(frozen=True)
class _Said:
    words: Sequence[str]
    heard_in: Sequence[SpokenLanguage]
    is_live: bool


@dataclass(frozen=True)
class _Read:
    phrase: PhraseId
    word: str

    @property
    def in_english(self) -> str:
        return ENGLISH_FOR.get(self.word, self.word)

    @property
    def language(self) -> SpokenLanguage | None:
        if self.word == MADE_UP:
            return None
        return SPOKEN_TOO if self.word in ENGLISH_FOR else SPOKEN


type _Bubbles = Mapping[TurnId, Sequence[_Read]]


class EveryWordIsReadOnce:
    def __init__(self, happened: MutableMapping[Happening, int]) -> None:
        self._happened = happened
        self._happened_here = set[Happening]()
        self._speakers: dict[PhraseId, PhraseId] = {}
        self._said: dict[PhraseId, _Said] = {}
        self._read_in: dict[PhraseId, SpokenLanguage] = {}
        self._bubbles: _Bubbles = {}

    def sees(self, moment: Moment) -> None:
        said_before = dict(self._said)
        self._follow(moment)
        bubbles = _bubbles_read(moment)
        for speaker in set(self._speakers.values()):
            self._reads_each_word_once(bubbles, speaker)
        parted = {phrase for phrase in self._said if sum(phrase in _phrases_in(each) for each in bubbles.values()) > 1}
        for words in bubbles.values():
            self._is_one_persons_in_one_language(words, parted)
        if isinstance(moment.event, Settles):
            settled = moment.event.phrase
            as_it_settled = self._bubbles if any(each.is_live for each in said_before.values()) else bubbles
            self._is_read_in_the_likeliest_language(bubbles, settled, as_it_settled=as_it_settled)
        self._counts(bubbles, parted, event=moment.event, said_before=said_before)
        self._bubbles = bubbles

    def sees_all_go_well(self, moment: Moment) -> None:
        assert not moment.asked, "the session still asks, though all it asked is answered"
        unfinished = [each for each in moment.phones["a"].screen.bubbles if each.progress == "on_its_way"]
        assert not unfinished, f"{unfinished} are never finished"

    def _follow(self, moment: Moment) -> None:
        match moment.event:
            case IsSaid(phrase, words, before):
                self._is_heard(phrase, _Said(_english(words), (SPOKEN,), is_live=True), before=before)
            case Settles(phrase, words, before, _, language, or_else):
                heard_in = (language,) if or_else is None else (language, or_else)
                self._is_heard(phrase, _Said(_english(words), heard_in, is_live=False), before=before)
            case Goes(phrase) | IsAnswered(ReadingOf(phrase), "finds no words"):
                del self._said[phrase]
            case (
                IsAnswered()
                | TimePasses()
                | CreditsAre()
                | FrontDeskEndsIt()
                | Arrives()
                | Leaves()
                | Chooses()
                | Names()
                | EndsIt()
            ):
                pass

    def _is_heard(self, phrase: PhraseId, said: _Said, *, before: PhraseId | None) -> None:
        self._speakers[phrase] = phrase if before is None else self._speakers[before]
        self._said[phrase] = said

    def _reads_each_word_once(self, bubbles: _Bubbles, speaker: PhraseId) -> None:
        said = [
            (phrase, word)
            for phrase, each in sorted(self._said.items())
            if self._speakers[phrase] == speaker
            for word in each.words
        ]
        read = [each for words in bubbles.values() for each in words if self._speakers[each.phrase] == speaker]
        as_said = [
            (each.phrase, word if each.word == MADE_UP else each.in_english)
            for each, (_, word) in zip(read, said, strict=False)
        ]
        assert as_said == said, f"{said} was said, but what is read is {read}"
        assert len(read) == len(said), f"{said} was said, but what is read is {read}"

    def _is_one_persons_in_one_language(self, words: Sequence[_Read], parted: AbstractSet[PhraseId]) -> None:
        assert len({self._speakers[each.phrase] for each in words}) <= 1, f"two people share a Bubble: {words}"
        settled = [each for each in words if not self._said[each.phrase].is_live and each.phrase not in parted]
        assert any(
            all(each.language in {None, one} or one not in self._said[each.phrase].heard_in for each in settled)
            for one in (SPOKEN, SPOKEN_TOO)
        ), f"a Bubble is in two languages: {words}"

    def _is_read_in_the_likeliest_language(
        self, bubbles: _Bubbles, settled: PhraseId, *, as_it_settled: _Bubbles
    ) -> None:
        in_each = [_phrases_in(words) for words in as_it_settled.values()]
        others = [each for phrases in in_each for each in phrases if each != settled and not self._said[each].is_live]
        heard = [self._said[phrase].heard_in for phrase in (settled, *others)]
        fits = Counter(languages[0] for languages in heard)
        one_speaks = len({self._speakers[phrase] for phrase in (settled, *others)}) == 1
        if not one_speaks or any(len(each) == 1 for each in heard) or fits[SPOKEN] == fits[SPOKEN_TOO]:
            return
        likeliest = max(fits, key=lambda language: fits[language])
        read = [each for words in bubbles.values() for each in words if each.phrase == settled]
        assert {each.language for each in read} == {likeliest}, f"{read} is not read in {likeliest}, as {fits} fit"

    def _counts(
        self, bubbles: _Bubbles, parted: AbstractSet[PhraseId], *, event: Event, said_before: Mapping[PhraseId, _Said]
    ) -> None:
        speaks_in = [{self._speakers[phrase] for phrase in _phrases_in(words)} for words in bubbles.values()]
        read_in = {
            each.phrase: each.language
            for words in bubbles.values()
            for each in words
            if each.language is not None and not self._said[each.phrase].is_live
        }
        now = set[Happening]()
        if parted:
            now.add("a Phrase is parted")
        if len(speaks_in) > len({who for each in speaks_in for who in each}):
            now.add("goes on in a new Bubble")
        if any(self._read_in.get(phrase, language) != language for phrase, language in read_in.items()):
            now.add("a Phrase is read in another language")
        if isinstance(event, Settles):
            if event.phrase in parted and read_in.get(event.phrase) != event.language:
                now.add("a Phrase is parted as it settles in a language it fits less")
            last = event.carries_on
            if (
                event.phrase not in said_before
                and last in read_in
                and _in(bubbles, last).isdisjoint(_in(self._bubbles, last))
            ):
                now.add("a Phrase settles before it is shown, and moves the one before")
        self._read_in = read_in
        for each in now - self._happened_here:
            self._happened[each] = self._happened.get(each, 0) + 1
        self._happened_here |= now


def _phrases_in(words: Sequence[_Read]) -> AbstractSet[PhraseId]:
    return {each.phrase for each in words}


def _in(bubbles: _Bubbles, phrase: PhraseId) -> AbstractSet[TurnId]:
    return {bubble for bubble, words in bubbles.items() if phrase in _phrases_in(words)}


def _english(words: str) -> Sequence[str]:
    return [ENGLISH_FOR.get(word, word) for word, _ in NUMBERED.findall(words)]


def _bubbles_read(moment: Moment) -> _Bubbles:
    return {
        bubble.id: [
            _Read(PhraseId(int(phrase)), word.lower())
            for word, phrase in NUMBERED.findall(plain(bubble.caption if bubble.heard is None else bubble.heard))
        ]
        for bubble in moment.phones["a"].screen.bubbles
    }
