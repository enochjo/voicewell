import sqlite3
import sys
import tempfile
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

from checkout import ROOT

from voicewell.front_desk.faked import FakedVoicewell
from voicewell.front_desk.main import assembled
from voicewell.shared.clock.fake import SteppedClock

_LIST = ROOT / "scripts/checks/saved_tables.sql"
_LIVE_NAME = "front_desk.sqlite3"


async def _no_program(_settings: Mapping[str, str]) -> None: ...


def _opened_by_the_front_desk(disk: Path) -> None:
    assembled(FakedVoicewell(SteppedClock(), disk, _no_program).outside)


def _tables_in(database: sqlite3.Connection) -> dict[str, str]:
    query = "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
    return dict(database.execute(query).fetchall())


def _columns_of(database: sqlite3.Connection, table: str) -> list[str]:
    columns = [
        f"{name} {kind}{' NOT NULL' * needed}{'' if default is None else f' DEFAULT {default}'}{' PRIMARY KEY' * (key > 0)}"
        for _, name, kind, needed, default, key in database.execute(f"PRAGMA table_info({table})")
    ]
    unique = [
        f"UNIQUE ({', '.join(column for _, _, column in database.execute(f'PRAGMA index_info({index})'))})"
        for _, index, is_unique, origin, _ in database.execute(f"PRAGMA index_list({table})")
        if is_unique and origin == "u"
    ]
    return columns + sorted(unique)


def _breach_in(table: str, new: sqlite3.Connection, *, live: sqlite3.Connection) -> str | None:
    if table not in _tables_in(new):
        return f"{table}: the rows saved in it are lost, as the Front desk makes no such table any more"
    if table not in _tables_in(live) or not live.execute(f"SELECT 1 FROM {table}").fetchone():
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
                values = ", ".join("1" for _ in live.execute(f"PRAGMA table_info({table})"))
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
