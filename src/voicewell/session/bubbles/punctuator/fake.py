from collections.abc import Sequence
from dataclasses import dataclass

from voicewell.session.bubbles.punctuator import Case, Mark, WordsAsHeard, Written, each_sentence_capitalised

_MARKS: tuple[Mark, ...] = (".", ",", "?")


@dataclass(frozen=True)
class _Scripted:
    heard: str
    written: Written


class FakePunctuator:
    def __init__(self, properly_written: Sequence[str]) -> None:
        self._properly_written = properly_written

    def written(self, words: tuple[str, ...]) -> tuple[Written, ...]:
        return each_sentence_capitalised(self._as_scripted(words))

    def _as_scripted(self, words: tuple[str, ...]) -> Sequence[Written]:
        script = [_read(word) for text in self._properly_written for word in text.split()]
        for first in range(len(script)):
            said = script[first : first + len(words)]
            if tuple(each.heard for each in said) == words:
                return [each.written for each in said]
        return WordsAsHeard().written(words)


def as_heard(properly_written: str) -> str:
    return " ".join(_read(word).heard for word in properly_written.split())


def _read(word: str) -> _Scripted:
    mark: Mark = next((mark for mark in _MARKS if word.endswith(mark)), "")
    bare = word.removesuffix(mark)
    return _Scripted(bare.lower(), Written(_case_of(bare), mark))


def _case_of(word: str) -> Case:
    if len(word) > 1 and word.isupper():
        return "upper"
    return "capitalised" if word[0].isupper() else "lower"
