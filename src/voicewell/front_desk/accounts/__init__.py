import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from voicewell.front_desk.accounts.google import GoogleSignIn
from voicewell.front_desk.database import AccountId, Database
from voicewell.shared.clock import Clock

__all__ = ["Account", "Accounts"]

KEPT_UNUSED = timedelta(days=90)
USE_WRITTEN_EVERY = timedelta(days=1)


@dataclass(frozen=True)
class Account:
    id: AccountId
    name: str
    email: str


class Accounts:
    def __init__(self, database: Database, google: GoogleSignIn, owner_email: str, clock: Clock) -> None:
        self._database = database
        self._google = google
        self._owner_email = owner_email
        self._clock = clock
        with database.changing() as tables:
            tables.execute(
                "CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "google_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, email TEXT NOT NULL)"
            )
            tables.execute(
                "CREATE TABLE IF NOT EXISTS hashed_sign_ins (mark_hash TEXT PRIMARY KEY, "
                "account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE, last_used TEXT NOT NULL)"
            )
            if tables.execute("SELECT 1 FROM sqlite_master WHERE name = 'sign_ins'").fetchone():
                now = clock.now().isoformat()
                unhashed = tables.execute("SELECT mark, account FROM sign_ins").fetchall()
                tables.executemany(
                    "INSERT INTO hashed_sign_ins VALUES (?, ?, ?)",
                    [(_hashed(mark), account, now) for mark, account in unhashed],
                )
                tables.execute("DROP TABLE sign_ins")

    @property
    def google_client_id(self) -> str:
        return self._google.client_id

    async def sign_in(self, google_id_token: str) -> str | None:
        person = await self._google.account(google_id_token)
        if person is None:
            return None
        mark = secrets.token_hex(32)
        with self._database.changing() as tables:
            tables.execute(
                "INSERT INTO accounts (google_id, name, email) VALUES (?, ?, ?) ON CONFLICT (google_id) DO UPDATE SET "
                "name = excluded.name, email = excluded.email",
                (person.id, person.name, person.email),
            )
            tables.execute(
                "INSERT INTO hashed_sign_ins SELECT ?, id, ? FROM accounts WHERE google_id = ?",
                (_hashed(mark), self._clock.now().isoformat(), person.id),
            )
        return mark

    def sign_out(self, mark: str) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM hashed_sign_ins WHERE mark_hash = ?", (_hashed(mark),))

    def signed_in(self, mark: str) -> Account | None:
        mark_hash, now = _hashed(mark), self._clock.now()
        with self._database.changing() as tables:
            tables.execute("DELETE FROM hashed_sign_ins WHERE last_used < ?", ((now - KEPT_UNUSED).isoformat(),))
            tables.execute(
                "UPDATE hashed_sign_ins SET last_used = ? WHERE mark_hash = ? AND last_used < ?",
                (now.isoformat(), mark_hash, (now - USE_WRITTEN_EVERY).isoformat()),
            )
        found = self._database.read(
            "SELECT id, name, email FROM hashed_sign_ins JOIN accounts ON id = account WHERE mark_hash = ?", mark_hash
        )
        return Account(*found[0]) if found else None

    def is_the_owners(self, account: Account) -> bool:
        return account.email == self._owner_email

    def every(self) -> list[Account]:
        return [Account(*row) for row in self._database.read("SELECT id, name, email FROM accounts ORDER BY id")]

    def delete(self, account: AccountId) -> None:
        with self._database.changing() as tables:
            tables.execute("DELETE FROM accounts WHERE id = ?", (account,))


def _hashed(mark: str) -> str:
    return hashlib.sha256(mark.encode()).hexdigest()
