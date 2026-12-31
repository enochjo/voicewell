from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet

from voicewell.session.ids import TurnId
from voicewell.session.messages import Bubble
from voicewell.shared.languages import LanguageCode
from voicewell.test_session.played_orders import (
    PlayedPhone,
)
from voicewell.test_session.what_is_owed.sentences import Phrase
from voicewell.test_session.what_is_owed.translations import Translations

__all__ = ["Reader"]


class Reader:
    def __init__(self, phone: PlayedPhone) -> None:
        self.phone = phone
        self.language: LanguageCode | None = None
        self.is_new = False
        self.shown: Mapping[TurnId, Bubble] = {}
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

    def begins(self, language: LanguageCode, due: AbstractSet[TurnId]) -> None:
        self.language, self.is_new, self._due = language, True, {*due}

    def changes_to(self, language: LanguageCode, translations: Translations, *, is_over: bool) -> None:
        assert self.language is not None, "a reader changes from one language to another"
        unfinished = {turn for turn, bubble in self.shown.items() if bubble.progress != "written"}
        still_to_come = {
            turn for turn in self.shown if translations.is_left_unfinished(turn, into=language, is_over=is_over)
        }
        self._awaits = unfinished | still_to_come | (self._awaits & self._still_reads_in.keys())
        self._still_reads_in = dict.fromkeys(self.shown, self.language) | self._still_reads_in
        self.language = language

    def check(self, translations: Translations, *, carried_on: TurnId | None, is_over: bool) -> None:
        language_before = self._reads_in(carried_on)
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
        if carried_on is not None and self._reads_in(carried_on) == language_before:
            self._check_it_reads_on(shown_before.get(carried_on), now=self.shown.get(carried_on))

    def _reads_in(self, turn: TurnId | None) -> LanguageCode | None:
        return self.language if turn is None else self._still_reads_in.get(turn, self.language)

    def _check_it_reads_on(self, before: Bubble | None, *, now: Bubble | None) -> None:
        if before is None or now is None:
            return
        goes_on = now.caption.startswith(before.caption) and (now.heard or "").startswith(before.heard or "")
        assert goes_on, f"{self.phone.audio_key} loses words of {before} as more is said: {now}"

    def check_that_nothing_said_is_missing(self, phrases: Iterable[Phrase]) -> None:
        for said in phrases:
            if (bubble := self.shown.get(said.turn)) is not None:
                reads = bubble.caption if bubble.heard is None else bubble.heard
                assert said.words in reads, f"{self.phone.audio_key} doesn't read {said.words} in {bubble}"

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


def _is_better(before: Bubble, *, than: Bubble) -> bool:
    if before.progress == "written":
        return than.progress != "written"
    return bool(before.caption) and not than.caption and than.progress == before.progress
