from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from typing import Literal

from voicewell.session.ids import PhraseId, TurnId
from voicewell.session.messages import Bubble, Progress
from voicewell.shared.languages import LanguageCode
from voicewell.test_session.played_orders import (
    SPOKEN,
    Asked,
    TranslationOf,
    phrases_in,
    translated,
)
from voicewell.test_session.what_is_owed.sentences import GIVEN_UP_ON_AFTER_SECONDS, Sentences, Turn

__all__ = ["Translations"]


@dataclass(frozen=True)
class Came:
    letters: Mapping[PhraseId, str]
    words: str


@dataclass(frozen=True)
class Translation:
    asked: Asked
    letters: Mapping[PhraseId, str]
    stands: Literal["asked", "given up on", "wanted anew"] = "asked"


class Translations:
    def __init__(self, sentences: Sentences) -> None:
        self._sentences = sentences
        self._latest: dict[tuple[LanguageCode, TurnId], Translation] = {}
        self._came: dict[tuple[LanguageCode, TurnId], Came] = {}
        self._followed_in: set[tuple[LanguageCode, TurnId]] = set()

    def follow(self, turn: TurnId, *, read: AbstractSet[LanguageCode]) -> None:
        now = self._sentences.now.get(turn)
        if now is None:
            self._latest = {key: latest for key, latest in self._latest.items() if key[1] != turn}
            self._came = {key: came for key, came in self._came.items() if key[1] != turn}
            self._followed_in = {key for key in self._followed_in if key[1] != turn}
            return
        self._followed_in |= {(language, turn) for language in read}
        already = {key for key, came in self._came.items() if key[1] == turn and came.letters == now.letters}
        self._latest = {key: latest for key, latest in self._latest.items() if key not in already}

    def is_asked(self, asked: Asked, *, of: TranslationOf, turn: TurnId) -> None:
        key, now = (of.into, turn), self._sentences.now[turn]
        latest = self._latest.get(key)
        came = self._came.get(key)
        assert came is None or came.letters != now.letters, f"Haiku is asked for {of}, which came already"
        if latest is not None and latest.letters == now.letters:
            assert latest.stands != "asked", f"Haiku is asked for {of} twice at once"
            assert latest.stands == "wanted anew", f"Haiku is asked again for {of}, given up on already"
        self._latest[key] = Translation(asked, now.letters)

    def come(self, of: TranslationOf) -> None:
        translated_letters = Turn(phrases_in(of.words), (), may_change=False).letters
        for turn, now in self._sentences.now.items():
            key = of.into, turn
            latest, came = self._latest.get(key), self._came.get(key)
            if latest is not None and latest.letters == translated_letters:
                self._came[key] = Came(translated_letters, of.words)
                del self._latest[key]
                continue
            still_stands = key in self._followed_in and translated_letters.items() <= now.letters.items()
            if still_stands and (came is None or came.letters.keys() < translated_letters.keys()):
                self._came[key] = Came(translated_letters, of.words)

    def fail(self, asked: Asked) -> None:
        for key, latest in self._latest.items():
            if latest.asked is asked:
                self._comes_to_nothing(key, latest)

    def are_waited_for(self, asked: Sequence[Asked]) -> None:
        for key, latest in self._latest.items():
            is_late = latest.asked in asked and latest.asked.seconds >= GIVEN_UP_ON_AFTER_SECONDS
            if is_late and latest.stands == "asked":
                self._comes_to_nothing(key, latest)

    def _comes_to_nothing(self, key: tuple[LanguageCode, TurnId], latest: Translation) -> None:
        self._latest[key] = replace(latest, stands="given up on")
        now, came = self._sentences.now[key[1]].letters, self._came.get(key)
        if came is not None and latest.letters == now and not came.letters.items() <= now.items():
            del self._came[key]

    def are_wanted_again(self, language: LanguageCode) -> None:
        for (into, turn), latest in self._latest.items():
            if into == language and latest.stands == "given up on":
                self._latest[into, turn] = replace(latest, stands="wanted anew")

    def are_followed(self, turns: AbstractSet[TurnId], *, into: LanguageCode) -> None:
        self._followed_in |= {(into, turn) for turn in turns}

    def known_in(self, language: LanguageCode) -> AbstractSet[TurnId]:
        return {turn for into, turn in self._followed_in if into == language}

    def coming_in(self, language: LanguageCode) -> AbstractSet[TurnId]:
        return {
            turn
            for (into, turn), latest in self._latest.items()
            if into == language and latest.stands == "asked" and latest.letters == self._sentences.now[turn].letters
        }

    def is_left_unfinished(self, turn: TurnId, *, into: LanguageCode, is_over: bool) -> bool:
        return (into, turn) in self._followed_in and self._progress(turn, into, is_over=is_over) != "written"

    def bubble(self, turn: TurnId, language: LanguageCode, *, is_over: bool) -> Bubble | None:
        is_asked_for = self._stands(turn, language) is not None
        return self.words_kept(turn, language, is_over=is_over) if is_asked_for or is_over else None

    def words_kept(self, turn: TurnId, language: LanguageCode, *, is_over: bool) -> Bubble | None:
        now = self._sentences.now.get(turn)
        if now is None:
            return None
        progress = self._progress(turn, language, is_over=is_over)
        came = Came(now.letters, now.stands) if language == SPOKEN else self._came.get((language, turn))
        if came is None or came.letters.keys().isdisjoint(now.settled):
            return Bubble(turn, "", now.words, progress)
        since = [words for phrase, words in now.settled.items() if phrase not in came.letters]
        caption = " ".join(
            [came.words if language == SPOKEN else translated(came.words, into=language), *since, *now.being_said]
        )
        return Bubble(turn, caption, None if language == SPOKEN else now.words, progress)

    def _progress(self, turn: TurnId, language: LanguageCode, *, is_over: bool) -> Progress:
        now, stands = self._sentences.now[turn], self._stands(turn, language)
        if is_over:
            return "written" if stands == "written" and not now.being_said else "not_captioned"
        return "on_its_way" if stands is None or now.may_change else stands

    def _stands(self, turn: TurnId, language: LanguageCode) -> Progress | None:
        now, latest = self._sentences.now.get(turn), self._latest.get((language, turn))
        if now is None or not now.settled:
            return "on_its_way"
        came = self._came.get((language, turn))
        if language == SPOKEN or (came is not None and came.letters == now.letters):
            return "written"
        if latest is None or latest.letters != now.letters or latest.stands == "wanted anew":
            return None
        return "on_its_way" if latest.stands == "asked" else "not_captioned"
