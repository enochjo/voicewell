from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal, Protocol

from voicewell.session.bubbles.ready_clauses import ends_a_sentence

__all__ = ["Case", "Mark", "Punctuator", "WordsAsHeard", "Written", "each_sentence_capitalised"]

type Case = Literal["lower", "capitalised", "upper"]
type Mark = Literal["", ".", ",", "?"]


@dataclass(frozen=True)
class Written:
    case: Case
    mark: Mark


class Punctuator(Protocol):
    def written(self, words: tuple[str, ...]) -> tuple[Written, ...]: ...


class WordsAsHeard:
    def written(self, words: tuple[str, ...]) -> tuple[Written, ...]:
        return (Written("lower", ""),) * len(words)


def each_sentence_capitalised(speech: Sequence[Written]) -> tuple[Written, ...]:
    marks_before = (".", *(word.mark for word in speech))
    return tuple(
        replace(word, case="capitalised") if word.case == "lower" and ends_a_sentence(before) else word
        for before, word in zip(marks_before, speech, strict=False)
    )
