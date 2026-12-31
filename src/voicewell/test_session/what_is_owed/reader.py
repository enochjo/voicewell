from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from voicewell.session.ids import TurnId
from voicewell.session.messages import Bubble
from voicewell.shared.languages import LanguageCode
from voicewell.test_session.played_orders import PlayedPhone
from voicewell.test_session.what_is_owed.translations import Translations

__all__ = ["OwedToReader", "Reader"]


@dataclass(frozen=True)
class OwedToReader:
    due: AbstractSet[TurnId]
    may_read: Mapping[TurnId, Sequence[Bubble]]
    reads_on_from: Bubble | None


class Reader:
    def __init__(self, phone: PlayedPhone) -> None:
        self.phone = phone
        self.language: LanguageCode | None = None
        self._shown: Mapping[TurnId, Bubble] = {}
        self._due: set[TurnId] = set()
        self._awaits: set[TurnId] = set()
        self._still_reads_in: dict[TurnId, LanguageCode] = {}

    def follows(self, turn: TurnId, *, is_gone: bool) -> None:
        if is_gone:
            self._due.discard(turn)
            self._awaits.discard(turn)
            self._still_reads_in.pop(turn, None)
        elif self.language is not None:
            self._due.add(turn)
            self._awaits.add(turn)

    def chooses(self, language: LanguageCode, translations: Translations, *, is_over: bool) -> None:
        if self.language is None:
            self.language, self._due = language, {*translations.known_in(language)}
            return
        unfinished = {turn for turn, bubble in self._shown.items() if bubble.progress != "written"}
        still_to_come = {
            turn for turn in self._shown if translations.is_left_unfinished(turn, into=language, is_over=is_over)
        }
        self._awaits = unfinished | still_to_come | (self._awaits & self._still_reads_in.keys())
        self._still_reads_in = dict.fromkeys(self._shown, self.language) | self._still_reads_in
        self.language = language

    def waits_for(self, turn: TurnId) -> bool:
        is_shown = any(turn == bubble.id for bubble in self.phone.screen.bubbles)
        return turn in self._awaits or (is_shown and turn not in self._still_reads_in)

    def owed(self, translations: Translations, *, carried_on: TurnId | None, is_over: bool) -> OwedToReader:
        read_before, language_before = self._shown, self._reads_in(carried_on)
        self._shown = {bubble.id: bubble for bubble in self.phone.screen.bubbles}
        may_read = {turn: self._may_read(turn, translations, read_before, is_over=is_over) for turn in self._shown}
        reads_on = carried_on is not None and self._reads_in(carried_on) == language_before
        return OwedToReader({*self._due}, may_read, read_before.get(carried_on) if reads_on and carried_on else None)

    def _reads_in(self, turn: TurnId | None) -> LanguageCode | None:
        return self.language if turn is None else self._still_reads_in.get(turn, self.language)

    def _may_read(
        self, turn: TurnId, translations: Translations, read_before: Mapping[TurnId, Bubble], *, is_over: bool
    ) -> Sequence[Bubble]:
        if self.language is None:
            return ()
        wanted = translations.bubble(turn, self.language, is_over=is_over)
        read_in = self._still_reads_in.get(turn)
        before = None if read_in is None else translations.words_kept(turn, read_in, is_over=is_over)
        if self.waits_for(turn):
            translations.are_followed({turn}, into=self.language)
        if self._shown[turn] == wanted:
            self._still_reads_in.pop(turn, None)
        if before is None:
            return [] if wanted is None else [wanted]
        is_better = wanted is not None and _is_better(before, than=wanted)
        may_stay = is_better or (before.progress == "written" and turn not in self._awaits)
        is_lost = is_better and read_before.get(turn) == before
        return [*([before] if may_stay else []), *([] if wanted is None or is_lost else [wanted])]


def _is_better(before: Bubble, *, than: Bubble) -> bool:
    if before.progress == "written":
        return than.progress != "written"
    return bool(before.caption) and not than.caption and than.progress == before.progress
