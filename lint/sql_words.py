import itertools
import re
from collections.abc import Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

_WORD = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"|:\w+|\w+|->>|->|\|\||\S")
_ALTERS = re.compile(
    r"(?:replace|json_\w+|jsonb_\w+|iif|substr|substring|printf|format|trim|upper|lower|concat)", re.IGNORECASE
)
_ADDS_A_COLUMN = re.compile(r"\s*ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN\s+(.+)", re.IGNORECASE | re.DOTALL)
_BEGINS = frozenset({"DELETE", "INSERT", "REPLACE", "SELECT", "UPDATE"})
_ENDS_WHAT_IS_SET = frozenset({"WHERE", "RETURNING", "FROM", "ORDER", "LIMIT", "ON"})
_STANDS_ALONE = re.compile(r"\?|:\w+|\w+|'(?:[^']|'')*'")
_IS_HANDED_IN = re.compile(r"\?|:\w+")
_BRACKETS = frozenset({"(", ")"})
_COMPARE = _BRACKETS | {"=", "!", "<", ">", "-", "IS", "NOT", "LIKE", "GLOB", "IN", "BETWEEN"}
_MADE_UP = re.compile(r"'.*'|\d+|NULL|TRUE|FALSE", re.IGNORECASE | re.DOTALL)
_ONLY_COUNTS = frozenset({"COUNT", "EXISTS"})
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
            for one in _items(words[place + 1 :], _ENDS_WHAT_IS_SET):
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
        yield from _items(words[upper.index("SELECT") + 1 :], _ENDS_WHAT_IS_SET)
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
            yield from _items(words[begun:place], _ENDS_WHAT_IS_SET)


def _items(words: Sequence[str], ends: AbstractSet[str]) -> Iterator[list[str]]:
    one, depth = list[str](), 0
    for word in words:
        if depth == 0 and word.upper() in ends:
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


def columns_changed_in(sql: str) -> list[str]:
    words = _words_of(sql)
    begun = next((place for place, word in enumerate(words) if word.upper() == "SET"), len(words))
    return [one[0] for one in _items(words[begun + 1 :], _ENDS_WHAT_IS_SET) if one]


def column_added_in(sql: str) -> Iterator[tuple[str, str]]:
    found = _ADDS_A_COLUMN.match(sql)
    if found is not None:
        yield found[1], found[2].strip()


def _table_changed_in(sql: str) -> str | None:
    words = _words_of(sql)
    if words[0].upper() != "UPDATE":
        return None
    return _table_at(words, 3 if words[1].upper() == "OR" else 1)


def table_taken_from(sql: str) -> str | None:
    words = _words_of(sql)
    if [word.upper() for word in words[:2]] == ["DROP", "TABLE"]:
        return words[-1]
    return _table_at(words, 2) if words[0].upper() == "DELETE" else None


def words_compared_with(columns: AbstractSet[str], sql: str) -> Iterator[tuple[str, str]]:
    words = _words_of(sql)
    for place, word in enumerate(words):
        for beside in (words[place + 1 :], words[:place][::-1]) if word in columns else ():
            between = len(list(itertools.takewhile(lambda each: each.upper() in _COMPARE, beside)))
            other = "".join(beside[between : between + 1])
            if set(beside[:between]) - _BRACKETS and _MADE_UP.fullmatch(other):
                yield word, other


def goes_into_a_row(sql: str, tables: Mapping[str, Sequence[str]]) -> list[bool]:
    words, is_set, found = _words_of(sql), False, list[bool]()
    added = dict(_places_added(words, tables))
    for place, word in enumerate(words):
        is_set = word.upper() == "SET" or (is_set and word.upper() not in _ENDS_WHAT_IS_SET)
        if word == "?":
            found.append(is_set or place in added)
    return found


def table_written_in(sql: str) -> str | None:
    words = _words_of(sql)
    upper = [word.upper() for word in words]
    if upper[0] in {"INSERT", "REPLACE"}:
        return _table_at(words, upper.index("INTO") + 1)
    return _table_changed_in(sql) or table_taken_from(sql)


@dataclass(frozen=True)
class Column:
    table: str
    name: str


@dataclass(frozen=True)
class Made:
    columns: Mapping[str, Sequence[str]]
    leads_to: Mapping[Column, Column]


_NO_COLUMN = frozenset({"PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "CONSTRAINT"})


def tables_made(every: Sequence[str]) -> Made:
    columns, leads_to = dict[str, Sequence[str]](), dict[Column, str]()
    for sql in every:
        words = _words_of(sql)
        if [word.upper() for word in words[:2]] == ["CREATE", "TABLE"] and "(" in words:
            table = words[words.index("(") - 1]
            held = [
                one for one in _items(words[words.index("(") + 1 : -1], frozenset()) if one[0].upper() not in _NO_COLUMN
            ]
            columns[table] = [one[0] for one in held]
            for one in held:
                upper = [word.upper() for word in one]
                if "REFERENCES" in upper:
                    leads_to[Column(table, one[0])] = one[upper.index("REFERENCES") + 1]
    return Made(columns, {column: Column(to, columns[to][0]) for column, to in leads_to.items() if to in columns})


def columns_filled(sql: str, tables: Mapping[str, Sequence[str]]) -> list[Column | None]:
    words = _words_of(sql)
    here = _tables_named(words, tables)
    added = dict(_places_added(words, tables))
    return [
        added.get(place) or _compared_with(words, place, here=here) for place, word in enumerate(words) if word == "?"
    ]


def _places_added(words: Sequence[str], tables: Mapping[str, Sequence[str]]) -> Iterator[tuple[int, Column]]:
    upper = [word.upper() for word in words]
    if upper[0] not in {"INSERT", "REPLACE"}:
        return
    start = upper.index("INTO") + 1
    table, names = words[start], list(tables.get(words[start], ()))
    if words[start + 1] == "(":
        close = words.index(")", start)
        names = [word for word in words[start + 2 : close] if word != ","]
        start = close
    begins = next((place for place, word in enumerate(upper) if place > start and word in {"VALUES", "SELECT"}), None)
    if begins is None:
        return
    column = depth = 0
    inner = int(upper[begins] == "VALUES")
    for place in range(begins + 1, len(words)):
        depth += (words[place] == "(") - (words[place] == ")")
        if depth == inner and words[place] == ",":
            column += 1
        if (depth == 0 and upper[place] in _ENDS_WHAT_IS_SET) or column >= len(names):
            return
        yield place, Column(table, names[column])


def _compared_with(words: Sequence[str], place: int, *, here: Mapping[str, Sequence[str]]) -> Column | None:
    before = [word for word in words[max(0, place - 2) : place] if word not in {"(", ","}]
    if (len(before) > 1 and before[-1] in {"=", "<", ">", "!"}) or [word.upper() for word in before[-1:]] == ["IN"]:
        named = next((word for word in reversed(words[:place]) if re.fullmatch(r"[a-z_]\w*", word)), "")
        return _column_named(named, here)
    if [word.upper() for word in words[place + 1 : place + 2]] == ["IN"]:
        return _column_named(words[place + 3], here)
    return None


def _column_named(name: str, here: Mapping[str, Sequence[str]]) -> Column | None:
    holders = [table for table, columns in here.items() if name in columns]
    return Column(holders[0], name) if len(holders) == 1 else None


def _tables_named(words: Sequence[str], tables: Mapping[str, Sequence[str]]) -> dict[str, Sequence[str]]:
    after = {"FROM", "JOIN", "INTO", "UPDATE"}
    return {
        word: tables[word] for before, word in itertools.pairwise(words) if before.upper() in after and word in tables
    }


def columns_read(sql: str, tables: Mapping[str, Sequence[str]]) -> dict[str, Column]:
    words = _words_of(sql)
    if words[0].upper() != "SELECT":
        return {}
    here = _tables_named(words, tables)
    if words[1:3] == ["*", "FROM"]:
        return {name: Column(words[3], name) for name in tables.get(words[3], ())}
    found = dict[str, Column]()
    for one in _items(words[1:], _ENDS_WHAT_IS_SET):
        named = one[:-2] if [word.upper() for word in one[-2:-1]] == ["AS"] else one
        column = _column_named(named[-1], here) if len(named) in {1, 3} else None
        if column is not None:
            found[one[-1]] = column
    return found


def columns_reckoned_with(sql: str, tables: Mapping[str, Sequence[str]]) -> list[Column]:
    words = _words_of(sql)
    if words[0].upper() != "SELECT":
        return []
    here = _tables_named(words, tables)
    reckoned = [
        one for one in _items(words[1:], _ENDS_WHAT_IS_SET) if "(" in one and one[0].upper() not in _ONLY_COUNTS
    ]
    return [column for one in reckoned for word in one if (column := _column_named(word, here)) is not None]
