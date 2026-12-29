import re
from collections.abc import Sequence

from voicewell.session.listener import as_heard

__all__ = ["letters", "said_since"]

_KHMER_LETTER = r"\u1780-\u17b3"
_MAY_END_A_WORD = re.compile(
    rf"[{_KHMER_LETTER}](?:\u17d2[{_KHMER_LETTER}]|[^\s{_KHMER_LETTER}])*|[^\s{_KHMER_LETTER}]+"
)


def letters(words: str) -> str:
    return as_heard(words).replace(" ", "").replace("'", "")


def said_since(before: str, *, now: str) -> str | None:
    said, heard = letters(before), letters(now)
    last = next((each for word in reversed(_MAY_END_A_WORD.findall(before)) if (each := letters(word))), "")
    differ = _letters_that_differ(said, heard)
    fewest, ends, length = len(said) + len(heard) + 1, 0, 0
    for word in _MAY_END_A_WORD.finditer(now):
        length += len(letters(word[0]))
        leaves_out_the_last = length < len(heard) and (
            differ[-1][length] == differ[len(said) - len(last)][length] + len(last)
        )
        if differ[-1][length] < fewest and not leaves_out_the_last:
            fewest, ends = differ[-1][length], word.end()
    misheard = fewest - max(0, len(said) - len(heard))
    if misheard > max(1, min(len(said), len(heard)) / 2):
        return None
    since = now[ends:].strip()
    return since if letters(since) else ""


def _letters_that_differ(one: str, other: str) -> Sequence[Sequence[int]]:
    rows = [list(range(len(other) + 1))]
    for at, letter in enumerate(one):
        above, row = rows[-1], [at + 1]
        for to, against in enumerate(other):
            row.append(min(above[to] + (letter != against), above[to + 1] + 1, row[to] + 1))
        rows.append(row)
    return rows
