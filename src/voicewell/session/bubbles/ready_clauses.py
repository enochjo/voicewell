"""Which clauses of a translation are ready to show, and what ends a sentence."""

from collections import Counter
from collections.abc import Iterable, Sequence

import regex

from voicewell.session.bubbles.translator import Clause
from voicewell.session.config import TranslationSection

# One of Unicode's own sentence-ending marks, such as ".", "？" or Khmer's "។", not a hand-made list.
_SENTENCE_END = regex.compile(r"\p{Sentence_Terminal}$")


def ends_a_sentence(word: str) -> bool:
    """Whether `word`, in any script, ends a sentence."""
    return _SENTENCE_END.search(word) is not None


def ready_clauses(
    clauses: Iterable[Clause], said: Sequence[str], entries: TranslationSection, *, finished: bool
) -> list[Clause]:
    """The leading `clauses`, translating the words `said`, that can show for good, neighbours that repeat each other
    made one. If `finished`, no more words can join `said`, and they cover it whole."""
    ready: list[Clause] = []
    for clause in clauses:
        reached = ready[-1].last_word if ready else 0
        # The translator may number its clauses wrongly; from there on they can't be matched to the words.
        if not reached < clause.last_word <= len(said) or not clause.text:
            break
        if ready and _repeat(ready[-1].text, clause.text, entries):
            longer = max(clause.text, ready.pop().text, key=lambda text: len(_letters(text)))
            clause = Clause(clause.last_word, longer)
        ready.append(clause)
    if ready and finished:
        ready[-1] = Clause(len(said), ready[-1].text)
    elif ready and not ends_a_sentence(said[ready[-1].last_word - 1]):
        # The words to come may go on with it.
        ready.pop()
    return ready


def _repeat(one: str, other: str, entries: TranslationSection) -> bool:
    """Whether two clauses' translations say much the same: the same, one inside the other, or mostly the same letter
    pairs."""
    a, b = _letters(one), _letters(other)
    shorter = min(len(a), len(b))
    if not shorter:
        return False
    if a == b or (shorter >= entries.repeat_least_letters and (a in b or b in a)):
        return True
    shared = (_pairs(a) & _pairs(b)).total()
    return shorter > 1 and 2 * shared / (len(a) + len(b) - 2) >= entries.repeat_likeness


def _letters(text: str) -> str:
    return "".join(letter for letter in text if letter.isalnum())


def _pairs(letters: str) -> Counter[str]:
    return Counter(letters[start : start + 2] for start in range(len(letters) - 1))
