"""The saved tables' check: opens a database made from saved_tables.sql, the tables the live one may still hold, with today's
Front desk, and fails, naming each table, when it then isn't what a new one would be. `write` adds new tables to the list."""

import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from checkout import ROOT

from voicewell.front_desk.accounts.google.fake import FakeGoogleSignIn
from voicewell.front_desk.credits.stripe.fake import FakeStripe
from voicewell.front_desk.main import Outside, assembled
from voicewell.front_desk.sessions import GivenToSessions
from voicewell.front_desk.sessions.cloudflare.fake import FakeCloudflare
from voicewell.gpus.runpod.fake import FakeRunPod
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.home_shelf.fake import FakeHomeShelf

LIST = ROOT / "scripts/checks/saved_tables.sql"
# What the live database's file is called. Said here again on purpose: under another name, it would start empty.
LIVE_NAME = "front_desk.sqlite3"


def opened_by_the_front_desk(disk: Path) -> None:
    """Has today's Front desk open the database on `disk`, making or changing its tables as it starts."""
    clock = SteppedClock()
    assembled(
        Outside(
            clock=clock,
            runpod=FakeRunPod(clock),
            cloudflare=FakeCloudflare(clock),
            google=FakeGoogleSignIn("client"),
            stripe=FakeStripe(test_mode=True),
            shelf=FakeHomeShelf(clock),
            disk=disk,
            phone_page=disk,
            owner_email="owner@voicewell.test",
            given_to_sessions=GivenToSessions("https://voicewell.test", "", ""),
        )
    )


def tables_in(database: sqlite3.Connection) -> dict[str, str]:
    """The statement that made each table, by its name."""
    query = "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid"
    return dict(database.execute(query).fetchall())


def columns_of(database: sqlite3.Connection, table: str) -> list[str]:
    """Each column of `table` as SQL would declare it, in order, then each set of columns no two rows may share."""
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


def breach_in(table: str, new: sqlite3.Connection, live: sqlite3.Connection) -> str | None:
    """What would go wrong with the rows the live database holds in `table`, if anything."""
    if table not in tables_in(new):
        return f"{table}: the rows saved in it are lost, as the Front desk makes no such table any more"
    if table not in tables_in(live) or not live.execute(f"SELECT 1 FROM {table}").fetchone():
        return f"{table}: the rows saved in it are deleted as the Front desk starts"
    wanted, held = columns_of(new, table), columns_of(live, table)
    if wanted == held:
        return None
    lacks = [f"lacks {column}" for column in wanted if column not in held]
    keeps = [f"still has {column}" for column in held if column not in wanted]
    return f"{table}: in the live database it {', '.join(lacks + keeps) or 'has its columns in another order'}"


def check_saved_tables(*, write: bool) -> int:
    with tempfile.TemporaryDirectory() as folder:
        new_disk, live_disk = Path(folder, "new"), Path(folder, "live")
        new_disk.mkdir()
        live_disk.mkdir()
        with closing(sqlite3.connect(live_disk / LIVE_NAME)) as live:
            live.executescript(LIST.read_text())
            saved = list(tables_in(live))
            for table in saved:
                # One row, of a value every kind of column takes.
                values = ", ".join("1" for _ in live.execute(f"PRAGMA table_info({table})"))
                live.execute(f"INSERT INTO {table} VALUES ({values})")
            live.commit()
        opened_by_the_front_desk(new_disk)
        opened_by_the_front_desk(live_disk)
        if not (new_disk / LIVE_NAME).is_file():
            print(f"The Front desk no longer opens {LIVE_NAME}, so it would start with none of what is saved")
            return 1
        with (
            closing(sqlite3.connect(new_disk / LIVE_NAME)) as new,
            closing(sqlite3.connect(live_disk / LIVE_NAME)) as live,
        ):
            breaches = [breach for table in saved if (breach := breach_in(table, new, live))]
            unlisted = {table: made for table, made in tables_in(new).items() if table not in saved}
    if breaches:
        print("\n".join(breaches))
        return 1
    if write:
        with LIST.open("a") as list_:
            list_.writelines(f"{made};\n" for made in unlisted.values())
        return 0
    for table in unlisted:
        print(f"{table}: a new table, not yet listed. Run uv run python scripts/checks/saved_tables.py write")
    return 1 if unlisted else 0


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["check"]:
            sys.exit(check_saved_tables(write=False))
        case ["write"]:
            sys.exit(check_saved_tables(write=True))
        case _:
            sys.exit("Usage: saved_tables.py check | write")
