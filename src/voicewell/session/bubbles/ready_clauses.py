from collections import Counter
from collections.abc import Iterable, Sequence

import regex

from voicewell.session.bubbles.translator import Clause
from voicewell.session.config import TranslationSection

_SENTENCE_END = regex.compile(r"\p{Sentence_Terminal}$")


def ends_a_sentence(word: str) -> bool:
    return _SENTENCE_END.search(word) is not None


def ready_clauses(
    clauses: Iterable[Clause], said: Sequence[str], entries: TranslationSection, *, finished: bool
) -> list[Clause]:
    ready: list[Clause] = []
    for clause in clauses:
        reached = ready[-1].last_word if ready else 0
        if not reached < clause.last_word <= len(said) or not clause.text:
            break
        if ready and _repeat(ready[-1].text, other=clause.text, entries=entries):
            longer = max(clause.text, ready.pop().text, key=lambda text: len(_letters(text)))
            ready.append(Clause(clause.last_word, longer))
        else:
            ready.append(clause)
    if ready and finished:
        ready[-1] = Clause(len(said), ready[-1].text)
    elif ready and not ends_a_sentence(said[ready[-1].last_word - 1]):
        ready.pop()
    return ready


def _repeat(one: str, *, other: str, entries: TranslationSection) -> bool:
    a, b = _letters(one), _letters(other)
    shorter, longer = sorted((a, b), key=len)
    if not shorter:
        return False
    if a == b or (len(shorter) >= entries.repeat_least_letters and shorter in longer):
        return True
    shared = (_pairs(a) & _pairs(b)).total()
    return len(shorter) > 1 and 2 * shared / (len(a) + len(b) - 2) >= entries.repeat_likeness


def _letters(text: str) -> str:
    return "".join(letter for letter in text if letter.isalnum())


def _pairs(letters: str) -> Counter[str]:
    return Counter(letters[start : start + 2] for start in range(len(letters) - 1))
