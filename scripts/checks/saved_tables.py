import sqlite3
import sys
import tempfile
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from checkout import ROOT

from voicewell.front_desk.faked import FakedVoicewell
from voicewell.front_desk.main import assembled
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.wire import read_rows

_LIST = ROOT / "scripts/checks/saved_tables.sql"
_COLUMNS = "SELECT name, type AS made_of, [notnull], dflt_value, pk FROM pragma_table_info('{}')"
_LIVE_NAME = "front_desk.sqlite3"


async def _no_program(_settings: Mapping[str, str]) -> None: ...


def _opened_by_the_front_desk(disk: Path) -> None:
    assembled(FakedVoicewell(SteppedClock(), disk, _no_program).outside)


@dataclass(frozen=True)
class _Table:
    name: str
    sql: str


@dataclass(frozen=True)
class _Counted:
    count: int


@dataclass(frozen=True)
class _Column:
    name: str
    made_of: str
    notnull: int
    dflt_value: str | None
    pk: int


@dataclass(frozen=True)
class _Index:
    name: str
    unique: int
    origin: str


@dataclass(frozen=True)
class _Indexed:
    name: str


def _tables_in(database: sqlite3.Connection) -> Mapping[str, str]:
    query = "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
    return {table.name: table.sql for table in read_rows(database.execute(query), _Table)}


def _rows_in(database: sqlite3.Connection, table: str) -> int:
    (counted,) = read_rows(database.execute(f"SELECT COUNT(*) AS count FROM {table}"), _Counted)
    return counted.count


def _indexed(database: sqlite3.Connection, index: _Index) -> Sequence[str]:
    return [each.name for each in read_rows(database.execute(f"PRAGMA index_info({index.name})"), _Indexed)]


def _columns_of(database: sqlite3.Connection, table: str) -> list[str]:
    columns = [
        f"{column.name} {column.made_of}{' NOT NULL' * column.notnull}"
        f"{'' if column.dflt_value is None else f' DEFAULT {column.dflt_value}'}{' PRIMARY KEY' * (column.pk > 0)}"
        for column in read_rows(database.execute(_COLUMNS.format(table)), _Column)
    ]
    unique = [
        f"UNIQUE ({', '.join(_indexed(database, index))})"
        for index in read_rows(database.execute(f"PRAGMA index_list({table})"), _Index)
        if index.unique and index.origin == "u"
    ]
    return columns + sorted(unique)


def _breach_in(table: str, new: sqlite3.Connection, *, live: sqlite3.Connection) -> str | None:
    if table not in _tables_in(new):
        return f"{table}: the rows saved in it are lost, as the Front desk makes no such table any more"
    if table not in _tables_in(live) or _rows_in(live, table) == 0:
        return f"{table}: the rows saved in it are deleted as the Front desk starts"
    wanted, held = _columns_of(new, table), _columns_of(live, table)
    if wanted == held:
        return None
    lacks = [f"lacks {column}" for column in wanted if column not in held]
    keeps = [f"still has {column}" for column in held if column not in wanted]
    return f"{table}: in the live database it {', '.join(lacks + keeps) or 'has its columns in another order'}"


def _held_against_the_live_ones() -> Mapping[str, str] | str:
    with tempfile.TemporaryDirectory() as folder:
        new_disk, live_disk = Path(folder, "new"), Path(folder, "live")
        new_disk.mkdir()
        live_disk.mkdir()
        with closing(sqlite3.connect(live_disk / _LIVE_NAME)) as live:
            live.executescript(_LIST.read_text())
            saved = list(_tables_in(live))
            for table in saved:
                values = ", ".join("1" for _ in read_rows(live.execute(_COLUMNS.format(table)), _Column))
                live.execute(f"INSERT INTO {table} VALUES ({values})")
            live.commit()
        _opened_by_the_front_desk(new_disk)
        _opened_by_the_front_desk(live_disk)
        if not (new_disk / _LIVE_NAME).is_file():
            return f"The Front desk no longer opens {_LIVE_NAME}, so it would start with none of what is saved"
        with (
            closing(sqlite3.connect(new_disk / _LIVE_NAME)) as new,
            closing(sqlite3.connect(live_disk / _LIVE_NAME)) as live,
        ):
            breaches = [breach for table in saved if (breach := _breach_in(table, new, live=live)) is not None]
            unlisted = {table: made for table, made in _tables_in(new).items() if table not in saved}
    return "\n".join(breaches) or unlisted


def _saved_tables_checked() -> str | None:
    found = _held_against_the_live_ones()
    if isinstance(found, str):
        return found
    new = [f"{table}: a new table, not yet listed. Run scripts/check write saved-tables" for table in found]
    return "\n".join(new) or None


def _saved_tables_written() -> str | None:
    found = _held_against_the_live_ones()
    if isinstance(found, str):
        return found
    with _LIST.open("a") as list_:
        list_.writelines(f"{made};\n" for made in found.values())
    return None


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["check"]:
            sys.exit(_saved_tables_checked())
        case ["write"]:
            sys.exit(_saved_tables_written())
        case _:
            sys.exit("Usage: saved_tables.py check | write")
