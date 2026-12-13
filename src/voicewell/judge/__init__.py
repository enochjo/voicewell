"""The judge: the model that reads a Test clip's Answer key to cut it into clauses with key questions, and says what a
reader of the translation shown would answer to them, for the Bench's Measures of meaning."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Turn:
    """One turn of the Answer key, its `words` in the order said."""

    speaker: str
    words: tuple[str, ...]


@dataclass(frozen=True)
class KeyQuestion:
    """A question a reader must answer rightly to have understood a clause, and its right `answer`, in the language
    said."""

    question: str
    answer: str


@dataclass(frozen=True)
class Clause:
    """A short stretch of what was said, words `first` to `last`, numbered from 0 across the Answer key's turns, in
    order, with its key questions."""

    first: int
    last: int
    questions: tuple[KeyQuestion, ...]


# What a reader of one translation shown would answer to one key question: rightly; wrongly, which misleads them; or
# nothing, as it doesn't say.
type Verdict = Literal["right", "wrong", "unanswered"]


class Judge(Protocol):
    """Judges meaning faithfully and the same way every time; each call gives None, no answer, when it fails for any
    reason, and never raises."""

    @property
    def dollars_used(self) -> float:
        """What every call so far used of the owner's subscription, answered or not, in the US dollars reported for
        it; it is never billed."""
        ...

    async def clauses(self, turns: Sequence[Turn]) -> tuple[Clause, ...] | None:
        """`turns`, the whole Answer key in the order said, cut into short clauses in order, each with its key
        questions."""
        ...

    async def verdicts(
        self, said: str, questions: Sequence[KeyQuestion], shown: Sequence[str]
    ) -> tuple[tuple[Verdict, ...], ...] | None:
        """For each translation in `shown`, judged alone, a reader's Verdict on each of `questions`, in order, about
        the clause `said`."""
        ...

    async def invented(self, said: str, shown: str) -> int | None:
        """How many things the translation `shown` tells a reader that `said`, everything said, doesn't support."""
        ...


__all__ = ["Clause", "Judge", "KeyQuestion", "Turn", "Verdict"]
