import itertools
import re
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet

_WORD = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"|:\w+|\w+|->>|->|\|\||\S")
_ENDS_WHAT_IS_SET = frozenset({"WHERE", "RETURNING", "FROM", "ORDER", "LIMIT", "ON"})
_STANDS_ALONE = re.compile(r"\?|:\w+|\w+|'(?:[^']|'')*'")
_IS_HANDED_IN = re.compile(r"\?|:\w+")
_FROM_THE_ROW_ADDED = ("excluded", ".")


def _words_of(sql: str) -> list[str]:
    return _WORD.findall(sql)


def worked_out_in(sql: str) -> Iterator[str]:
    words = _words_of(sql)
    for place, word in enumerate(words):
        if word.upper() == "SET":
            for one in _items(words[place + 1 :]):
                if one[1:2] != ["="] or not _is_as_handed_in(one[2:]):
                    yield " ".join(one)
    if words[0].upper() in {"INSERT", "REPLACE"}:
        yield from (" ".join(one) for one in _added(words) if not _stands_alone(one))


def _is_as_handed_in(given: Sequence[str]) -> bool:
    if tuple(given[:2]) == _FROM_THE_ROW_ADDED:
        return len(given) == len((*_FROM_THE_ROW_ADDED, "column"))
    return len(given) == 1 and _IS_HANDED_IN.fullmatch(given[0]) is not None


def _stands_alone(given: Sequence[str]) -> bool:
    names = given[2:] if given[1:2] == ["."] else given
    return len(names) == 1 and _STANDS_ALONE.fullmatch(names[0]) is not None


def _added(words: Sequence[str]) -> Iterator[list[str]]:
    upper = [word.upper() for word in words]
    if "SELECT" in upper:
        yield from _items(words[upper.index("SELECT") + 1 :])
    elif "VALUES" in upper:
        yield from _in_rows(words[upper.index("VALUES") + 1 :])


def _in_rows(words: Sequence[str]) -> Iterator[list[str]]:
    begun = depth = 0
    for place, word in enumerate(words):
        if depth == 0 and word.upper() in _ENDS_WHAT_IS_SET:
            return
        depth += (word == "(") - (word == ")")
        if depth == 1 and word == "(":
            begun = place + 1
        if depth == 0 and word == ")":
            yield from _items(words[begun:place])


def _items(words: Sequence[str]) -> Iterator[list[str]]:
    one, depth = list[str](), 0
    for word in words:
        if depth == 0 and word.upper() in _ENDS_WHAT_IS_SET:
            break
        if depth == 0 and word == ",":
            yield one
            one = []
            continue
        depth += (word == "(") - (word == ")")
        one.append(word)
    yield one


def renamed_to(sql: str, columns: AbstractSet[str]) -> Iterator[str]:
    words = _words_of(sql)
    for before, word in itertools.pairwise(words):
        if word in columns and (before.upper() == "AS" or before == ")"):
            yield word


def takes_only_its_key(sql: str) -> bool:
    words = [word.upper() for word in _words_of(sql)]
    asked = words[words.index("WHERE") + 1 :] if "WHERE" in words else []
    each = " ".join(asked).split(" AND ")
    return all(re.fullmatch(r"\w+ = (?:\?|:\w+)", one) for one in each)


def table_added_to(sql: str) -> str | None:
    words = _words_of(sql)
    is_added_as_said = words[0].upper() in {"INSERT", "REPLACE"} and "SELECT" not in map(str.upper, words)
    return words[[word.upper() for word in words].index("INTO") + 1] if is_added_as_said else None


def table_changed_in(sql: str) -> str | None:
    words = _words_of(sql)
    return words[1] if words[0].upper() == "UPDATE" else None


def table_taken_from(sql: str) -> str | None:
    words = _words_of(sql)
    return words[2] if words[0].upper() == "DELETE" else None
