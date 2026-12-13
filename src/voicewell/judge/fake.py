"""The judge's one fake, for the Bench's own tests: fixed rules that are plainly not judging, read through the
translator's fake, whose Hangul letters stand for capitals."""

from collections.abc import Sequence

from voicewell.judge import Clause, KeyQuestion, Turn, Verdict

# What each call uses of the subscription, in US dollars: a round figure, plainly not Claude Code's.
_DOLLARS_A_CALL = 0.10


class FakeJudge:
    """A Judge cutting each turn into one clause whose one key question asks for its last word. A translation answers
    it right when it holds that word, and wrong when it holds the clause's first word but not its last, as a draft cut
    off before the verb misleads; and invents each word that wasn't said. Each call uses 10 US cents, answered or not.
    A test may make it `fails`, or name a word, `answers_nothing_holding`, that leaves a translation answering nothing."""

    def __init__(self) -> None:
        self.fails = False
        self.answers_nothing_holding: str | None = None
        # One mark for each call made, as calls come on more than one thread.
        self._call_marks: list[None] = []

    @property
    def dollars_used(self) -> float:
        return _DOLLARS_A_CALL * len(self._call_marks)

    async def clauses(self, turns: Sequence[Turn]) -> tuple[Clause, ...] | None:
        self._call_marks.append(None)
        if self.fails:
            return None
        clauses, at = [], 0
        for turn in turns:
            last = at + len(turn.words) - 1
            asked = KeyQuestion(f"What is the last word of {turn.speaker}'s turn?", turn.words[-1])
            clauses.append(Clause(at, last, (asked,)))
            at = last + 1
        return tuple(clauses)

    async def verdicts(
        self, said: str, questions: Sequence[KeyQuestion], shown: Sequence[str]
    ) -> tuple[tuple[Verdict, ...], ...] | None:
        self._call_marks.append(None)
        if self.fails:
            return None
        first = _words(said)[0]
        return tuple(
            tuple(
                "unanswered"
                if self.answers_nothing_holding in _words(text)
                else "right"
                if _letters(question.answer) in _words(text)
                else "wrong"
                if first in _words(text)
                else "unanswered"
                for question in questions
            )
            for text in shown
        )

    async def invented(self, said: str, shown: str) -> int | None:
        self._call_marks.append(None)
        if self.fails:
            return None
        return len(set(_words(shown)) - set(_words(said)))


def _letters(word: str) -> str:
    """`word`'s letters as capitals, each Hangul letter the translator's fake writes read back as its capital."""
    read = (chr(ord(letter) - 0xAC00 + ord("A")) if 0xAC00 <= ord(letter) < 0xAC00 + 26 else letter for letter in word)
    return "".join(letter.upper() for letter in read if letter.isascii() and letter.isalpha())


def _words(text: str) -> list[str]:
    return [letters for word in text.split() if (letters := _letters(word))]
