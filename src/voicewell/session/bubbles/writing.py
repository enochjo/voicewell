import functools

from voicewell.session.bubbles.punctuator import Case, Punctuator
from voicewell.shared.languages import LANGUAGES

_ANSWERS_KEPT = 4096


class Writing:
    def __init__(self, punctuator: Punctuator) -> None:
        self._punctuated = functools.lru_cache(_ANSWERS_KEPT)(punctuator.written)

    def for_a_reader(
        self, words: tuple[str, ...], *, goes_on_from: tuple[str, ...], language: str | None, still_open: bool
    ) -> tuple[str, ...]:
        if language is None or not LANGUAGES[language].punctuated:
            return words
        speech = (*goes_on_from, *words)
        shown = []
        for number, (word, written) in enumerate(zip(speech, self._punctuated(speech), strict=True), 1):
            is_a_guess = still_open and number == len(speech)
            shown.append(_in_case(word, written.case) + ("" if is_a_guess else written.mark))
        return tuple(shown[len(goes_on_from) :])


def _in_case(word: str, case: Case) -> str:
    match case:
        case "lower":
            return word
        case "capitalised":
            return word[0].upper() + word[1:]
        case "upper":
            return word.upper()
