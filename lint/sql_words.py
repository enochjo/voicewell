import itertools
import re
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet

_WORD = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"|:\w+|\w+|->>|->|\|\||\S")
_ALTERS = re.compile(
    r"(?:replace|json_\w+|jsonb_\w+|iif|substr|substring|printf|format|trim|upper|lower|concat)", re.IGNORECASE
)
_BEGINS = frozenset({"DELETE", "INSERT", "REPLACE", "SELECT", "UPDATE"})
_ENDS_WHAT_IS_SET = frozenset({"WHERE", "RETURNING", "FROM", "ORDER", "LIMIT", "ON"})
_STANDS_ALONE = re.compile(r"\?|:\w+|\w+|'(?:[^']|'')*'")
_IS_HANDED_IN = re.compile(r"\?|:\w+")
_FROM_THE_ROW_ADDED = ("excluded", ".")


def _words_of(sql: str) -> list[str]:
    words = [word.strip('"') for word in _WORD.findall(sql)]
    depth = 0
    for place, word in enumerate(words):
        depth += (word == "(") - (word == ")")
        if words[0].upper() == "WITH" and depth == 0 and word.upper() in _BEGINS:
            return words[place:]
    return words


def _table_at(words: Sequence[str], place: int) -> str:
    return words[place + 2] if words[place + 1 : place + 2] == ["."] else words[place]


def altered_in(sql: str) -> list[str]:
    words = _WORD.findall(sql)
    called = [f"{word}(" for word, after in itertools.pairwise(words) if after == "(" and _ALTERS.fullmatch(word)]
    return [*called, *(word for word in words if word.upper() == "CASE" or word == "||")]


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
    each = re.split(r"(?i) AND ", " ".join(_asked_in(sql)))
    return all(re.fullmatch(r"\w+ = (?:\?|:\w+)", one) for one in each)


def takes_only(sql: str, *, kind: str) -> bool:
    each = [] if " OR " in (asked := " ".join(_asked_in(sql))).upper() else re.split(r"(?i) AND ", asked)
    return any(re.fullmatch(rf"\w+ ->> 'kind' = '{kind}'", one) for one in each)


def _asked_in(sql: str) -> Sequence[str]:
    words = _words_of(sql)
    return words[next((place for place, word in enumerate(words, 1) if word.upper() == "WHERE"), len(words)) :]


def columns_changed_in(sql: str) -> list[str]:
    words = _words_of(sql)
    begun = next((place for place, word in enumerate(words) if word.upper() == "SET"), len(words))
    return [one[0] for one in _items(words[begun + 1 :]) if one]


def table_added_to(sql: str) -> str | None:
    words = _words_of(sql)
    is_added_as_said = words[0].upper() in {"INSERT", "REPLACE"} and "SELECT" not in map(str.upper, words)
    return _table_at(words, [word.upper() for word in words].index("INTO") + 1) if is_added_as_said else None


def table_changed_in(sql: str) -> str | None:
    words = _words_of(sql)
    if words[0].upper() != "UPDATE":
        return None
    return _table_at(words, 3 if words[1].upper() == "OR" else 1)


def table_taken_from(sql: str) -> str | None:
    words = _words_of(sql)
    return _table_at(words, 2) if words[0].upper() == "DELETE" else None


def table_written_in(sql: str) -> str | None:
    words = _words_of(sql)
    upper = [word.upper() for word in words]
    if upper[0] in {"INSERT", "REPLACE"}:
        return _table_at(words, upper.index("INTO") + 1)
    return table_changed_in(sql) or table_taken_from(sql)
