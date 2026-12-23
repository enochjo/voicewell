"""The Front desk's notes of its sessions, one for each whose GPU was rented, kept across restarts."""

import sqlite3
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.front_desk.database import FrontDeskDatabase
from voicewell.front_desk.renting.rentals import Rental

__all__ = ["Note", "SessionNotes"]

# How long after a session ends its Guests may still become Members of its Group, from Ended.
JOINABLE_AFTER_THE_END = timedelta(minutes=30)


@dataclass(frozen=True)
class Note(Rental):
    """One session, by its number `id`: its Rental, the Group it is held for, the Google id of its Host, the marks that
    let the Host's Phone and any Guest's in, and how far it has got."""

    group_id: str
    group_name: str
    host: str
    host_mark: str
    guest_mark: str
    id: int
    # The session's own invite, and when it was first found ready; None until then.
    invite: str | None
    ready_at: datetime | None
    # Why its start failed, if it did.
    failed: str | None
    # When it was last seen running.
    seen_at: datetime
    # When it was asked to end, whoever asked.
    asked_at: datetime | None
    # When it ended, once its bill is closed.
    ended_at: datetime | None

    @property
    def over_at(self) -> datetime | None:
        """When it ended or, until that is known, was asked to; None while it is starting or live."""
        return self.ended_at or self.asked_at

    def may_be_joined(self, now: datetime) -> bool:
        """Whether, if it was ever ready, its Guests may become Members of its Group at `now`."""
        return self.over_at is None or now <= self.over_at + JOINABLE_AFTER_THE_END


_COLUMNS = ", ".join(field.name for field in fields(Note))


class SessionNotes:
    """Every session's note, in `database`, each list first started first."""

    def __init__(self, database: FrontDeskDatabase) -> None:
        self._database = database
        with database.changing() as tables:
            # A column to each of Note's fields, and when the session's GPU was ended.
            tables.execute(
                "CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY, group_id TEXT NOT NULL, "
                "group_name TEXT NOT NULL, host TEXT NOT NULL, host_mark TEXT NOT NULL, guest_mark TEXT NOT NULL, "
                "gpu TEXT NOT NULL, card TEXT NOT NULL, dollars_per_hour TEXT NOT NULL, rented_at TEXT NOT NULL, "
                "tunnel TEXT NOT NULL, session_address TEXT NOT NULL, shared_secret TEXT NOT NULL, invite TEXT, "
                "ready_at TEXT, failed TEXT, seen_at TEXT NOT NULL, asked_at TEXT, ended_at TEXT, gone_at TEXT)"
            )

    def add(
        self, rental: Rental, *, group_id: str, group_name: str, host: str, host_mark: str, guest_mark: str
    ) -> Note:
        """The note of a new session on `rental`."""
        kept = asdict(rental) | {
            "group_id": group_id,
            "group_name": group_name,
            "host": host,
            "host_mark": host_mark,
            "guest_mark": guest_mark,
            "seen_at": rental.rented_at,
        }
        with self._database.changing() as tables:
            added = tables.execute(
                f"INSERT INTO sessions ({', '.join(kept)}) VALUES ({', '.join('?' * len(kept))})",
                [_written(value) for value in kept.values()],
            )
        assert added.lastrowid is not None
        return self.noted(added.lastrowid)

    def ready(self, session: int, invite: str, at: datetime) -> None:
        """Notes that session number `session` was first found ready `at`, with its own `invite`."""
        self._change(session, invite=invite, ready_at=at)

    def seen(self, session: int, at: datetime) -> None:
        """Notes that session number `session` was seen running `at`."""
        self._change(session, seen_at=at)

    def asked_to_end(self, session: int, at: datetime) -> None:
        """Notes that session number `session` was asked to end `at`."""
        self._change(session, asked_at=at)

    def ended(self, session: int, at: datetime, failed: str | None) -> None:
        """Notes that session number `session` ended `at`, its bill closed, and why its start `failed`, if it did."""
        self._change(session, ended_at=at, failed=failed)

    def gone(self, session: int, at: datetime) -> None:
        """Notes that session number `session`'s GPU was ended `at`, so nothing is left of it."""
        self._change(session, gone_at=at)

    def hand_over(self, host: str, to: str) -> None:
        """Makes every session `host` hosted one of `to`'s."""
        with self._database.changing() as tables:
            tables.execute("UPDATE sessions SET host = ? WHERE host = ?", (to, host))

    def _change(self, session: int, **kept: str | datetime | None) -> None:
        with self._database.changing() as tables:
            tables.execute(
                f"UPDATE sessions SET {', '.join(f'{column} = ?' for column in kept)} WHERE id = ?",
                [*(_written(value) for value in kept.values()), session],
            )

    def noted(self, session: int) -> Note:
        """The note of session number `session`."""
        (note,) = self._where("id = ?", session)
        return note

    def live(self) -> list[Note]:
        """Every session starting or live, and not asked to end."""
        return self._where("ended_at IS NULL AND asked_at IS NULL")

    def not_gone(self) -> list[Note]:
        """Every session whose GPU hasn't been ended, over or not."""
        return self._where("gone_at IS NULL")

    def marked(self, mark: str) -> Note | None:
        """The newest session whose Host mark, Guests' mark or own invite is `mark`."""
        return next(reversed(self._where("? IN (host_mark, guest_mark, invite)", mark)), None)

    def at(self, session_address: str) -> Note | None:
        """The session at `session_address`."""
        return next(reversed(self._where("session_address = ?", session_address)), None)

    def _where(self, condition: str, *values: str | int) -> list[Note]:
        rows = self._database.read(f"SELECT {_COLUMNS} FROM sessions WHERE {condition} ORDER BY id", *values)
        return [_read(row) for row in rows]


def _written(value: str | Decimal | datetime | None) -> str | None:
    match value:
        case datetime():
            return value.isoformat()
        case Decimal():
            return str(value)
        case _:
            return value


def _read(row: sqlite3.Row) -> Note:
    kept = dict(row)
    for column in ("rented_at", "ready_at", "seen_at", "asked_at", "ended_at"):
        kept[column] = None if kept[column] is None else datetime.fromisoformat(kept[column])
    return Note(**kept | {"dollars_per_hour": Decimal(kept["dollars_per_hour"])})
